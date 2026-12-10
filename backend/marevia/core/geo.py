"""Geodesy helpers. Local tangent-plane (ENU) projection is accurate to well under 1 m
over the ~30 km Bosphorus extent, which is sufficient for CPA/TCPA and sim kinematics."""
from __future__ import annotations

import math

import numpy as np

EARTH_R = 6_371_008.8  # mean Earth radius, m


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


class LocalProjection:
    """Equirectangular projection about a reference point: (lat, lon) <-> (east m, north m)."""

    def __init__(self, lat0: float, lon0: float):
        self.lat0 = lat0
        self.lon0 = lon0
        self._kx = math.radians(1.0) * EARTH_R * math.cos(math.radians(lat0))
        self._ky = math.radians(1.0) * EARTH_R

    def to_xy(self, lat, lon):
        lat = np.asarray(lat, dtype=float)
        lon = np.asarray(lon, dtype=float)
        return (lon - self.lon0) * self._kx, (lat - self.lat0) * self._ky

    def to_latlon(self, x, y):
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        return self.lat0 + y / self._ky, self.lon0 + x / self._kx


def velocity_en(sog_kn: float, cog_deg: float) -> tuple[float, float]:
    """Velocity vector (east, north) in m/s from SOG [kn] and COG [deg true]."""
    v = sog_kn * 1852.0 / 3600.0
    c = math.radians(cog_deg)
    return v * math.sin(c), v * math.cos(c)
