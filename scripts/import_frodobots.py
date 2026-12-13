"""Import sidewalk-robot cases from FrodoBots-2K (CC BY-SA 4.0) without downloading the 20-90 GB parts.

Reads each ride's control log over HTTP range requests, picks a window where the robot rolls forward
steadily, pulls only that one front-camera segment (~3 MB), and submits it to the running backend as a
camera=robot case pinned at the dataset's GPS fix. Faces are NOT blurred in this dataset: internal use only.

  .venv/bin/python scripts/import_frodobots.py --part 0 --rides 6 --dry-run
  .venv/bin/python scripts/import_frodobots.py --part 0 --rides 6
"""
import argparse, bisect, csv, io, re, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.httpzip import open_zip, read_member  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

BASE = "https://frodobots-2k-dataset.s3.ap-southeast-1.amazonaws.com/output_rides_{}.zip"
OUT = ROOT / "data" / "clips" / "frodobots"
FFMPEG = str(Path.home() / ".local/bin/ffmpeg")
SEG_RE = re.compile(r"uid_s_1000__uid_e_video_(\d{17})\.ts$")  # uid 1000 = front camera (1024x576)


def seg_time(stamp):
    return datetime.strptime(stamp, "%Y%m%d%H%M%S%f").replace(tzinfo=timezone.utc).timestamp()


def rows(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name).decode())))


def pick_window(control, seg_start, seg_len, seconds):
    """Best t0 inside the segment: forward speed high and steady, little turning, for the whole window."""
    ts = [float(r["timestamp"]) for r in control]
    best = None
    for off in [x * 0.5 for x in range(0, int((seg_len - seconds - 0.5) * 2))]:
        a, b = seg_start + off, seg_start + off + seconds
        i, j = bisect.bisect_left(ts, a), bisect.bisect_right(ts, b)
        w = control[i:j]
        if len(w) < seconds * 5:  # ~10 Hz log: need most of it
            continue
        lin = [float(r["linear"]) for r in w]
        ang = [abs(float(r["angular"])) for r in w]
        moving = sum(1 for v in lin if v > 0.2) / len(lin)
        if moving < 0.9:
            continue
        score = sum(lin) / len(lin) - 0.5 * sum(ang) / len(ang)
        if best is None or score > best[0]:
            best = (score, round(off, 1))
    return best


def gps_at(gps, t):
    pts = [(float(r["timestamp"]) / (1000 if float(r["timestamp"]) > 1e11 else 1), float(r["latitude"]), float(r["longitude"]))
           for r in gps if r.get("latitude") not in (None, "", "0", "0.0")]
    pts = [p for p in pts if abs(p[1]) > 0.01 or abs(p[2]) > 0.01]
    if not pts:
        return None
    return min(pts, key=lambda p: abs(p[0] - t))[1:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--rides", type=int, default=6, help="how many cases to make")
    ap.add_argument("--seconds", type=int, default=5)
    ap.add_argument("--per-area", type=int, default=2, help="max cases per ~10 km area")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--bbox", help="only rides whose GPS falls in west,south,east,north (e.g. San Francisco: -122.52,37.70,-122.35,37.84)")
    a = ap.parse_args()

    url = BASE.format(a.part)
    z = open_zip(url)
    names = z.namelist()
    rides = sorted({n.split("/")[1] for n in names if n.count("/") >= 2 and "/ride_" in n})
    print(f"part {a.part}: {len(rides)} rides")
    step = max(1, len(rides) // (a.rides * 3))
    if a.bbox:
        w, so, e, n = (float(x) for x in a.bbox.split(","))
        infos = {i.filename: i for i in z.infolist()}

        def inside(ride):
            rid = ride.split("_")[1]
            info = infos.get(f"output_rides_{a.part}/{ride}/gps_data_{rid}.csv")
            if not info:
                return None
            try:
                pts = list(csv.DictReader(io.StringIO(read_member(url, info).decode())))
            except Exception:
                return None
            hits = sum(1 for r in pts if r.get("latitude") and w <= float(r["longitude"]) <= e and so <= float(r["latitude"]) <= n)
            return ride if pts and hits >= len(pts) / 2 else None

        with ThreadPoolExecutor(16) as ex:
            rides = [r for r in ex.map(inside, rides) if r]
        print(f"  {len(rides)} ride(s) inside the bbox")
        step = 1
    made, per_area = 0, {}
    for ride in rides[::step]:
        if made >= a.rides:
            break
        rid = ride.split("_")[1]
        pre = f"output_rides_{a.part}/{ride}/"
        segs = sorted((m[1], n) for n in names if n.startswith(pre) and (m := SEG_RE.search(n)))
        if len(segs) < 3:
            continue
        try:
            control = rows(z, f"{pre}control_data_{rid}.csv")
            gps = rows(z, f"{pre}gps_data_{rid}.csv")
        except KeyError:
            continue
        chosen = None
        for k, (stamp, name) in enumerate(segs[1:-1], start=1):  # skip warm-up and the last (short) segment
            w = pick_window(control, seg_time(stamp), 16.5, a.seconds)
            if w and (chosen is None or w[0] > chosen[0]):
                chosen = (w[0], w[1], stamp, name)
        if not chosen:
            print(f"  ride {rid}: robot never rolls steadily for {a.seconds}s, skipped")
            continue
        _, t0, stamp, name = chosen
        loc = gps_at(gps, seg_time(stamp) + t0)
        place = (round(loc[0], 1), round(loc[1], 1)) if loc else None
        if per_area.get(place, 0) >= a.per_area:  # spread across cities
            print(f"  ride {rid}: already {a.per_area} from area {place}, skipped")
            continue
        per_area[place] = per_area.get(place, 0) + 1
        print(f"  ride {rid}: segment {stamp}, t0={t0}s, gps={loc}")
        if a.dry_run:
            made += 1
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        ts_path = OUT / f"ride_{rid}_{stamp}.ts"
        mp4 = ts_path.with_suffix(".mp4")
        if not mp4.exists():
            ts_path.write_bytes(z.read(name))
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(ts_path), "-an", "-c:v", "copy",
                            "-avoid_negative_ts", "make_zero", str(mp4)], check=True)
            ts_path.unlink()
        source = (f"FrodoBots-2K dataset (CC BY-SA 4.0, https://huggingface.co/datasets/BitRobot/FrodoBots-2K), "
                  f"part {a.part}, ride {rid}, front camera segment {stamp}. Faces not blurred: internal use only.")
        data = {"t0": str(t0), "seconds": str(a.seconds), "camera": "robot", "source": source}
        if loc:
            data.update(lat=str(loc[0]), lng=str(loc[1]), location_source="dataset GPS")
        with open(mp4, "rb") as fh:
            r = requests.post(f"{a.api}/cases", files={"clip": (mp4.name, fh, "video/mp4")}, data=data, timeout=300)
        print("   ->", r.status_code, r.json())
        with open(ROOT / "data" / "clips" / "SOURCES.txt", "a") as s:
            s.write(f"frodobots/{mp4.name}: {source}\n")
        made += 1
        time.sleep(1)
    print(f"{made} case(s){' (dry run)' if a.dry_run else ''}")


if __name__ == "__main__":
    main()
