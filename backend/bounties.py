"""Collection bounties: the dashboard's collection priorities, offered to contributors as extra rewards.

A bounty is a (camera, scene, light, weather) slice with thin coverage or low scores. A clip earns the bounty
bonus when the judge tags it with that slice AND the bounty was open when the clip was uploaded (computed from the
clips that existed before it). Pilot ledger: estimates only, no payouts.
"""
import os

from . import judge, store

TARGET = 5          # clips per slice before a coverage bounty closes
LOW_SCORE = 60      # slices scoring below this stay open as "the model struggles here"
MAX_PER_CAMERA = 5
LAUNCHED = 1797205609  # clips uploaded before bounties existed don't earn them
CONDITIONS = [("day", "clear"), ("day", "rain"), ("day", "fog"), ("night", "clear"), ("night", "rain")]
SCENES = {"car": judge.SCENE_TYPES, "robot": judge.ROBOT_SCENE_TYPES}


def _cents(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


BASE = _cents("BOUNTY_BASE_CENTS", 100)
LOW_EXTRA = _cents("BOUNTY_LOW_SCORE_CENTS", 50)

TIPS = {
    "intersection": "Film through a signalised intersection: approach, wait or turn, with cross traffic visible.",
    "straight urban": "A city street with traffic lights, parked cars and a vehicle ahead.",
    "highway": "Merges, lane changes and traffic ahead at speed (phone on a mount; a passenger films).",
    "residential": "Quiet streets with parked cars, driveways and people walking.",
    "parking": "Slowly through a parking lot with cars backing out and people walking.",
    "sidewalk": "Walk a busy sidewalk with people ahead, poles and doorways.",
    "road crossing": "Cross at a crosswalk with cars waiting or turning, from curb to curb.",
    "campus or park path": "A park or campus path with walkers, cyclists or scooters.",
    "plaza": "An open plaza with people crossing in different directions.",
    "street without sidewalk": "A street edge with no sidewalk, cars passing close.",
}
COND_TEXT = {("day", "clear"): "in daylight", ("day", "rain"): "in the rain", ("day", "fog"): "in fog",
             ("night", "clear"): "at night", ("night", "rain"): "at night in the rain"}


def _cam(c):
    return "robot" if c.get("camera") == "robot" else "car" if c.get("camera", "car") == "car" else None


def open_bounties(before=None):
    """Open bounties computed from scored clips created before `before` (None = now)."""
    cs = [c for c in store.all_cases() if c.get("status") == "done" and c.get("score") is not None
          and (before is None or (c.get("created") or 0) < before)]
    out = []
    for cam, scenes in SCENES.items():
        for scene in scenes:
            for light, weather in CONDITIONS:
                group = [c for c in cs if _cam(c) == cam and (c.get("tags") or {}).get("scene_type") == scene
                         and (c.get("tags") or {}).get("light") == light and (c.get("tags") or {}).get("weather") == weather]
                n = len(group)
                mean = sum(c["score"] for c in group) / n if n else None
                low = mean is not None and mean < LOW_SCORE
                if n >= TARGET and not low:
                    continue
                need = max(TARGET - n, 0) or 3
                cents = BASE + (LOW_EXTRA if low else 0)
                priority = max(TARGET - n, 0) * 8 + (LOW_SCORE - mean if low else 0) + (6 if light == "night" or weather != "clear" else 0)
                why = ("no clips yet" if n == 0 else
                       f"the model scores {round(mean)} here (n={n})" if low else f"only {n} clip{'s' if n != 1 else ''} so far")
                out.append({
                    "id": f"{cam}:{scene}:{light}:{weather}", "camera": cam, "scene_type": scene, "light": light,
                    "weather": weather, "title": f"{scene.capitalize()} {COND_TEXT[(light, weather)]}",
                    "need": need, "have": n, "mean_score": round(mean) if mean is not None else None,
                    "bonus_cents": cents, "why": why, "tip": TIPS.get(scene, ""), "priority": round(priority, 1),
                })
    out.sort(key=lambda b: -b["priority"])
    keep = [b for cam in SCENES for b in [x for x in out if x["camera"] == cam][:MAX_PER_CAMERA]]
    return sorted(keep, key=lambda b: -b["priority"])


def matched(case):
    """The open bounty (at upload time) this scored clip fulfils, or None."""
    tags = case.get("tags") or {}
    cam = _cam(case)
    if not cam or (case.get("created") or 0) < LAUNCHED:
        return None
    bid = f"{cam}:{tags.get('scene_type')}:{tags.get('light')}:{tags.get('weather')}"
    return next((b for b in open_bounties(before=case.get("created")) if b["id"] == bid), None)
