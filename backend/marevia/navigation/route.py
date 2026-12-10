"""Planned route as a polyline in local ENU metres with optional reference speed per vertex.
Vectorized pure-pursuit guidance and cross-track error."""
from __future__ import annotations

import numpy as np


class Route:
    def __init__(self, xy: np.ndarray, speed_kn: np.ndarray | None = None):
        xy = np.asarray(xy, dtype=float)
        # drop consecutive duplicate vertices
        keep = np.r_[True, np.hypot(*np.diff(xy, axis=0).T) > 1.0]
        self.xy = xy[keep]
        if len(self.xy) < 2:
            raise ValueError("route needs >= 2 distinct points")
        self.speed_kn = None if speed_kn is None else np.asarray(speed_kn, dtype=float)[keep]
        seg = np.diff(self.xy, axis=0)
        self.seg = seg
        self.seg_len = np.hypot(seg[:, 0], seg[:, 1])
        self.s_vert = np.r_[0.0, np.cumsum(self.seg_len)]
        self.length = float(self.s_vert[-1])

    def project(self, x, y):
        """Vectorized: nearest point on route. Returns (s_along, xte signed (+ = starboard of route), seg index)."""
        x = np.atleast_1d(np.asarray(x, dtype=float))
        y = np.atleast_1d(np.asarray(y, dtype=float))
        P = np.stack([x, y], axis=-1)[:, None, :]  # (N,1,2)
        A = self.xy[:-1][None]  # (1,S,2)
        d = self.seg[None]
        L2 = np.maximum(self.seg_len ** 2, 1e-9)[None]
        t = np.clip(((P - A) * d).sum(-1) / L2, 0, 1)  # (N,S)
        C = A + t[..., None] * d
        dist = np.hypot(*(P - C).transpose(2, 0, 1))
        i = dist.argmin(axis=1)
        n = np.arange(len(x))
        s = self.s_vert[i] + t[n, i] * self.seg_len[i]
        cross = d[0, i, 0] * (y - A[0, i, 1]) - d[0, i, 1] * (x - A[0, i, 0])  # >0 => left (port) of route
        xte = -np.sign(cross) * dist[n, i]
        return s, xte, i

    def point_at(self, s):
        s = np.clip(np.asarray(s, dtype=float), 0, self.length)
        i = np.clip(np.searchsorted(self.s_vert, s, side="right") - 1, 0, len(self.seg) - 1)
        f = (s - self.s_vert[i]) / np.maximum(self.seg_len[i], 1e-9)
        return self.xy[i, 0] + f * self.seg[i, 0], self.xy[i, 1] + f * self.seg[i, 1]

    def course_at(self, s):
        i = np.clip(np.searchsorted(self.s_vert, np.asarray(s, dtype=float), side="right") - 1, 0, len(self.seg) - 1)
        return (np.degrees(np.arctan2(self.seg[i, 0], self.seg[i, 1])) + 360) % 360

    def speed_at(self, s, default_kn: float) -> np.ndarray:
        s = np.asarray(s, dtype=float)
        if self.speed_kn is None:
            return np.full(np.shape(s), default_kn)
        v = np.interp(s, self.s_vert, self.speed_kn)
        return np.where(np.isnan(v), default_kn, v)

    def pursuit(self, x, y, lookahead_m: float):
        """Desired course (deg) toward the point `lookahead_m` ahead along the route; also returns s and xte."""
        s, xte, _ = self.project(x, y)
        tx, ty = self.point_at(s + lookahead_m)
        crs = (np.degrees(np.arctan2(tx - np.atleast_1d(x), ty - np.atleast_1d(y))) + 360) % 360
        return crs, s, xte
