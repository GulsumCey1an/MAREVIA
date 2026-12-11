"""Per-run safety/efficiency metrics, accumulated step by step (identical code for every mode, so baseline,
AI-assisted and historical runs are directly comparable)."""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import Polygon

from ..risk.scoring import SafetyDomain


def hull_polygon(x: float, y: float, psi_deg: float, L: float, B: float) -> Polygon:
    h = math.radians(psi_deg)
    pts = [(0, L / 2), (B / 2, L / 4), (B / 2, -L / 2), (-B / 2, -L / 2), (-B / 2, L / 4)]
    return Polygon([(x + px * math.cos(h) + py * math.sin(h), y - px * math.sin(h) + py * math.cos(h)) for px, py in pts])


class Metrics:
    def __init__(self, domain: SafetyDomain, own_L: float, own_B: float, service_ids=frozenset()):
        """service_ids: harbour service craft (AIS type 50 pilot, 52 tug, 53 port tender) that operate alongside a
        transiting tanker by design (pilot boarding, tug escort). Their hull contacts are counted separately and
        excluded from collision_events; nothing is hidden."""
        self.service = set(service_ids)
        self.service_contacts = 0
        self.uncertain_contacts = 0
        self.reactive_yields = 0  # reactive-target assumption: number of yield onsets (0 when the model is off)  # hull overlap with a target whose position is a stale/data-gap estimate
        self.min_dist_ns_m = math.inf
        self.dom = domain
        self.L, self.B = own_L, own_B
        self.min_dist_m = math.inf
        self.min_dist_target: str | None = None
        self.min_dist_t: float | None = None
        self.min_domain_index = math.inf
        self.critical_s = 0.0
        self.high_s = 0.0
        self.collisions = 0
        self.near_misses = 0
        self._in_collision: set[str] = set()
        self._in_near: set[str] = set()
        self.xte_max = 0.0
        self._xte_sum = 0.0
        self._xte_n = 0
        self.distance_m = 0.0
        self.duration_s = 0.0
        self.route_completed_t: float | None = None
        self.unknown_map_s = 0.0
        self.manoeuvre_changes = 0
        self.emergencies = 0
        self.emergency_warnings = 0
        self._last = None

    def update(self, t: float, dt: float, own_xy, own_psi: float, tx, ty, tpsi, tL, tB, tids, max_risk: float,
               xte: float | None, map_known: bool | None, tq=None) -> None:
        """tq: per-target data quality; 'stale' targets (held / data-gap estimates) never count as collisions
        (P3 audit: they produced ghost contacts) but are reported as uncertain_contacts."""
        ox, oy = own_xy
        if self._last is not None:
            self.distance_m += math.hypot(ox - self._last[0], oy - self._last[1])
        self._last = (ox, oy)
        self.duration_s = t
        if max_risk >= 0.8:
            self.critical_s += dt
        if max_risk >= 0.5:
            self.high_s += dt
        if xte is not None:
            self.xte_max = max(self.xte_max, abs(xte))
            self._xte_sum += abs(xte)
            self._xte_n += 1
        if map_known is False:
            self.unknown_map_s += dt
        if len(tx) == 0:
            return
        dx, dy = np.asarray(tx) - ox, np.asarray(ty) - oy
        d = np.hypot(dx, dy)
        i = int(d.argmin())
        if d[i] < self.min_dist_m:
            self.min_dist_m, self.min_dist_target, self.min_dist_t = float(d[i]), tids[i], t
        stale = np.array([q == "stale" for q in tq]) if tq is not None else np.zeros(len(tids), bool)
        ns = np.array([tid not in self.service for tid in tids]) & ~stale
        if ns.any():
            self.min_dist_ns_m = min(self.min_dist_ns_m, float(d[ns].min()))
        p = math.radians(own_psi)
        idx = self.dom.index(dx * math.sin(p) + dy * math.cos(p), dx * math.cos(p) - dy * math.sin(p), self.L, np.nan_to_num(tL))
        self.min_domain_index = min(self.min_domain_index, float(idx.min()))
        near = {tids[k] for k in np.where(idx < self.dom.critical_fraction)[0]}
        self.near_misses += len(near - self._in_near)
        self._in_near = near
        coll = set()
        own_poly = None
        for k in np.where(d < 0.5 * (self.L + np.nan_to_num(tL, nan=50.0)) + 5)[0]:
            own_poly = own_poly or hull_polygon(ox, oy, own_psi, self.L, self.B)
            Lk = tL[k] if not np.isnan(tL[k]) else 50.0
            Bk = tB[k] if not np.isnan(tB[k]) else 10.0
            if own_poly.intersects(hull_polygon(tx[k], ty[k], tpsi[k], Lk, Bk)):
                coll.add(tids[k])
        new = coll - self._in_collision
        unc = {tids[k] for k in np.where(stale)[0]} & new
        self.uncertain_contacts += len(unc)
        new -= unc
        self.collisions += len(new - self.service)
        self.service_contacts += len(new & self.service)
        self._in_collision = coll

    def summary(self) -> dict:
        f = lambda v: None if v is None or (isinstance(v, float) and math.isinf(v)) else round(float(v), 2)  # noqa: E731
        return {
            "min_distance_m": f(self.min_dist_m), "min_distance_target": self.min_dist_target, "min_distance_t_s": f(self.min_dist_t),
            "min_domain_index": f(self.min_domain_index), "critical_risk_s": f(self.critical_s), "high_risk_s": f(self.high_s),
            "collision_events": self.collisions, "near_miss_events": self.near_misses,
            "service_craft_contacts": self.service_contacts, "uncertain_contacts": self.uncertain_contacts, "reactive_yields": self.reactive_yields, "min_distance_non_service_m": f(self.min_dist_ns_m),
            "route_deviation_max_m": f(self.xte_max), "route_deviation_mean_m": f(self._xte_sum / self._xte_n) if self._xte_n else None,
            "distance_m": f(self.distance_m), "elapsed_s": f(self.duration_s), "route_completed_t_s": f(self.route_completed_t),
            "unknown_map_s": f(self.unknown_map_s), "manoeuvre_changes": self.manoeuvre_changes, "emergencies": self.emergencies,
            "emergency_warnings": self.emergency_warnings,
        }
