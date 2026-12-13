"""Case pipeline: forecast check, counterfactual replay, scenario catalog.

Jobs run on a 3-worker pool, so at most 3 generations are ever in flight, and every
POST /generations passes a 10-per-minute limiter. POST /generations is never retried.
"""
import json
import shutil
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import mapctx, clips, judge, scoring, store
from . import reactor_client as rc

LABEL = "Generated illustration - not evidence, not a safety assessment."
CF_LABEL = "Illustration - not a prediction of what would have happened"
DEFAULT_SEED = 1000
TERMINAL = {"done", "failed"}

EXEC = ThreadPoolExecutor(max_workers=3, thread_name_prefix="gen")
HALT = {"reason": None}  # set on 402: stop creating generations until restart
_upload_lock = threading.Lock()
_finish_lock = threading.Lock()


class _Limiter:
    def __init__(self, n=10, per=60.0):
        self.n, self.per, self.t, self.lock = n, per, deque(), threading.Lock()

    def acquire(self):
        while True:
            with self.lock:
                now = time.time()
                while self.t and now - self.t[0] > self.per:
                    self.t.popleft()
                if len(self.t) < self.n:
                    self.t.append(now)
                    return
                wait = self.per - (now - self.t[0]) + 0.1
            time.sleep(wait)


LIMIT = _Limiter()


# ---- prompts -----------------------------------------------------------------

CAMERAS = {
    "car": ("Forward-facing dashcam view from inside a car", "camera car", "car"),
    "bicycle": ("Forward-facing camera mounted on a bicycle ridden in traffic", "camera bicycle", "bicycle"),
    "robot": ("Low forward-facing camera on a small sidewalk delivery robot, about half a metre above the ground, "
              "moving at walking pace", "robot", "robot"),
}


def _clause(text):
    text = (text or "").strip().rstrip(".")
    for prefix in ("the camera car ", "the camera bicycle ", "the camera vehicle ", "the robot "):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
    return text[:1].lower() + text[1:] if text else text


def build_prompt(scene, ego_action, extra=None, camera="car"):
    view, noun, vehicle = CAMERAS.get(camera, CAMERAS["car"])
    lines = [
        f"{view}, one continuous shot, realistic footage.",
        f"Scene: {scene.strip()}",
        f"The {noun} {_clause(ego_action)}.",
    ]
    if extra:
        lines.append(extra.strip().rstrip(".") + ".")
    lines.append(f"Other {'people and ' if camera == 'robot' else ''}road users behave naturally. The camera moves only with the {vehicle}.")
    return "\n".join(lines)


# ---- case creation -------------------------------------------------------------

def create_case(clip_src, t0, seconds=5, crop=None, lat=None, lng=None, source=None, filename=None, camera="car",
                location_source=None):
    seconds = int(seconds)
    if camera not in CAMERAS:
        raise clips.ClipError(f"camera must be one of {sorted(CAMERAS)}")
    if not 5 <= seconds <= 20:
        raise clips.ClipError("seconds must be a whole number from 5 to 20")
    cid = store.new_id()
    d = store.case_dir(cid)
    d.mkdir(parents=True)
    try:
        ext = Path(filename or clip_src).suffix.lower() or ".mp4"
        clip = d / f"source{ext}"
        shutil.move(str(clip_src), clip)
        ex = clips.extract(clip, float(t0), seconds, d, crop=crop)
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise
    # Pin = where it was filmed. The file's own location wins; then what the uploader sent (and how they got it).
    filmed = clips.video_location(clip)
    if filmed:
        (lat, lng), location_source = filmed, "video file"
    elif lat is not None and lng is not None:
        location_source = location_source or "uploader"
    else:
        lat = lng = location_source = None
    rec = {
        "id": cid,
        "created": time.time(),
        "status": "queued",
        "stage": "queued",
        "error": None,
        "clip": store.rel(clip),
        "clip_name": filename,
        "source": source or "unspecified",
        "source_info": ex["source_info"],
        "t0": float(t0),
        "seconds": seconds,
        "crop": crop,
        "camera": camera,
        "lat": lat,
        "lng": lng,
        "location_source": location_source,
        "start": store.rel(ex["start"]),
        "real": store.rel(ex["real"]),
        "label": LABEL,
        "variants": {},
        "score": None,
        "table": None,
    }
    store.save(rec)
    return rec


# ---- generation ----------------------------------------------------------------

def _set_variant(cid, key, **fields):
    def fn(rec):
        rec["variants"].setdefault(key, {}).update(fields)
    return store.update(cid, fn)


