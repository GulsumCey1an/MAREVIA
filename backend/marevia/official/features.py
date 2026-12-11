"""Causal decision features — ONE implementation shared by training (dataset.py) and runtime (runner.py/safety.py).

Inputs at decision time t (all available at t):
  own: position, previous applied action (course/speed over the last step), the action change before that,
       dimensions/draft
  axis/map: along-axis s, lateral e, axis direction, upcoming axis curvature, clearance to the official forbidden
            area (land + DRVAL2<=10 m shallows + outside coverage) along rays
  traffic: latest observation per vessel with ts <= t and age <= MAX_AGE (extrapolated to t with its own
           reported SOG/COG — uses only that past record), within 2 nm
No future own positions, no future traffic records and never `gercek_iz`.
"""
from __future__ import annotations

import numpy as np

from .geo import wrap180

KNOT = 1852.0 / 3600.0
R_FAR = 3704.0      # 2 nm feature radius
R_NEAR = 1852.0     # 1 nm
TCPA_H = 600.0      # s
MAX_AGE_S = 180.0   # traffic observation age used for TRAINING features (matches open scenarios' kayit_yasi_max_sn)
CURV_D = (250.0, 500.0, 1000.0, 2000.0)
RAY_REL = (-60.0, -30.0, -15.0, 0.0, 15.0, 30.0, 60.0)
RAY_MAX = 2000.0

OWN_FEATURES = ["s_km", "e_m", "cog_rel_axis", "sog_prev", "dcog_prev", "dsog_prev", "len_m", "beam_m", "draft_m",
                "sog_entry", "sog_hist",
                *[f"curv_{int(d)}" for d in CURV_D], "clear_here",
                *[f"ray_{int(a) if a >= 0 else 'm' + str(int(-a))}" for a in RAY_REL], "ray_axis_port", "ray_axis_stbd"]
TRAFFIC_FEATURES = ["n_2nm", "n_1nm", "r_min", "r_min_sin", "r_min_cos", "cpa_min", "tcpa_cpa", "cpa_sin", "cpa_cos",
                    "cpa_tgt_len", "cpa_tgt_sog", "ahead_r", "ahead_closing", "n_opposite_1nm", "n_crossing_1nm"]
FEATURES = OWN_FEATURES + TRAFFIC_FEATURES


def own_features(x, y, s, e, axis_dir_here, prev_cog, prev_sog, dcog_prev, dsog_prev, L, B, T, axis, raster,
                 sog_entry=np.nan, sog_hist=np.nan):
    """All args arrays of shape (N,) (dims may be scalars). Returns (N, len(OWN_FEATURES)).
    sog_entry = reported SOG at scenario start (baslangic.sog); sog_hist = mean reported SOG over the pre-start
    history (gecmis, ~300 s). Both are known at t=0 and anchor the ship's cruise speed."""
    n = len(np.atleast_1d(x))
    b = lambda v: np.broadcast_to(np.asarray(v, float), (n,))  # noqa: E731
    x, y, s, e, ah = b(x), b(y), b(s), b(e), b(axis_dir_here)
    pc, ps = b(prev_cog), b(prev_sog)
    d0 = axis.dir_at(s)
    cols = [s / 1000.0, e, wrap180(pc - ah), ps, b(dcog_prev), b(dsog_prev), b(L), b(B), b(T), b(sog_entry), b(sog_hist)]
    cols += [wrap180(axis.dir_at(s + d) - d0) for d in CURV_D]
    cols.append(raster.clearance(x, y))
    for a in RAY_REL:
        cols.append(raster.ray_free(x, y, pc + a, RAY_MAX))
    cols.append(raster.ray_free(x, y, ah - 90.0, RAY_MAX))
    cols.append(raster.ray_free(x, y, ah + 90.0, RAY_MAX))
    return np.column_stack(cols)


def extrapolate_targets(tx, ty, tsog, tcog, age_s):
    """Dead-reckon each target from its own last (past) record to the decision time."""
    v = np.nan_to_num(tsog, nan=0.0) * KNOT
    c = np.radians(np.nan_to_num(tcog, nan=0.0))
    return tx + v * np.sin(c) * age_s, ty + v * np.cos(c) * age_s


