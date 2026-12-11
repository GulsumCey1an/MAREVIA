"""Visual geographic basemap (OpenStreetMap coastline, labels, bridges, seamarks) — NOT a navigational chart.

Use:
- display (frontend draws land / labels from /api/basemap; works offline: the asset is bundled in the repo);
- land-contact check: a predicted position on OSM land is a hazard (land is never navigable).
  Water is NOT thereby safe: depth, shoals, piers and obstructions are UNKNOWN without the official chart.
Alignment is validated against official AIS (`validate_against_ais`): share of moving-vessel fixes on land.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import box, shape

ASSET = Path(__file__).resolve().parent / "assets" / "bosphorus_basemap.geojson"
SOURCE_LABEL = "osm_coastline (visual grade, ODbL; not an official chart, no depths)"


@dataclass
class Basemap:
    fc: dict
    land: object  # shapely (multi)polygon, lon/lat
    coverage: object  # bbox polygon of the extract
    meta: dict

    def on_land(self, lat, lon) -> np.ndarray:
        lat, lon = np.atleast_1d(lat), np.atleast_1d(lon)
        return shapely.contains_xy(self.land, lon, lat)

    def covered(self, lat, lon) -> np.ndarray:
        lat, lon = np.atleast_1d(lat), np.atleast_1d(lon)
        return shapely.contains_xy(self.coverage, lon, lat)

    def distance_to_land_m(self, lat: float, lon: float) -> float:
        from shapely.geometry import Point
        k = np.cos(np.radians(lat))
        d_deg = self.land.boundary.distance(Point(lon, lat))  # approx (anisotropic), only for display
        return float(d_deg * 111_320 * (0.5 + 0.5 * k))


@lru_cache(maxsize=2)
def load_basemap(path: str | None = None) -> Basemap | None:
    p = Path(path) if path else ASSET
    if not p.exists():
        return None
    fc = json.loads(p.read_text(encoding="utf-8"))
    land = [shape(f["geometry"]) for f in fc["features"] if f["properties"].get("layer") == "land"]
    if not land:
        return None
    from shapely.ops import unary_union
    lu = unary_union(land)
    shapely.prepare(lu)
    cov = box(*fc["bbox"])
    shapely.prepare(cov)
    return Basemap(fc=fc, land=lu, coverage=cov, meta=fc.get("properties", {}))


def validate_against_ais(bm: Basemap, positions, min_sog_kn: float = 3.0) -> dict:
    """positions: DataFrame with lat, lon, sog. Moving vessels (sog >= min_sog) must be on water: the on-land share
    measures coastline alignment/projection errors (plus AIS position noise)."""
    df = positions[(positions["sog"] >= min_sog_kn)]
    on = bm.on_land(df["lat"].to_numpy(), df["lon"].to_numpy())
    return {"n_moving_fixes": int(len(df)), "on_land": int(on.sum()),
            "on_land_pct": round(100.0 * float(on.mean()), 4) if len(df) else None, "min_sog_kn": min_sog_kn}


OBSTACLE_KINDS = ("buoy_lateral", "buoy_cardinal", "beacon_lateral", "beacon_cardinal")
OBSTACLE_RADIUS_M = 25.0  # assumed keep-clear radius around a buoy/beacon position


def fixed_obstacles(bm: Basemap) -> list:
    """Buoys/beacons from OSM seamarks that lie on water, buffered by OBSTACLE_RADIUS_M (visual grade)."""
    from shapely.geometry import Point
    out = []
    for f in bm.fc["features"]:
        pr = f["properties"]
        if pr.get("layer") == "seamark" and pr.get("kind") in OBSTACLE_KINDS:
            lon, lat = f["geometry"]["coordinates"]
            if bool(bm.on_land(lat, lon)[0]):
                continue
            from shapely.affinity import scale
            k = np.cos(np.radians(lat))
            c = Point(lon, lat)
            out.append(scale(c.buffer(OBSTACLE_RADIUS_M / 111_320, quad_segs=4), xfact=1.0 / k, yfact=1.0, origin=c))
    return out
