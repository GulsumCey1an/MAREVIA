"""Deterministic fixed-step simulation session.

P1 scope: constant-velocity kinematic propagation of every vessel (NO AI captain, NO ship dynamics yet —
those plug in via the `Controller`/`Dynamics` protocols in P2). Every frame computes exact CPA/TCPA and
factual map checks (land / unknown coverage / charted depth vs draught). Each session writes a JSONL log.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from ..config import CONFIG_VERSION
from ..core.geo import LocalProjection, velocity_en
from ..core.models import (NavigationDecision, RiskEvent, RiskKind, RiskLevel, Scenario, SimClockState, SimStatus,
                           VesselState, VizFrame)
from ..geo.nautical_map import NauticalMap
from ..risk.cpa import compute_cpa


class Dynamics(Protocol):
    def step(self, s: VesselState, dt: float, cmd: NavigationDecision | None) -> VesselState: ...


class Controller(Protocol):
    def decide(self, own: VesselState, others: list[VesselState], t: float) -> NavigationDecision | None: ...


class ConstantVelocity:
    def step(self, s: VesselState, dt: float, cmd: NavigationDecision | None = None) -> VesselState:
        proj = LocalProjection(s.lat, s.lon)
        ve, vn = velocity_en(s.sog_kn or 0.0, s.cog_deg if s.cog_deg is not None else (s.heading_deg or 0.0))
        lat, lon = proj.to_latlon(ve * dt, vn * dt)
        return s.model_copy(update={"t": s.t + dt, "lat": float(lat), "lon": float(lon)})


class SimSession:
    def __init__(self, scenario: Scenario, nmap: NauticalMap | None, log_dir: Path,
                 dynamics: Dynamics | None = None, controller: Controller | None = None):
        self.scenario = scenario
        self.nmap = nmap
        self.dynamics = dynamics or ConstantVelocity()
        self.controller = controller
        self.log_dir = log_dir
        self.lock = threading.RLock()
        self.speed_factor = 1.0
        self._wall_anchor: float | None = None
        self._sim_anchor = 0.0
        self.reset()

    # ----- state -----
    def reset(self) -> None:
        with self.lock:
            self.t = 0.0
            self.status = SimStatus.ready
            self.states = {v.vessel_id: v.initial.model_copy(update={
                "t": 0.0, "is_own_ship": v.is_own_ship, "name": v.name or v.initial.name,
                "dims": v.dims or v.initial.dims, "source": self.scenario.origin}) for v in self.scenario.vessels}
            self.decisions: list[NavigationDecision] = []
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            self.log_path = self.log_dir / f"{self.scenario.scenario_id}_{stamp}.jsonl"
            self._log({"event": "reset", "scenario": self.scenario.scenario_id, "origin": self.scenario.origin,
                       "seed": self.scenario.seed, "dt_s": self.scenario.dt_s, "config_version": CONFIG_VERSION})
            self._wall_anchor = None

    def _log(self, rec: dict) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"wall_utc": datetime.now(timezone.utc).isoformat(), "t": self.t, **rec}) + "\n")

    def step(self, n: int = 1) -> None:
        with self.lock:
            dt = self.scenario.dt_s
            for _ in range(n):
                if self.t >= self.scenario.duration_s - 1e-9:
                    self.status = SimStatus.finished
                    self._log({"event": "finished"})
                    break
                own = self.own()
                if self.controller and own:
                    d = self.controller.decide(own, [s for s in self.states.values() if not s.is_own_ship], self.t)
                    if d:
                        self.decisions.append(d)
                        self._log({"event": "decision", **d.model_dump(mode="json")})
                for vid, s in list(self.states.items()):
                    self.states[vid] = self.dynamics.step(s, dt, None)
                self.t = round(self.t + dt, 9)

    def play(self, speed_factor: float | None = None) -> None:
        with self.lock:
            if speed_factor:
                self.speed_factor = max(0.1, min(100.0, speed_factor))
            if self.status in (SimStatus.ready, SimStatus.paused):
                self.status = SimStatus.running
                self._wall_anchor, self._sim_anchor = time.monotonic(), self.t
                self._log({"event": "play", "speed_factor": self.speed_factor})

    def pause(self) -> None:
        with self.lock:
            self.advance()
            if self.status == SimStatus.running:
                self.status = SimStatus.paused
                self._log({"event": "pause"})

    def advance(self) -> None:
        """Catch simulation up to wall clock (fixed dt steps => deterministic trajectory)."""
        with self.lock:
            if self.status != SimStatus.running or self._wall_anchor is None:
                return
            target = self._sim_anchor + (time.monotonic() - self._wall_anchor) * self.speed_factor
            n = int((target - self.t) / self.scenario.dt_s + 1e-9)
            if n > 0:
                self.step(min(n, 10_000))

    def own(self) -> VesselState | None:
        return next((s for s in self.states.values() if s.is_own_ship), None)

    def clock(self) -> SimClockState:
        return SimClockState(t=self.t, dt_s=self.scenario.dt_s, duration_s=self.scenario.duration_s,
                             speed_factor=self.speed_factor, status=self.status, epoch_utc=self.scenario.epoch_utc)

    def frame(self) -> VizFrame:
        with self.lock:
            self.advance()
            vessels = list(self.states.values())
            own = self.own()
            cpa = [compute_cpa(own, v) for v in vessels if own and v.vessel_id != own.vessel_id]
            risks = self._map_checks(vessels)
            return VizFrame(t=self.t, clock=self.clock(), vessels=vessels, cpa=cpa, risks=risks,
                            decisions=self.decisions[-10:], origin=self.scenario.origin)

    def _map_checks(self, vessels: list[VesselState]) -> list[RiskEvent]:
        out: list[RiskEvent] = []
        for v in vessels:
            if self.nmap is None:
                out.append(RiskEvent(t=self.t, kind=RiskKind.coverage, level=RiskLevel.unknown, vessel_id=v.vessel_id,
                                     message="No nautical map loaded: grounding risk UNKNOWN"))
                continue
            ps = self.nmap.point_status(v.lat, v.lon)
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
        return self.scenario.epoch_utc + timedelta(seconds=t)
