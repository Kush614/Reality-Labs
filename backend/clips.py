"""ffmpeg work: start frame, real continuation, frame sampling, side-by-sides.

All model-facing outputs are 1248x704, matching FastPAN2's fixed output.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

W, H = 1248, 704
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
H264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart"]


class ClipError(ValueError):
    pass


def _run(args):
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode != 0:
        raise ClipError(f"{Path(args[0]).name} failed: {p.stderr.strip()[-600:]}")
    return p.stdout


def vf(crop=None):
    """Shared filter. `crop` is an ffmpeg crop spec "w:h:x:y" applied first, to drop
    burned-in timestamps/logos or the fisheye edges. Used identically for frame and clip."""
    base = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    return f"crop={crop},{base}" if crop else base


def probe(path):
    out = _run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                "-of", "json", str(path)])
    info = json.loads(out)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise ClipError("no video stream in file")
    return {"duration": float(info["format"]["duration"]), "width": video.get("width"), "height": video.get("height")}


_ISO6709 = re.compile(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)")
_LOC_TAGS = ("com.apple.quicktime.location.iso6709", "location", "location-eng")


def video_location(path):
    """Where the clip was filmed, from the file's own metadata (iPhone .mov, Android .mp4): (lat, lng) or None."""
    try:
        info = json.loads(_run([FFPROBE, "-v", "error", "-show_entries", "format_tags:stream_tags",
                                "-of", "json", str(path)]))
    except (ClipError, ValueError):
        return None
    tags = {}
    for src in [info.get("format") or {}] + (info.get("streams") or []):
        for k, v in (src.get("tags") or {}).items():
            tags.setdefault(k.lower(), str(v))
    for key in _LOC_TAGS:
        m = _ISO6709.match(tags.get(key, "").strip())
        if m:
            lat, lng = float(m[1]), float(m[2])
            if -90 <= lat <= 90 and -180 <= lng <= 180 and (lat, lng) != (0.0, 0.0):
                return lat, lng
    return None


def extract(clip, t0, seconds, out_dir, crop=None):
    """Write start.png (frame at t0) and real.mp4 (t0..t0+seconds, 24 fps, no audio)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    info = probe(clip)
    if t0 < 0:
        raise ClipError("t0 must be >= 0")
    if info["duration"] + 0.05 < t0 + seconds:
        raise ClipError(f"clip is {info['duration']:.2f}s; need at least t0 + seconds = {t0 + seconds:.2f}s")
    start, real = out / "start.png", out / "real.mp4"
    _run([FFMPEG, "-y", "-v", "error", "-ss", f"{t0:.3f}", "-i", str(clip), "-frames:v", "1",
          "-vf", vf(crop), str(start)])
    _run([FFMPEG, "-y", "-v", "error", "-ss", f"{t0:.3f}", "-i", str(clip), "-t", str(seconds),
          "-vf", f"{vf(crop)},fps=24", "-an", *H264, str(real)])
    return {"start": str(start), "real": str(real), "source_info": info}


def sample_frames(video, out_dir, n=6, width=768):
    """n evenly spaced JPEG frames (small, for the judge). The last one sits at the very end."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dur = probe(video)["duration"]
    paths = []
    for i in range(n):
        t = dur * i / (n - 1) if n > 1 else 0
        t = min(t, max(0.0, dur - 0.08))
        p = out / f"f{i}.jpg"
        _run([FFMPEG, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
              "-vf", f"scale={width}:-2", "-q:v", "3", str(p)])
        paths.append(str(p))
    return paths


def stack(videos, out_path, width=None):
    """Side-by-side. Two clips stay full size; three are scaled to 832 wide each."""
    n = len(videos)
    width = width or (W if n <= 2 else 832)
    args = [FFMPEG, "-y", "-v", "error"]
    for v in videos:
        args += ["-i", str(v)]
    scaled = ";".join(f"[{i}:v]scale={width}:-2,fps=24,setsar=1[v{i}]" for i in range(n))
    inputs = "".join(f"[v{i}]" for i in range(n))
    args += ["-filter_complex", f"{scaled};{inputs}hstack=inputs={n}:shortest=1[out]",
             "-map", "[out]", "-an", *H264, str(out_path)]
    _run(args)
    return str(out_path)
