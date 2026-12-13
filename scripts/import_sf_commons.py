"""Preload San Francisco cases from openly licensed Commons videos that have no GPS.

Pins come from the footage itself: the judge reads street-name signs in sampled frames, and OpenStreetMap
gives the exact point where those two streets meet. Frames without two readable cross streets that really
intersect in SF get no case (no guessed pins). Each case records location_source accordingly.

  .venv/bin/python scripts/import_sf_commons.py data/clips/sf/<file> --every 60 --crop 2304:1296:128:0 --dry-run
"""
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")
from backend import clips, judge  # noqa: E402
from backend.mapctx import OVERPASS, UA  # noqa: E402

FFMPEG = str(Path.home() / ".local/bin/ffmpeg")
SF = (37.70, -122.52, 37.84, -122.35)  # south, west, north, east (Overpass order)


def read_signs(jpg, camera):
    schema = judge._obj({
        "street_a": {"type": "string", "description": "Full street name from a readable street-name sign, OpenStreetMap style, e.g. 'Folsom Street'. Empty if none."},
        "street_b": {"type": "string", "description": "The crossing street's full name from a readable sign, e.g. '4th Street'. Empty if none."},
        "evidence": {"type": "string", "description": "Where in the image each name is readable."},
        "camera_moving_on_street": {"type": "boolean", "description": "Camera is on a street or sidewalk with the view ahead along it (not indoors, not aerial)."},
    })
    q = ("This frame is from a video filmed in San Francisco. Read ONLY street-name signs (the small green or blue "
         "signs at intersections) that are clearly legible. Give the two crossing street names if both are readable. "
         "Do not guess from landmarks, shops or memory; leave a name empty unless you can read it.")
    return judge._ask([("Frame:", [jpg])], q, schema, effort="low", system=judge._system(camera))


def intersection(a, b):
    """Point where streets named a and b share a node in SF, or None."""
    q = (f'[out:json][timeout:25];way["highway"]["name"="{a}"]({SF[0]},{SF[1]},{SF[2]},{SF[3]})->.a;'
         f'way["highway"]["name"="{b}"]({SF[0]},{SF[1]},{SF[2]},{SF[3]})->.b;node(w.a)(w.b);out;')
    for url in OVERPASS:
        try:
            r = requests.post(url, data={"data": q}, headers=UA, timeout=30)
            r.raise_for_status()
            j = r.json()
            if j.get("remark") and not j.get("elements"):
                continue
            els = j.get("elements", [])
            if els:
                return els[0]["lat"], els[0]["lon"]
            return None
        except (requests.RequestException, ValueError):
            continue
    return None


def frame(src, t, out, crop):
    vf = (f"crop={crop}," if crop else "") + "scale=2048:-2"  # signs are small: keep detail
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", str(t), "-i", str(src), "-frames:v", "1", "-vf", vf, str(out)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("--every", type=float, default=60, help="seconds between sampled frames")
    ap.add_argument("--start", type=float, default=5)
    ap.add_argument("--seconds", type=int, default=5)
    ap.add_argument("--crop", help='ffmpeg crop "w:h:x:y" (removes burned-in text)')
    ap.add_argument("--camera", default="car", choices=["car", "bicycle", "robot"])
    ap.add_argument("--max", type=int, default=8, help="max cases from this clip")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--times", help="comma-separated sample times to use instead of --every (e.g. from a dry run)")
    a = ap.parse_args()
    src = Path(a.clip)
    dur = clips.probe(src)["duration"]
    src_line = next((l.split(": ", 1)[1].strip() for l in (ROOT / "data/clips/SOURCES.txt").read_text().splitlines()
                     if l.startswith(f"sf/{src.name}:")), f"{src.name} (see data/clips/SOURCES.txt)")
    made, used = 0, set()
    with tempfile.TemporaryDirectory() as d:
        times = [float(x) for x in a.times.split(",")] if a.times else []
        t = times.pop(0) if a.times else a.start
        while t is not None and t + a.seconds + 1 < dur and made < a.max:
            jpg = Path(d) / f"f_{t:.0f}.jpg"
            frame(src, t, jpg, a.crop)
            try:
                s = read_signs(str(jpg), a.camera)
            except Exception as e:
                if "credentials" in str(e):
                    raise SystemExit(f"judge: {e}")
                print(f"  t={t:.0f}s judge error: {e}")
                t = (times.pop(0) if times else None) if a.times else t + a.every
                continue
            sa, sb = s["street_a"].strip(), s["street_b"].strip()
            loc = intersection(sa, sb) if sa and sb and sa != sb and s["camera_moving_on_street"] else None
            print(f"  t={t:.0f}s signs: {sa or '-'} / {sb or '-'} -> {loc or 'no pin'}   ({s['evidence'][:80]})")
            key = tuple(sorted((sa, sb)))
            if loc and key not in used:
                used.add(key)
                made += 1
                if not a.dry_run:
                    seg = Path(d) / f"seg_{t:.0f}.mp4"
                    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", str(max(0, t - 1)), "-i", str(src), "-t", str(a.seconds + 2),
                                    "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(seg)], check=True)
                    data = {"t0": str(min(1, t)), "seconds": str(a.seconds), "camera": a.camera,
                            "source": f"{src_line}; segment from {t - 1:.0f}s", "lat": str(loc[0]), "lng": str(loc[1]),
                            "location_source": f"street signs read in the frame ({sa} & {sb}), intersection from OpenStreetMap"}
                    if a.crop:
                        data["crop"] = a.crop
                    with open(seg, "rb") as fh:
                        r = requests.post(f"{a.api}/cases", files={"clip": (f"{src.stem}_{t:.0f}.mp4", fh, "video/mp4")}, data=data, timeout=300)
                    print("     ->", r.status_code, r.json())
            time.sleep(1)
            t = (times.pop(0) if times else None) if a.times else t + a.every
    print(f"{made} case(s){' (dry run)' if a.dry_run else ''}")


if __name__ == "__main__":
    main()