def _start_file_id(cid):
    """Upload start.png once per case; Reactor keeps input files about 24 h, so refresh after 20 h."""
    with _upload_lock:
        rec = store.get(cid)
        sf = rec.get("start_file") or {}
        if sf.get("id") and time.time() - sf.get("at", 0) < 20 * 3600:
            return sf["id"]
        fid = rc.upload_image(store.absp(rec["start"]))
        store.update(cid, lambda r: r.__setitem__("start_file", {"id": fid, "at": time.time()}))
        return fid


def _generate_once(cid, key, prompt, seed, mode, seconds):
    if HALT["reason"]:
        raise rc.CreditsError(HALT["reason"], code="credits")
    file_id = _start_file_id(cid)
    for attempt in range(6):
        _set_variant(cid, key, gen_status="waiting for rate limit")
        LIMIT.acquire()
        try:
            # Network errors are never retried (the generation may exist). Only an explicit
            # 429 rejection, where Reactor created nothing, is backed off and tried again.
            gid = rc.create_generation(prompt, seconds, seed, file_id, mode)
            break
        except rc.ReactorError as e:
            if e.code != "rate_limited" or attempt == 5:
                raise
            wait = max(10.0, e.retry_after or 10.0) * (attempt + 1)
            _set_variant(cid, key, gen_status=f"rate limited by Reactor; retrying in {wait:.0f}s")
            time.sleep(wait)
    _set_variant(cid, key, gen_id=gid, gen_status="queued", seed=seed, prompt_mode=mode, prompt=prompt)
    gen = rc.wait_for(gid, on_status=lambda s: _set_variant(cid, key, gen_status=s))
    paths = rc.download_files(gen, store.case_dir(cid) / key)
    meta = rc.read_clip_meta(paths.get("result.json", ""))
    return {
        "files": {name: store.rel(p) for name, p in paths.items()},
        "caption": meta.get("caption"),
        "rewrite_status": meta.get("rewrite_status"),
        "rewrite_reason": meta.get("rewrite_reason"),
        "frames": meta.get("frames"),
    }


def _generate(cid, key, prompt, seed, mode, seconds):
    """One generation; if the rewrite fell back to raw, make one fresh request with the next seed."""
    res = _generate_once(cid, key, prompt, seed, mode, seconds)
    if mode == "rewrite" and res["rewrite_status"] == "fallback_raw":
        _set_variant(cid, key, note=f"rewrite fell back to raw on seed {seed}; regenerated with seed {seed + 1}")
        seed += 1
        res = _generate_once(cid, key, prompt, seed, mode, seconds)
    res["seed"] = seed
    return res


def _friendly(e):
    if isinstance(e, rc.CreditsError):
        HALT["reason"] = str(e)
        return "Reactor credits or spend limit reached (402). Generation is stopped until this is fixed and the server restarts."
    if isinstance(e, rc.ReactorError) and e.code == "moderated":
        return ("This prompt was blocked by moderation. Rephrase it in neutral wording "
                "(for example 'stops short of the cyclist') and try again.")
    return str(e)


def _fail(cid, key, e):
    traceback.print_exc()
    msg = _friendly(e)

    def fn(rec):
        if key:
            rec["variants"].setdefault(key, {}).update(status="failed", error=msg)
        if key in (None, "forecast"):
            rec.update(status="failed", stage="failed", error=msg)
    store.update(cid, fn)


def _frames(cid, video_rel, name):
    return clips.sample_frames(store.absp(video_rel), store.case_dir(cid) / name)


# ---- 1. forecast check -----------------------------------------------------------

def submit_forecast(cid):
    return EXEC.submit(run_forecast, cid)


_SIDE = ThreadPoolExecutor(max_workers=12)  # judge calls and map lookups that can overlap with each other


