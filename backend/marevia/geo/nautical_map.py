"""Static nautical map: land, depth, traffic separation (TSS), bridges, obstacles, coverage.

Safety rule: a point is only 'known' if it lies inside explicit coverage (or, without explicit coverage,
inside a depth area or land polygon). Anything else is UNKNOWN and must never be treated as safe water.

Input adapter: GeoJSON FeatureCollection(s). Layer of each feature comes from (first match):
properties.layer / properties.type / properties.kind / file name. The official map format is not yet
known; add an adapter producing `MapFeature`s for it without touching the query logic.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

Layer = Literal["land", "depth", "tss_lane", "tss_separation", "bridge", "obstacle", "coverage", "other"]

LAYER_ALIASES: dict[str, Layer] = {
    "land": "land", "coast": "land", "coastline": "land", "kara": "land", "kiyi": "land",
    "depth": "depth", "depare": "depth", "depth_area": "depth", "bathymetry": "depth", "derinlik": "depth",
    "tss": "tss_lane", "tss_lane": "tss_lane", "traffic_lane": "tss_lane", "lane": "tss_lane", "trafik": "tss_lane",
    "tss_separation": "tss_separation", "separation_zone": "tss_separation", "separation": "tss_separation",
    "bridge": "bridge", "kopru": "bridge", "köprü": "bridge",
    "obstacle": "obstacle", "wreck": "obstacle", "engel": "obstacle", "pier": "obstacle",
    "coverage": "coverage", "extent": "coverage",
}
DEPTH_KEYS = ("depth_m", "depth", "drval1", "min_depth", "derinlik")


@dataclass
class MapFeature:
    layer: Layer
    geom: BaseGeometry
    props: dict[str, Any] = field(default_factory=dict)

    @property
    def depth_m(self) -> float | None:
        for k in DEPTH_KEYS:
            v = self.props.get(k)
            if isinstance(v, (int, float)):
                return float(v)
        return None


class PointStatus(BaseModel):
    coverage: Literal["known", "unknown"]
    on_land: bool | None  # None => unknown
    depth_m: float | None  # minimum charted depth at point, None => unknown
    in_tss: str | None
    in_separation_zone: bool | None
    near_obstacles: list[str]
    under_bridge: str | None
    bridge_clearance_m: float | None


def _layer_of(props: dict, fallback: str) -> Layer:
    for k in ("layer", "type", "kind", "class", "category"):
        v = props.get(k)
        if isinstance(v, str) and v.lower() in LAYER_ALIASES:
            return LAYER_ALIASES[v.lower()]
    stem = fallback.lower()
    for alias, layer in LAYER_ALIASES.items():
        if alias in stem:
            return layer
    return "other"


def features_from_geojson(obj: dict, source_name: str = "") -> list[MapFeature]:
    feats = obj.get("features", []) if obj.get("type") == "FeatureCollection" else [obj]
    out = []
    for f in feats:
        g = f.get("geometry")
        if not g:
            continue
        props = f.get("properties") or {}
        out.append(MapFeature(_layer_of(props, source_name), shape(g), props))
    return out


class NauticalMap:
    def __init__(self, features: list[MapFeature], synthetic: bool, name: str):
        self.features = features
        self.synthetic = synthetic
        self.name = name
        self.by_layer: dict[str, list[MapFeature]] = {}
        for f in features:
            self.by_layer.setdefault(f.layer, []).append(f)
        self._trees = {k: STRtree([f.geom for f in v]) for k, v in self.by_layer.items()}
        cov = [f.geom for f in self.by_layer.get("coverage", [])]
        if not cov:
            cov = [f.geom for f in self.by_layer.get("depth", []) + self.by_layer.get("land", [])]
        self.coverage = unary_union(cov) if cov else None

    @classmethod
    def from_files(cls, paths: list[Path], synthetic: bool, name: str) -> "NauticalMap":
        feats: list[MapFeature] = []
        for p in paths:
            feats += features_from_geojson(json.loads(p.read_text(encoding="utf-8")), p.stem)
        return cls(feats, synthetic, name)

    def _hits(self, layer: str, geom: BaseGeometry, predicate: str = "intersects") -> list[MapFeature]:
        tree = self._trees.get(layer)
        if tree is None:
            return []
        return [self.by_layer[layer][i] for i in tree.query(geom, predicate=predicate)]

    def point_status(self, lat: float, lon: float, obstacle_radius_deg: float = 0.0005) -> PointStatus:
        p = Point(lon, lat)
        known = self.coverage is not None and self.coverage.covers(p)
        if not known:
            return PointStatus(coverage="unknown", on_land=None, depth_m=None, in_tss=None, in_separation_zone=None,
                               near_obstacles=[], under_bridge=None, bridge_clearance_m=None)
        on_land = bool(self._hits("land", p))
        depths = [f.depth_m for f in self._hits("depth", p) if f.depth_m is not None]
        lanes = self._hits("tss_lane", p)
        bridges = self._hits("bridge", p)
        obst = self._hits("obstacle", p.buffer(obstacle_radius_deg))
        clr = next((float(b.props[k]) for b in bridges for k in ("clearance_m", "air_draft_m", "height_m")
                    if isinstance(b.props.get(k), (int, float))), None)
        return PointStatus(
            coverage="known", on_land=on_land, depth_m=None if on_land else (min(depths) if depths else None),
            in_tss=str(lanes[0].props.get("name") or lanes[0].props.get("id") or "lane") if lanes else None,
            in_separation_zone=bool(self._hits("tss_separation", p)),
            near_obstacles=[str(o.props.get("name") or o.props.get("id") or "obstacle") for o in obst],
            under_bridge=str(bridges[0].props.get("name") or "bridge") if bridges else None,
            bridge_clearance_m=clr,
        )

    def layers_geojson(self) -> dict[str, dict]:
        from shapely.geometry import mapping

        return {
            layer: {"type": "FeatureCollection", "features": [
                {"type": "Feature", "geometry": mapping(f.geom),
                 "properties": {k: v for k, v in f.props.items() if isinstance(v, (str, int, float, bool))}}
                for f in feats]}
            for layer, feats in self.by_layer.items()
        }

    def bounds(self) -> list[float] | None:
        if self.coverage is None:
            return None
        return list(self.coverage.bounds)
