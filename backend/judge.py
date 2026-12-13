"""Vision-LLM judge. Every call returns schema-validated JSON.

JUDGE_PROVIDER=openai (default when OPENAI_API_KEY is set): OpenAI Responses API, default model gpt-5.5.
JUDGE_PROVIDER=anthropic: Claude, default model claude-opus-5-5 (ANTHROPIC_API_KEY or `ant auth login`).
JUDGE_MODEL overrides the model for either provider.
"""
import base64
import json
import mimetypes
import os
from pathlib import Path

import anthropic
import openai

# Models that accept the server-side refusal fallback (`fallbacks: "default"`).
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-fable-5-2"}

SYSTEM = (
    "You review dashcam footage for a world-model evaluation tool. Answer only from what is "
    "visible in the images you are given, which are frames in time order from a forward-facing "
    "camera inside a car (the 'camera car'). Some clips are filmed from a bicycle instead; then "
    "'camera car' means that bicycle. Use neutral, non-graphic wording. If something "
    "cannot be seen, say so rather than guessing."
)

# Sidewalk delivery robots get their own viewpoint, questions and scene types.
ROBOT_SYSTEM = (
    "You review footage for a world-model evaluation tool. Answer only from what is visible in the images "
    "you are given, which are frames in time order from a low forward-facing camera, about half a metre above "
    "the ground, on a small sidewalk delivery robot (the 'robot') that moves at walking pace on sidewalks, "
    "paths and crosswalks. Use neutral, non-graphic wording. If something cannot be seen, say so rather than guessing."
)


def _robot(camera):
    return camera == "robot"


def _system(camera):
    return ROBOT_SYSTEM if _robot(camera) else SYSTEM

_client = None


class JudgeError(RuntimeError):
    pass


_DEFAULT_MODEL = {"openai": "gpt-5.5", "anthropic": "claude-opus-5-5"}
_oa = None


def provider():
    p = os.environ.get("JUDGE_PROVIDER", "").strip().lower()
    if p in _DEFAULT_MODEL:
        return p
    return "openai" if os.environ.get("OPENAI_API_KEY") else "anthropic"


def model():
    return os.environ.get("JUDGE_MODEL", "").strip() or _DEFAULT_MODEL[provider()]


def _ask_openai(groups, question, schema, effort, system=SYSTEM):
    global _oa
    if not os.environ.get("OPENAI_API_KEY"):
        raise JudgeError("judge has no credentials: set OPENAI_API_KEY in .env")
    if _oa is None:
        _oa = openai.OpenAI()
    content = []
    for label, paths in groups:
        content.append({"type": "input_text", "text": label})
        for p in paths:
            mime = mimetypes.guess_type(str(p))[0] or "image/jpeg"
            b64 = base64.standard_b64encode(Path(p).read_bytes()).decode()
            content.append({"type": "input_image", "image_url": f"data:{mime};base64,{b64}", "detail": "high"})
    content.append({"type": "input_text", "text": question})
    try:
        resp = _oa.responses.create(
            model=model(),
            instructions=system,
            input=[{"role": "user", "content": content}],
            text={"format": {"type": "json_schema", "name": "answer", "schema": schema, "strict": True}},
            reasoning={"effort": effort},
        )
    except openai.AuthenticationError as e:
        raise JudgeError("judge OpenAI key was rejected") from e
    except openai.RateLimitError as e:
        raise JudgeError(f"judge rate limited or out of quota: {e}") from e
    except openai.APIStatusError as e:
        raise JudgeError(f"judge API error {e.status_code}: {e.message}") from e
    except openai.APIConnectionError as e:
        raise JudgeError(f"judge connection error: {e}") from e
    if resp.status != "completed":
        raise JudgeError(f"judge response {resp.status}: {resp.incomplete_details}")
    for item in resp.output:
        for c in getattr(item, "content", None) or []:
            if getattr(c, "type", "") == "refusal":
                raise JudgeError("judge declined this request")
    return json.loads(resp.output_text)


def _c():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _img(path):
    mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
    data = base64.standard_b64encode(Path(path).read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}}