def run_forecast(cid):
    """Only the generation waits on the judge's scene description; everything else runs alongside it."""
    try:
        t_start = time.time()
        times = {}
        store.update(cid, lambda r: r.update(status="running", stage="describing"))
        rc._headers()  # no Reactor key: fail before spending any judge calls
        _SIDE.submit(mapctx.tag_case, cid)  # map context never blocks the forecast
        rec = store.get(cid)
        cam = rec.get("camera", "car")
        real_frames = _frames(cid, rec["real"], "frames_real")
        f_scene = _SIDE.submit(judge.describe_scene, store.absp(rec["start"]), cam)
        f_ego = _SIDE.submit(judge.ego_action, real_frames, cam)
        f_real = _SIDE.submit(judge.answer_questions, real_frames, cam)  # scored while the forecast generates
        scene, ego = f_scene.result(), f_ego.result()
        times["describe_s"] = round(time.time() - t_start, 1)
        # Forecast prompt: visible scene + the camera's own action only. Never other road users' future.
        prompt = build_prompt(scene["scene"], ego, camera=cam)

        def save_scene(r):
            r["scene"] = scene
            r["tags"] = {k: scene[k] for k in ("scene_type", "light", "weather")}
            r["ego_action"] = ego
            r["stage"] = "generating"
            r["variants"]["forecast"] = {"kind": "forecast", "label": "Forecast", "prompt": prompt,
                                         "seed": DEFAULT_SEED, "prompt_mode": "rewrite", "status": "generating"}
            if scene.get("burned_in_overlay"):
                r["warning"] = "Burned-in text or logo detected: re-run this clip with a crop to remove it."
        store.update(cid, save_scene)

        t_gen = time.time()
        res = _generate(cid, "forecast", prompt, DEFAULT_SEED, "rewrite", rec["seconds"])
        times["generate_s"] = round(time.time() - t_gen, 1)
        _set_variant(cid, "forecast", status="scoring", **res)
        store.update(cid, lambda r: r.update(stage="scoring"))

        t_score = time.time()
        pred = res["files"]["output.mp4"]
        pred_frames = _frames(cid, pred, "frames_pred")
        f_pred = _SIDE.submit(judge.answer_questions, pred_frames, cam)
        f_end = _SIDE.submit(judge.compare_end_states, pred_frames[-1], real_frames[-1], cam)
        f_sbs = _SIDE.submit(clips.stack, [store.absp(pred), store.absp(rec["real"])], store.case_dir(cid) / "side_by_side.mp4")
        result = scoring.build_table(f_pred.result(), f_real.result(), f_end.result(), cam)
        sbs = f_sbs.result()
        times["score_s"] = round(time.time() - t_score, 1)
        times["total_s"] = round(time.time() - t_start, 1)

        def done(r):
            r.update(score=result["score"], table=result["table"], side_by_side=store.rel(sbs),
                     status="done", stage="done", error=None, timings=times)
            r["variants"]["forecast"]["status"] = "done"
        store.update(cid, done)
    except Exception as e:
        _fail(cid, "forecast", e)


# ---- 2. counterfactual replay ------------------------------------------------------

DEFAULT_ACTIONS = [
    "begins braking firmly at 1 second and stops by 3 seconds",
    "begins braking firmly at 2 seconds and stops by 4 seconds",
    "steers smoothly into the left lane starting at 1 second and keeps going",
]
ROBOT_ACTIONS = [
    "stops at 1 second and stays stopped until the end",
    "slows to a crawl at 1 second and keeps creeping forward",
    "veers to the right edge of the sidewalk starting at 1 second and keeps going",
]


def default_actions(camera):
    return ROBOT_ACTIONS if camera == "robot" else DEFAULT_ACTIONS


def start_counterfactuals(cid, actions, event=None):
    """Same start frame and seed; only the camera vehicle's action changes. With `event`, every variant
    also contains that event (e.g. a car cutting across), so the triple shows how each action plays out."""
    actions = [a.strip() for a in (actions or default_actions(store.get(cid).get("camera", "car"))) if a and a.strip()][:3]
    event = (event or "").strip() or None
    if not actions:
        raise ValueError("give 1 to 3 ego actions")
    rec = store.get(cid)
    f = rec["variants"].get("forecast") or {}
    if f.get("status") not in ("scoring", "done"):
        raise ValueError("the forecast for this case has not finished generating yet")
    keys = [f"cf{i}" for i in range(1, len(actions) + 1)]

    def setup(r):
        for k in [k for k in r["variants"] if k.startswith("cf")]:
            del r["variants"][k]
        r.pop("cf_stack", None)
        r["cf_event"] = event
        for k, a in zip(keys, actions):
            r["variants"][k] = {"kind": "counterfactual", "label": a, "action": a, "status": "queued"}
    store.update(cid, setup)
    for k in keys:
        EXEC.submit(run_counterfactual, cid, k)
    return keys


def _time_range(s):
    a, b = str(s).split("to")
    return float(a), float(b)


