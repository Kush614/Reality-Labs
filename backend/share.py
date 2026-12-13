"""Postable clips: label burned in, optional downscale, optional manual blur boxes.

There is deliberately no automatic face/plate detection. OpenCV's bundled detectors were tried on this
footage and missed clearly readable plates while blurring road signs, which is worse than nothing because
it looks safe. Before posting: pick clips where no plate or face is readable, or mark boxes to blur, and
watch the whole result.
"""
import subprocess

from . import clips

LABEL = "Generated illustration - not evidence, not a safety assessment"
FONTS = ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _font():
    from pathlib import Path
    return next((f for f in FONTS if Path(f).exists()), None)


def parse_box(spec):
    """'x,y,w,h' or 'x,y,w,h@t1-t2' (pixels in the source video, seconds)."""
    box, _, span = spec.partition("@")
    x, y, w, h = (int(v) for v in box.split(","))
    t1, t2 = (float(v) for v in span.split("-")) if span else (None, None)
    return {"x": x, "y": y, "w": w, "h": h, "t1": t1, "t2": t2}


def make_share(src, out, blur_boxes=None, width=None):
    """Write `out`: `src` with each box blurred (optionally only between t1 and t2), optionally scaled
    to `width`, and the label burned in at the bottom."""
    chains, last = [], "0:v"
    for i, b in enumerate(blur_boxes or []):
        when = f":enable='between(t,{b['t1']},{b['t2']})'" if b.get("t1") is not None else ""
        chains.append(f"[{last}]split[m{i}][c{i}];[c{i}]crop={b['w']}:{b['h']}:{b['x']}:{b['y']},boxblur=20:3[b{i}];"
                      f"[m{i}][b{i}]overlay={b['x']}:{b['y']}{when}[o{i}]")
        last = f"o{i}"
    scale = f"scale={int(width)}:-2," if width else ""
    font = _font()
    label = LABEL.replace(":", r"\:")
    text = (f"drawtext={'fontfile=' + font + ':' if font else ''}text='{label}':fontcolor=white:"
            f"fontsize=h/28:box=1:boxcolor=black@0.6:boxborderw=8:x=(w-text_w)/2:y=h-text_h-h/30")
    chains.append(f"[{last}]{scale}{text}[out]")
    clips._run([clips.FFMPEG, "-y", "-v", "error", "-i", str(src), "-filter_complex", ";".join(chains),
                "-map", "[out]", "-an", *clips.H264, str(out)])
    return {"path": str(out), "boxes": len(blur_boxes or [])}
