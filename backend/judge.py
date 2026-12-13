"""Vision-LLM judge (Claude). Every call returns schema-validated JSON.

Credentials: ANTHROPIC_API_KEY, or a profile from `ant auth login`.
Model: JUDGE_MODEL (default claude-opus-5-5).
"""
import base64
import json
import mimetypes
import os
from pathlib import Path

import anthropic

# Models that accept the server-side refusal fallback (`fallbacks: "default"`).
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-fable-5-2"}

SYSTEM = (
    "You review dashcam footage for a world-model evaluation tool. Answer only from what is "
    "visible in the images you are given, which are frames in time order from a forward-facing "
    "camera inside a car (the 'camera car'). Use neutral, non-graphic wording. If something "
    "cannot be seen, say so rather than guessing."
)

_client = None


class JudgeError(RuntimeError):
    pass


def model():
    return os.environ.get("JUDGE_MODEL", "").strip() or "claude-opus-5-5"


def _c():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _img(path):
    mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
    data = base64.standard_b64encode(Path(path).read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}}


def _ask(groups, question, schema, effort="medium"):
    """groups: list of (label, [image paths]). Returns parsed JSON matching schema."""
    content = []
    for label, paths in groups:
        content.append({"type": "text", "text": label})
        content += [_img(p) for p in paths]
    content.append({"type": "text", "text": question})
    kwargs = dict(
        model=model(),
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    try:
        if model() in _FALLBACK_MODELS:
            resp = _c().beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            resp = _c().messages.create(**kwargs)
    except TypeError as e:  # raised when no credential could be resolved at all
        if "authentication" not in str(e).lower():
            raise
        raise JudgeError("judge has no credentials: set ANTHROPIC_API_KEY in .env, or run `ant auth login`") from e
    except anthropic.AuthenticationError as e:
        raise JudgeError("judge has no valid credentials: set ANTHROPIC_API_KEY or run `ant auth login`") from e
    except anthropic.RateLimitError as e:
        raise JudgeError(f"judge rate limited: {e}") from e
    except anthropic.APIStatusError as e:
        raise JudgeError(f"judge API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise JudgeError(f"judge connection error: {e}") from e
    if resp.stop_reason == "refusal":
        raise JudgeError("judge declined this request")
    if resp.stop_reason == "max_tokens":
        raise JudgeError("judge answer was cut off (max_tokens)")
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        raise JudgeError("judge returned no text")
    return json.loads(text)


def _obj(props, required=None):
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


def _enum(*vals):
    return {"type": "string", "enum": list(vals)}


# ---- scene tags + description (start frame) ---------------------------------

SCENE_TYPES = ["intersection", "straight urban", "highway", "residential", "parking"]


def describe_scene(start_frame):
    schema = _obj({
        "scene": {"type": "string", "description": "Two sentences: road type, lanes, weather, light, visible vehicles and people. Still description, no future action."},
        "scene_type": _enum(*SCENE_TYPES),
        "light": _enum("day", "dusk", "night"),
        "weather": _enum("clear", "rain", "fog", "snow"),
        "burned_in_overlay": {"type": "boolean", "description": "True if a timestamp, speed readout or logo is burned into the image."},
    })
    return _ask([("Start frame of a dashcam clip:", [start_frame])],
                "Describe this start frame and tag it.", schema, effort="low")


# ---- ego action (from the real continuation) --------------------------------

def ego_action(real_frames):
    schema = _obj({"ego_action": {"type": "string", "description": "One sentence starting with a verb, with timing in seconds, e.g. 'travels forward at city speed for 3 seconds, then slows smoothly to a stop by 5 seconds'."}})
    q = ("Describe only how the camera vehicle itself moves over this clip: speed (stopped, slow, city "
         "speed, highway speed), any speeding up or slowing down and roughly when, and any turn or lane "
         "change. Do not mention other vehicles, people or signals. The frames are evenly spaced over the clip.")
    return _ask([("Frames from the clip, in order:", real_frames)], q, schema)["ego_action"]


# ---- forecast questions ------------------------------------------------------

QUESTION_KEYS = ["lead_vehicle", "crossing_agents", "oncoming_or_side_traffic", "ego_motion", "signal_state"]


def answer_questions(frames):
    schema = _obj({
        "lead_vehicle": _enum("none", "keeps distance", "gets closer", "brakes or stops", "changes lane"),
        "crossing_agents": _enum("yes", "no"),
        "oncoming_or_side_traffic": _enum("none", "passes normally", "enters ego lane"),
        "ego_motion": _enum("keeps speed", "slows", "stops", "turns left", "turns right", "changes lane"),
        "signal_state": _enum("red", "amber", "green", "changes", "not visible"),
        "end_state": {"type": "string", "description": "One sentence describing the final frame: where road users are relative to the camera car."},
    })
    q = ("Answer about this clip:\n"
         "- lead_vehicle: what does the vehicle directly ahead in the camera car's lane do?\n"
         "- crossing_agents: does any pedestrian, cyclist or vehicle cross the camera car's path?\n"
         "- oncoming_or_side_traffic: what does oncoming or side traffic do?\n"
         "- ego_motion: how does the camera car move?\n"
         "- signal_state: the traffic light facing the camera car, if visible.\n"
         "- end_state: one sentence describing the final frame.")
    return _ask([("Frames from the clip, evenly spaced, in order:", frames)], q, schema)


def compare_end_states(predicted_last, real_last):
    schema = _obj({"match": {"type": "boolean"}, "note": {"type": "string"}})
    q = ("Do these two end states match in what matters for driving (positions of road users relative "
         "to the camera car)? Ignore image quality and small visual differences. Give match, then one sentence.")
    return _ask([("End state A:", [predicted_last]), ("End state B:", [real_last])], q, schema)


# ---- counterfactual / scenario outcome ---------------------------------------

def outcome(frames, change):
    schema = _obj({
        "outcome": _enum("clear", "close", "contact"),
        "note": {"type": "string", "description": "One neutral sentence."},
    })
    q = (f"This generated clip shows: {change}\n"
         "Label the outcome for the camera car: 'clear' (comfortable gap kept to all road users), "
         "'close' (very small gap), or 'contact' (vehicles or people touch). Then one neutral sentence.")
    return _ask([("Frames from a generated clip, in order:", frames)], q, schema)


def propose_scenarios(start_frame, n=3):
    schema = _obj({"events": {"type": "array", "items": {"type": "string"}}})
    q = (f"Propose {n} plausible but rare events that fit this exact scene and would matter to the camera "
         "car's driver (e.g. a pedestrian steps out, a parked car door opens, a stalled vehicle ahead). "
         "Each is one sentence with timing, e.g. 'At about 2 seconds a pedestrian steps off the right kerb "
         "into the lane ahead.' Only use things that could exist in this frame. Neutral, non-graphic wording; "
         "never describe injuries or damage.")
    events = _ask([("Start frame:", [start_frame])], q, schema)["events"]
    return [e.strip() for e in events if e.strip()][:n]


# ---- raw caption edit for clean counterfactuals ------------------------------

def edit_caption(caption_json, new_ego_action, seconds):
    """Rewrite only the camera-car parts of a FastPAN2 raw caption. Returns the new caption string."""
    schema = _obj({"caption": {"type": "string", "description": "The full edited caption as one line of JSON."}})
    q = (
        "Below is a FastPAN2 caption (one line of JSON) for a dashcam clip. Edit it so the camera car "
        f"instead does this: {new_ego_action}\n\nRules:\n"
        "- Change ONLY entries describing the camera car / camera: its actions in events[].contained_actions, "
        "the matching event_description text, and events[].camera_motion (moving car = dolly_forward, "
        "stopped = static; static never combines with a movement).\n"
        "- You may split or re-time events so they match the new timing. Event time_range_sec values must cover "
        f"0 to {seconds} with no gaps and add up to exactly {seconds}; event_index counts from 0.\n"
        "- Keep every other key, value, subject id and the key order identical. Keep it one line of JSON.\n"
        "- Neutral wording, nothing graphic.\n\nCaption:\n" + caption_json
    )
    return _ask([], q, schema, effort="medium")["caption"]
