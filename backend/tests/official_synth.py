"""SYNTHETIC test data in the official nested daily AIS shape (root: date/time_format/window/vessels[]; vessel:
track_id/ship_type/.../positions[]). Generated in tmp dirs only; never written next to official data."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

DATE = "2026-09-02"
T0 = datetime(2026, 9, 2, tzinfo=timezone.utc).timestamp()


def _pos(ts, lat, lon, sog, cog, hdg=None, rot=0.0):
    return {"ts": int(ts), "lat": float(lat), "lon": float(lon), "sog": float(sog), "cog": float(cog),
            "heading": float(cog if hdg is None else hdg), "rot_raw": 0, "rot_deg_min": float(rot)}


def line_track(t_start, p0, p1, sog_kn, dt=10.0):
    """Straight track p0 -> p1 (lat, lon) at sog_kn, positions every dt seconds."""
    (la0, lo0), (la1, lo1) = p0, p1
    dy = (la1 - la0) * 111_195.0
    dx = (lo1 - lo0) * 111_195.0 * np.cos(np.radians(0.5 * (la0 + la1)))
    dist = float(np.hypot(dx, dy))
    cog = float((np.degrees(np.arctan2(dx, dy)) + 360) % 360)
    dur = dist / (sog_kn * 1852 / 3600)
    n = int(dur // dt) + 1
    f = np.linspace(0, 1, n)
    return [_pos(t_start + k * dt, la0 + fk * (la1 - la0), lo0 + fk * (lo1 - lo0), sog_kn, cog) for k, fk in enumerate(f)]


def vessel(tid, ship_type, positions, length=180.0, beam=30.0, draft=10.0):
    return {"track_id": tid, "ship_type": ship_type, "ais_class": "A", "a": length * 0.8, "b": length * 0.2,
            "c": beam / 2, "d": beam / 2, "length_m": length, "beam_m": beam, "draft_m": draft, "positions": positions}


def day(vessels, date=DATE, t0=T0):
    w0 = datetime.fromtimestamp(t0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    w1 = datetime.fromtimestamp(t0 + 86400, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"date": date, "time_format": "unix_seconds_utc", "window_start_utc": w0, "window_end_utc": w1,
            "vessels": vessels}


SOUTH = (41.000, 29.000)  # below the south detection gate (lat 41.015)
NORTH = (41.210, 29.110)  # above the north detection gate (lat 41.200)


def standard_day() -> dict:
    """Tanker 101 transits northbound (complete), tanker 102 southbound, cargo 201 meets 101 head-on,
    tanker 103 northbound with a 20-min gap (partial)."""
    t = T0 + 3600
    v101 = vessel(101, 80, line_track(t, SOUTH, NORTH, 9.0))
    v102 = vessel(102, 84, line_track(t, NORTH, SOUTH, 9.0))
    v201 = vessel(201, 70, line_track(t + 900, NORTH, SOUTH, 10.0), length=120, beam=20, draft=7)
    p103 = line_track(t + 7200, SOUTH, NORTH, 9.0)
    p103 = [p for p in p103 if not (t + 7200 + 1800 <= p["ts"] < t + 7200 + 3000)]
    v103 = vessel(103, 81, p103)
    return day([v101, v102, v201, v103])


def write_dataset(root: Path, days: list[dict]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for d in days:
        (root / f"ais_{d['date']}.json").write_text(json.dumps(d), encoding="utf-8")
    return root
