"""FastAPI app. Run: uv run uvicorn backend.app:app --host 0.0.0.0 --port 8000"""
import shutil
import tempfile
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from . import bounties, clips, contrib, judge, pipeline, store, teams  # noqa: E402

app = FastAPI(title="Dashcam Reality Check")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
store.DATA.mkdir(parents=True, exist_ok=True)
pipeline.mark_interrupted()

MEDIA_KEYS = ("clip", "start", "real", "side_by_side", "cf_stack", "sc_stack", "catalog")


def _media(rel):
    return f"/media/{rel}" if rel else None


def public(rec):
    """Case record for clients: local /media URLs only (never Reactor's signed URLs)."""
    out = {k: v for k, v in rec.items() if k not in ("start_file", "contributor")}
    for k in MEDIA_KEYS:
        if out.get(k):
            out[k + "_url"] = _media(out[k])
    variants = {}
    for key, v in rec.get("variants", {}).items():
        v = dict(v)
        files = v.pop("files", None) or {}
        v["video_url"] = _media(files.get("output.mp4"))
        v["last_frame_url"] = _media(files.get("last_frame.png"))
        v["result_url"] = _media(files.get("result.json"))
        variants[key] = v
    out["variants"] = variants
    out["halted"] = pipeline.HALT["reason"]
    return out


@app.get("/health")
def health():
    import os
    return {"ok": True, "ffmpeg": shutil.which("ffmpeg") is not None,
            "reactor_key": bool(os.environ.get("REACTOR_API_KEY")), "judge_model": judge.model(),
            "halted": pipeline.HALT["reason"]}


