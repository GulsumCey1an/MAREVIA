"""Configurable safety domain and deterministic collision-risk scoring.

Safety domain: asymmetric ellipse around own ship (fore/aft/port/starboard semi-axes in own lengths, with
absolute minima), enlarged by half the target length. domain_index = normalized distance (1 = on the boundary,
<1 = intrusion). Defaults are tuned for a narrow channel (assumed values, configurable per session).

Risk score in [0,1] = max(geometric CPA/TCPA score, current-range score). Heuristic, NOT a probability.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from ..core.models import RiskLevel


@dataclass
class SafetyDomain:
    fore_L: float = 2.5
    aft_L: float = 1.0
    starboard_L: float = 1.0
    port_L: float = 1.0
    min_m: float = 150.0
    critical_fraction: float = 0.5  # d_crit = fraction * domain radius
    t_critical_s: float = 180.0  # TCPA under which risk is not discounted
    t_horizon_s: float = 900.0  # TCPA beyond which risk is 0
    small_craft_m: float = 20.0
    small_craft_factor: float = 0.5  # domain shrink for targets < small_craft_m (size-dependent domain, assumed)
    source: str = "assumed (narrow-channel defaults)"

    @classmethod
    def from_empirical(cls, emp: dict | None, **overrides) -> "SafetyDomain":
        """Domain semi-axes from the empirical AIS domain (`OfficialAnalytics.empirical_domain`): per-sector low
        quantile of observed passing distances around tankers, in own lengths. Falls back to defaults if missing."""
        d = cls(**overrides)
        sec = (emp or {}).get("sectors_L") or {}
        vals = {k: (sec.get(k) or {}).get("q") for k in ("fore", "aft", "starboard", "port")}
        if all(v and v > 0 for v in vals.values()):
            d.fore_L, d.aft_L, d.starboard_L, d.port_L = (round(float(vals[k]), 3) for k in ("fore", "aft", "starboard", "port"))
            d.source = (f"measured_ais: q{int(100 * emp.get('quantile', 0.05))} of observed passing distances around tankers "
                        f"({emp.get('n_transits')} complete transits); min_m, small-craft factor and timing assumed")
        return d

    def semi_axes(self, L: float, tgt_L: float = 0.0) -> tuple[float, float, float, float]:
        e = 0.5 * tgt_L
        f = lambda k: max(k * L, self.min_m) + e  # noqa: E731
        return f(self.fore_L), f(self.aft_L), f(self.starboard_L), f(self.port_L)

    def index(self, ahead, stbd, L: float, tgt_L=0.0):
        """Normalized distance in own frame (ahead [m], starboard [m]); arrays broadcast."""
        fo, af, sb, po = self.semi_axes(L, 0.0)
        tl = np.asarray(tgt_L, dtype=float)
        e = 0.5 * tl
        k = np.where((tl > 0) & (tl < self.small_craft_m), self.small_craft_factor, 1.0)
        ay = np.maximum(np.where(ahead >= 0, fo, af) * k, 0.5 * L) + e
        ax = np.maximum(np.where(stbd >= 0, sb, po) * k, 0.5 * L * 0.4) + e
        return np.sqrt((stbd / ax) ** 2 + (ahead / ay) ** 2)

    def radius_along(self, rel_bearing_deg, L: float, tgt_L: float = 0.0):
        """Domain radius along a relative bearing (deg from own bow)."""
        b = np.radians(rel_bearing_deg)
        ahead, stbd = np.cos(b), np.sin(b)
        return 1.0 / np.maximum(self.index(ahead, stbd, L, tgt_L), 1e-9)

    def to_dict(self) -> dict:
        return asdict(self)


def risk_score(cpa_m: float, tcpa_s: float, range_m: float, d_safe: float, dom: SafetyDomain) -> float:
    d_crit = dom.critical_fraction * d_safe
    if range_m <= d_crit:
        return 1.0
    f_cpa = float(np.clip((d_safe - cpa_m) / max(d_safe - d_crit, 1e-6), 0, 1))
    if tcpa_s < 0:
        f_t = 0.0
    elif tcpa_s <= dom.t_critical_s:
        f_t = 1.0
    else:
        f_t = float(np.clip(1 - (tcpa_s - dom.t_critical_s) / (dom.t_horizon_s - dom.t_critical_s), 0, 1))
    geo = f_cpa * f_t
    near = float(np.clip((d_safe - range_m) / max(d_safe - d_crit, 1e-6), 0, 1)) * 0.6 if range_m < d_safe else 0.0
    return max(geo, near)


def level_of(score: float, uncertain: bool = False) -> RiskLevel:
    if score >= 0.8:
        return RiskLevel.critical
    if score >= 0.5:
        return RiskLevel.high
    if score >= 0.25:
        return RiskLevel.medium
    if score > 0.0:
        return RiskLevel.low
    return RiskLevel.unknown if uncertain else RiskLevel.none


def predict_ctrv(x, y, cog_deg, sog_kn, rot_deg_min, taus, turn_horizon_s: float = 120.0, max_rot_deg_min: float = 30.0):
    """Vectorized target prediction: constant turn rate for `turn_horizon_s`, then straight.
    Inputs shape (M,), taus (T,). Returns X, Y of shape (M, T). Missing ROT -> straight; missing SOG/COG -> stationary."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    v = np.nan_to_num(np.asarray(sog_kn, float), nan=0.0) * 1852 / 3600
    c = np.radians(np.nan_to_num(np.asarray(cog_deg, float), nan=0.0))
    w = np.radians(np.clip(np.nan_to_num(np.asarray(rot_deg_min, float), nan=0.0), -max_rot_deg_min, max_rot_deg_min) / 60.0)
    taus = np.asarray(taus, float)[None, :]
    tt = np.minimum(taus, turn_horizon_s)
    rest = np.maximum(taus - turn_horizon_s, 0.0)
    v_, c_, w_ = v[:, None], c[:, None], w[:, None]
    small = np.abs(w_) < 1e-6
    w_safe = np.where(small, 1.0, w_)
    dx_turn = np.where(small, v_ * np.sin(c_) * tt, v_ / w_safe * (np.cos(c_) - np.cos(c_ + w_ * tt)))
    dy_turn = np.where(small, v_ * np.cos(c_) * tt, v_ / w_safe * (np.sin(c_ + w_ * tt) - np.sin(c_)))
    c_end = c_ + w_ * tt
    X = x[:, None] + dx_turn + v_ * np.sin(c_end) * rest
    Y = y[:, None] + dy_turn + v_ * np.cos(c_end) * rest
    return X, Y


# --- prediction uncertainty (ASSUMED model, documented; not calibrated) ---
UNC_BASE_M = 10.0  # AIS position noise + antenna offset
UNC_COG_DEG = 5.0  # course uncertainty of a constant-velocity / constant-turn prediction
UNC_SOG_KN = 0.5  # speed uncertainty


def position_uncertainty_m(sog_kn, tau_s, age_s=0.0):
    """Radius (m) of the region a target can plausibly be in after tau_s seconds of prediction:
    base + along/cross-track growth from course and speed uncertainty + drift during the data age."""
    v = np.nan_to_num(np.asarray(sog_kn, float), nan=5.0) * 1852 / 3600
    tau = np.asarray(tau_s, float)
    age = np.nan_to_num(np.asarray(age_s, float), nan=0.0)
    grow = v * np.sin(np.radians(UNC_COG_DEG)) + UNC_SOG_KN * 1852 / 3600
    return UNC_BASE_M + grow * (tau + age) + np.where(age > 60, v * (age - 60), 0.0)
