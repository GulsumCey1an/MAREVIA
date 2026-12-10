"""Deterministic unit conversions."""
from __future__ import annotations

KN_TO_MPS = 1852.0 / 3600.0
NM_TO_M = 1852.0


def kn_to_mps(v: float) -> float:
    return v * KN_TO_MPS


def mps_to_kn(v: float) -> float:
    return v / KN_TO_MPS


def m_to_nm(d: float) -> float:
    return d / NM_TO_M


def nm_to_m(d: float) -> float:
    return d * NM_TO_M


def kmh_to_kn(v: float) -> float:
    return v / 1.852


def norm_deg(a: float) -> float:
    """Normalize angle to [0, 360)."""
    r = a % 360.0
    return 0.0 if r == 360.0 else r


def angle_diff(a: float, b: float) -> float:
    """Signed smallest difference a-b in (-180, 180]."""
    d = (a - b + 180.0) % 360.0 - 180.0
    return 180.0 if d == -180.0 else d
