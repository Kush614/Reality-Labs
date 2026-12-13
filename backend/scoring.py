"""Forecast score: explainable per-question agreement between predicted and real clips."""
from . import judge


def score_forecast(pred_frames, real_frames, camera="car"):
    """Ask the judge the same questions about each clip, compare end states, return score + table."""
    pred = judge.answer_questions(pred_frames, camera)
    real = judge.answer_questions(real_frames, camera)
    end = judge.compare_end_states(pred_frames[-1], real_frames[-1], camera)
    return build_table(pred, real, end, camera)


def build_table(pred, real, end, camera="car"):
    rows, matches, answered = [], 0, 0
    for key in judge.question_keys(camera):
        p, r = pred.get(key), real.get(key)
        skipped = p == "not visible" and r == "not visible"
        match = None if skipped else (p == r)
        if not skipped:
            answered += 1
            matches += int(match)
        rows.append({"question": key, "predicted": p, "real": r, "match": match, "skipped": skipped})
    rows.append({"question": "end_state", "predicted": pred.get("end_state"), "real": real.get("end_state"),
                 "match": bool(end["match"]), "skipped": False, "note": end.get("note")})
    score = round(100 * (matches + int(bool(end["match"]))) / (answered + 1))
    return {"score": score, "table": rows}
