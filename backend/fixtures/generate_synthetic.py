"""Generate SYNTHETIC fixtures (schematic channel, fake AIS, test scenario).

!! NOT OFFICIAL DATA, NOT REAL GEOGRAPHY. The channel is a schematic shape placed near the Bosphorus
coordinates only so the map frames correctly. MMSIs use the non-existent MID 999. !!

Deterministic: fixed seed. Run: python backend/fixtures/generate_synthetic.py
"""
from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shapely.geometry import LineString, Point, box, mapping

SEED = 20260
OUT = Path(__file__).parent / "synthetic"
BANNER = "SYNTHETIC FIXTURE - not official competition data, not real geography, not for navigation"

CENTER = [(28.995, 41.000), (29.005, 41.040), (29.040, 41.080), (29.060, 41.120), (29.075, 41.170), (29.110, 41.230)]
EPOCH = datetime(2026, 1, 1, 6, 0, tzinfo=timezone.utc)


def feat(geom, **props):
    return {"type": "Feature", "geometry": mapping(geom), "properties": {"synthetic": True, **props}}


def build_map() -> dict:
    cl = LineString(CENTER)
    extent = box(28.960, 40.985, 29.145, 41.245)
    channel = cl.buffer(0.0065, cap_style="flat").intersection(extent)
    channel = channel.union(Point(CENTER[0]).buffer(0.0065)).union(Point(CENTER[-1]).buffer(0.0065))
    deep = cl.buffer(0.0035, cap_style="flat")
    land = extent.difference(channel)
    feats = [
        feat(extent, layer="coverage", name="synthetic coverage"),
        feat(land, layer="land", name="synthetic banks"),
        feat(channel.difference(deep), layer="depth", depth_m=8.0, name="shallow margin"),
        feat(deep.intersection(channel), layer="depth", depth_m=40.0, name="deep channel"),
        feat(cl.offset_curve(-0.0018).buffer(0.0011, cap_style="flat"), layer="tss_lane", name="northbound", direction="N"),
        feat(cl.offset_curve(0.0018).buffer(0.0011, cap_style="flat"), layer="tss_lane", name="southbound", direction="S"),
        feat(cl.buffer(0.0004, cap_style="flat"), layer="tss_separation", name="separation zone"),
        feat(LineString([(28.985, 41.045), (29.030, 41.045)]).buffer(0.0006, cap_style="flat").intersection(channel),
             layer="bridge", name="Synthetic Bridge A", clearance_m=64.0),
        feat(Point(29.033, 41.079).buffer(0.0004), layer="obstacle", name="synthetic wreck"),
    ]
    return {"type": "FeatureCollection", "name": "synthetic_map", "synthetic": True, "description": BANNER, "features": feats}


