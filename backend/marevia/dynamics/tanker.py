"""Reduced-order tanker manoeuvring model (simulation only, NOT a validated hydrodynamic model).

State: east x, north y [m], heading psi [deg], rate of turn r [deg/s], speed u [m/s].
- Heading: autopilot-like P controller on heading error gives desired ROT, limited by
  r_max = min(measured AIS |ROT| p99, u / R_min) with R_min = turn_radius_L * L; the actual ROT follows with
  a first-order (Nomoto-type) lag T = T' * L / u.
- Speed: first-order toward commanded speed, bounded by acceleration / deceleration limits.
- Course over ground = heading (no drift/current/wind: environment data not available -> stated as limitation).

Every parameter carries its provenance: "measured_ais" (official AIS statistics), "ais_static" (vessel's own
AIS static data) or "assumed" (engineering assumption, documented here).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

KN = 1852.0 / 3600.0


@dataclass
class Param:
    value: float
    source: str  # measured_ais | ais_static | assumed
    note: str = ""


@dataclass
class TankerParams:
    length_m: Param = field(default_factory=lambda: Param(183.0, "assumed", "default MR tanker"))
    beam_m: Param = field(default_factory=lambda: Param(32.2, "assumed"))
    draft_m: Param = field(default_factory=lambda: Param(11.0, "assumed"))
    turn_radius_L: Param = field(default_factory=lambda: Param(2.5, "assumed", "min turning radius in ship lengths"))
    nomoto_T_prime: Param = field(default_factory=lambda: Param(1.5, "assumed", "non-dimensional ROT time constant"))
    heading_gain: Param = field(default_factory=lambda: Param(1 / 30.0, "assumed", "autopilot: deg/s of ROT per deg error"))
    rot_max_deg_min: Param = field(default_factory=lambda: Param(28.0, "assumed", "replace with measured |ROT| p99"))
    accel_mps2: Param = field(default_factory=lambda: Param(0.0064, "assumed"))
    decel_mps2: Param = field(default_factory=lambda: Param(0.0129, "assumed"))
    emergency_decel_factor: Param = field(default_factory=lambda: Param(1.5, "assumed", "crash-stop vs normal decel"))
    min_speed_kn: Param = field(default_factory=lambda: Param(4.0, "assumed", "minimum steerage speed"))
    max_speed_kn: Param = field(default_factory=lambda: Param(12.6, "assumed"))

    @classmethod
    def from_sources(cls, length=None, beam=None, draft=None, profile: dict | None = None) -> "TankerParams":
        p = cls()
        if length:
            p.length_m = Param(float(length), "ais_static")
        if beam:
            p.beam_m = Param(float(beam), "ais_static")
        if draft:
            p.draft_m = Param(float(draft), "ais_static")
        if profile and profile.get("n_transits"):
            n = profile["n_transits"]
            if profile.get("abs_rot_deg_min"):
                p.rot_max_deg_min = Param(profile["abs_rot_deg_min"]["0.99"], "measured_ais", f"|ROT| p99 over {n} tanker transits")
            if profile.get("accel_mps2"):
                a95 = profile["accel_mps2"]["0.95"]
                d05 = -profile["accel_mps2"]["0.05"]
                if a95 > 0:
                    p.accel_mps2 = Param(a95, "measured_ais", f"dSOG/dt p95 over {n} transits")
                if d05 > 0:
                    p.decel_mps2 = Param(d05, "measured_ais", f"-dSOG/dt p05 over {n} transits")
            if profile.get("sog_kn"):
                p.max_speed_kn = Param(profile["sog_kn"]["0.99"], "measured_ais", f"SOG p99 over {n} transits")
        return p

    def describe(self) -> dict:
        return {k: {"value": round(v.value, 5), "source": v.source, "note": v.note} for k, v in self.__dict__.items()}

    def r_max_deg_s(self, u: np.ndarray | float) -> np.ndarray:
        """Max ROT [deg/s] at speed u [m/s]."""
        r_kin = np.degrees(np.asarray(u, dtype=float) / (self.turn_radius_L.value * self.length_m.value))
        return np.minimum(r_kin, self.rot_max_deg_min.value / 60.0)


@dataclass
class ShipState:
    x: float
    y: float
    psi: float
    r: float  # deg/s
    u: float  # m/s


def _wrap180(a):
    return (np.asarray(a) + 180.0) % 360.0 - 180.0


def step_batch(x, y, psi, r, u, psi_cmd, u_cmd, p: TankerParams, dt: float, emergency=None, current=None):
    """Vectorized explicit step for N ships/candidates. All arrays shape (N,). Returns new (x, y, psi, r, u)."""
    err = _wrap180(psi_cmd - psi)
    rmax = p.r_max_deg_s(np.maximum(u, 0.3))
    r_des = np.clip(err * p.heading_gain.value, -rmax, rmax)
    T = p.nomoto_T_prime.value * p.length_m.value / np.maximum(u, 0.5)
    r_new = r + (r_des - r) * np.minimum(dt / T, 1.0)
    r_new = np.clip(r_new, -rmax, rmax)
    dec = p.decel_mps2.value * (np.where(emergency, p.emergency_decel_factor.value, 1.0) if emergency is not None else 1.0)
    du = np.clip(u_cmd - u, -dec * dt, p.accel_mps2.value * dt)
    u_new = np.maximum(u + du, 0.0)
    psi_mid = psi + 0.5 * (r + r_new) * dt * 0.5  # midpoint heading for position update
    u_mid = 0.5 * (u + u_new)
    rad = np.radians(psi_mid)
    x_new = x + u_mid * np.sin(rad) * dt
    y_new = y + u_mid * np.cos(rad) * dt
    if current is not None:  # uniform current (east, north) m/s: drift over ground; only from an explicit input
        x_new = x_new + current[0] * dt
        y_new = y_new + current[1] * dt
    psi_new = (psi + 0.5 * (r + r_new) * dt) % 360.0
    return x_new, y_new, psi_new, r_new, u_new


def step(s: ShipState, psi_cmd: float, u_cmd: float, p: TankerParams, dt: float, emergency: bool = False,
         current=None) -> ShipState:
    a = lambda v: np.array([v], dtype=float)  # noqa: E731
    x, y, psi, r, u = step_batch(a(s.x), a(s.y), a(s.psi), a(s.r), a(s.u), a(psi_cmd), a(u_cmd), p, dt,
                                 np.array([emergency]), current)
    return ShipState(float(x[0]), float(y[0]), float(psi[0]), float(r[0]), float(u[0]))


def stopping_distance_m(u_mps: float, p: TankerParams, emergency: bool = True) -> float:
    d = p.decel_mps2.value * (p.emergency_decel_factor.value if emergency else 1.0)
    return u_mps ** 2 / (2 * d) if d > 0 else math.inf
