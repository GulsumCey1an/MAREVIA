"""Official ENC map geometry helpers for features and the safety shield.

- The authoritative grounding metric is the official `HaritaKontrol` (segment intersection with LNDARE or
  DEPARE with DRVAL2 <= 10 m). It is used unchanged in safety.py / runner.py.
- For fast model *features* the same forbidden area (official land + official shallow polygons) plus everything
  outside the official coverage (unknown = not safe) is rasterised on a 20 m UTM-35N grid; a Euclidean distance
  transform gives clearance values. Raster features are approximations and are never used as the grounding metric.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt

from ..config import Settings
from .package import OfficialPackage, get_package, sha256_file

CELL_M = 20.0
RASTER_VERSION = "r1"
_INV = Transformer.from_crs("EPSG:32635", "EPSG:4326", always_xy=True)


def wrap180(a):
    return (np.asarray(a, float) + 180.0) % 360.0 - 180.0


@dataclass
class ForbiddenRaster:
    x0: float
    y0: float
    nx: int
    ny: int
    cell: float
    clear: np.ndarray  # metres to nearest forbidden/unknown cell (0 inside)

    def clearance(self, x, y):
        i = np.clip(((np.asarray(y) - self.y0) / self.cell).astype(int), 0, self.ny - 1)
        j = np.clip(((np.asarray(x) - self.x0) / self.cell).astype(int), 0, self.nx - 1)
        inside = (np.asarray(x) >= self.x0) & (np.asarray(x) < self.x0 + self.nx * self.cell) & \
                 (np.asarray(y) >= self.y0) & (np.asarray(y) < self.y0 + self.ny * self.cell)
        return np.where(inside, self.clear[i, j], 0.0)

    def ray_free(self, x, y, bearing_deg, max_m=2000.0, step=None):
        """Free distance (m) along a bearing (deg true) before reaching forbidden/unknown water. Vectorised."""
        step = step or self.cell
        x = np.asarray(x, float)[..., None]; y = np.asarray(y, float)[..., None]
        b = np.radians(np.asarray(bearing_deg, float))[..., None]
        d = np.arange(step, max_m + step, step)
        px, py = x + np.sin(b) * d, y + np.cos(b) * d
        hit = self.clearance(px, py) <= 0.0
        first = np.where(hit.any(-1), hit.argmax(-1), len(d))
        return np.where(first < len(d), d[np.minimum(first, len(d) - 1)] - step, max_m)


def _build_raster(pkg: OfficialPackage) -> ForbiddenRaster:
    hk = pkg.hk
    forb = shapely.union(hk.kara, hk.sig_su)
    minx, miny, maxx, maxy = hk.kapsam.bounds
    xs, ys = pkg.xy(np.array([miny, maxy, miny, maxy]), np.array([minx, minx, maxx, maxx]))
    x0, x1 = float(np.min(xs)) - 200, float(np.max(xs)) + 200
    y0, y1 = float(np.min(ys)) - 200, float(np.max(ys)) + 200
    nx, ny = int((x1 - x0) / CELL_M) + 1, int((y1 - y0) / CELL_M) + 1
    gx = x0 + (np.arange(nx) + 0.5) * CELL_M
    gy = y0 + (np.arange(ny) + 0.5) * CELL_M
    X, Y = np.meshgrid(gx, gy)
    lon, lat = _INV.transform(X.ravel(), Y.ravel())
    shapely.prepare(forb)
    bad = shapely.contains_xy(forb, lon, lat) | ~shapely.contains_xy(hk.kapsam, lon, lat)
    bad = bad.reshape(ny, nx)
    clear = distance_transform_edt(~bad) * CELL_M
    return ForbiddenRaster(x0, y0, nx, ny, CELL_M, clear.astype(np.float32))


@lru_cache(maxsize=2)
def forbidden_raster(pkg_dir: str | None = None) -> ForbiddenRaster:
    pkg = get_package(Path(pkg_dir) if pkg_dir else None)
    fp = sha256_file(pkg.veri / "statik_harita.geojson")[:12] + sha256_file(pkg.veri / "harita_kapsami.geojson")[:8]
    cache = Settings().derived_dir / "official_ml" / f"forbidden_{RASTER_VERSION}_{fp}.npz"
    if cache.exists():
        z = np.load(cache)
        return ForbiddenRaster(float(z["x0"]), float(z["y0"]), int(z["nx"]), int(z["ny"]), float(z["cell"]), z["clear"])
    r = _build_raster(pkg)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, x0=r.x0, y0=r.y0, nx=r.nx, ny=r.ny, cell=r.cell, clear=r.clear)
    return r


class Axis:
    """Reference-axis lookups on top of the official Eksen (s, e, direction)."""

    def __init__(self, pkg: OfficialPackage):
        self.e = pkg.eksen
        self.length = float(self.e.uzunluk)

    def s_e(self, lat, lon, batch: int = 2000):
        lat = np.atleast_1d(np.asarray(lat, float)); lon = np.atleast_1d(np.asarray(lon, float))
        S, E, H = np.empty(len(lat)), np.empty(len(lat)), np.empty(len(lat))
        for i in range(0, len(lat), batch):  # README: give s_e a few thousand rows at a time
            S[i:i + batch], E[i:i + batch], H[i:i + batch] = self.e.s_e(lat[i:i + batch], lon[i:i + batch])
        return S, E, H

    def dir_at(self, s):
        i = np.clip(np.searchsorted(self.e.s0, np.asarray(s, float), side="right") - 1, 0, len(self.e.yon) - 1)
        return self.e.yon[i]


class AxisXY:
    """The official axis as a UTM polyline, for vectorised projection (x, y) -> (s, e) and back.
    Used only to predict lane-following targets along the strait (safety shield); s/e here are planar UTM
    distances, consistent between project() and point(). Official metrics still use Eksen.s_e."""

    def __init__(self, pkg: OfficialPackage):
        e = pkg.eksen
        x, y = pkg.xy(np.asarray(e.lat, float), np.asarray(e.lon, float))
        self.x, self.y = np.asarray(x, float), np.asarray(y, float)
        dx, dy = np.diff(self.x), np.diff(self.y)
        self.L = np.hypot(dx, dy)
        self.ux, self.uy = dx / self.L, dy / self.L
        self.s0 = np.concatenate([[0.0], np.cumsum(self.L)])[:-1]
        self.length = float(self.s0[-1] + self.L[-1])

    def project(self, px, py):
        """Nearest-segment projection. Returns s, e (positive to the right of the axis direction), segment index."""
        px = np.atleast_1d(np.asarray(px, float))[:, None]; py = np.atleast_1d(np.asarray(py, float))[:, None]
        rx, ry = px - self.x[None, :-1], py - self.y[None, :-1]
        f = np.clip(rx * self.ux + ry * self.uy, 0.0, self.L)
        cx, cy = rx - f * self.ux, ry - f * self.uy
        i = np.argmin(cx * cx + cy * cy, axis=1)
        k = np.arange(len(i))
        e = rx[k, i] * self.uy[i] - ry[k, i] * self.ux[i]   # cross product: right of direction = positive
        return self.s0[i] + f[k, i], e, i

    def point(self, s, e):
        s = np.clip(np.asarray(s, float), 0.0, self.length)
        i = np.clip(np.searchsorted(self.s0, s, side="right") - 1, 0, len(self.L) - 1)
        f = s - self.s0[i]
        return self.x[i] + f * self.ux[i] + e * self.uy[i], self.y[i] + f * self.uy[i] - e * self.ux[i]

    def heading(self, i):
        return np.degrees(np.arctan2(self.ux[i], self.uy[i])) % 360.0


def official_layers(pkg: OfficialPackage) -> dict:
    """Official ENC map as GeoJSON for display (properties preserved, plus a display class)."""
    gj = pkg.map_geojson()
    feats = []
    for f in gj["features"]:
        p = dict(f["properties"])
        n = p.get("nesne")
        if n == "DEPARE":
            d2 = p.get("DRVAL2")
            p["cls"] = "shallow" if d2 is not None and float(d2) <= 10.0 else "depth"
        else:
            p["cls"] = {"LNDARE": "land", "BRIDGE": "bridge"}.get(n, "tss")
        feats.append({"type": "Feature", "geometry": f["geometry"], "properties": p})
    return {"type": "FeatureCollection", "features": feats, "source": gj.get("kaynak"), "olcek": gj.get("olcek"),
            "coverage": pkg.coverage_geojson()}


def load_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))