def traffic_features(ox, oy, ocog, osog, tx, ty, tcog, tsog, tlen):
    """Own rows (N,) vs targets (M,) already at decision time. Returns (N, len(TRAFFIC_FEATURES))."""
    ox, oy, ocog, osog = (np.atleast_1d(np.asarray(a, float)) for a in (ox, oy, ocog, osog))
    N, M = len(ox), len(np.atleast_1d(tx))
    out = np.zeros((N, len(TRAFFIC_FEATURES)))
    out[:, 2] = R_FAR; out[:, 5] = R_FAR; out[:, 6] = TCPA_H; out[:, 11] = R_FAR
    out[:, 9] = np.nan; out[:, 10] = np.nan
    if M == 0:
        return out
    rx = np.asarray(tx, float)[None, :] - ox[:, None]
    ry = np.asarray(ty, float)[None, :] - oy[:, None]
    rng = np.hypot(rx, ry)
    near = rng < R_FAR
    ovx = (osog * KNOT * np.sin(np.radians(ocog)))[:, None]
    ovy = (osog * KNOT * np.cos(np.radians(ocog)))[:, None]
    tv = np.nan_to_num(np.asarray(tsog, float), nan=0.0) * KNOT
    tc = np.radians(np.nan_to_num(np.asarray(tcog, float), nan=0.0))
    tvx, tvy = (tv * np.sin(tc))[None, :], (tv * np.cos(tc))[None, :]
    wx, wy = tvx - ovx, tvy - ovy
    w2 = np.maximum(wx * wx + wy * wy, 1e-9)
    tcpa = -(rx * wx + ry * wy) / w2
    cpa = np.hypot(rx + wx * np.clip(tcpa, 0, None), ry + wy * np.clip(tcpa, 0, None))
    brg = np.degrees(np.arctan2(rx, ry))
    rel = np.radians(wrap180(brg - ocog[:, None]))
    out[:, 0] = near.sum(1)
    out[:, 1] = (rng < R_NEAR).sum(1)
    rr = np.where(near, rng, np.inf)
    k = rr.argmin(1); ii = np.arange(N)
    has = np.isfinite(rr[ii, k])
    out[:, 2] = np.where(has, rr[ii, k], R_FAR)
    out[:, 3] = np.where(has, np.sin(rel[ii, k]), 0.0)
    out[:, 4] = np.where(has, np.cos(rel[ii, k]), 0.0)
    cand = near & (tcpa >= 0) & (tcpa <= TCPA_H)
    cc = np.where(cand, cpa, np.inf)
    j = cc.argmin(1); hc = np.isfinite(cc[ii, j])
    out[:, 5] = np.where(hc, cc[ii, j], R_FAR)
    out[:, 6] = np.where(hc, tcpa[ii, j], TCPA_H)
    out[:, 7] = np.where(hc, np.sin(rel[ii, j]), 0.0)
    out[:, 8] = np.where(hc, np.cos(rel[ii, j]), 0.0)
    tl = np.asarray(tlen, float)
    out[:, 9] = np.where(hc, tl[j], np.nan)
    out[:, 10] = np.where(hc, tv[j] / KNOT, np.nan)
    ahead = near & (np.abs(np.degrees(rel)) <= 15.0)
    ar = np.where(ahead, rng, np.inf)
    a = ar.argmin(1); ha = np.isfinite(ar[ii, a])
    out[:, 11] = np.where(ha, ar[ii, a], R_FAR)
    along_t = (tvx * np.sin(np.radians(ocog))[:, None] + tvy * np.cos(np.radians(ocog))[:, None])
    out[:, 12] = np.where(ha, (osog * KNOT - along_t[ii, a]) / KNOT, 0.0)
    dcrs = np.abs(wrap180(np.degrees(tc)[None, :] - ocog[:, None]))
    moving = (tv > 0.5 * KNOT)[None, :]
    n1 = rng < R_NEAR
    out[:, 13] = (n1 & moving & (dcrs > 150)).sum(1)
    out[:, 14] = (n1 & moving & (dcrs > 30) & (dcrs <= 150)).sum(1)
    return out