def validate_caption(original, edited, seconds):
    e = json.loads(edited)
    try:
        o = json.loads(original)
    except ValueError:
        o = None
    if o is not None and list(e) != list(o):
        raise ValueError("edited caption changed the key order")
    events = sorted(e.get("events") or [], key=lambda ev: ev.get("event_index", 0))
    if not events:
        raise ValueError("edited caption has no events")
    t = 0.0
    for i, ev in enumerate(events):
        if ev.get("event_index") != i:
            raise ValueError("event_index must count from 0")
        a, b = _time_range(ev["time_range_sec"])
        if abs(a - t) > 0.01 or b <= a:
            raise ValueError("event time ranges have a gap or overlap")
        t = b
    if abs(t - seconds) > 0.01:
        raise ValueError(f"events end at {t}s, not {seconds}s")
    if len(edited.encode()) > 12000:
        raise ValueError("edited caption too long")
    return json.dumps(e, ensure_ascii=False)


def run_counterfactual(cid, key):
    try:
        rec = store.get(cid)
        v, f = rec["variants"][key], rec["variants"]["forecast"]
        seconds, seed, action = rec["seconds"], f.get("seed", DEFAULT_SEED), v["action"]
        caption, note, mode, prompt = f.get("caption"), None, "raw", None
        event = rec.get("cf_event")
        if event:
            caption, note = None, "shared event added to every variant: rewrite mode, same seed"
        if caption:
            cap = caption if isinstance(caption, str) else json.dumps(caption, ensure_ascii=False)
            _set_variant(cid, key, status="editing caption")
            try:
                prompt = validate_caption(cap, judge.edit_caption(cap, action, seconds, rec.get("camera", "car")), seconds)
            except Exception as e:  # fall back to a plain prompt with the same seed
                note = f"raw caption edit failed ({e}); used rewrite mode with the same seed"
        elif not event:
            note = "forecast returned no caption; used rewrite mode with the same seed"
        if prompt is None:
            mode, prompt = "rewrite", build_prompt(rec["scene"]["scene"], action, extra=event, camera=rec.get("camera", "car"))
        _set_variant(cid, key, status="generating", prompt=prompt, prompt_mode=mode, seed=seed, note=note)
        res = _generate(cid, key, prompt, seed, mode, seconds)
        _set_variant(cid, key, status="labelling", **res)
        lab = judge.outcome(_frames(cid, res["files"]["output.mp4"], f"frames_{key}"), f"the camera vehicle {_clause(action)}" + (f". Also: {event}" if event else ""), rec.get("camera", "car"))
        _set_variant(cid, key, status="done", outcome=lab["outcome"], outcome_note=lab["note"])
    except Exception as e:
        _fail(cid, key, e)
    _finish_group(cid, "cf")


# ---- 3. scenario catalog ------------------------------------------------------------

def start_scenarios(cid, events=None):
    rec = store.get(cid)
    if not rec.get("scene"):
        scene = judge.describe_scene(store.absp(rec["start"]), rec.get("camera", "car"))
        store.update(cid, lambda r: r.update(scene=scene, tags={k: scene[k] for k in ("scene_type", "light", "weather")}))
        rec = store.get(cid)
    events = [e.strip() for e in (events or []) if e and e.strip()][:3]
    if not events:
        events = judge.propose_scenarios(store.absp(rec["start"]), camera=rec.get("camera", "car"))
    keys = [f"sc{i}" for i in range(1, len(events) + 1)]

    def setup(r):
        for k in [k for k in r["variants"] if k.startswith("sc")]:
            del r["variants"][k]
        r.pop("sc_stack", None)
        r.pop("catalog", None)
        for k, ev in zip(keys, events):
            r["variants"][k] = {"kind": "scenario", "label": ev, "event": ev, "status": "queued"}
    store.update(cid, setup)
    for k in keys:
        EXEC.submit(run_scenario, cid, k)
    return keys


def run_scenario(cid, key):
    try:
        rec = store.get(cid)
        v = rec["variants"][key]
        ego = rec.get("ego_action") or ("rolls forward along the sidewalk at walking pace" if rec.get("camera") == "robot" else "travels forward at a steady city speed")
        prompt = build_prompt(rec["scene"]["scene"], ego, extra=v["event"], camera=rec.get("camera", "car"))
        _set_variant(cid, key, status="generating", prompt=prompt, prompt_mode="rewrite", seed=DEFAULT_SEED)
        res = _generate(cid, key, prompt, DEFAULT_SEED, "rewrite", rec["seconds"])
        _set_variant(cid, key, status="labelling", **res)
        lab = judge.outcome(_frames(cid, res["files"]["output.mp4"], f"frames_{key}"), v["event"], rec.get("camera", "car"))
        _set_variant(cid, key, status="done", outcome=lab["outcome"], outcome_note=lab["note"])
    except Exception as e:
        _fail(cid, key, e)
    _finish_group(cid, "sc")


