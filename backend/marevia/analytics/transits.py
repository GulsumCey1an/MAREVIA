"""South->north Bosphorus transit candidates from trajectory evidence.

Gates were calibrated on the official v1.0 tanker positions (20-day sample): tanker traffic crosses
lat 41.015 at lon ~28.99-29.00 and lat 41.200 at lon ~29.105-29.113. They are evidence gates for
transit detection ONLY (not navigational geometry; not used for grounding safety).

Classification (never claims more than the evidence shows):
- "complete_by_gates": northbound crossing of the south gate, later northbound crossing of the north gate,
  duration plausible, no data gap > MAX_GAP_S between the gates, no unusable records in between.
- "partial": some evidence of northbound movement through the strait but criteria above not all met
  (reason list explains which).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from ..data.official_ais import OfficialStore, _haversine_np


@dataclass(frozen=True)
class Gate:
    name: str
    lat: float
    lon_min: float
    lon_max: float


SOUTH_GATE = Gate("south", 41.015, 28.975, 29.020)
NORTH_GATE = Gate("north", 41.200, 29.080, 29.140)
MAX_GAP_S = 600.0
MIN_DURATION_S = 20 * 60
MAX_DURATION_S = 4 * 3600
MIN_NORTHWARD_FRACTION = 0.8


@dataclass
class Transit:
    date: str
    track_id: int
    status: str  # complete_by_gates | partial
    reasons: list[str] = field(default_factory=list)
    t_south: float | None = None
    t_north: float | None = None
    duration_s: float | None = None
    max_gap_s: float | None = None
    northward_fraction: float | None = None
    n_points: int = 0
    sog_median: float | None = None
    spans_midnight: bool = False
    ship_type: int | None = None
    length_m: float | None = None
    beam_m: float | None = None
    draft_m: float | None = None
    ais_class: str | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in d.items()}


def gate_crossings(lat: np.ndarray, lon: np.ndarray, ts: np.ndarray, g: Gate) -> list[tuple[float, int]]:
    """Return (crossing time, direction +1 northbound / -1 southbound) where the segment crosses the gate
    latitude with interpolated longitude inside the gate band."""
    out = []
    if len(lat) < 2:
        return out
    a, b = lat[:-1] - g.lat, lat[1:] - g.lat
    idx = np.where((a < 0) & (b >= 0) | (a >= 0) & (b < 0))[0]
    for i in idx:
        f = (g.lat - lat[i]) / (lat[i + 1] - lat[i])
        lo = lon[i] + f * (lon[i + 1] - lon[i])
        if g.lon_min <= lo <= g.lon_max:
            out.append((float(ts[i] + f * (ts[i + 1] - ts[i])), 1 if lat[i + 1] > lat[i] else -1))
    return out


def classify_track(df: pd.DataFrame, date: str, track_id: int, static: dict, spans_midnight=False) -> Transit | None:
    """df: usable positions of one track sorted by ts. Returns None when there is no northbound gate evidence."""
    lat, lon, ts = df["lat"].to_numpy(), df["lon"].to_numpy(), df["ts"].to_numpy().astype(float)
    s = [c for c in gate_crossings(lat, lon, ts, SOUTH_GATE) if c[1] > 0]
    n = [c for c in gate_crossings(lat, lon, ts, NORTH_GATE) if c[1] > 0]
    if not s and not n:
        return None
    tr = Transit(date=date, track_id=int(track_id), status="partial", n_points=len(df), spans_midnight=spans_midnight,
                 **{k: static.get(k) for k in ("ship_type", "length_m", "beam_m", "draft_m", "ais_class")})
    if not s:
        tr.reasons.append("no_northbound_south_gate_crossing_in_data")
    if not n:
        tr.reasons.append("no_northbound_north_gate_crossing_in_data")
    if s and n:
        ts_s = s[0][0]
        later = [c for c in n if c[0] > ts_s]
        if not later:
            tr.reasons.append("north_gate_before_south_gate")
        else:
            ts_n = later[0][0]
            tr.t_south, tr.t_north, tr.duration_s = ts_s, ts_n, ts_n - ts_s
            seg = df[(df["ts"] >= ts_s - 120) & (df["ts"] <= ts_n + 120)]
            gaps = np.diff(seg["ts"].to_numpy().astype(float))
            tr.max_gap_s = float(gaps.max()) if len(gaps) else None
            dl = np.diff(seg["lat"].to_numpy())
            tr.northward_fraction = float((dl > 0).sum() / max(1, (dl != 0).sum()))
            tr.sog_median = float(seg["sog"].median()) if seg["sog"].notna().any() else None
            if tr.max_gap_s is None or tr.max_gap_s > MAX_GAP_S:
                tr.reasons.append(f"data_gap_over_{int(MAX_GAP_S)}s")
            if not MIN_DURATION_S <= tr.duration_s <= MAX_DURATION_S:
                tr.reasons.append("implausible_duration")
            if tr.northward_fraction < MIN_NORTHWARD_FRACTION:
                tr.reasons.append("non_monotonic_progress")
            if not tr.reasons:
                tr.status = "complete_by_gates"
    if tr.t_south is None and s:
        tr.t_south = s[0][0]
    if tr.t_north is None and n:
        tr.t_north = n[0][0]
    return tr


def _continuous(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Evidence-based cross-midnight link: next-day segment starts within MAX_GAP_S and is spatially reachable."""
    if a.empty or b.empty:
        return False
    la, lb = a.iloc[-1], b.iloc[0]
    dt = float(lb["ts"] - la["ts"])
    if not 0 < dt <= MAX_GAP_S:
        return False
    d = float(_haversine_np(la["lat"], la["lon"], lb["lat"], lb["lon"]))
    return d / dt * 3600 / 1852 < 30


