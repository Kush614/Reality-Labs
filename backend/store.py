"""JSON-file storage: data/<case_id>/case.json. Paths inside records are relative to DATA."""
import json
import os
import secrets
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DATA_DIR", ROOT / "data")).resolve()
_lock = threading.RLock()


def case_dir(cid):
    return DATA / cid


def rel(path):
    return str(Path(path).resolve().relative_to(DATA))


def absp(relpath):
    return DATA / relpath


def new_id():
    return time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def get(cid):
    p = case_dir(cid) / "case.json"
    if not p.exists():
        return None
    with _lock:
        return json.loads(p.read_text())


def save(rec):
    with _lock:
        d = case_dir(rec["id"])
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "case.json.tmp"
        tmp.write_text(json.dumps(rec, indent=2))
        tmp.replace(d / "case.json")


def update(cid, fn):
    """Read-modify-write under the lock. fn mutates the record in place."""
    with _lock:
        rec = get(cid)
        fn(rec)
        rec["updated"] = time.time()
        save(rec)
        return rec


def all_cases():
    if not DATA.exists():
        return []
    out = []
    for p in sorted(DATA.glob("*/case.json")):
        try:
            out.append(json.loads(p.read_text()))
        except ValueError:
            pass
    return out
