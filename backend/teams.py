"""ADAS/AV team dashboard data and the data-grounded analyst chat.

Internal tool: case detail links include real footage. The public map (/map/feed) stays generated-only.
"""
import json

from . import judge, pipeline, store

QUESTION_TEXT = {
    "lead_vehicle": "Lead vehicle behaviour", "crossing_agents": "Crossing pedestrians/cyclists",
    "oncoming_or_side_traffic": "Oncoming / side traffic", "ego_motion": "Ego motion", "signal_state": "Traffic signal",
    "path_ahead": "Path ahead (people/objects)", "vehicles": "Vehicles near the path", "path_surface": "Path surface (curb, road, ramp)",
    "end_state": "Final-frame scene",
}


def _compact(c):
    tags = c.get("tags") or {}
    table = c.get("table") or []
    whatifs = [{"label": v.get("label"), "outcome": v.get("outcome")} for k, v in (c.get("variants") or {}).items()
               if k.startswith("cf") and v.get("status") == "done"]
    return {
        "id": c["id"], "created": c.get("created"), "camera": c.get("camera", "car"), "score": c.get("score"),
        "scene_type": tags.get("scene_type") or "unknown", "light": tags.get("light") or "unknown",
        "weather": tags.get("weather") or "unknown", "map_road": pipeline._map_road(c),
        "lat": c.get("lat"), "lng": c.get("lng"), "location_source": c.get("location_source"),
        "source": (c.get("source") or "")[:160], "ego_action": c.get("ego_action"),
        "questions": [{"q": r["question"], "match": r.get("match"), "skipped": r.get("skipped"),
                       "predicted": r.get("predicted") if r["question"] != "end_state" else None,
                       "real": r.get("real") if r["question"] != "end_state" else None} for r in table],
        "missed": [r["question"] for r in table if r.get("match") is False],
        "whatifs": whatifs,
    }


def cases():
    return [_compact(c) for c in sorted(store.all_cases(), key=lambda c: c.get("created") or 0, reverse=True)
            if c.get("status") == "done" and c.get("score") is not None]


def _question_stats(cs):
    out = {}
    for c in cs:
        for r in c["questions"]:
            if r["skipped"] or r["match"] is None:
                continue
            k = (c["camera"] == "robot", r["q"])
            d = out.setdefault(k, {"question": r["q"], "label": QUESTION_TEXT.get(r["q"], r["q"]),
                                   "set": "robot" if k[0] else "car/bike", "asked": 0, "missed": 0})
            d["asked"] += 1
            d["missed"] += int(not r["match"])
    for d in out.values():
        d["miss_rate"] = round(d["missed"] / d["asked"], 2)
    return sorted(out.values(), key=lambda d: -d["miss_rate"])


def chat_system(view=None):
    cs = cases()
    if view:
        ids = set(view)
        shown = [c for c in cs if c["id"] in ids]
    else:
        shown = cs
    rows = [{k: c[k] for k in ("id", "camera", "score", "scene_type", "light", "weather", "map_road", "missed")}
            | {"pinned": c["lat"] is not None, "ego": (c["ego_action"] or "")[:90],
               "mismatches": [f"{r['q']}: predicted {r['predicted']!r}, real {r['real']!r}" for r in c["questions"]
                              if r["match"] is False and r["predicted"] is not None],
               "whatifs": [f"{w['label']}: {w['outcome']}" for w in c["whatifs"]]} for c in cs]
    data = {"stats": pipeline.stats(), "question_miss_rates": _question_stats(cs), "cases": rows,
            "current_dashboard_filter": (f"{len(shown)} of {len(cs)} cases visible" if view is not None else "no filter")}
    return f"""You are the analyst assistant on the Reality Check dashboard for ADAS / AV / sidewalk-robot teams.
The dashboard evaluates the FastPAN2 world model: from one start frame and the ego's own action it predicts the next 5-10 s,
and a vision judge compares the prediction with the real footage on fixed questions. Score = 100 x (matching answers +
end-state match) / (answered questions + 1). Under 50 = the model missed what happened. Car/bike and robot cases use
different question sets, so compare scores within a camera type. What-ifs are counterfactual replays (same seed, different
ego action) with an outcome: clear / close / contact.

Answer ONLY from the data below. Be concise and concrete: numbers, counts, and case IDs (write IDs exactly, e.g.
20261213-152003-bd26, the dashboard turns them into links). Say when the sample is too small to conclude (n < 5).
You may suggest data-collection priorities, filters to apply, or eval follow-ups. Never claim safety conclusions: these
are generated illustrations, not evidence or a safety assessment. Plain text, short bullet lines allowed, no markdown tables.

DATA (JSON):
{json.dumps(data, separators=(',', ':'))}"""


def chat(messages, view=None):
    msgs = [{"role": m["role"], "content": str(m["content"])[:2000]} for m in messages[-12:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    if not msgs or msgs[-1]["role"] != "user":
        raise ValueError("last message must be from the user")
    return judge.chat(chat_system(view), msgs)
