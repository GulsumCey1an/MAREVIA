"""Build the Bosphorus VISUAL basemap (land polygons, place labels, bridges, seamarks) from OpenStreetMap.

NOT an authoritative navigational chart: OSM coastline is crowd-sourced, has no depths, no datum guarantee and is
used only for (a) display and (b) a land-contact check (land is never navigable; water is NOT thereby safe —
depth stays UNKNOWN). Data (c) OpenStreetMap contributors, ODbL 1.0.

Usage (from backend/, internet needed once):  python tools/fetch_basemap.py
Writes marevia/geo/assets/bosphorus_basemap.geojson (committed so the demo works offline).
"""
from __future__ import annotations

import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests
import shapely
from shapely.geometry import LineString, Point, box, mapping
from shapely.ops import linemerge, polygonize, unary_union

BBOX = (28.90, 40.94, 29.25, 41.30)  # lon0, lat0, lon1, lat1 (covers the official AIS extent 28.95-29.20, 40.97-41.27)
OUT = Path(__file__).resolve().parents[1] / "marevia/geo/assets/bosphorus_basemap.geojson"
ENDPOINTS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
SIMPLIFY_DEG = 0.00002  # ~2 m


def query() -> dict:
    lo0, la0, lo1, la1 = BBOX
    b = f"({la0},{lo0},{la1},{lo1})"
    q = f"""[out:json][timeout:180];
way["natural"="coastline"]{b};out geom;
node["place"~"^(city|town|suburb|village)$"]["name"]{b};out;
way["bridge"="yes"]["highway"~"^(motorway|trunk|primary)$"]["name"~"Köprü"]{b};out geom;
node["seamark:type"~"^(light_major|light_minor|buoy_lateral|buoy_cardinal|beacon_lateral|beacon_cardinal|landmark)$"]{b};out;
"""
    last = None
    wait = 5.0
    for attempt in range(6):  # exponential backoff across public mirrors (servers are often at capacity)
        for url in ENDPOINTS:
            try:
                r = requests.post(url, data={"data": q}, timeout=240, headers={"User-Agent": "marevia-basemap-builder/1.0"})
                r.raise_for_status()
                return r.json()
            except Exception as e:  # try the next public mirror
                last = f"{url}: {e}"
                print("retry:", last[:160], flush=True)
        time.sleep(wait)
        wait *= 2
    raise RuntimeError(f"Overpass unavailable: {last}")


def land_polygons(coast: list[LineString]):
    frame = box(*BBOX)
    lines = [ln.intersection(frame) for ln in coast]
    lines = [g for g in lines if not g.is_empty]
    noded = unary_union([frame.boundary] + lines)
    faces = list(polygonize(noded))
    tree = shapely.STRtree(faces)
    score = defaultdict(int)
    k = math.cos(math.radians(41.1))
    eps = 0.00005
    for ln in coast:
        cs = list(ln.coords)
        for (x0, y0), (x1, y1) in zip(cs[::3], cs[1::3]):
            dx, dy = (x1 - x0) * k, (y1 - y0)
            n = math.hypot(dx, dy)
            if n < 1e-9:
                continue
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            nx, ny = -dy / n, dx / n  # left normal (metric frame) -> OSM: land on the left of coastline ways
            for sgn, w in ((1, 1), (-1, -1)):
                p = Point(mx + sgn * nx * eps / k, my + sgn * ny * eps)
                for i in tree.query(p, predicate="intersects"):
                    score[int(i)] += w
    land = [faces[i] for i, s in score.items() if s > 0]
    return unary_union(land), len(faces), sum(1 for s in score.values() if s > 0)


def main():
    data = query()
    els = data.get("elements", [])
    coast, places, bridges, marks = [], [], defaultdict(list), []
    for e in els:
        tags = e.get("tags", {})
        if e["type"] == "way" and tags.get("natural") == "coastline" and e.get("geometry"):
            coast.append(LineString([(g["lon"], g["lat"]) for g in e["geometry"]]))
        elif e["type"] == "node" and "place" in tags:
            places.append(e)
        elif e["type"] == "way" and tags.get("bridge") == "yes" and e.get("geometry"):
            bridges[tags.get("name")].append(LineString([(g["lon"], g["lat"]) for g in e["geometry"]]))
        elif e["type"] == "node" and "seamark:type" in tags:
            marks.append(e)
    merged = linemerge(coast)
    coast_lines = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
    land, n_faces, n_land = land_polygons(coast_lines)
    land = land.simplify(SIMPLIFY_DEG, preserve_topology=True)
    feats = [{"type": "Feature", "properties": {"layer": "land", "source": "osm_coastline"}, "geometry": mapping(land)}]
    for p in places:
        t = p["tags"]
        feats.append({"type": "Feature", "properties": {"layer": "place", "name": t.get("name"), "place": t.get("place")},
                      "geometry": {"type": "Point", "coordinates": [round(p["lon"], 6), round(p["lat"], 6)]}})
    for name, parts in bridges.items():
        g = unary_union(parts).simplify(SIMPLIFY_DEG)
        feats.append({"type": "Feature", "properties": {"layer": "bridge", "name": name}, "geometry": mapping(g)})
    for m in marks:
        t = m["tags"]
        feats.append({"type": "Feature", "properties": {"layer": "seamark", "kind": t.get("seamark:type"),
                                                        "name": t.get("seamark:name") or t.get("name")},
                      "geometry": {"type": "Point", "coordinates": [round(m["lon"], 6), round(m["lat"], 6)]}})
    fc = {"type": "FeatureCollection", "name": "bosphorus_basemap", "bbox": list(BBOX),
          "properties": {"source": "OpenStreetMap (Overpass API)", "license": "ODbL 1.0",
                         "attribution": "© OpenStreetMap contributors", "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                         "purpose": "visual basemap + land-contact check only; NOT a navigational chart; no depths",
                         "coastline_ways": len(coast), "faces": n_faces, "land_faces": n_land},
          "features": feats}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(fc, separators=(",", ":"))
    txt = txt.replace("e-0", "e-0")  # keep compact
    OUT.write_text(txt, encoding="utf-8")
    print(json.dumps({"out": str(OUT), "bytes": len(txt), "coastline_ways": len(coast), "faces": n_faces, "land_faces": n_land,
                      "places": len(places), "bridges": len(bridges), "seamarks": len(marks)}))


if __name__ == "__main__":
    sys.exit(main())
