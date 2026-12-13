"""Import street-level cases from Mapillary (imagery CC BY-SA 4.0; faces and plates already blurred by Mapillary).

A Mapillary sequence is a series of time-stamped photos. Where photos are close together in time (a dashcam
or phone capturing every 0.5-2 s), those photos ARE the real continuation: they are stitched into a clip at
their real timings and submitted like any other case, pinned at the first photo's GPS.

Needs a free Mapillary client token (mapillary.com/dashboard/developers) in .env as MAPILLARY_TOKEN.

  .venv/bin/python scripts/import_mapillary.py --bbox 13.40,52.51,13.42,52.52 --cases 3 --camera car --dry-run
"""
import argparse, os, subprocess, sys, tempfile
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
GRAPH = "https://graph.mapillary.com"
FFMPEG = str(Path.home() / ".local/bin/ffmpeg")
OUT = ROOT / "data" / "clips" / "mapillary"
MAX_GAP = 2.0  # seconds between photos: larger gaps are not a usable "what happened next"


def token():
    t = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if not t:
        raise SystemExit("MAPILLARY_TOKEN missing: create a free client token at mapillary.com/dashboard/developers "
                         "and add MAPILLARY_TOKEN=MLY|... to .env")
    return t


def images_in_bbox(bbox, tok):
    # bbox: west,south,east,north. Mapillary caps the area per request: keep boxes ~0.01 degree wide.
    r = requests.get(f"{GRAPH}/images", timeout=60, headers={"Authorization": f"OAuth {tok}"},
                     params={"bbox": bbox, "limit": 2000,
                             "fields": "id,sequence,captured_at,is_pano,geometry,camera_type,thumb_2048_url"})
    r.raise_for_status()
    return r.json().get("data", [])


def runs(images, seconds):
    """Per sequence, the first stretch of non-panoramic photos covering `seconds` with no gap over MAX_GAP."""
    by_seq = {}
    for im in images:
        if not im.get("is_pano") and im.get("thumb_2048_url"):
            by_seq.setdefault(im["sequence"], []).append(im)
    for seq, ims in by_seq.items():
        ims.sort(key=lambda i: i["captured_at"])
        start = 0
        for k in range(1, len(ims)):
            if (ims[k]["captured_at"] - ims[k - 1]["captured_at"]) / 1000 > MAX_GAP:
                start = k
                continue
            if (ims[k]["captured_at"] - ims[start]["captured_at"]) / 1000 >= seconds:
                yield seq, ims[start:k + 1]
                break


def stitch(run, out):
    """Photos at their real timings -> 24 fps H.264 clip (scaled to one size)."""
    with tempfile.TemporaryDirectory() as d:
        lines = []
        for k, im in enumerate(run):
            p = Path(d) / f"{k:04d}.jpg"
            p.write_bytes(requests.get(im["thumb_2048_url"], timeout=60).content)
            lines.append(f"file '{p}'")
            if k + 1 < len(run):
                lines.append(f"duration {(run[k + 1]['captured_at'] - im['captured_at']) / 1000:.3f}")
        lines.append(f"duration 0.5\nfile '{Path(d) / f'{len(run) - 1:04d}.jpg'}'")
        lst = Path(d) / "list.txt"
        lst.write_text("\n".join(lines) + "\n")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=24,format=yuv420p",
                        "-c:v", "libx264", "-crf", "18", str(out)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", required=True, help="west,south,east,north (keep it ~0.01 degree wide)")
    ap.add_argument("--cases", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=5)
    ap.add_argument("--camera", default="car", choices=["car", "bicycle", "robot"],
                    help="what the capture rig was on (Mapillary does not say; check the photos)")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    tok = token()
    ims = images_in_bbox(a.bbox, tok)
    found = list(runs(ims, a.seconds))
    print(f"{len(ims)} photos, {len(found)} sequence(s) with photos <= {MAX_GAP}s apart for {a.seconds}s")
    for seq, run in found[:a.cases]:
        lng, lat = run[0]["geometry"]["coordinates"]
        span = (run[-1]["captured_at"] - run[0]["captured_at"]) / 1000
        print(f"  sequence {seq}: {len(run)} photos over {span:.1f}s at {lat:.5f},{lng:.5f} ({run[0].get('camera_type')})")
        if a.dry_run:
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        mp4 = OUT / f"{seq}_{run[0]['id']}.mp4"
        stitch(run, mp4)
        source = (f"Mapillary (CC BY-SA 4.0, faces/plates blurred by Mapillary), sequence {seq}, photos "
                  f"{run[0]['id']}..{run[-1]['id']}, stitched at real capture times")
        with open(mp4, "rb") as fh:
            r = requests.post(f"{a.api}/cases", files={"clip": (mp4.name, fh, "video/mp4")}, timeout=300,
                              data={"t0": "0", "seconds": str(a.seconds), "camera": a.camera, "source": source,
                                    "lat": str(lat), "lng": str(lng), "location_source": "Mapillary photo GPS"})
        print("   ->", r.status_code, r.json())
        with open(ROOT / "data" / "clips" / "SOURCES.txt", "a") as s:
            s.write(f"mapillary/{mp4.name}: {source}\n")


if __name__ == "__main__":
    main()
