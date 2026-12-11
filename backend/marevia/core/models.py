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
    # P2: how this state was obtained. measured = AIS sample at this time; interpolated = between two
    # samples (gap <= limit); stale = last sample older than stale limit (position frozen, NOT extrapolated);
    # simulated = produced by the simulator (dynamics model)
    quality: Literal["measured", "interpolated", "stale", "simulated"] = "simulated"
    age_s: float | None = None  # seconds since the AIS sample this state is based on
    track_id: str | None = None  # official dataset track identifier (pseudonymous; no MMSI)
    ship_class: str | None = None  # tanker | non_tanker | unknown | invalid


class ScenarioVessel(BaseModel):
    vessel_id: str
    name: str | None = None
    is_own_ship: bool = False
    initial: VesselState
    dims: VesselDimensions | None = None
    route: list[tuple[float, float]] | None = None  # [(lat, lon), ...] planned route (own ship)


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
    note: str | None = None  # why the clock is in its state (user pause, finish reason, cannot keep up)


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


SessionMode = Literal["synthetic_sim", "historical_replay", "counterfactual"]


class TargetAssessment(BaseModel):
    target_id: str
    range_m: float
    bearing_deg: float
    relative_bearing_deg: float
    cpa_m: float
    tcpa_s: float
    predicted_min_dist_m: float | None = None  # from curved (CTRV) prediction over the horizon
    predicted_t_min_s: float | None = None
    domain_index: float | None = None  # <1 => predicted intrusion into own safety domain
    encounter: str  # head_on | crossing_give_way | crossing_stand_on | overtaking | overtaken | stationary | none | unknown
    own_role: str  # give_way | stand_on | both_give_way | none | unknown
    rules: list[str] = []
    risk_score: float = Field(ge=0, le=1)
    risk_level: RiskLevel
    data_quality: str
    uncertain: bool = False
    note: str | None = None


class RejectedOption(BaseModel):
    label: str
    cost: float | None  # None = not eligible in this situation
    reason: str


class CaptainDecision(BaseModel):
    t: float
    action: str  # keep_course | alter_starboard | alter_port | slow_down | alter_starboard_slow | alter_port_slow | emergency | insufficient_data | resume_route
    course_offset_deg: float
    target_heading_deg: float | None
    target_sog_kn: float | None
    situation: str
    why_it_matters: str
    rules: list[str]
    selected_reason: str
    rejected: list[RejectedOption] = []
    confidence: float = Field(ge=0, le=1)
    confidence_factors: dict[str, float] = {}
    uncertainties: list[str] = []
    warnings: list[str] = []
    advisory_only: bool = False  # True in historical replay: the recorded ship did NOT follow this
    prediction: list[dict] = []  # predicted risk timeline for the selected plan [{tau, risk, min_dist_m}]
    cost: float | None = None
    # P3: is any evaluated manoeuvre demonstrably safe? clear | marginal | no_safe_option | no_risk
    safety_status: str = "no_risk"
    safety_note: str | None = None
    best_clearance_index: float | None = None  # best predicted min domain index over options WITHOUT contact/map hazard (None: no such option)
    selected_clearance_index: float | None = None  # predicted min domain index of the SELECTED plan (always computed)
    n_options: int = 0
    n_options_hazard_free: int = 0  # options without predicted contact or map hazard


class VizFrame(BaseModel):
    """Single synchronized frame consumed by both 2D map and 3D bridge view."""
    t: float
    clock: SimClockState
    vessels: list[VesselState]
    cpa: list[CpaResult] = []
    risks: list[RiskEvent] = []
    decisions: list[NavigationDecision] = []
    origin: DataOrigin
    mode: SessionMode = "synthetic_sim"
    notice: str | None = None
    assessments: list[TargetAssessment] = []
    captain: CaptainDecision | None = None
    metrics: dict | None = None
    # P3: predicted trajectories with uncertainty radius [{id, kind: own|target, level, pts: [[lat, lon, tau_s, r_m]]}]
    predictions: list[dict] = []
    environment: dict | None = None  # map / depth / current / wind status with source labels
