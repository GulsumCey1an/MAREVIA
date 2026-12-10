"""Canonical interfaces shared by all modules and the frontend (mirrored in frontend/src/api/types.ts).

Conventions (SI-nautical, fixed for the whole system):
- positions: WGS84 decimal degrees (lat, lon)
- speed: knots; course/heading: degrees true [0, 360)
- distances: metres internally; nautical miles only for display
- time: UTC, simulation time in seconds since scenario epoch
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

DataOrigin = Literal["official", "upload", "synthetic"]


class Provenance(BaseModel):
    origin: DataOrigin
    source_path: str
    sha256: str
    size_bytes: int
    registered_at: datetime
    dataset_version: str | None = None  # e.g. "v1.0", "v1.1", "final"
    note: str | None = None


class VesselDimensions(BaseModel):
    length_m: float | None = None
    beam_m: float | None = None
    draught_m: float | None = None
    # AIS reference-point offsets (A=bow, B=stern, C=port, D=starboard)
    to_bow_m: float | None = None
    to_stern_m: float | None = None
    to_port_m: float | None = None
    to_starboard_m: float | None = None


class VesselState(BaseModel):
    vessel_id: str  # MMSI as string, or scenario-local id
    t: float  # simulation seconds
    lat: float
    lon: float
    sog_kn: float | None = None
    cog_deg: float | None = None
    heading_deg: float | None = None
    rot_deg_min: float | None = None
    nav_status: int | None = None
    is_own_ship: bool = False
    name: str | None = None
    ship_type: int | None = None
    dims: VesselDimensions | None = None
    source: DataOrigin = "synthetic"


class ScenarioVessel(BaseModel):
    vessel_id: str
    name: str | None = None
    is_own_ship: bool = False
    initial: VesselState
    dims: VesselDimensions | None = None


class Scenario(BaseModel):
    scenario_id: str
    title: str
    origin: DataOrigin
    epoch_utc: datetime
    duration_s: float = Field(gt=0)
    dt_s: float = Field(default=1.0, gt=0)
    seed: int = 0
    vessels: list[ScenarioVessel]
    map_dataset_id: str | None = None
    description: str | None = None


class SimStatus(str, Enum):
    idle = "idle"
    ready = "ready"
    running = "running"
    paused = "paused"
    finished = "finished"


class SimClockState(BaseModel):
    t: float
    dt_s: float
    duration_s: float
    speed_factor: float
    status: SimStatus
    epoch_utc: datetime | None = None


class NavAction(str, Enum):
    keep = "keep_course"
    alter_starboard = "alter_starboard"
    alter_port = "alter_port"
    slow_down = "slow_down"
    stop = "stop"


class NavigationDecision(BaseModel):
    t: float
    vessel_id: str
    action: NavAction
    target_heading_deg: float | None = None
    target_sog_kn: float | None = None
    rationale: str
    rule_refs: list[str] = []  # e.g. ["COLREG-15", "TSS"]


class CpaResult(BaseModel):
    own_id: str
    target_id: str
    t: float
    range_m: float
    bearing_deg: float
    cpa_m: float
    tcpa_s: float  # negative => CPA already passed
    diverging: bool


class RiskLevel(str, Enum):
    none = "none"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"
    unknown = "unknown"  # e.g. outside map coverage — never treated as safe


class RiskKind(str, Enum):
    collision = "collision"
    grounding = "grounding"
    obstacle = "obstacle"
    coverage = "coverage"
    anomaly = "anomaly"


class RiskEvent(BaseModel):
    t: float
    kind: RiskKind
    level: RiskLevel
    score: float | None = Field(default=None, ge=0, le=1)
    vessel_id: str
    other_id: str | None = None
    message: str


class VizFrame(BaseModel):
    """Single synchronized frame consumed by both 2D map and 3D bridge view."""
    t: float
    clock: SimClockState
    vessels: list[VesselState]
    cpa: list[CpaResult] = []
    risks: list[RiskEvent] = []
    decisions: list[NavigationDecision] = []
    origin: DataOrigin
