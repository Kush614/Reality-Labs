"""Map context at a case's pin, from OpenStreetMap via the public Overpass API (free, no key; data ODbL).

Used to tag cases ("on a footway", "residential road", "crossing nearby") so accuracy can be grouped by
what the map says, independently of what the judge saw. Light use only: one request per case."""
import math
import threading
import time

import requests

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
            "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "reality-check-eval/0.1 (world-model evaluation; low volume)"}
ROAD_RANK = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
             "living_street", "service"]
_lock = threading.Lock()  # one lookup at a time: the public servers rate-limit bursts
FOOT = {"footway", "path", "pedestrian", "cycleway", "steps", "bridleway"}


def _dist_to_segment(p, a, b):
    # metres, equirectangular approximation (fine at these distances)
    k = math.cos(math.radians(p[0]))
    P, A, B = [(x[1] * k * 111320, x[0] * 110540) for x in (p, a, b)]
    dx, dy = B[0] - A[0], B[1] - A[1]
    t = 0 if dx == dy == 0 else max(0, min(1, ((P[0] - A[0]) * dx + (P[1] - A[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(P[0] - (A[0] + t * dx), P[1] - (A[1] + t * dy))


def context(lat, lng, radius=30):
    q = (f"[out:json][timeout:20];(way(around:{radius},{lat},{lng})[highway];"
         f"node(around:{radius},{lat},{lng})[highway=crossing];);out geom tags;")
    data, errors = None, []
    for url in OVERPASS:  # public instances are often busy: try the next one
        try:
            r = requests.post(url, data={"data": q}, headers=UA, timeout=25)
            r.raise_for_status()
            data = r.json()
            if data.get("remark") and not data.get("elements"):  # busy/timeout answer, not an empty result
                errors.append(f"{url.split('/')[2]}: {data['remark'][:60]}")
                data = None
                continue
            break
        except (requests.RequestException, ValueError) as e:
            errors.append(f"{url.split('/')[2]}: {type(e).__name__}")
    if data is None:
        raise RuntimeError("OpenStreetMap lookup failed: " + "; ".join(errors))
    ways, crossing = [], None
    for el in data.get("elements", []):
        if el["type"] == "node":
            d = _dist_to_segment((lat, lng), (el["lat"], el["lon"]), (el["lat"], el["lon"]))
            crossing = d if crossing is None else min(crossing, d)
        elif el.get("geometry"):
            g = [(n["lat"], n["lon"]) for n in el["geometry"]]
            d = min(_dist_to_segment((lat, lng), a, b) for a, b in zip(g, g[1:])) if len(g) > 1 else 1e9
            ways.append((d, el["tags"]))
    ways.sort(key=lambda w: w[0])
    roads = [(d, t) for d, t in ways if t.get("highway") in ROAD_RANK]
    foot = [(d, t) for d, t in ways if t.get("highway") in FOOT]
    nearest_road = roads[0] if roads else None
    return {
        "nearest_road": nearest_road[1].get("highway") if nearest_road else None,
        "nearest_road_name": nearest_road[1].get("name") if nearest_road else None,
        "road_distance_m": round(nearest_road[0], 1) if nearest_road else None,
        "sidewalk_tag": nearest_road[1].get("sidewalk") if nearest_road else None,
        "maxspeed": nearest_road[1].get("maxspeed") if nearest_road else None,
        "roads_nearby": sorted({t["highway"] for d, t in roads}, key=ROAD_RANK.index),
        "on_footway": bool(foot and foot[0][0] <= 6),
        "crossing_within_m": round(crossing, 1) if crossing is not None else None,
        "source": "OpenStreetMap contributors (ODbL), via Overpass API",
    }


def tag_case(cid):
    """Store map context on a case with a pin. Never raises: a map lookup must not fail a case."""
    from . import store
    rec = store.get(cid)
    have = rec.get("map_context")
    if rec.get("lat") is None or rec.get("lng") is None or (have and not have.get("error")):
        return have
    with _lock:
        ctx = None
        for attempt in range(3):
            try:
                ctx = context(rec["lat"], rec["lng"])
                break
            except Exception as e:
                ctx = {"error": str(e)[:200]}
                time.sleep(5 * (attempt + 1))
        time.sleep(1)
    store.update(cid, lambda r: r.__setitem__("map_context", ctx))
    return ctx