def bearing(lat1, lon1, lat2, lon2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def move(lat, lon, cog, sog_kn, dt):
    d = sog_kn * 1852 / 3600 * dt
    return (lat + d * math.cos(math.radians(cog)) / 111_195.0,
            lon + d * math.sin(math.radians(cog)) / (111_195.0 * math.cos(math.radians(lat))))


# Scenario vessels (constant velocity on first straight leg)
LEG_COG = bearing(41.000, 28.995, 41.040, 29.005)
VESSELS = [
    dict(vessel_id="999000001", name="SYN TANKER ALPHA", is_own_ship=True, lat=41.0015, lon=28.9969, sog=8.0, cog=LEG_COG,
         dims=dict(length_m=183.0, beam_m=32.2, draught_m=11.5)),
    dict(vessel_id="999000002", name="SYN BULKER BRAVO", is_own_ship=False, lat=41.0370, lon=29.0020, sog=10.0,
         cog=(LEG_COG + 180) % 360, dims=dict(length_m=225.0, beam_m=32.0, draught_m=12.0)),
    dict(vessel_id="999000003", name="SYN FERRY CHARLIE", is_own_ship=False, lat=41.0180, lon=28.9935, sog=12.0, cog=95.0,
         dims=dict(length_m=60.0, beam_m=14.0, draught_m=3.5)),
]


def build_scenario() -> dict:
    return {
        "scenario_id": "syn_p1_head_on_crossing",
        "title": "SYNTHETIC P1 - head-on + crossing (constant velocity, no AI captain)",
        "origin": "synthetic", "epoch_utc": EPOCH.isoformat(), "duration_s": 900, "dt_s": 1.0, "seed": SEED,
        "description": BANNER,
        "vessels": [{"vessel_id": v["vessel_id"], "name": v["name"], "is_own_ship": v["is_own_ship"], "dims": v["dims"],
                     "initial": {"vessel_id": v["vessel_id"], "t": 0, "lat": v["lat"], "lon": v["lon"], "sog_kn": v["sog"],
                                 "cog_deg": round(v["cog"], 3), "heading_deg": round(v["cog"], 3), "name": v["name"]}}
                    for v in VESSELS],
    }


def build_ais(rng: random.Random) -> tuple[list[dict], list[str]]:
    """Array file (NOAA-like keys) and NDJSON file (nested position, epoch ms) of the same tracks + defects."""
    arr, nd = [], []
    for v in VESSELS:
        lat, lon = v["lat"], v["lon"]
        for k in range(0, 900, 10):
            ts = EPOCH + timedelta(seconds=k)
            sog = v["sog"] + rng.uniform(-0.2, 0.2)
            cog = (v["cog"] + rng.uniform(-1.0, 1.0)) % 360
            arr.append({"MMSI": int(v["vessel_id"]), "BaseDateTime": ts.strftime("%Y-%m-%dT%H:%M:%S"), "LAT": round(lat, 6),
                        "LON": round(lon, 6), "SOG": round(sog, 1), "COG": round(cog, 1), "Heading": round(cog),
                        "VesselName": v["name"], "Length": v["dims"]["length_m"], "Width": v["dims"]["beam_m"],
                        "Draft": v["dims"]["draught_m"], "VesselType": 80 if "TANKER" in v["name"] else 70})
            nd.append(json.dumps({"mmsi": v["vessel_id"], "msgtime": int(ts.timestamp() * 1000),
                                  "position": {"latitude": round(lat, 6), "longitude": round(lon, 6)},
                                  "speedOverGround": round(sog, 1), "courseOverGround": round(cog, 1), "trueHeading": 511}))
            lat, lon = move(lat, lon, v["cog"], v["sog"], 10)
    # deliberate defects for validation tests
    arr.append(dict(arr[0]))  # exact duplicate
    arr.append({**arr[1], "LAT": 91.0})  # AIS 'not available' latitude
    arr.append({**arr[2], "MMSI": 123})  # invalid MMSI (kept, flagged)
    arr.append({**arr[3], "BaseDateTime": None})  # missing timestamp
    arr.append({**arr[4], "BaseDateTime": (EPOCH + timedelta(seconds=45)).strftime("%Y-%m-%dT%H:%M:%S"),
                "SOG": 102.3, "Heading": 511})  # sentinels -> null (distinct timestamp, not a duplicate)
    return arr, nd


def main():
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "synthetic_map.geojson").write_text(json.dumps(build_map()), encoding="utf-8")
    (OUT / "synthetic_scenario_01.json").write_text(json.dumps(build_scenario(), indent=1), encoding="utf-8")
    arr, nd = build_ais(rng)
    (OUT / "synthetic_ais_array.json").write_text(json.dumps(arr), encoding="utf-8")
    (OUT / "synthetic_ais_stream.ndjson").write_text("\n".join(nd) + "\n", encoding="utf-8")
    (OUT / "README_SYNTHETIC.md").write_text(f"# {BANNER}\n\nGenerated by ../generate_synthetic.py (seed {SEED}).\n", encoding="utf-8")
    print(f"wrote fixtures to {OUT}")


if __name__ == "__main__":
    main()
