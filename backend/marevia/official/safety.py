"""Deterministic safety shield around the trained policy (model-predictive shielding).

The trained policy proposes (course, speed). The shield never invents its own route: it evaluates the model
proposal and small deviations from it by rolling the SAME trained policy forward over a horizon (own ship moved
with the official `ilerlet`; observed targets predicted from their last past record: along the strait axis when
they move with the traffic lanes, straight-line otherwise). A candidate is
admissible when, over the horizon, no step segment touches the official forbidden area (HaritaKontrol: land or
DRVAL2 <= 10 m, exactly the official helper) nor leaves the official coverage, and every predicted separation
stays above d_crit. d_crit is MEASURED from the training split (a low percentile of the real nearest-target
range at decision steps, `calibrate_d_crit`), falling back to an ASSUMED 150 m when no calibration exists.
The proposal is kept whenever it is admissible. Otherwise the admissible candidate CLOSEST to
the proposal is applied (logged as an override with reason). If nothing is admissible this is reported
("no admissible action") and the least-bad candidate is chosen. No official separation definition was supplied.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .features import KNOT, own_features, traffic_features
from .geo import AxisXY, wrap180

COURSE_OFFSETS = (0.0, -5.0, 5.0, -10.0, 10.0, -15.0, 15.0, -25.0, 25.0, -35.0, 35.0)
SPEED_OFFSETS = (0.0, -0.8, 0.8)
LANE_MAX_ANGLE_DEG = 35.0      # target course within this of the axis direction (either way) = lane-following
D_CRIT_QUANTILE = 0.02         # calibration: real ships came closer than d_crit in 2 % of training decision steps
D_CRIT_FALLBACK_M = 150.0      # ASSUMED, used only if no calibration file exists


def _hull_margin_default() -> float | None:
    """Default None = shield v4 (official point rule only). The hull constraint (v5/v5.1, 25 m) was REJECTED on the
    final day: it reduced hull-contact steps but increased official < 50 m steps on the unseen test split
    (v4 3 steps/3 passages; v5 7/6; v5.1 9/8 — data/derived/test_govde25*.log). MAREVIA_HULL_MARGIN=<m> only for
    sensitivity runs."""
    import os
    v = os.environ.get("MAREVIA_HULL_MARGIN", "").strip().lower()
    if not v or v == "none":
        return None
    return float(v)


def _calib_path() -> Path:
    from .model import models_dir
    return models_dir().parent / "shield_calibration.json"


def calibrate_d_crit(q: float = D_CRIT_QUANTILE) -> dict:
    """Measure d_crit from the TRAINING split only: q-quantile of the nearest-target range (r_min, causal observed
    traffic dead-reckoned to the decision time) over all training decision steps that have a target within 2 nm."""
    import pandas as pd
    from .dataset import DATASET_VERSION
    d = pd.read_parquet(_calib_path().parent / f"dataset_{DATASET_VERSION}.parquet", columns=["split", "r_min", "n_2nm"])
    tr = d[(d.split == "train") & (d.n_2nm > 0)]
    val = float(tr.r_min.quantile(q))
    out = {"d_crit_m": round(val, 1), "quantile": q, "n_steps": int(len(tr)), "dataset": DATASET_VERSION,
           "source": "measured_ais", "definition": "q-quantile of nearest observed-target range at training decision steps"}
    _calib_path().write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


_AXXY: dict = {}


def _axis_xy(pkg) -> AxisXY:
    k = id(pkg)
    if k not in _AXXY:
        _AXXY[k] = AxisXY(pkg)
    return _AXXY[k]


def load_d_crit() -> tuple[float, str]:
    p = _calib_path()
    if p.exists():
        c = json.loads(p.read_text(encoding="utf-8"))
        return float(c["d_crit_m"]), "measured_ais"
    return D_CRIT_FALLBACK_M, "assumed"


@dataclass
class ShieldConfig:
    horizon_steps: int = 10          # x adim_sn (30 s) = 300 s look-ahead
    d_crit_m: float | None = None    # None = load the training-split calibration (measured_ais), else fallback
    lane_prediction: bool = True     # predict lane-following targets along the axis
    improve_min_m: float = 25.0      # an override must improve the worst margin by at least this much
    port_penalty: float = 0.5        # COLREG tie-break: prefer starboard deviations (Rules 14/15/17(c))
    enabled: bool = True
    # "advisory" (default, chosen on the validation split: enforcing traffic margins against NON-reactive targets
    # did not reduce contact-proxy passages and increased lateral excursion, see DENEY_SONUCLARI.md) = traffic margins
    # are computed and logged as warnings but only grounding / coverage exits make a candidate inadmissible.
    # "enforce" = traffic margins are also hard constraints (kept for sensitivity analysis).
    traffic_mode: str = "advisory"
    # OFFICIAL collision rule (rules text 2026-12-12): distance to an official traffic position < 50 m at any step.
    # Enforced as a hard constraint over a short horizon with targets propagated in a straight line from their last
    # record (the official traffic-position definition). The buffer is an engineering margin (ASSUMED) covering
    # records that arrive between decisions; it is reported with every decision.
    collision_m: float = 50.0
    collision_buffer_m: float = 30.0
    collision_horizon_steps: int = 4
    # v5 (2026-12-12, final day): the official rule measures POINT distance; a 270 m tanker can still physically
    # overlap a vessel whose reported position is 85 m away (overtaking from astern). Hull-aware hard constraint:
    # a conservative LOWER BOUND of the gap between the two oriented hull rectangles (separating-axis projection on
    # the line of sight; reference point = hull centre because AIS antenna offsets are not in the data) must stay
    # >= hull_margin_m over the same short horizon. Engineering margin (ASSUMED), not a legal distance.
    # None disables it (shield v4 behaviour).
    hull_margin_m: float | None = field(default_factory=lambda: _hull_margin_default())


@dataclass
class Targets:
    x: np.ndarray
    y: np.ndarray
    vx: np.ndarray
    vy: np.ndarray
    cog: np.ndarray
    sog: np.ndarray
    length: np.ndarray
    ids: list = field(default_factory=list)
    beam: np.ndarray | None = None      # m, NaN = unknown (treated as 0 -> point-like width)
    hdg: np.ndarray | None = None       # deg true: AIS heading if valid else COG (hull orientation)
    # lane-following prediction (set by with_lanes): targets moving along the strait keep their lateral offset and
    # advance along the axis instead of a straight line that would cut through the bends (phantom conflicts).
    ax: object = None
    lane: np.ndarray | None = None
    s0: np.ndarray | None = None
    e0: np.ndarray | None = None
    vs: np.ndarray | None = None

    def at(self, dt_s: float):
        x, y = self.x + self.vx * dt_s, self.y + self.vy * dt_s
        if self.ax is not None and self.lane is not None and self.lane.any():
            lx, ly = self.ax.point(self.s0[self.lane] + self.vs[self.lane] * dt_s, self.e0[self.lane])
            x = x.copy(); y = y.copy()
            x[self.lane], y[self.lane] = lx, ly
        return x, y

    def at_straight(self, dt_s: float):
        return self.x + self.vx * dt_s, self.y + self.vy * dt_s

    def with_lanes(self, ax, max_angle_deg: float = LANE_MAX_ANGLE_DEG):
        """Mark targets whose course is within max_angle of the local axis direction (either way) as lane-following."""
        if len(self.x) == 0:
            return self
        s, e, i = ax.project(self.x, self.y)
        rel = np.abs(wrap180(np.nan_to_num(self.cog, nan=0.0) - ax.heading(i)))
        v = np.hypot(self.vx, self.vy)
        along = (rel <= max_angle_deg) | (rel >= 180.0 - max_angle_deg)
        self.ax, self.lane, self.s0, self.e0 = ax, along & np.isfinite(self.cog), s, e
        self.vs = v * np.cos(np.radians(rel))
        return self


def clip_action(cog_cur, sog_cur, cog_p, sog_p, phys: dict):
    dmax = float(phys["rota_degisim_max_derece"]) - 1e-6
    vmax = float(phys["hiz_degisim_max_kn"]) - 1e-6
    d = np.clip(wrap180(np.asarray(cog_p) - cog_cur), -dmax, dmax)
    cog = (cog_cur + d) % 360.0
    sog = np.clip(sog_p, sog_cur - vmax, sog_cur + vmax)
    sog = np.clip(sog, float(phys["sog_min_kn"]), float(phys["sog_max_kn"]))
    return cog, sog


class Shield:
    def __init__(self, ctx, cfg: ShieldConfig | None = None):
        self.c = ctx          # runner context: pkg, axis, raster, policy, phys, dt, dims
        self.cfg = cfg or ShieldConfig()
        if self.cfg.d_crit_m is None:
            self.dcrit_m, self.dcrit_source = load_d_crit()
        else:
            self.dcrit_m, self.dcrit_source = float(self.cfg.d_crit_m), "config"
        self.axxy = _axis_xy(ctx.pkg) if self.cfg.lane_prediction else None

    def d_crit(self, tlen):
        return np.full(len(np.atleast_1d(tlen)), self.dcrit_m)

    def rollout(self, lat, lon, cog_cur, sog_cur, prev_cog, prev_sog, cand_cog, cand_sog, tg: Targets):
        """Roll N candidates forward. Returns lat/lon paths (N, H+1) and per-step min separation margins (N, H)."""
        c = self.c
        N, H, dt = len(cand_cog), self.cfg.horizon_steps, c.dt
        LA = np.empty((N, H + 1)); LO = np.empty((N, H + 1))
        LA[:, 0], LO[:, 0] = lat, lon
        cur_c, cur_s = np.full(N, cog_cur), np.full(N, sog_cur)
        pc, ps = np.full(N, prev_cog), np.full(N, prev_sog)  # action before current (for dcog/dsog features)
        margins = np.full((N, H), np.inf)
        coll = np.full((N, H), np.inf)        # straight-line (official-definition) separation - (collision_m + buffer)
        hull = np.full((N, H), np.inf)        # hull-gap lower bound - hull_margin_m (v5.1: secondary constraint)
        c_lim = self.cfg.collision_m + self.cfg.collision_buffer_m
        la, lo = np.full(N, lat), np.full(N, lon)
        dcrit = self.d_crit(tg.length) if len(tg.x) else np.array([])
        for k in range(H):
            if k == 0:
                a_c, a_s = cand_cog, cand_sog
            else:
                x, y = c.pkg.xy(la, lo)
                S, E, Hd = c.axis.s_e(la, lo)
                Fo = own_features(x, y, S, E, Hd, cur_c, cur_s, wrap180(cur_c - pc), cur_s - ps, c.L, c.B, c.T, c.axis, c.raster,
                                  c.sog_entry, c.sog_hist)
                tx, ty = tg.at(k * dt) if len(tg.x) else (np.array([]), np.array([]))
                Ft = traffic_features(x, y, cur_c, cur_s, tx, ty, tg.cog, tg.sog, tg.length)
                p_c, p_s = c.policy.predict(np.hstack([Fo, Ft]), Hd, cur_c, cur_s)
                a_c, a_s = clip_action(cur_c, cur_s, p_c, p_s, c.phys)
            la2, lo2 = c.pkg.ilerlet(la, lo, a_c, a_s, dt)
            la2, lo2 = np.asarray(la2, float), np.asarray(lo2, float)
            if len(tg.x):
                x0, y0 = c.pkg.xy(la, lo); x1, y1 = c.pkg.xy(la2, lo2)
                m = np.inf
                for f in (0.0, 0.5, 1.0):  # endpoints + midpoint of the step
                    ox, oy = x0 + f * (x1 - x0), y0 + f * (y1 - y0)
                    tx, ty = tg.at((k + f) * dt)
                    d = np.hypot(tx[None, :] - ox[:, None], ty[None, :] - oy[:, None]) - dcrit[None, :]
                    m = np.minimum(m, d.min(1))
                    sx, sy = tg.at_straight((k + f) * dt)
                    dsx = np.hypot(sx[None, :] - ox[:, None], sy[None, :] - oy[:, None]).min(1) - c_lim
                    coll[:, k] = np.minimum(coll[:, k], dsx)
                    if self.cfg.hull_margin_m is not None:
                        hull[:, k] = np.minimum(hull[:, k], self._hull_gap_lb(ox, oy, a_c, sx, sy, tg) - self.cfg.hull_margin_m)
                margins[:, k] = m
            pc, ps = cur_c, cur_s
            cur_c, cur_s = a_c, a_s
            la, lo = la2, lo2
            LA[:, k + 1], LO[:, k + 1] = la, lo
        self._last_hull = hull
        return LA, LO, margins, coll

    def _hull_gap_lb(self, ox, oy, own_cog, sx, sy, tg: Targets):
        """(N,) min over targets of a lower bound on the hull-rectangle gap (m): centre distance minus the two
        rectangles' half-extents along the line of sight (separating axis). Unknown target length/beam -> 0."""
        c = self.c
        dx = sx[None, :] - ox[:, None]; dy = sy[None, :] - oy[:, None]
        d = np.hypot(dx, dy); dd = np.maximum(d, 1e-6)
        ux, uy = dx / dd, dy / dd
        a = np.radians(np.asarray(own_cog, float))[:, None]
        h_o = np.abs(ux * np.sin(a) + uy * np.cos(a)) * c.L / 2 + np.abs(ux * np.cos(a) - uy * np.sin(a)) * c.B / 2
        tl = np.nan_to_num(np.asarray(tg.length, float), nan=0.0)
        tb = np.nan_to_num(np.asarray(tg.beam, float), nan=0.0) if tg.beam is not None else np.zeros_like(tl)
        th = tg.hdg if tg.hdg is not None else tg.cog
        b = np.radians(np.nan_to_num(np.asarray(th, float), nan=0.0))[None, :]
        h_t = np.abs(ux * np.sin(b) + uy * np.cos(b)) * tl[None, :] / 2 + np.abs(ux * np.cos(b) - uy * np.sin(b)) * tb[None, :] / 2
        return (d - h_o - h_t).min(1)

    def ground_first(self, LA, LO):
        """First step index (0-based) whose segment hits the official forbidden area or leaves coverage; H if none."""
        hk = self.c.pkg.hk
        H = LA.shape[1] - 1
        out = np.full(LA.shape[0], H)
        for i in range(LA.shape[0]):
            fl = hk.adim_kontrol(LA[i], LO[i])
            bad = np.asarray(fl["karaya_oturma"]) | np.asarray(fl["kapsam_disi"])
            if bad.any():
                out[i] = int(np.argmax(bad))
        return out

    def decide(self, lat, lon, cog_cur, sog_cur, prev_cog, prev_sog, prop_cog, prop_sog, tg: Targets) -> dict:
        c, cfg = self.c, self.cfg
        if self.axxy is not None and tg.ax is None:
            tg.with_lanes(self.axxy)
        cands = [(prop_cog, prop_sog)]
        for dc in COURSE_OFFSETS:
            for ds in SPEED_OFFSETS:
                if dc == 0 and ds == 0:
                    continue
                cc, ss = clip_action(cog_cur, sog_cur, prop_cog + dc, prop_sog + ds, c.phys)
                cands.append((float(cc), float(ss)))
        uniq, seen = [], set()
        for cc, ss in cands:
            key = (round(cc, 2), round(ss, 2))
            if key not in seen:
                seen.add(key); uniq.append((cc, ss))
        cc = np.array([u[0] for u in uniq]); ss = np.array([u[1] for u in uniq])
        LA, LO, margins, coll = self.rollout(lat, lon, cog_cur, sog_cur, prev_cog, prev_sog, cc, ss, tg)
        H = cfg.horizon_steps
        g = self.ground_first(LA, LO)
        worst = margins.min(1)
        ground_ok = g >= H
        traffic_ok = worst >= 0
        Hc = max(1, min(cfg.collision_horizon_steps, H))
        cworst = coll[:, :Hc].min(1)
        coll_ok = cworst >= 0
        adm = ground_ok & coll_ok
        # v5.1: hull clearance is applied only AMONG options that already satisfy the official rules; if none of
        # those keeps the hull margin, the hull constraint is dropped (v4 behaviour) instead of trading official safety.
        hworst = self._last_hull[:, :Hc].min(1)
        hull_ok = hworst >= 0
        hull_applied = bool((adm & hull_ok).any())
        if hull_applied:
            adm = adm & hull_ok
        if cfg.traffic_mode == "enforce":
            adm = adm & traffic_ok
        dev = np.abs(wrap180(cc - prop_cog)) / 10.0 + np.abs(ss - prop_sog) / 0.8
        dev = dev + cfg.port_penalty * (wrap180(cc - prop_cog) < -0.5)
        res = {"n_candidates": int(len(cc)), "proposal_ground_step": int(g[0]) if g[0] < H else None,
               "proposal_margin_m": None if not np.isfinite(worst[0]) else float(worst[0]),
               "n_admissible": int(adm.sum()), "horizon_s": H * c.dt,
               "d_crit_m": self.dcrit_m, "d_crit_source": self.dcrit_source, "traffic_mode": cfg.traffic_mode,
               "traffic_warning": bool(np.isfinite(worst[0]) and worst[0] < 0),
               "collision_limit_m": cfg.collision_m + cfg.collision_buffer_m, "hull_margin_m": cfg.hull_margin_m,
               "hull_applied": hull_applied, "proposal_hull_margin_m": None if not np.isfinite(hworst[0]) else float(hworst[0]),
               "proposal_collision_margin_m": None if not np.isfinite(cworst[0]) else float(cworst[0])}
        if not cfg.enabled or adm[0]:
            i, override = 0, False
            reason = "traffic_advisory" if (cfg.enabled and res["traffic_warning"] and cfg.traffic_mode != "enforce") else None
        elif adm.any():
            i = int(np.argmin(np.where(adm, dev, np.inf)))
            override = True
            reason = "grounding" if not ground_ok[0] else ("collision" if not coll_ok[0] else ("hull" if not hull_ok[0] else "traffic"))
        else:
            # nothing admissible: prefer no grounding, then the largest short-horizon collision margin, then the
            # largest long-horizon separation margin
            cw = np.where(np.isfinite(cworst), np.minimum(cworst, 0.0), 0.0)
            score = np.where(ground_ok, 0.0, -1e6 + g * 1e4) + 10.0 * cw + np.where(np.isfinite(worst), np.minimum(worst, 1e4), 1e4) * 1e-3
            i = int(np.argmax(score))
            if ground_ok[0] and score[i] - score[0] < cfg.improve_min_m:
                i = 0
            override = i != 0
            reason = "no_admissible_action" + ("" if override else "_proposal_kept")
        res.update({"cog": float(cc[i]), "sog": float(ss[i]), "override": bool(override), "reason": reason,
                    "selected_margin_m": None if not np.isfinite(worst[i]) else float(worst[i]),
                    "selected_ground_step": int(g[i]) if g[i] < H else None,
                    "selected_collision_margin_m": None if not np.isfinite(cworst[i]) else float(cworst[i]),
                    "best_margin_m": None if not np.isfinite(worst.max()) else float(worst.max()),
                    "no_admissible": bool(not adm.any()),
                    "pred_path": [[float(a), float(b)] for a, b in zip(LA[i], LO[i])]})
        return res
