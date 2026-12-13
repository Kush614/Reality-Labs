"""Command-line runs (no server needed).

  python -m backend.cli forecast data/clips/drive.mp4 --t0 12 --seconds 5 [--crop 1920:960:0:0]
  python -m backend.cli stats
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from . import pipeline, store  # noqa: E402


def forecast(a):
    # copy, since create_case moves the clip into the case folder
    tmp = Path(tempfile.mkdtemp(dir=store.DATA)) / Path(a.clip).name
    shutil.copy(a.clip, tmp)
    rec = pipeline.create_case(tmp, a.t0, a.seconds, crop=a.crop, lat=a.lat, lng=a.lng,
                               source=a.source, filename=Path(a.clip).name, camera=a.camera)
    tmp.parent.rmdir()
    print("case", rec["id"], "->", store.case_dir(rec["id"]))
    pipeline.run_forecast(rec["id"])
    rec = store.get(rec["id"])
    if rec["status"] != "done":
        print("FAILED:", rec.get("error"))
        return 1
    print(f"\nego action: {rec['ego_action']}\ntags: {rec['tags']}\nscore: {rec['score']}\n")
    for row in rec["table"]:
        mark = "-" if row["skipped"] else ("OK" if row["match"] else "X")
        print(f"  {mark:2} {row['question']:26} pred={row['predicted']!s:30.30} real={row['real']!s:30.30}")
    print("\nside-by-side:", store.absp(rec["side_by_side"]))
    print(pipeline.LABEL)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast")
    f.add_argument("clip")
    f.add_argument("--t0", type=float, required=True)
    f.add_argument("--seconds", type=int, default=5)
    f.add_argument("--crop", help='ffmpeg crop "w:h:x:y" applied before scaling (removes burned-in text)')
    f.add_argument("--lat", type=float)
    f.add_argument("--lng", type=float)
    f.add_argument("--camera", default="car", choices=["car", "bicycle"])
    f.add_argument("--source", help="where the clip came from (own dashcam, dataset name + licence)")
    sub.add_parser("stats")
    a = ap.parse_args()
    if a.cmd == "forecast":
        raise SystemExit(forecast(a))
    print(json.dumps(pipeline.stats(), indent=2))


if __name__ == "__main__":
    main()