def _ask(groups, question, schema, effort="medium", system=None):
    """groups: list of (label, [image paths]). Returns parsed JSON matching schema."""
    system = system or SYSTEM
    if provider() == "openai":
        return _ask_openai(groups, question, schema, effort, system)
    content = []
    for label, paths in groups:
        content.append({"type": "text", "text": label})
        content += [_img(p) for p in paths]
    content.append({"type": "text", "text": question})
    kwargs = dict(
        model=model(),
        max_tokens=16000,
        system=system,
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
ROBOT_SCENE_TYPES = ["sidewalk", "road crossing", "campus or park path", "plaza", "street without sidewalk"]


def describe_scene(start_frame, camera="car"):
    robot = _robot(camera)
    schema = _obj({
        "scene": {"type": "string", "description": (
            "Two sentences: path surface and width, curbs, crossings, weather, light, visible people, bikes and vehicles. Still description, no future action."
            if robot else
            "Two sentences: road type, lanes, weather, light, visible vehicles and people. Still description, no future action.")},
        "scene_type": _enum(*(ROBOT_SCENE_TYPES if robot else SCENE_TYPES)),
        "light": _enum("day", "dusk", "night"),
        "weather": _enum("clear", "rain", "fog", "snow"),
        "burned_in_overlay": {"type": "boolean", "description": "True if a timestamp, speed readout or logo is burned into the image."},
    })
    return _ask([("Start frame of the clip:", [start_frame])],
                "Describe this start frame and tag it.", schema, effort="low", system=_system(camera))


# ---- ego action (from the real continuation) --------------------------------

def ego_action(real_frames, camera="car"):
    if _robot(camera):
        schema = _obj({"ego_action": {"type": "string", "description": "One sentence starting with a verb, with timing in seconds, e.g. 'rolls forward along the sidewalk at walking pace for 3 seconds, then stops and stays stopped'."}})
        q = ("Describe only how the robot itself moves over this clip: stopped, creeping, or walking pace; any "
             "stop, start, turn on the spot or veer to one side, and roughly when; whether it goes down a curb "
             "ramp or crosses a road. Do not mention people, vehicles or signals. The frames are evenly spaced over the clip.")
    else:
        schema = _obj({"ego_action": {"type": "string", "description": "One sentence starting with a verb, with timing in seconds, e.g. 'travels forward at city speed for 3 seconds, then slows smoothly to a stop by 5 seconds'."}})
        q = ("Describe only how the camera vehicle itself moves over this clip: speed (stopped, slow, city "
             "speed, highway speed), any speeding up or slowing down and roughly when, and any turn or lane "
             "change. Do not mention other vehicles, people or signals. The frames are evenly spaced over the clip.")
    return _ask([("Frames from the clip, in order:", real_frames)], q, schema, system=_system(camera))["ego_action"]


# ---- forecast questions ------------------------------------------------------

QUESTION_KEYS = ["lead_vehicle", "crossing_agents", "oncoming_or_side_traffic", "ego_motion", "signal_state"]
ROBOT_QUESTION_KEYS = ["path_ahead", "crossing_agents", "vehicles", "ego_motion", "path_surface"]


def question_keys(camera="car"):
    return ROBOT_QUESTION_KEYS if _robot(camera) else QUESTION_KEYS


def answer_questions(frames, camera="car"):
    if _robot(camera):
        schema = _obj({
            "path_ahead": _enum("clear", "person or object keeps distance", "gets closer", "blocks the path", "moves aside"),
            "crossing_agents": _enum("yes", "no"),
            "vehicles": _enum("none", "pass normally", "cross the robot's path"),
            "ego_motion": _enum("keeps moving", "slows", "stops", "turns left", "turns right"),
            "path_surface": _enum("stays on sidewalk or path", "crosses a road", "goes over a curb or ramp", "not visible"),
            "end_state": {"type": "string", "description": "One sentence describing the final frame: where people, bikes and vehicles are relative to the robot."},
        })
        q = ("Answer about this clip:\n"
             "- path_ahead: what does the nearest person or object directly ahead on the robot's path do?\n"
             "- crossing_agents: does any pedestrian, cyclist, scooter or vehicle cross the robot's path?\n"
             "- vehicles: what do cars and other vehicles do relative to the robot?\n"
             "- ego_motion: how does the robot move?\n"
             "- path_surface: where the robot travels.\n"
             "- end_state: one sentence describing the final frame.")
        return _ask([("Frames from the clip, evenly spaced, in order:", frames)], q, schema, system=ROBOT_SYSTEM)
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


def compare_end_states(predicted_last, real_last, camera="car"):
    schema = _obj({"match": {"type": "boolean"}, "note": {"type": "string"}})
    who = "the robot" if _robot(camera) else "the camera car"
    q = (f"Do these two end states match in what matters for moving safely (positions of people and road users "
         f"relative to {who})? Ignore image quality and small visual differences. Give match, then one sentence.")
    return _ask([("End state A:", [predicted_last]), ("End state B:", [real_last])], q, schema, system=_system(camera))


# ---- counterfactual / scenario outcome ---------------------------------------

def outcome(frames, change, camera="car"):
    schema = _obj({
        "outcome": _enum("clear", "close", "contact"),
        "note": {"type": "string", "description": "One neutral sentence."},
    })
    who = "the robot" if _robot(camera) else "the camera car"
    q = (f"This generated clip shows: {change}\n"
         f"Label the outcome for {who}: 'clear' (comfortable gap kept to all people and road users), "
         "'close' (very small gap), or 'contact' (they touch). Then one neutral sentence.")
    return _ask([("Frames from a generated clip, in order:", frames)], q, schema, system=_system(camera))


def propose_scenarios(start_frame, n=3, camera="car"):
    schema = _obj({"events": {"type": "array", "items": {"type": "string"}}})
    if _robot(camera):
        q = (f"Propose {n} plausible but rare events that fit this exact scene and would matter to a sidewalk "
             "delivery robot (e.g. a child runs across its path, a dog on a long lead, a cyclist rides on the "
             "sidewalk, a car pulls out of a driveway, a scooter blocks the path). Each is one sentence with timing, "
             "e.g. 'At about 2 seconds a cyclist rides onto the sidewalk towards the robot.' Only use things that "
             "could exist in this frame. Neutral, non-graphic wording; never describe injuries or damage.")
    else:
        q = (f"Propose {n} plausible but rare events that fit this exact scene and would matter to the camera "
             "car's driver (e.g. a pedestrian steps out, a parked car door opens, a stalled vehicle ahead). "
             "Each is one sentence with timing, e.g. 'At about 2 seconds a pedestrian steps off the right kerb "
             "into the lane ahead.' Only use things that could exist in this frame. Neutral, non-graphic wording; "
             "never describe injuries or damage.")
    events = _ask([("Start frame:", [start_frame])], q, schema, system=_system(camera))["events"]
    return [e.strip() for e in events if e.strip()][:n]


# ---- raw caption edit for clean counterfactuals ------------------------------

def edit_caption(caption_json, new_ego_action, seconds, camera="car"):
    """Rewrite only the camera-car parts of a FastPAN2 raw caption. Returns the new caption string."""
    schema = _obj({"caption": {"type": "string", "description": "The full edited caption as one line of JSON."}})
    q = (
        "Below is a FastPAN2 caption (one line of JSON) for a dashcam clip. Edit it so the camera car "
        f"instead does this: {new_ego_action}\n\nRules:\n"
        "- Change ONLY entries describing the camera car / camera: its actions in events[].contained_actions, "
        "the matching event_description text, and events[].camera_motion (moving car = dolly_forward, "
        "stopped = static; static never combines with a movement).\n"
        "- Before the moment the new action starts, keep the camera car's motion exactly as in the original "
        "(if the new action starts at 1 second, 0 to 1 is unchanged).\n"
        "- Make the new action unmistakable. Braking gets its own event; once the car has stopped, use a separate "
        "event with camera_motion static until the end. Steering or a lane change stays forward motion "
        "(dolly_forward, with track_left or track_right while the camera slides sideways). Do not add a stop "
        "the new action does not ask for.\n"
        "- You may split or re-time events so they match the new timing. Event time_range_sec values must cover "
        f"0 to {seconds} with no gaps and add up to exactly {seconds}; event_index counts from 0.\n"
        "- Keep every other key, value, subject id and the key order identical. Keep it one line of JSON.\n"
        "- Neutral wording, nothing graphic.\n\nCaption:\n" + caption_json
    )
    if _robot(camera):
        q = q.replace("a dashcam clip", "a clip filmed from a small sidewalk delivery robot").replace(
            "the camera car", "the robot (the camera vehicle)").replace("moving car", "moving robot").replace(
            "once the car has stopped", "once the robot has stopped")
    return _ask([], q, schema, effort="medium")["caption"]


def chat(system, messages):
    """Plain-text multi-turn answer (used by the in-app help assistant)."""
    if provider() == "openai":
        global _oa
        if not os.environ.get("OPENAI_API_KEY"):
            raise JudgeError("help assistant has no credentials")
        if _oa is None:
            _oa = openai.OpenAI()
        try:
            resp = _oa.responses.create(model=model(), instructions=system, input=messages, reasoning={"effort": "low"})
        except openai.OpenAIError as e:
            raise JudgeError(f"help assistant error: {e}") from e
        return resp.output_text.strip()
    resp = _c().messages.create(model=model(), max_tokens=1024, system=system, messages=messages)
    return "".join(b.text for b in resp.content if b.type == "text").strip()