@app.post("/cases")
def create_case(
    clip: UploadFile = File(...),
    t0: float = Form(...),
    seconds: int = Form(5),
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None),
    crop: Optional[str] = Form(None),
    source: Optional[str] = Form(None),
    camera: str = Form("car"),
    location_source: Optional[str] = Form(None),
    contributor: Optional[str] = Form(None),
):
    suffix = Path(clip.filename or "clip.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=store.DATA) as tmp:
        shutil.copyfileobj(clip.file, tmp)
    try:
        rec = pipeline.create_case(tmp.name, t0, seconds, crop=crop or None, lat=lat, lng=lng,
                                   source=source, filename=clip.filename, camera=camera,
                                   location_source=location_source)
    except clips.ClipError as e:
        Path(tmp.name).unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    if contrib.valid_id(contributor):
        store.update(rec["id"], lambda r: r.update(contributor=contributor))
    pipeline.submit_forecast(rec["id"])
    return {"case_id": rec["id"]}


@app.get("/cases")
def list_cases():
    return [{"id": c["id"], "status": c.get("status"), "stage": c.get("stage"), "score": c.get("score"),
             "tags": c.get("tags"), "clip_name": c.get("clip_name"), "t0": c.get("t0"),
             "start_url": _media(c.get("start")), "created": c.get("created")}
            for c in reversed(store.all_cases())]


def _get(cid):
    rec = store.get(cid)
    if not rec:
        raise HTTPException(404, "no such case")
    return rec


@app.get("/cases/{cid}")
def get_case(cid: str):
    return public(_get(cid))


class Actions(BaseModel):
    actions: List[str] = []
    event: Optional[str] = None


class Events(BaseModel):
    events: List[str] = []


@app.post("/cases/{cid}/counterfactuals")
def counterfactuals(cid: str, body: Actions):
    _get(cid)
    try:
        return {"variant_ids": pipeline.start_counterfactuals(cid, body.actions, body.event)}
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/cases/{cid}/scenarios")
def scenarios(cid: str, body: Optional[Events] = None):
    _get(cid)
    try:
        return {"variant_ids": pipeline.start_scenarios(cid, body.events if body else None)}
    except judge.JudgeError as e:
        raise HTTPException(502, str(e))


@app.post("/cases/{cid}/rerun")
def rerun(cid: str):
    rec = _get(cid)
    if rec.get("status") in ("queued", "running"):
        raise HTTPException(409, "case is already running")
    store.update(cid, lambda r: r.update(status="queued", stage="queued", error=None, score=None, table=None))
    pipeline.submit_forecast(cid)
    return {"case_id": cid}


SHAREABLE = {"side_by_side": "side_by_side", "cf_stack": "cf_stack", "sc_stack": "sc_stack"}


class ShareReq(BaseModel):
    what: str = "side_by_side"
    width: Optional[int] = 1248
    blur: List[str] = []  # "x,y,w,h" or "x,y,w,h@t1-t2"


@app.post("/cases/{cid}/share")
def share(cid: str, body: Optional[ShareReq] = None):
    """Postable copy with the label burned in. No automatic face/plate blurring: watch it before posting."""
    from . import share as share_mod
    body = body or ShareReq()
    rec = _get(cid)
    if body.what not in SHAREABLE or not rec.get(body.what):
        raise HTTPException(404, f"nothing to share for '{body.what}' yet")
    try:
        boxes = [share_mod.parse_box(b) for b in body.blur]
    except ValueError:
        raise HTTPException(400, "blur boxes look like 'x,y,w,h' or 'x,y,w,h@t1-t2'")
    out = store.case_dir(cid) / f"share_{body.what}.mp4"
    share_mod.make_share(store.absp(rec[body.what]), out, boxes, body.width)
    store.update(cid, lambda r: r.setdefault("shares", {}).__setitem__(body.what, store.rel(out)))
    return {"url": _media(store.rel(out)),
            "warning": "No automatic face or plate blurring. Watch the whole clip before posting it."}


@app.get("/stats")
def stats():
    return pipeline.stats()


@app.get("/pins")
def pins():
    return pipeline.pins()


SF_BBOX = (-122.52, 37.70, -122.35, 37.84)  # west, south, east, north


@app.get("/map/feed")
def map_feed(bbox: Optional[str] = None):
    """Public-safe feed for the live map: pins, scores, map context and GENERATED clips only.
    Never the uploaded footage (raw clip, real.mp4, start frame or the side-by-side, which contains it)."""
    w, so, e, n = (float(x) for x in bbox.split(",")) if bbox else SF_BBOX
    out = []
    for c in store.all_cases():
        lat, lng = c.get("lat"), c.get("lng")
        if lat is None or lng is None or not (w <= lng <= e and so <= lat <= n):
            continue
        f = (c.get("variants") or {}).get("forecast") or {}
        files = f.get("files") or {}
        m = c.get("map_context") or {}
        cfs = [{"label": v.get("label"), "outcome": v.get("outcome"),
                "video_url": _media((v.get("files") or {}).get("output.mp4"))}
               for k, v in sorted((c.get("variants") or {}).items()) if k.startswith("cf") and v.get("status") == "done"]
        out.append({
            "id": c["id"], "lat": lat, "lng": lng, "camera": c.get("camera", "car"),
            "status": c.get("status"), "stage": c.get("stage"), "score": c.get("score"), "created": c.get("created"),
            "tags": c.get("tags"), "location_source": c.get("location_source"),
            "map_road": pipeline._map_road(c),
            "map_context": {k: m.get(k) for k in ("nearest_road", "nearest_road_name", "on_footway", "crossing_within_m")} if m and not m.get("error") else None,
            "table": [{"question": r["question"], "match": r["match"], "skipped": r["skipped"]} for r in (c.get("table") or [])],
            "generated_url": _media(files.get("output.mp4")),
            "what_ifs": cfs,
        })
    out.sort(key=lambda x: x["created"] or 0, reverse=True)
    return {"bbox": [w, so, e, n], "count": len(out), "cases": out}


@app.get("/export")
def export():
    return {"label": pipeline.LABEL, "cases": [public(c) for c in store.all_cases()]}


@app.get("/contributors/{contributor}/earnings")
def contributor_earnings(contributor: str):
    if not contrib.valid_id(contributor):
        raise HTTPException(400, "bad contributor id")
    return contrib.earnings(contributor)


class ChatMsg(BaseModel):
    role: str
    content: str


class ChatReq(BaseModel):
    messages: List[ChatMsg]
    contributor: Optional[str] = None


@app.post("/help/chat")
def help_chat(body: ChatReq):
    cid = body.contributor if contrib.valid_id(body.contributor) else None
    try:
        return {"reply": contrib.help_chat([m.model_dump() for m in body.messages], cid)}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except judge.JudgeError as e:
        raise HTTPException(503, str(e))


@app.get("/", include_in_schema=False)
def root():
    """One link for everything: the hub (the evaluator stays at /index.html)."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/hub.html")


@app.get("/hub/expo-qr.png")
def expo_qr(host: str):
    """QR code for opening the phone app in Expo Go on the same Wi-Fi (exp://<host>:8082)."""
    import io
    import re as _re
    import qrcode
    from fastapi.responses import Response
    if not _re.fullmatch(r"[A-Za-z0-9.-]{1,64}", host):
        raise HTTPException(400, "bad host")
    buf = io.BytesIO()
    qrcode.make(f"exp://{host}:8082", border=2).save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/bounties")
def list_bounties(camera: Optional[str] = None):
    bs = bounties.open_bounties()
    if camera in ("car", "robot"):
        bs = [b for b in bs if b["camera"] == camera]
    return {"bounties": bs, "payouts_live": contrib.PAYOUTS_LIVE,
            "note": "Pilot: bonus amounts are estimates; no payouts yet. The judge's scene tags decide a match."}


@app.get("/teams/cases")
def teams_cases():
    cs = teams.cases()
    return {"cases": cs, "questions": teams._question_stats(cs), "question_text": teams.QUESTION_TEXT,
            "label": "Generated illustration - not evidence, not a safety assessment."}


class TeamsChatReq(BaseModel):
    messages: List[ChatMsg]
    view: Optional[List[str]] = None  # case ids currently visible under the dashboard filters


@app.post("/teams/chat")
def teams_chat(body: TeamsChatReq):
    try:
        return {"reply": teams.chat([m.model_dump() for m in body.messages], body.view)}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except judge.JudgeError as e:
        raise HTTPException(503, str(e))


app.mount("/media", StaticFiles(directory=store.DATA), name="media")
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")

