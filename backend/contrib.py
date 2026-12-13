"""Contributors: reward estimates for uploaded training clips, and the in-app help chat.

Rewards are a PILOT LEDGER: amounts are estimates shown to contributors, no money is paid out yet.
Rates are set in .env (cents) so the team can tune them; the rules are explained in the app.
"""
import os
import re
import time

from . import bounties, judge, store

PAYOUTS_LIVE = False  # flip only when a real payout provider and terms exist


def _cents(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


RATES = {
    "base": ("Accepted clip (scored, pinned on the map)", _cents("REWARD_BASE_CENTS", 50)),
    "sf": ("Filmed in San Francisco (the live map city)", _cents("REWARD_SF_CENTS", 25)),
    "robot": ("Sidewalk / robot-height view (scarcest data)", _cents("REWARD_ROBOT_CENTS", 50)),
    "conditions": ("Night, rain or fog", _cents("REWARD_CONDITIONS_CENTS", 25)),
    "hard": ("Hard case: the world model got it wrong (score under 50)", _cents("REWARD_HARD_CENTS", 50)),
}
DAILY_CAP = _cents("REWARD_DAILY_CAP_CLIPS", 20)
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
SF = (-122.52, 37.70, -122.35, 37.84)


def valid_id(cid):
    return bool(cid and ID_RE.match(cid))


def _reward(c):
    """(cents, [reason lines], status) for one case."""
    if c.get("status") in ("queued", "running"):
        return 0, [], "processing"
    if c.get("status") != "done":
        return 0, ["Not accepted: processing failed"], "not accepted"
    if c.get("lat") is None:
        return 0, ["Not accepted: no location, so it can't go on the map"], "not accepted"
    lines, total = [], 0

    def add(key):
        nonlocal total
        label, cents = RATES[key]
        lines.append(f"{label}: +${cents / 100:.2f}")
        total += cents
    add("base")
    if SF[0] <= c["lng"] <= SF[2] and SF[1] <= c["lat"] <= SF[3]:
        add("sf")
    if c.get("camera") == "robot":
        add("robot")
    tags = c.get("tags") or {}
    if tags.get("light") == "night" or tags.get("weather") in ("rain", "fog", "snow"):
        add("conditions")
    if c.get("score") is not None and c["score"] < 50:
        add("hard")
    b = bounties.matched(c)
    if b:
        lines.append(f"Bounty: {b['title']}: +${b['bonus_cents'] / 100:.2f}")
        total += b["bonus_cents"]
    return total, lines, "earned"


def earnings(contributor):
    mine = sorted((c for c in store.all_cases() if c.get("contributor") == contributor), key=lambda c: c["created"])
    per_day, rows, total, pending = {}, [], 0, 0
    for c in mine:
        cents, lines, status = _reward(c)
        day = time.strftime("%Y-%m-%d", time.localtime(c["created"]))
        if status == "earned":
            per_day[day] = per_day.get(day, 0) + 1
            if per_day[day] > DAILY_CAP:
                cents, lines, status = 0, [f"Over the daily limit of {DAILY_CAP} clips"], "not accepted"
        if status == "processing":
            pending += 1
        total += cents
        rows.append({"case_id": c["id"], "created": c["created"], "camera": c.get("camera", "car"), "score": c.get("score"),
                     "status": status, "cents": cents, "lines": lines,
                     "where": (c.get("map_context") or {}).get("nearest_road_name")})
    rows.reverse()
    today = time.strftime("%Y-%m-%d")
    scored = [c["score"] for c in mine if c.get("status") == "done" and c.get("score") is not None]
    summary = {
        "today_cents": sum(r["cents"] for r in rows if time.strftime("%Y-%m-%d", time.localtime(r["created"])) == today),
        "today_clips": per_day.get(today, 0),
        "accepted": sum(1 for r in rows if r["status"] == "earned"),
        "avg_score": round(sum(scored) / len(scored)) if scored else None,
        "hard_cases": sum(1 for x in scored if x < 50),
        "by_camera": {k: sum(1 for c in mine if c.get("camera", "car") == k) for k in ("robot", "car", "bicycle")},
    }
    return {"contributor": contributor, "total_cents": total, "clips": len(mine), "processing": pending, "summary": summary,
            "payouts_live": PAYOUTS_LIVE, "rates": [{"key": k, "label": v[0], "cents": v[1]} for k, v in RATES.items()],
            "daily_cap": DAILY_CAP, "items": rows}


def help_system(contributor=None):
    rates = "\n".join(f"- {label}: ${cents / 100:.2f}" for label, cents in RATES.values())
    me = ""
    if contributor:
        e = earnings(contributor)
        me = (f"\nThis user so far: {e['clips']} clip(s) uploaded, {e['processing']} still processing, "
              f"estimated rewards ${e['total_cents'] / 100:.2f}.")
    open_b = "; ".join(f"{b['title']} ({b['camera']}, +${b['bonus_cents'] / 100:.2f})" for b in bounties.open_bounties()) or "none"
    return f"""You are the help assistant inside the Reality Check iPhone app. Answer in 1-4 short sentences, plain text, no markdown.
Only answer about using this app, recording good clips, scores, the map, privacy and rewards. Politely decline anything else.

What the app does: people record street video (from a car, a bike, or walking a sidewalk with the phone held low like a
delivery robot's camera). The app sends a 5 or 10 second moment to a world model (FastPAN2), which predicts what happens next
from the first frame. An AI judge compares the prediction with what really happened and gives a score out of 100.
Low scores are the most useful: they show where the model is wrong, which is what training needs.

Recording tips: landscape, phone steady and pointing straight ahead, lens clean, 10-20 seconds, keep moving forward.
Car: phone on a mount at the windshield, never hand-held while driving, the passenger can film. Robot: hold the phone about
knee-to-waist height (half a metre), walk a steady pace along the sidewalk. Avoid filming people up close.
Location: recording inside the app tags the clip with the phone's GPS while filming. For library videos, iPhone Camera must
have location on, or the app asks.

Privacy: uploaded footage is processed privately and never shown on the public map. The map shows only a pin, the score and
the AI-generated clip. Only upload footage you filmed yourself in public places.

Rewards (PILOT): the app shows estimated rewards per accepted clip. Payouts are NOT live yet: no money is paid today, and
amounts may change. Never promise payment. Rates:
{rates}
Bounties: the app's Bounties list shows scenarios the model needs more of (e.g. night intersections). A clip whose scene, light and weather the judge tags as matching an open bounty earns that bounty's extra bonus (also an estimate). The judge decides the match, so film the scenario clearly. Open bounties right now: {open_b}.
Limit {DAILY_CAP} paid clips per day. Clips with no location or that fail processing earn nothing.{me}

Processing takes about 30-60 seconds after upload. The SF live map is in the app's home screen."""


def help_chat(messages, contributor=None):
    msgs = [{"role": m["role"], "content": str(m["content"])[:1000]} for m in messages[-12:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    if not msgs or msgs[-1]["role"] != "user":
        raise ValueError("last message must be from the user")
    return judge.chat(help_system(contributor), msgs)