def detect_day(store: OfficialStore, date: str, tankers_only: bool = True) -> list[Transit]:
    days = store.days()
    vs = store.vessels(date)
    if tankers_only:
        vs = vs[vs["type_class"] == "tanker"]
    vs = vs[vs["n_usable"] > 1]
    if vs.empty:
        return []
    pos = store.positions(date, track_ids=vs["track_id"].tolist())
    nxt = days[days.index(date) + 1] if date in days and days.index(date) + 1 < len(days) else None
    pos_next = store.positions(nxt, t1=_day_start(nxt) + 4 * 3600, track_ids=vs["track_id"].tolist()) if nxt else None
    prv = days[days.index(date) - 1] if date in days and days.index(date) > 0 else None
    pos_prev = store.positions(prv, t0=_day_start(date) - MAX_GAP_S, track_ids=vs["track_id"].tolist()) if prv else None
    out = []
    for tid, g in pos.groupby("track_id"):
        static = vs[vs["track_id"] == tid].iloc[0].to_dict()
        spans = False
        if pos_next is not None and g["ts"].iloc[-1] % 86400 > 86400 - MAX_GAP_S:
            h = pos_next[pos_next["track_id"] == tid]
            if _continuous(g, h):
                g = pd.concat([g, h], ignore_index=True)
                spans = True
        tr = classify_track(g, date, tid, static, spans)
        if tr is None:
            continue
        if (tr.status != "complete_by_gates" and not any(c[1] > 0 for c in gate_crossings(
                g["lat"].to_numpy(), g["lon"].to_numpy(), g["ts"].to_numpy().astype(float), SOUTH_GATE))
                and pos_prev is not None and _continuous(pos_prev[pos_prev["track_id"] == tid], g)):
            continue  # continuation of a passage linked to (and reported on) the previous day
        # a transit belongs to the day its south-gate crossing happened
        if tr.t_south is not None and _date_of(tr.t_south) != date:
            continue
        out.append(tr)
    return sorted(out, key=lambda t: (t.status != "complete_by_gates", t.t_south or 1e18))


def _day_start(date: str) -> float:
    return pd.Timestamp(date, tz="UTC").timestamp()


def _date_of(t: float) -> str:
    return pd.Timestamp(t, unit="s", tz="UTC").strftime("%Y-%m-%d")
