"""Traffic providers: give the state of every non-own vessel at simulation time t.

- ConstantVelocityTraffic: synthetic targets, closed-form constant-velocity propagation (exact, deterministic).
- HistoricalTraffic: official AIS replay with timestamp-aware interpolation:
    * t inside [first, last] and bracketing samples <= max_interp_gap_s apart -> linear position, circular
      course/heading interpolation, quality "interpolated" (or "measured" if t hits a sample).
    * bracketing gap in (max_interp_gap_s, gap_interp_max_s] -> straight-line estimate between the two recorded samples,
      quality "stale" (DATA GAP estimate, uncertain; excluded from collision counting).
    * no usable bracket (after the last sample or gap > gap_interp_max_s) -> hold the last sample (never extrapolated):
      a MOVING vessel (SOG >= 1 kn or unknown) is held at most drop_moving_after_s (its true position drifts away
      from the held one at SOG x age), a slow/moored one up to drop_after_s; then it is removed.
      P3 audit: holding moving vessels for 600 s produced "ghost" hull contacts (e.g. a 8.6 kn craft held 354 s).
    * before first sample: absent.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.geo import LocalProjection
from ..core.models import VesselDimensions, VesselState


def _circ_interp(a0, a1, f):
    d = ((a1 - a0 + 180.0) % 360.0) - 180.0
    return (a0 + f * d) % 360.0


Q_CODES = ("measured", "interpolated", "stale", "simulated")


@dataclass
class TrafficArrays:
    """Vectorized traffic snapshot (no pydantic objects) used by the stepping loop."""
    ids: list[str]
    lat: np.ndarray
    lon: np.ndarray
    sog: np.ndarray
    cog: np.ndarray
    hdg: np.ndarray
    rot: np.ndarray
    length: np.ndarray
    beam: np.ndarray
    quality: list[str]
    age: np.ndarray
    names: list[str]


class ConstantVelocityTraffic:
    def __init__(self, initial: list[VesselState], proj: LocalProjection):
        self.initial = initial
        self.proj = proj
        self._xy = [proj.to_xy(v.lat, v.lon) for v in initial]

    def arrays_at(self, t: float, exclude: str | None = None) -> TrafficArrays:
        sts = [s for s in self.states_at(t) if s.vessel_id != exclude]
        f = lambda vals: np.array([np.nan if a is None else a for a in vals], dtype=float)  # noqa: E731
        return TrafficArrays([s.vessel_id for s in sts], f([s.lat for s in sts]), f([s.lon for s in sts]), f([s.sog_kn for s in sts]),
                             f([s.cog_deg for s in sts]), f([s.heading_deg for s in sts]), f([s.rot_deg_min for s in sts]),
                             f([s.dims.length_m if s.dims else None for s in sts]), f([s.dims.beam_m if s.dims else None for s in sts]),
                             ["simulated"] * len(sts), np.zeros(len(sts)), [s.name or s.vessel_id for s in sts])

    def states_at(self, t: float) -> list[VesselState]:
        out = []
        for v, (x0, y0) in zip(self.initial, self._xy):
            sog = v.sog_kn or 0.0
            crs = v.cog_deg if v.cog_deg is not None else (v.heading_deg or 0.0)
            d = sog * 1852 / 3600 * t
            lat, lon = self.proj.to_latlon(float(x0) + d * np.sin(np.radians(crs)), float(y0) + d * np.cos(np.radians(crs)))
            out.append(v.model_copy(update={"t": t, "lat": float(lat), "lon": float(lon), "quality": "simulated", "age_s": None}))
        return out


@dataclass
class _Track:
    vid: str
    ts: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    sog: np.ndarray
    cog: np.ndarray
    hdg: np.ndarray
    rot: np.ndarray
    static: dict


class HistoricalTraffic:
    def __init__(self, positions: pd.DataFrame, statics: dict[int, dict], epoch_unix: float,
                 max_interp_gap_s: float = 180.0, stale_after_s: float = 60.0, drop_after_s: float = 600.0,
                 id_prefix: str = "T", gap_interp_max_s: float = 600.0, drop_moving_after_s: float = 120.0):
        """positions: usable official rows (track_id, ts, lat, lon, sog, cog, heading, rot); epoch = sim t=0."""
        self.epoch = epoch_unix
        self.max_gap = max_interp_gap_s
        self.stale_after = stale_after_s
        self.drop_after = drop_after_s
        self.gap_max = max(gap_interp_max_s, max_interp_gap_s)
        self.drop_moving = drop_moving_after_s
        # reactive-target model (ASSUMPTION, off by default): per-target time delay along the RECORDED path. A target
        # that yields slows down on its own historical track (geometry unchanged, timing shifted).
        self.delay: dict[str, float] = {}
        self.rate: dict[str, float] = {}  # current speed factor of a yielding target (1 = as recorded)
        self.tracks: dict[str, _Track] = {}
        for tid, g in positions.sort_values(["track_id", "ts"]).groupby("track_id"):
            g = g.drop_duplicates("ts")
            vid = f"{id_prefix}{int(tid)}"
            f = lambda c: g[c].to_numpy(dtype=float)  # noqa: E731
            self.tracks[vid] = _Track(vid, f("ts") - epoch_unix, f("lat"), f("lon"), f("sog"), f("cog"), f("heading"), f("rot"),
                                      statics.get(int(tid), {}))

    def has(self, vid: str) -> bool:
        return vid in self.tracks

    def arrays_at(self, t: float, exclude: str | None = None) -> TrafficArrays:
        """Same rules as state_of(), vectorized over tracks (hot path)."""
        if not hasattr(self, "_cat"):
            self._build_cat()
        c = self._cat
        n = len(c["vid"])
        i = np.empty(n, dtype=np.int64)
        tq = np.full(n, float(t))
        if self.delay:
            tq = tq - np.array([self.delay.get(v, 0.0) for v in c["vid"]])
        for k in range(n):
            a, b = c["start"][k], c["end"][k]
            i[k] = a + np.searchsorted(c["ts"][a:b], tq[k], side="right") - 1
        valid = i >= c["start"]
        i = np.where(valid, i, c["start"])
        nxt = np.minimum(i + 1, c["end"] - 1)
        has_next = (i + 1 < c["end"]) & valid
        ts = c["ts"]
        gap = ts[nxt] - ts[i]
        bracket = has_next & (gap <= self.gap_max) & (gap > 0)  # interpolate (gap > max_gap => stale estimate)
        short = bracket & (gap <= self.max_gap)
        age_last = tq - ts[i]
        f = np.where(bracket, (tq - ts[i]) / np.where(gap > 0, gap, 1.0), 0.0)
        lerp = lambda arr: np.where(bracket & ~np.isnan(arr[nxt]), arr[i] + f * (arr[nxt] - arr[i]), arr[i])  # noqa: E731

        def circ(arr):
            d = ((arr[nxt] - arr[i] + 180.0) % 360.0) - 180.0
            return np.where(bracket & ~np.isnan(arr[nxt]), (arr[i] + f * d) % 360.0, arr[i])

        lat, lon, sog = lerp(c["lat"]), lerp(c["lon"]), lerp(c["sog"])
        if self.rate:
            sog = sog * np.array([self.rate.get(v, 1.0) for v in c["vid"]])
        cog, hdg = circ(c["cog"]), circ(c["hdg"])
        rot = c["rot"][i]
        moving = ~(c["sog"][i] < 1.0)  # NaN SOG counts as moving (unknown)
        keep = valid & (bracket | (age_last <= np.where(moving, self.drop_moving, self.drop_after)))
        if exclude is not None:
            keep &= c["vid"] != exclude
        age = np.where(bracket, np.minimum(age_last, ts[nxt] - tq), age_last)
        q = np.where(age_last == 0, "measured", np.where(short, "interpolated",
                     np.where(bracket, "stale", np.where(age_last > self.stale_after, "stale", "measured"))))
        k = np.where(keep)[0]
        return TrafficArrays(list(c["vid"][k]), lat[k], lon[k], sog[k], cog[k], hdg[k], rot[k], c["length"][k], c["beam"][k],
                             list(q[k]), age[k], list(c["vid"][k]))

    def _build_cat(self):
        vids, starts, ends, parts = [], [], [], {k: [] for k in ("ts", "lat", "lon", "sog", "cog", "hdg", "rot")}
        lens, beams = [], []
        pos = 0
        for vid, tr in self.tracks.items():
            if len(tr.ts) == 0:
                continue
            vids.append(vid)
            starts.append(pos)
            pos += len(tr.ts)
            ends.append(pos)
            for k in parts:
                parts[k].append(getattr(tr, k))
            st = tr.static
            lens.append(np.nan if st.get("length_m") is None else float(st["length_m"]))
            beams.append(np.nan if st.get("beam_m") is None else float(st["beam_m"]))
        self._cat = {"vid": np.array(vids, dtype=object), "start": np.array(starts), "end": np.array(ends),
                     **{k: np.concatenate(v) if v else np.zeros(0) for k, v in parts.items()},
                     "length": np.array(lens, float), "beam": np.array(beams, float)}

    def state_of(self, vid: str, t_sim: float) -> VesselState | None:
        tr = self.tracks[vid]
        t = t_sim - self.delay.get(vid, 0.0)
        ts = tr.ts
        if len(ts) == 0 or t < ts[0]:
            return None
        i = int(np.searchsorted(ts, t, side="right")) - 1  # last sample <= t
        age = t - ts[i]
        if i == len(ts) - 1 or ts[i + 1] - ts[i] > self.gap_max:
            # no usable bracket (after last sample or inside a long data gap): hold last sample, never extrapolate
            moving = not (tr.sog[i] < 1.0)
            if age > (self.drop_moving if moving else self.drop_after):
                return None
            q = "stale" if age > self.stale_after else "measured"  # "measured" = last sample, age_s tells how old
            lat, lon, sog, cog, hdg, rot = tr.lat[i], tr.lon[i], tr.sog[i], tr.cog[i], tr.hdg[i], tr.rot[i]
        else:
            f = (t - ts[i]) / (ts[i + 1] - ts[i])
            lat = tr.lat[i] + f * (tr.lat[i + 1] - tr.lat[i])
            lon = tr.lon[i] + f * (tr.lon[i + 1] - tr.lon[i])
            sog = tr.sog[i] + f * (tr.sog[i + 1] - tr.sog[i]) if not (np.isnan(tr.sog[i]) or np.isnan(tr.sog[i + 1])) else tr.sog[i]
            cog = _circ_interp(tr.cog[i], tr.cog[i + 1], f) if not (np.isnan(tr.cog[i]) or np.isnan(tr.cog[i + 1])) else tr.cog[i]
            hdg = _circ_interp(tr.hdg[i], tr.hdg[i + 1], f) if not (np.isnan(tr.hdg[i]) or np.isnan(tr.hdg[i + 1])) else tr.hdg[i]
            rot = tr.rot[i]
            q = "measured" if age == 0 else ("interpolated" if ts[i + 1] - ts[i] <= self.max_gap else "stale")
            age = min(age, ts[i + 1] - t)
        st = tr.static
        nan2none = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)  # noqa: E731
        return VesselState(
            vessel_id=vid, t=t_sim, lat=float(lat), lon=float(lon), sog_kn=nan2none(sog * self.rate.get(vid, 1.0)), cog_deg=nan2none(cog),
            heading_deg=nan2none(hdg), rot_deg_min=nan2none(rot), source="official", quality=q, age_s=float(age),
            track_id=vid[1:], ship_type=int(st["ship_type"]) if st.get("ship_type") is not None and not np.isnan(st["ship_type"]) else None,
            ship_class=st.get("type_class"),
            dims=VesselDimensions(length_m=nan2none(st.get("length_m")), beam_m=nan2none(st.get("beam_m")),
                                  draught_m=nan2none(st.get("draft_m"))))

    def states_at(self, t: float, exclude: str | None = None) -> list[VesselState]:
        out = []
        for vid in self.tracks:
            if vid == exclude:
                continue
            s = self.state_of(vid, t)
            if s is not None:
                out.append(s)
        return out
