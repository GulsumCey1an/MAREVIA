"""Deterministic CPA/TCPA under constant-velocity assumption (relative-motion solution).
Risk *scoring* (weights, thresholds, COLREG context) is P2; this module provides the exact geometry."""
from __future__ import annotations

import math

from ..core.geo import LocalProjection, bearing_deg, velocity_en
from ..core.models import CpaResult, VesselState


def cpa_tcpa_xy(p_own, v_own, p_tgt, v_tgt) -> tuple[float, float, bool]:
    """Positions (m) and velocities (m/s) in a common plane -> (cpa_m, tcpa_s, diverging)."""
    rx, ry = p_tgt[0] - p_own[0], p_tgt[1] - p_own[1]
    vx, vy = v_tgt[0] - v_own[0], v_tgt[1] - v_own[1]
    vv = vx * vx + vy * vy
    if vv < 1e-12:  # identical velocities: range is constant
        return math.hypot(rx, ry), 0.0, False
    tcpa = -(rx * vx + ry * vy) / vv
    cx, cy = rx + vx * tcpa, ry + vy * tcpa
    return math.hypot(cx, cy), tcpa, tcpa < 0


def compute_cpa(own: VesselState, tgt: VesselState) -> CpaResult:
    proj = LocalProjection(own.lat, own.lon)
    tx, ty = proj.to_xy(tgt.lat, tgt.lon)
    vo = velocity_en(own.sog_kn or 0.0, own.cog_deg or 0.0)
    vt = velocity_en(tgt.sog_kn or 0.0, tgt.cog_deg or 0.0)
    cpa, tcpa, div = cpa_tcpa_xy((0.0, 0.0), vo, (float(tx), float(ty)), vt)
    return CpaResult(own_id=own.vessel_id, target_id=tgt.vessel_id, t=own.t, range_m=math.hypot(float(tx), float(ty)),
                     bearing_deg=bearing_deg(own.lat, own.lon, tgt.lat, tgt.lon), cpa_m=cpa, tcpa_s=tcpa, diverging=div)