def _finish_group(cid, prefix):
    """When every variant in a group is finished, build the side-by-side (and the scenario catalog)."""
    with _finish_lock:
        rec = store.get(cid)
        group = sorted((k, v) for k, v in rec["variants"].items() if k.startswith(prefix))
        if not group or any(v.get("status") not in TERMINAL for _, v in group):
            return
        if rec.get(f"{prefix}_stack") or rec.get(f"{prefix}_finished"):
            return
        store.update(cid, lambda r: r.__setitem__(f"{prefix}_finished", True))
    done = [(k, v) for k, v in group if v.get("status") == "done"]
    try:
        if len(done) >= 2:
            out = clips.stack([store.absp(v["files"]["output.mp4"]) for _, v in done],
                              store.case_dir(cid) / f"{prefix}_stack.mp4")
            store.update(cid, lambda r: r.__setitem__(f"{prefix}_stack", store.rel(out)))
        if prefix == "sc":
            write_catalog(cid)
    except Exception:
        traceback.print_exc()
    finally:
        store.update(cid, lambda r: r.pop(f"{prefix}_finished", None))


def write_catalog(cid):
    rec = store.get(cid)
    cat = {
        "case_id": cid,
        "start_frame": "start.png",
        "scene_type": (rec.get("tags") or {}).get("scene_type"),
        "label": LABEL,
        "scenarios": [
            {"event": v["event"], "prompt": v.get("prompt"), "caption": v.get("caption"),
             "seed": v.get("seed"), "clip": v["files"]["output.mp4"].split("/", 1)[1],
             "outcome": v.get("outcome"), "outcome_note": v.get("outcome_note")}
            for k, v in sorted(rec["variants"].items()) if k.startswith("sc") and v.get("status") == "done"
        ],
    }
    p = store.case_dir(cid) / "catalog.json"
    p.write_text(json.dumps(cat, indent=2))
    store.update(cid, lambda r: r.__setitem__("catalog", store.rel(p)))
    return cat


# ---- aggregates -----------------------------------------------------------------------

def stats():
    scored = [c for c in store.all_cases() if c.get("score") is not None]

    def agg(items):
        return {"count": len(items), "mean_score": round(sum(c["score"] for c in items) / len(items), 1) if items else None}

    out = {"overall": agg(scored)}
    for dim in ("scene_type", "light", "weather"):
        groups = {}
        for c in scored:
            groups.setdefault((c.get("tags") or {}).get(dim) or "unknown", []).append(c)
        out[dim] = {k: agg(v) for k, v in sorted(groups.items())}
    # Robot cases are scored on robot questions: compare within a camera, not across.
    extra = {"camera": lambda c: c.get("camera", "car"), "map_road": _map_road}
    for dim, fn in extra.items():
        groups = {}
        for c in scored:
            groups.setdefault(fn(c), []).append(c)
        out[dim] = {k: agg(v) for k, v in sorted(groups.items())}
    return out


def _map_road(c):
    m = c.get("map_context") or {}
    if not m or m.get("error"):
        return "no map data" if c.get("lat") is not None else "no pin"
    # A footway (sidewalk, crosswalk) only describes where a ROBOT is; car pins at intersections sit next to crosswalks.
    if m.get("on_footway") and (c.get("camera") == "robot" or not m.get("nearest_road")):
        return "footway"
    return m.get("nearest_road") or "no road within 30 m"


def pins():
    return [{"case_id": c["id"], "lat": c["lat"], "lng": c["lng"], "score": c.get("score"),
             "location_source": c.get("location_source"), "camera": c.get("camera", "car"),
             "map_road": _map_road(c),
             "scene_type": (c.get("tags") or {}).get("scene_type")}
            for c in store.all_cases() if c.get("lat") is not None and c.get("lng") is not None]


def mark_interrupted():
    """On startup: anything still in flight belonged to a previous process."""
    for c in store.all_cases():
        changed = False
        if c.get("status") in ("queued", "running"):
            c.update(status="failed", stage="failed", error="interrupted by a server restart; re-run the case")
            changed = True
        for v in c.get("variants", {}).values():
            if v.get("status") not in TERMINAL:
                v.update(status="failed", error="interrupted by a server restart")
                changed = True
        if changed:
            store.save(c)
