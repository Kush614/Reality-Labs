"""Minimal client for Reactor's Generations API, model reactor/fast-pan2.

CLI:  python -m backend.reactor_client start.png "prompt text" --seconds 5 --out data/test
"""
import argparse
import json
import mimetypes
import os
import time
from pathlib import Path

import requests

API = "https://api.reactor.inc"
MODEL = "reactor/fast-pan2"


class ReactorError(RuntimeError):
    def __init__(self, message, code=None, retry_after=None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


MAX_PROMPT_TOKENS = 1536


def estimate_tokens(text):
    """Conservative estimate (about 3.2 characters per token). Reactor rejects prompts over 1536 tokens."""
    return int(len(text) / 3.2) + 1


class CreditsError(ReactorError):
    """402: credits or spend limit reached. Stop and tell the user."""


def _headers():
    key = os.environ.get("REACTOR_API_KEY", "").strip()
    if not key:
        raise ReactorError("REACTOR_API_KEY is not set (put it in .env)", code="no_key")
    return {"Authorization": f"Bearer {key}"}


def upload_image(path: str) -> str:
    p = Path(path)
    data = p.read_bytes()
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    r = requests.post(
        f"{API}/files",
        headers=_headers(),
        json={"name": p.name, "size": len(data), "mime_type": mime},
        timeout=30,
    )
    if r.status_code == 402:
        raise CreditsError(f"upload refused (402): {r.text}", code="credits")
    r.raise_for_status()
    info = r.json()
    # Presigned URL: no API key, exact Content-Type and byte count.
    put = requests.put(info["presigned_url"], data=data, headers={"Content-Type": mime}, timeout=120)
    if put.status_code == 403:
        raise ReactorError("upload PUT 403: size/Content-Type mismatch or expired URL", code="upload_403")
    put.raise_for_status()
    return info["file_id"]


def create_generation(prompt, seconds=5, seed=1000, starting_frame=None, prompt_mode="rewrite"):
    inp = {
        "prompt": prompt.strip(),
        "seconds": int(seconds),
        "seed": int(seed),
        "prompt_mode": prompt_mode,
    }
    if starting_frame:
        inp["starting_frame"] = starting_frame
    if estimate_tokens(inp["prompt"]) > MAX_PROMPT_TOKENS:
        raise ReactorError(f"prompt is about {estimate_tokens(inp['prompt'])} tokens; the limit is {MAX_PROMPT_TOKENS}",
                           code="prompt_too_long")
    # No automatic retry here: the generation may already have started and be billed.
    r = requests.post(
        f"{API}/generations", headers=_headers(), json={"model": MODEL, "input": inp}, timeout=30
    )
    if r.status_code == 402:
        raise CreditsError(f"Reactor credits or spend limit reached (402): {r.text}", code="credits")
    if r.status_code == 429:
        # A 429 is a definite rejection: nothing was created, so the caller may back off and try again.
        raise ReactorError(f"rate limited (429): {r.text}", code="rate_limited",
                           retry_after=float(r.headers.get("Retry-After", 10)))
    if r.status_code != 202:
        raise ReactorError(f"create failed {r.status_code}: {r.text}", code=f"http_{r.status_code}")
    return r.json()["id"]


def get_generation(gen_id):
    r = requests.get(f"{API}/generations/{gen_id}", headers=_headers(), timeout=30)
    if r.status_code in (429, 503):
        return {"status": "running", "_retry_after": float(r.headers.get("Retry-After", 5))}
    r.raise_for_status()
    body = r.json()
    body["_retry_after"] = float(r.headers.get("Retry-After", 5))
    return body


def wait_for(gen_id, timeout_s=900, on_status=None):
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        try:
            gen = get_generation(gen_id)
        except requests.RequestException:
            gen = {"status": last or "running", "_retry_after": 5.0}  # GET is safe to repeat
        status = gen["status"]
        if on_status and status != last:
            on_status(status)
        last = status
        if status == "succeeded":
            return gen
        if status == "failed":
            err = gen.get("error") or {}
            raise ReactorError(
                f"generation failed: {err.get('code')}: {err.get('message')}", code=err.get("code")
            )
        time.sleep(min(10.0, max(5.0, gen.get("_retry_after", 5.0))))
    raise ReactorError(f"timed out waiting for {gen_id}", code="client_timeout")


def download_files(gen, out_dir):
    """Download every result file at once (signed URLs expire in minutes; no API key)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for f in gen["files"]:
        resp = requests.get(f["url"], timeout=180)
        if resp.status_code in (401, 403):
            # URL expired: fetch fresh signed URLs and try this file once more.
            fresh = {x["name"]: x for x in get_generation(gen["id"]).get("files", [])}
            resp = requests.get(fresh[f["name"]]["url"], timeout=180)
        resp.raise_for_status()
        target = out / f["name"]
        target.write_bytes(resp.content)
        paths[f["name"]] = str(target)
    return paths


def read_clip_meta(result_json_path):
    """Return data.clip from the clip_generated message in result.json (or {})."""
    try:
        data = json.loads(Path(result_json_path).read_text())
    except (OSError, ValueError):
        return {}
    msgs = data.get("messages", []) if isinstance(data, dict) else data
    for m in msgs or []:
        if isinstance(m, dict) and m.get("type") == "clip_generated":
            return (m.get("data") or {}).get("clip") or {}
    return {}


def main():
    ap = argparse.ArgumentParser(description="Generate one FastPAN2 clip from a still + prompt")
    ap.add_argument("image")
    ap.add_argument("prompt")
    ap.add_argument("--seconds", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--mode", default="rewrite", choices=["rewrite", "raw"])
    ap.add_argument("--out", default="data/cli_test")
    a = ap.parse_args()

    from dotenv import load_dotenv

    load_dotenv()
    fid = upload_image(a.image)
    print("uploaded", fid)
    gid = create_generation(a.prompt, a.seconds, a.seed, fid, a.mode)
    print("generation", gid)
    gen = wait_for(gid, on_status=lambda s: print("  status:", s))
    paths = download_files(gen, a.out)
    meta = read_clip_meta(paths.get("result.json", ""))
    print(json.dumps({"files": paths, "rewrite_status": meta.get("rewrite_status")}, indent=2))
    if meta.get("rewrite_status") == "fallback_raw":
        print("WARNING: rewrite failed (fallback_raw); regenerate for a usable clip")


if __name__ == "__main__":
    main()
