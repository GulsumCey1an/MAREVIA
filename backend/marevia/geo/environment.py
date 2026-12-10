"""Adapters for data the organizers have NOT yet provided (official static map, bathymetry, weather, current).

Contract: every provider answers with a value AND a status. Status "unknown" is the default and must
propagate to the UI/decisions as UNKNOWN — never as safe/calm. New official formats are integrated by adding
an adapter class + registering a sniffing rule in `detect_map_adapter`; consumers do not change.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import numpy as np

Status = Literal["known", "unknown"]


@dataclass
class Sample:
    value: float | tuple[float, float] | None
    status: Status
    source: str


class BathymetryProvider(Protocol):
    def depth_at(self, lat: float, lon: float) -> Sample: ...


class CurrentProvider(Protocol):
    def current_at(self, lat: float, lon: float, t_unix: float) -> Sample: ...  # (east, north) m/s


class WeatherProvider(Protocol):
    def wind_at(self, lat: float, lon: float, t_unix: float) -> Sample: ...  # (speed m/s, from-direction deg)


class UnknownEnvironment:
    """Default when no official data exists: everything UNKNOWN."""

    def depth_at(self, lat, lon) -> Sample:
        return Sample(None, "unknown", "none")

    def current_at(self, lat, lon, t_unix) -> Sample:
        return Sample(None, "unknown", "none")

    def wind_at(self, lat, lon, t_unix) -> Sample:
        return Sample(None, "unknown", "none")


class GridBathymetry:
    """Regular lat/lon grid adapter. JSON: {"lat0","lon0","dlat","dlon","nrows","ncols","depth":[row-major], "nodata"}
    (lat0/lon0 = south-west cell centre). Cells with nodata or outside the grid are UNKNOWN."""

    def __init__(self, lat0, lon0, dlat, dlon, depth: np.ndarray, nodata=None, source="grid"):
        self.lat0, self.lon0, self.dlat, self.dlon = lat0, lon0, dlat, dlon
        self.depth = np.asarray(depth, float)
        self.nodata = nodata
        self.source = source

    @classmethod
    def from_json(cls, path: Path) -> "GridBathymetry":
        o = json.loads(Path(path).read_text(encoding="utf-8"))
        d = np.asarray(o["depth"], float).reshape(o["nrows"], o["ncols"])
        return cls(o["lat0"], o["lon0"], o["dlat"], o["dlon"], d, o.get("nodata"), source=Path(path).name)

    def depth_at(self, lat: float, lon: float) -> Sample:
        i = int(round((lat - self.lat0) / self.dlat))
        j = int(round((lon - self.lon0) / self.dlon))
        if not (0 <= i < self.depth.shape[0] and 0 <= j < self.depth.shape[1]):
            return Sample(None, "unknown", self.source)
        v = self.depth[i, j]
        if np.isnan(v) or (self.nodata is not None and v == self.nodata):
            return Sample(None, "unknown", self.source)
        return Sample(float(v), "known", self.source)


def detect_map_adapter(path: Path) -> str:
    """Sniff a file and name the adapter able to read it, or 'needs_adapter' (never guessed silently)."""
    name = path.name.lower()
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:4096]
    except OSError:
        return "needs_adapter"
    if name.endswith(".geojson") or '"FeatureCollection"' in head:
        return "geojson_layers"
    if '"nrows"' in head and '"depth"' in head:
        return "grid_bathymetry"
    return "needs_adapter"
