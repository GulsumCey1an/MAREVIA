"""Unified deterministic fixed-step session for all modes.

modes:
- synthetic_sim:     synthetic targets (constant velocity) + simulated own tanker (dynamics; AI captain optional)
- historical_replay: official AIS replay of every vessel incl. own tanker; captain runs in ADVISORY mode only
                     (the recorded ship did not receive or follow these recommendations)
- counterfactual:    official AIS replay of other vessels + simulated own tanker starting from its recorded state
                     (historical targets do NOT react to the simulated own ship — stated limitation)

Simulation time advances in fixed dt steps (wall clock only decides how many steps run), so any run is
reproducible. Each session writes a JSONL audit log.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

import numpy as np

from ..config import CONFIG_VERSION
from ..core.geo import LocalProjection, velocity_en
from ..core.models import (CaptainDecision, CpaResult, NavAction, NavigationDecision, RiskEvent, RiskKind, RiskLevel,
                           Scenario, SessionMode, SimClockState, SimStatus, VesselDimensions, VesselState, VizFrame)
from ..dynamics.tanker import KN, ShipState, TankerParams, step
from ..geo.nautical_map import NauticalMap
from ..navigation.captain import Captain, CaptainConfig, MapView, OwnKin, Targets
from ..navigation.route import Route
from ..risk.scoring import SafetyDomain
from .metrics import Metrics
from .traffic import ConstantVelocityTraffic, HistoricalTraffic


SERVICE_TYPES = {50, 52, 53}  # AIS: pilot vessel, tug, port tender (operate alongside transiting tankers)


class Dynamics(Protocol):  # kept for P1 compatibility / extension
    def step(self, s: VesselState, dt: float, cmd: NavigationDecision | None) -> VesselState: ...


class Controller(Protocol):
    def decide(self, own: VesselState, others: list[VesselState], t: float) -> NavigationDecision | None: ...


class ConstantVelocity:
    def step(self, s: VesselState, dt: float, cmd: NavigationDecision | None = None) -> VesselState:
        proj = LocalProjection(s.lat, s.lon)
        ve, vn = velocity_en(s.sog_kn or 0.0, s.cog_deg if s.cog_deg is not None else (s.heading_deg or 0.0))
        lat, lon = proj.to_latlon(ve * dt, vn * dt)
        return s.model_copy(update={"t": s.t + dt, "lat": float(lat), "lon": float(lon)})


@dataclass
class OwnSpec:
    vessel_id: str
    name: str | None
    params: TankerParams
    dims: VesselDimensions
    simulated: bool  # False => historical own (replay)
    init: ShipState | None = None
    route: Route | None = None
    base_course: float = 0.0
    u_ref_kn: float = 8.0
    ship_type: int | None = None
    track_id: str | None = None


@dataclass
class SessionSpec:
    session_id: str
    title: str
    mode: SessionMode
    origin: str
    epoch_utc: datetime
    duration_s: float
    dt_s: float
    seed: int
    own: OwnSpec
    traffic: object  # ConstantVelocityTraffic | HistoricalTraffic
    proj: LocalProjection
    nmap: NauticalMap | None = None
    ai_enabled: bool = False
    domain: SafetyDomain = field(default_factory=SafetyDomain)
    captain_cfg: CaptainConfig = field(default_factory=CaptainConfig)
    narrow_channel: bool = True
    context_rules: list[str] = field(default_factory=list)
    notice: str | None = None
    view_range_m: float = 14_816.0  # 8 nm sent to the UI
    meta: dict = field(default_factory=dict)
    basemap: object | None = None  # geo.basemap.Basemap (OSM visual coastline): land-contact check only, depth UNKNOWN
    current_en: tuple[float, float] | None = None  # uniform current (east, north) m/s — explicit input only
    current_source: str | None = None  # e.g. "operator_input"; None = no current data (UNKNOWN, not modelled)
    # reactive historical targets (ASSUMPTION for sensitivity analysis; off = targets exactly as recorded)
    reactive_targets: bool = False


def build_mapview(nmap: NauticalMap | None, proj: LocalProjection, draft_m: float, ukc_m: float, basemap=None) -> MapView | None:
    if (nmap is None or nmap.coverage is None) and basemap is not None:
        # OSM visual basemap: land (+ charted-in-OSM buoys/beacons as small fixed obstacles) is a hazard; water depth
        # stays UNKNOWN (depth_known=False keeps the unknown-water corridor penalty active)
        import shapely
        from shapely.ops import unary_union
        from ..geo.basemap import SOURCE_LABEL, fixed_obstacles
        hz = unary_union([basemap.land] + fixed_obstacles(basemap))
        shapely.prepare(hz)
        return MapView(to_latlon=proj.to_latlon, land=hz, shallow=None, separation=None, coverage=basemap.coverage,
                       depth_known=False, source=SOURCE_LABEL)
    if nmap is None or nmap.coverage is None:
        return None
    import shapely
    from shapely.ops import unary_union

    def u(geoms):
        if not geoms:
            return None
        g = unary_union(geoms)
        shapely.prepare(g)
        return g

    shallow = [f.geom for f in nmap.by_layer.get("depth", []) if f.depth_m is not None and f.depth_m < draft_m + ukc_m]
    mv = MapView(to_latlon=proj.to_latlon, land=u([f.geom for f in nmap.by_layer.get("land", [])]), shallow=u(shallow),
                 separation=u([f.geom for f in nmap.by_layer.get("tss_separation", [])]), coverage=u([nmap.coverage]))
    return mv


class Session:
    def __init__(self, spec: SessionSpec, log_dir: Path):
        self.spec = spec
        self.scenario_id = spec.session_id
        self.log_dir = log_dir
        self.lock = threading.RLock()
        self.speed_factor = 1.0
        self._wall_anchor: float | None = None
        self._sim_anchor = 0.0
        own = spec.own
        self.captain = Captain(own.params, spec.captain_cfg, spec.domain, spec.narrow_channel)
        self.mapview = build_mapview(spec.nmap, spec.proj, own.params.draft_m.value, spec.captain_cfg.ukc_m, spec.basemap)
        self.captain.current_en = spec.current_en
        self.reset()

    # P1 API compatibility
    @property
    def scenario(self):
        return self.spec

    @property
    def nmap(self):
        return self.spec.nmap

    # ---------------- lifecycle ----------------
    def reset(self) -> None:
        with self.lock:
            sp = self.spec
            self.t = 0.0
            self.status = SimStatus.ready
            self.status_note = None
            self.captain.reset()
            self.own_state: ShipState | None = sp.own.init if sp.own.simulated else None
            self.decisions: list[NavigationDecision] = []
            self.audit: list[dict] = []
            self.timeline: list[dict] = []
            svc = {vid for vid, tr in sp.traffic.tracks.items() if tr.static.get("ship_type") in SERVICE_TYPES} \
                if isinstance(sp.traffic, HistoricalTraffic) else set()
            self.metrics = Metrics(sp.domain, sp.own.params.length_m.value, sp.own.params.beam_m.value, svc)
            if isinstance(sp.traffic, HistoricalTraffic):
                sp.traffic.delay, sp.traffic.rate = {}, {}
            self._last_dec_key = None
            self._last_levels: dict[str, str] = {}
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in sp.session_id)
            self.log_path = self.log_dir / f"{safe}_{stamp}.jsonl"
            self._log({"event": "reset", "session": sp.session_id, "mode": sp.mode, "origin": sp.origin, "seed": sp.seed,
                       "dt_s": sp.dt_s, "ai_enabled": sp.ai_enabled, "config_version": CONFIG_VERSION,
                       "own_params": sp.own.params.describe(), "domain": sp.domain.to_dict(), "meta": sp.meta})
            self._wall_anchor = None
            self._record(0.0)

    def set_ai(self, enabled: bool) -> None:
        with self.lock:
            self.spec.ai_enabled = enabled
            self._log({"event": "ai_toggle", "enabled": enabled})

    def _log(self, rec: dict) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"wall_utc": datetime.now(timezone.utc).isoformat(), "t": getattr(self, "t", 0.0), **rec},
                               default=str) + "\n")

    # ---------------- state access ----------------
    def own_vessel(self, t: float | None = None) -> VesselState | None:
        sp, t = self.spec, self.t if t is None else t
        if sp.own.simulated:
            s = self.own_state
            lat, lon = sp.proj.to_latlon(s.x, s.y)
            return VesselState(vessel_id=sp.own.vessel_id, t=t, lat=float(lat), lon=float(lon), sog_kn=s.u / KN, cog_deg=s.psi,
                               heading_deg=s.psi, rot_deg_min=s.r * 60, is_own_ship=True, name=sp.own.name, dims=sp.own.dims,
                               source=sp.origin if sp.origin != "official" else "official", quality="simulated",
                               ship_type=sp.own.ship_type, track_id=sp.own.track_id, ship_class="tanker")
        st = sp.traffic.state_of(sp.own.vessel_id, t)
        if st is None:
            return None
        return st.model_copy(update={"is_own_ship": True, "name": sp.own.name})

    def own(self) -> VesselState | None:
        return self.own_vessel()

    def targets(self, t: float | None = None) -> list[VesselState]:
        t = self.t if t is None else t
        tr = self.spec.traffic
        if isinstance(tr, HistoricalTraffic):
            return tr.states_at(t, exclude=self.spec.own.vessel_id)  # own track is never its own target
        return tr.states_at(t)

    def _kin(self, v: VesselState) -> OwnKin:
        sp = self.spec
        if sp.own.simulated:
            s = self.own_state
            return OwnKin(s.x, s.y, s.psi, s.r, s.u, "simulated")
        x, y = sp.proj.to_xy(v.lat, v.lon)
        crs = v.heading_deg if v.heading_deg is not None else v.cog_deg
        return OwnKin(float(x), float(y), crs or 0.0, (v.rot_deg_min or 0.0) / 60, (v.sog_kn or 0.0) * KN, v.quality,
                      course_known=crs is not None, speed_known=v.sog_kn is not None, cog=v.cog_deg)

    def _targets_arr(self, tgts: list[VesselState]) -> Targets:
        p = self.spec.proj
        xy = [p.to_xy(v.lat, v.lon) for v in tgts]
        f = lambda vals: np.array([np.nan if a is None else a for a in vals], dtype=float)  # noqa: E731
        return Targets(
            ids=[v.vessel_id for v in tgts], x=np.array([float(a) for a, _ in xy]), y=np.array([float(b) for _, b in xy]),
            cog=f([v.cog_deg if v.cog_deg is not None else v.heading_deg for v in tgts]), sog=f([v.sog_kn for v in tgts]),
            rot=f([v.rot_deg_min for v in tgts]), length=f([v.dims.length_m if v.dims else None for v in tgts]),
            quality=[v.quality for v in tgts], age=f([v.age_s or 0.0 for v in tgts]), names=[v.name or v.vessel_id for v in tgts])

    def _tarr(self, t: float | None = None) -> tuple[Targets, np.ndarray, np.ndarray]:
        """Vectorized targets (hot path): Targets + heading array + beam array."""
        t = self.t if t is None else t
        a = self.spec.traffic.arrays_at(t, exclude=self.spec.own.vessel_id)
        x, y = self.spec.proj.to_xy(a.lat, a.lon)
        x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
        cog = np.where(np.isnan(a.cog), a.hdg, a.cog)
        psi = np.nan_to_num(np.where(np.isnan(a.hdg), cog, a.hdg), nan=0.0)
        tg = Targets(ids=a.ids, x=x, y=y, cog=cog, sog=a.sog, rot=a.rot, length=a.length, quality=a.quality, age=a.age, names=a.names)
        return tg, psi, a.beam

    def _route_ref(self, x: float, y: float) -> tuple[float, float, float | None]:
        """(base course, reference speed kn, xte) from the planned route."""
        sp = self.spec.own
        if sp.route is None:
            return sp.base_course, sp.u_ref_kn, None
        s, xte, _ = sp.route.project(np.array([x]), np.array([y]))
        return float(sp.route.course_at(s)[0]), float(sp.route.speed_at(s, sp.u_ref_kn)[0]), float(xte[0])

    # ---------------- stepping ----------------
    def step(self, n: int = 1) -> None:
        with self.lock:
            sp = self.spec
            dt = sp.dt_s
            for _ in range(n):
                if self.t >= sp.duration_s - 1e-9 or self.status == SimStatus.finished:
                    self._finish()
                    break
                ov = self.own_vessel()
                if ov is None:  # historical own ship left the data window
                    self._finish("own ship has no data")
                    break
                kin = self._kin(ov)
                base, uref, _ = self._route_ref(kin.x, kin.y)
                use_captain = self.spec.ai_enabled or not sp.own.simulated
                if use_captain:
                    d = self.captain.decide(kin, self._tarr()[0], self.t, sp.own.route, self.mapview, base, uref,
                                            sp.context_rules, advisory=not sp.own.simulated)
                    self._audit_decision(d)
                if sp.own.simulated:
                    if self.spec.ai_enabled:
                        psi_c, u_c, emer = self.captain.command(sp.own.route, kin.x, kin.y, base, uref)
                    else:
                        psi_c, u_c, emer = self._route_follow(kin.x, kin.y, base), uref, False
                    self.own_state = step(self.own_state, psi_c, u_c * KN, sp.own.params, dt, emer, sp.current_en)
                if sp.reactive_targets and isinstance(sp.traffic, HistoricalTraffic):
                    self._react(kin, dt)
                self.t = round(self.t + dt, 9)
                self._record(dt)
                if sp.own.simulated and sp.own.route is not None:
                    s, _, _ = sp.own.route.project(np.array([self.own_state.x]), np.array([self.own_state.y]))
                    if s[0] >= sp.own.route.length - max(50.0, sp.own.params.length_m.value / 2):
                        self.metrics.route_completed_t = self.t
                        self._finish("route completed")
                        break

    REACT_RANGE_M = 1852.0
    REACT_TCPA_S = 180.0
    REACT_FACTOR = 0.4  # a yielding target proceeds on its recorded path at 40 % of its recorded speed
    REACT_MAX_DELAY_S = 600.0

    def _react(self, kin, dt: float) -> None:
        """Reactive-target ASSUMPTION: a moving historical target predicted (linear CPA) to pass closer than
        max(150 m, own length) to the simulated own ship within 180 s yields by slowing down on its own recorded
        path (time delay); it resumes recorded timing (no catch-up) once clear. Applied identically to every variant."""
        tr = self.spec.traffic
        tg, _, _ = self._tarr()
        if not len(tg.ids):
            return
        L = self.spec.own.params.length_m.value
        vo = np.array([kin.u * np.sin(np.radians(kin.course)), kin.u * np.cos(np.radians(kin.course))])
        rx, ry = tg.x - kin.x, tg.y - kin.y
        sog = np.nan_to_num(tg.sog, nan=0.0) * KN
        cog = np.radians(np.nan_to_num(tg.cog, nan=0.0))
        wx, wy = sog * np.sin(cog) - vo[0], sog * np.cos(cog) - vo[1]
        ww = np.maximum(wx * wx + wy * wy, 1e-9)
        tc = -(rx * wx + ry * wy) / ww
        cpa = np.hypot(rx + wx * np.clip(tc, 0, None), ry + wy * np.clip(tc, 0, None))
        yield_ = (np.hypot(rx, ry) < self.REACT_RANGE_M) & (tc > 0) & (tc < self.REACT_TCPA_S) & (cpa < max(150.0, L)) & (sog > 0.5 * KN)
        new_rate = {}
        for k, vid in enumerate(tg.ids):
            if yield_[k] and tr.delay.get(vid, 0.0) < self.REACT_MAX_DELAY_S:
                tr.delay[vid] = tr.delay.get(vid, 0.0) + (1.0 - self.REACT_FACTOR) * dt
                new_rate[vid] = self.REACT_FACTOR
        if new_rate.keys() - set(tr.rate):
            self.metrics.reactive_yields += len(new_rate.keys() - set(tr.rate))
        tr.rate = new_rate

    def _route_follow(self, x, y, base):
        sp = self.spec.own
        if sp.route is None:
            return base
        look = self.spec.captain_cfg.lookahead_L * sp.params.length_m.value + 200
        return float(sp.route.pursuit(np.array([x]), np.array([y]), look)[0][0])

    def _finish(self, why: str = "duration reached") -> None:
        if self.status != SimStatus.finished:
            self.status = SimStatus.finished
            self.status_note = "BİTTİ: " + self.FINISH_TR.get(why, why)
            self._log({"event": "finished", "reason": why, "metrics": self.metrics.summary()})

    def _audit_decision(self, d: CaptainDecision) -> None:
        # identity of a manoeuvre = action + offset (+ commanded speed reduction); the route's reference speed
        # varies continuously and must not count as a new decision
        key = (d.action.replace("resume_route", "keep_course"), d.course_offset_deg, self.captain.active.dspeed)
        if key == self._last_dec_key:
            return
        self._last_dec_key = key
        if self.audit:
            self.metrics.manoeuvre_changes += 1
        if d.action == "emergency":
            self.metrics.emergencies += 1
        if d.warnings:
            self.metrics.emergency_warnings += 1
        rec = {"t": d.t, "type": "decision", "action": d.action, "offset_deg": d.course_offset_deg, "target_sog_kn": d.target_sog_kn,
               "situation": d.situation, "why": d.why_it_matters, "rules": d.rules, "selected_reason": d.selected_reason,
               "rejected": [r.model_dump() for r in d.rejected], "confidence": d.confidence, "warnings": d.warnings,
               "advisory_only": d.advisory_only}
        self.audit.append(rec)
        act = {"keep_course": NavAction.keep, "resume_route": NavAction.keep, "slow_down": NavAction.slow_down,
               "emergency": NavAction.stop, "insufficient_data": NavAction.keep}.get(
            d.action, NavAction.alter_starboard if "starboard" in d.action else NavAction.alter_port)
        self.decisions.append(NavigationDecision(t=d.t, vessel_id=self.spec.own.vessel_id, action=act, target_heading_deg=d.target_heading_deg,
                                                 target_sog_kn=d.target_sog_kn, rationale=d.selected_reason, rule_refs=d.rules))
        self._log({"event": "decision", **rec})

    def _record(self, dt: float) -> None:
        """Metrics + risk timeline at current t (identical for every mode)."""
        sp = self.spec
        ov = self.own_vessel()
        if ov is None:
            return
        kin = self._kin(ov)
        tg, psi_all, beam_all = self._tarr()
        near = np.hypot(tg.x - kin.x, tg.y - kin.y) <= sp.captain_cfg.consider_range_m
        tg_n = tg.subset(near)
        ass = self.captain.assess(kin, tg_n, self.t, sp.own.route)
        max_risk = max((a.risk_score for a in ass), default=0.0)
        _, _, xte = self._route_ref(kin.x, kin.y)
        if not sp.own.simulated and sp.own.route is not None:
            xte = None  # historical own defines the route itself
        map_known = None
        if sp.nmap is not None:
            map_known = sp.nmap.point_status(ov.lat, ov.lon).coverage == "known"
        elif sp.origin == "official":
            map_known = False
        self.metrics.update(self.t, dt, (kin.x, kin.y), kin.psi, tg_n.x, tg_n.y, psi_all[near], tg_n.length, beam_all[near],
                            tg_n.ids, max_risk, xte, map_known, tg_n.quality)
        lvl_now = {a.target_id: a.risk_level.value for a in ass if a.risk_level.value in ("medium", "high", "critical")}
        for tid, lv in lvl_now.items():
            if self._last_levels.get(tid) != lv:
                self.audit.append({"t": self.t, "type": "risk", "target": tid, "level": lv})
        self._last_levels = lvl_now
        step_n = int(round(self.t / sp.dt_s))
        if step_n % max(1, int(round(5.0 / sp.dt_s))) == 0:
            md = min((a.range_m for a in ass), default=None)
            self.timeline.append({"t": self.t, "max_risk": round(max_risk, 3), "min_range_m": None if md is None else round(md, 1),
                                  "n_targets": len(ass), "lat": round(ov.lat, 6), "lon": round(ov.lon, 6),
                                  "xte_m": None if xte is None else round(xte, 1)})

    # ---------------- clock ----------------
    def play(self, speed_factor: float | None = None) -> None:
        with self.lock:
            if speed_factor:
                self.speed_factor = max(0.1, min(120.0, speed_factor))
            if self.status in (SimStatus.ready, SimStatus.paused):
                self.status = SimStatus.running
                self._wall_anchor, self._sim_anchor = time.monotonic(), self.t
                self.status_note = None
                self._log({"event": "play", "speed_factor": self.speed_factor})

    def pause(self) -> None:
        with self.lock:
            self.advance()
            if self.status == SimStatus.running:
                self.status = SimStatus.paused
                self.status_note = "DURAKLATILDI: kullanıcı"
                self._log({"event": "pause"})

    def advance(self) -> None:
        with self.lock:
            if self.status != SimStatus.running or self._wall_anchor is None:
                return
            target = self._sim_anchor + (time.monotonic() - self._wall_anchor) * self.speed_factor
            n = int((target - self.t) / self.spec.dt_s + 1e-9)
            if n > 0:
                # P4 fix: bounded work per request (a frame poll used to compute up to 600 steps synchronously,
                # which froze the UI and looked like an unexplained pause). Lag is reported, physics never skipped.
                cap = self.MAX_STEPS_PER_ADVANCE
                self.step(min(n, cap))
                if self.status == SimStatus.running and n > cap:
                    self._wall_anchor, self._sim_anchor = time.monotonic(), self.t
                    self.status_note = (f"HIZ SINIRLI: hesaplama istenen {self.speed_factor:g}× hızı yakalayamıyor; "
                                        "simülasyon daha yavaş ilerliyor (adım atlanmaz)")
                elif self.status == SimStatus.running:
                    self.status_note = None

    MAX_STEPS_PER_ADVANCE = 120
    FINISH_TR = {"duration reached": "süre doldu", "route completed": "rota tamamlandı (çıkışa ulaşıldı)",
                 "own ship has no data": "kendi geminin kaydı bitti (veri penceresi dışı)"}

    def clock(self) -> SimClockState:
        return SimClockState(t=self.t, dt_s=self.spec.dt_s, duration_s=self.spec.duration_s, speed_factor=self.speed_factor,
                             status=self.status, epoch_utc=self.spec.epoch_utc, note=getattr(self, "status_note", None))

    # ---------------- frame ----------------
    def frame(self) -> VizFrame:
        with self.lock:
            self.advance()
            sp = self.spec
            own = self.own_vessel()
            vessels: list[VesselState] = []
            cpa: list[CpaResult] = []
            ass = []
            if own is not None:
                kin = self._kin(own)
                tg, _, _ = self._tarr()
                rng = np.hypot(tg.x - kin.x, tg.y - kin.y)
                in_view = {tid for tid, r in zip(tg.ids, rng) if r <= sp.view_range_m}
                tr = sp.traffic
                if isinstance(tr, HistoricalTraffic):
                    tgts = [st for st in (tr.state_of(v, self.t) for v in tg.ids if v in in_view) if st is not None]
                else:
                    tgts = [v for v in self.targets() if v.vessel_id in in_view]
                vessels = [own] + tgts
                near = rng <= sp.captain_cfg.consider_range_m
                near_ids = {tid for tid, m in zip(tg.ids, near) if m}
                ass = self.captain.assess(kin, tg.subset(near), self.t, sp.own.route)
                cpa = [CpaResult(own_id=own.vessel_id, target_id=a.target_id, t=self.t, range_m=a.range_m, bearing_deg=a.bearing_deg,
                                 cpa_m=a.cpa_m, tcpa_s=a.tcpa_s, diverging=a.tcpa_s < 0) for a in ass]
                near_v = [own] + [v for v in tgts if v.vessel_id in near_ids]
            else:
                near_v = []
            risks = self._map_checks(near_v)
            for a in ass:
                if a.risk_level.value in ("medium", "high", "critical"):
                    risks.append(RiskEvent(t=self.t, kind=RiskKind.collision, level=a.risk_level, score=a.risk_score,
                                           vessel_id=sp.own.vessel_id, other_id=a.target_id,
                                           message=f"{a.encounter}: CPA {a.cpa_m:.0f} m, TCPA {a.tcpa_s:.0f} s"))
            show_captain = sp.ai_enabled or not sp.own.simulated
            preds = self._predictions(own, kin, tg, ass) if own is not None else []
            return VizFrame(t=self.t, clock=self.clock(), vessels=vessels, cpa=cpa, risks=risks, decisions=self.decisions[-10:],
                            origin=sp.origin, mode=sp.mode, notice=sp.notice, assessments=ass,
                            captain=self.captain.last if show_captain else None, metrics=self.metrics.summary(),
                            predictions=preds, environment=self.environment())

    def environment(self) -> dict:
        sp = self.spec
        if sp.nmap is not None:
            mp = {"status": "known" if not sp.nmap.synthetic else "synthetic", "source": "synthetic map (SYNTHETIC)" if sp.nmap.synthetic else "official map"}
        elif sp.basemap is not None:
            mp = {"status": "land_only", "source": "OSM kıyı çizgisi (görsel; resmi harita değil)"}
        else:
            mp = {"status": "unknown", "source": None}
        depth_known = sp.nmap is not None and bool(sp.nmap.by_layer.get("depth"))
        cur = None if sp.current_en is None else {"east_mps": sp.current_en[0], "north_mps": sp.current_en[1],
                                                   "speed_kn": round(float(np.hypot(*sp.current_en)) / KN, 2),
                                                   "set_deg": round(float(np.degrees(np.arctan2(*sp.current_en))) % 360, 1)}
        return {"map": mp, "depth": "known" if depth_known else "unknown",
                "current": {"status": "input" if cur else "unknown", "source": sp.current_source, "value": cur},
                "wind": {"status": "unknown", "source": None}}

    def _predictions(self, own: VesselState, kin, tg, ass) -> list[dict]:
        """Predicted paths with an ASSUMED uncertainty radius for the own ship (plan / route-following) and for
        targets at medium risk or above (max 8). Display only: risk scoring uses the same predictors."""
        from ..risk.scoring import position_uncertainty_m, predict_ctrv
        sp = self.spec
        taus = np.arange(0.0, 601.0, 30.0)
        out = []
        po = self.captain.predict_own_along_route(kin, sp.own.route, taus)
        if po is None:
            c = np.radians(kin.course)
            po = (kin.x + kin.u * np.sin(c) * taus, kin.y + kin.u * np.cos(c) * taus)
        ru = 10.0 + 0.03 * kin.u * taus  # own-model error (assumed 3 % of distance run)
        lat, lon = sp.proj.to_latlon(po[0], po[1])
        out.append({"id": own.vessel_id, "kind": "own", "level": None,
                    "pts": [[round(float(a), 6), round(float(b), 6), float(t), round(float(r), 1)] for a, b, t, r in zip(lat, lon, taus, ru)]})
        rank = sorted([a for a in ass if a.risk_level.value in ("medium", "high", "critical")], key=lambda a: -a.risk_score)[:8]
        idx = {tid: i for i, tid in enumerate(tg.ids)}
        for a in rank:
            i = idx.get(a.target_id)
            if i is None:
                continue
            X, Y = predict_ctrv(tg.x[i:i + 1], tg.y[i:i + 1], tg.cog[i:i + 1], tg.sog[i:i + 1], tg.rot[i:i + 1], taus)
            r = position_uncertainty_m(tg.sog[i], taus, tg.age[i])
            la, lo = sp.proj.to_latlon(X[0], Y[0])
            out.append({"id": a.target_id, "kind": "target", "level": a.risk_level.value,
                        "pts": [[round(float(p), 6), round(float(q), 6), float(t), round(float(rr), 1)] for p, q, t, rr in zip(la, lo, taus, r)]})
        return out

    def _map_checks(self, vessels: list[VesselState]) -> list[RiskEvent]:
        out: list[RiskEvent] = []
        nmap = self.spec.nmap
        bm = self.spec.basemap
        for v in vessels:
            if nmap is None and bm is not None:
                if not bool(bm.covered(v.lat, v.lon)[0]):
                    out.append(RiskEvent(t=self.t, kind=RiskKind.coverage, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                         message="Kıyı altlığı kapsamı dışı: karaya oturma riski BİLİNMİYOR"))
                elif bool(bm.on_land(v.lat, v.lon)[0]):
                    out.append(RiskEvent(t=self.t, kind=RiskKind.grounding, level=RiskLevel.critical, vessel_id=v.vessel_id,
                                         message="Konum OSM kara poligonu içinde (görsel kıyı çizgisi, resmi harita değil)"))
                else:
                    out.append(RiskEvent(t=self.t, kind=RiskKind.grounding, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                         message="Suda (OSM kıyı çizgisi) ama derinlik verisi yok: karaya oturma riski BİLİNMİYOR"))
                continue
            if nmap is None:
                out.append(RiskEvent(t=self.t, kind=RiskKind.coverage, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                     message="No nautical map loaded: grounding risk UNKNOWN"))
                continue
            ps = nmap.point_status(v.lat, v.lon)
            if ps.coverage == "unknown":
                out.append(RiskEvent(t=self.t, kind=RiskKind.coverage, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                     message="Position outside map coverage: treated as UNKNOWN, not safe"))
            elif ps.on_land:
                out.append(RiskEvent(t=self.t, kind=RiskKind.grounding, level=RiskLevel.critical, vessel_id=v.vessel_id,
                                     message="Position on land polygon"))
            elif ps.depth_m is None:
                out.append(RiskEvent(t=self.t, kind=RiskKind.grounding, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                     message="No charted depth at position: UNKNOWN"))
            elif v.dims and v.dims.draught_m is not None and ps.depth_m < v.dims.draught_m:
                out.append(RiskEvent(t=self.t, kind=RiskKind.grounding, level=RiskLevel.critical, vessel_id=v.vessel_id,
                                     message=f"Charted depth {ps.depth_m:.1f} m < draught {v.dims.draught_m:.1f} m"))
            if ps.coverage == "known" and ps.in_separation_zone:
                out.append(RiskEvent(t=self.t, kind=RiskKind.obstacle, level=RiskLevel.medium, vessel_id=v.vessel_id,
                                     message="Inside TSS separation zone"))
            for o in ps.near_obstacles:
                out.append(RiskEvent(t=self.t, kind=RiskKind.obstacle, level=RiskLevel.high, vessel_id=v.vessel_id,
                                     other_id=o, message=f"Near charted obstacle {o}"))
        return out

    def utc_at(self, t: float) -> datetime:
        return self.spec.epoch_utc + timedelta(seconds=t)

    def run_to_end(self, max_steps: int = 1_000_000) -> dict:
        with self.lock:
            n = 0
            while self.status != SimStatus.finished and n < max_steps:
                self.step(1)
                n += 1
            return self.metrics.summary()


# ---------------------------------------------------------------------------
# synthetic scenario builder (P1 compatible constructor)
# ---------------------------------------------------------------------------
def synthetic_spec(scenario: Scenario, nmap: NauticalMap | None, ai_enabled: bool = False, profile: dict | None = None) -> SessionSpec:
    own_v = next((v for v in scenario.vessels if v.is_own_ship), scenario.vessels[0])
    others = [v for v in scenario.vessels if v is not own_v]
    ini = own_v.initial
    proj = LocalProjection(ini.lat, ini.lon)
    dims = own_v.dims or ini.dims or VesselDimensions()
    params = TankerParams.from_sources(dims.length_m, dims.beam_m, dims.draught_m, profile)
    crs = ini.cog_deg if ini.cog_deg is not None else (ini.heading_deg or 0.0)
    sog = ini.sog_kn or 0.0
    if own_v.route:
        xy = np.array([proj.to_xy(a, b) for a, b in own_v.route], dtype=float)
        route = Route(np.vstack([[0.0, 0.0], xy]))
    else:  # straight planned track along the initial course, long enough for the whole scenario
        d = max(sog * KN * scenario.duration_s * 1.5, 2000.0)
        route = Route(np.array([[0.0, 0.0], [d * np.sin(np.radians(crs)), d * np.cos(np.radians(crs))]]))
    init = ShipState(0.0, 0.0, crs, 0.0, sog * KN)
    tgt_states = [v.initial.model_copy(update={"vessel_id": v.vessel_id, "name": v.name or v.initial.name,
                                               "dims": v.dims or v.initial.dims, "source": scenario.origin}) for v in others]
    rules = ["COLREG-9"]
    if nmap is not None and nmap.by_layer.get("tss_lane"):
        rules.append("COLREG-10")
    return SessionSpec(
        session_id=scenario.scenario_id, title=scenario.title, mode="synthetic_sim", origin=scenario.origin,
        epoch_utc=scenario.epoch_utc, duration_s=scenario.duration_s, dt_s=scenario.dt_s, seed=scenario.seed,
        own=OwnSpec(own_v.vessel_id, own_v.name or ini.name, params, dims, True, init, route, crs, sog),
        traffic=ConstantVelocityTraffic(tgt_states, proj), proj=proj, nmap=nmap, ai_enabled=ai_enabled,
        context_rules=rules, notice="SENTETİK SENARYO — gerçek trafik/coğrafya değildir",
        meta={"scenario_title": scenario.title})


class SimSession(Session):
    """P1-compatible: SimSession(scenario, nmap, log_dir[, ai_enabled])."""

    def __init__(self, scenario: Scenario, nmap: NauticalMap | None, log_dir: Path, dynamics=None, controller=None,
                 ai_enabled: bool = False, profile: dict | None = None):
        super().__init__(synthetic_spec(scenario, nmap, ai_enabled, profile), log_dir)
