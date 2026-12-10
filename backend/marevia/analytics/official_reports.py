"""Measured, cached reports over the ingested official dataset: quality, cross-day linkage, transits,
tanker behaviour profile. Everything is computed from data; nothing is estimated without labelling it."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.official_ais import INGEST_VERSION, QUALITY_FLAGS, OfficialStore, _haversine_np
from . import transits as tr

REPORT_VERSION = "r1.3"


class OfficialAnalytics:
    def __init__(self, store: OfficialStore):
        self.store = store
        self.dir = store.root / "reports"
        self.dir.mkdir(exist_ok=True)

    def _cached(self, name: str, fn, force: bool = False):
        p = self.dir / f"{name}.json"
        if p.exists() and not force:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("_report_version") == REPORT_VERSION and d.get("_ingest_version") == INGEST_VERSION:
                return d
        t0 = time.time()
        d = fn()
        d["_report_version"], d["_ingest_version"] = REPORT_VERSION, INGEST_VERSION
        d["_compute_s"] = round(time.time() - t0, 2)
        p.write_text(json.dumps(d, indent=1, default=_json_default), encoding="utf-8")
        return d

    # ---------- transits ----------
    def transits(self, date: str, force: bool = False) -> list[dict]:
        return self._cached(f"transits_{date}", lambda: {"date": date, "gates": [tr.SOUTH_GATE.__dict__, tr.NORTH_GATE.__dict__],
                                                          "transits": [t.to_dict() for t in tr.detect_day(self.store, date)]}, force)["transits"]

    def all_transits(self) -> list[dict]:
        return [t for d in self.store.days() for t in self.transits(d)]

    # ---------- cross-day linkage evidence ----------
    def linkage(self, force: bool = False) -> dict:
        def run():
            days = self.store.days()
            same = tot = static_ok = mid = cont = 0
            for d0, d1 in zip(days, days[1:]):
                a, b = self.store.vessels(d0), self.store.vessels(d1)
                m = a.merge(b, on="track_id", suffixes=("_a", "_b"))
                tot += len(a)
                same += len(m)
                eq = lambda x, y: (m[x] == m[y]) | (m[x].isna() & m[y].isna())  # noqa: E731
                static_ok += int((eq("ship_type_a", "ship_type_b") & eq("length_m_a", "length_m_b") & eq("beam_m_a", "beam_m_b")).sum())
                e = m[(m.t_last_a % 86400 > 86400 - 900) & (m.t_first_b % 86400 < 900)]
                mid += len(e)
                if len(e):
                    dist = _haversine_np(e.lat_last_a.values, e.lon_last_a.values, e.lat_first_b.values, e.lon_first_b.values)
                    dt = np.maximum((e.t_first_b - e.t_last_a).values, 1)
                    cont += int((dist / dt * 3600 / 1852 < 30).sum())
            return {
                "day_pairs": len(days) - 1, "tracks_total": tot, "same_id_next_day": same,
                "same_id_static_consistent": static_ok, "midnight_spanning_pairs": mid, "midnight_spatially_continuous": cont,
                "conclusion": ("track_id behaves as a dataset-wide pseudonymous identifier (static data and midnight "
                               "continuity agree); links are still made only with per-case continuity evidence")
                if same and static_ok / same > 0.98 and mid and cont / mid > 0.98 else
                "track_id consistency NOT established; tracks are not linked across days",
            }
        return self._cached("linkage", run, force)

    # ---------- quality ----------
    def quality(self, force: bool = False) -> dict:
        def run():
            days = self.store.days()
            per = [self.store.day_stats(d) for d in days]
            m = self.store.manifest()
            tot = lambda k: int(sum(s[k] for s in per))  # noqa: E731
            flags = {k: int(sum(s["flags"][k] for s in per)) for k in QUALITY_FLAGS}
            miss = {k: int(sum(s["missing_fields"][k] for s in per)) for k in per[0]["missing_fields"]} if per else {}
            sent = {k: int(sum(s["sentinels_as_unavailable"][k] for s in per)) for k in per[0]["sentinels_as_unavailable"]} if per else {}
            types: dict[str, int] = {}
            for s in per:
                for k, v in s["ship_type_class"].items():
                    types[k] = types.get(k, 0) + v
            # unique tracks across the whole dataset (track_id is dataset-wide per linkage evidence)
            all_v = pd.concat([self.store.vessels(d)[["track_id", "type_class", "ship_type"]] for d in days])
            per_track_types = all_v.groupby("track_id")["ship_type"].nunique()
            uniq_tankers = all_v[all_v.type_class == "tanker"]["track_id"].nunique()
            transits = self.all_transits()
            return {
                "dataset": str(self.store.raw_dir), "ingest_version": INGEST_VERSION, "days": len(days),
                "date_first": days[0] if days else None, "date_last": days[-1] if days else None,
                "files_ok": sum(1 for f in m["files"].values() if f["status"] == "ok"),
                "files_error": [k for k, f in m["files"].items() if f["status"] != "ok"],
                "raw_bytes": int(sum(p.stat().st_size for p in self.store.raw_files())),
                "processing_s_total": round(sum(f.get("processing_s", 0) for f in m["files"].values()), 1),
                "positions_total": tot("positions_total"), "positions_usable": tot("positions_usable"),
                "track_days": tot("vessels"), "unique_tracks": int(all_v["track_id"].nunique()),
                "tanker_track_days": tot("tankers"), "unique_tanker_tracks": int(uniq_tankers),
                "tracks_with_inconsistent_ship_type_across_days": int((per_track_types > 1).sum()),
                "ship_type_class_track_days": types,
                "flags": flags, "missing_fields": miss, "sentinels_as_unavailable": sent,
                "dims_missing_length_track_days": tot("dims_missing_length"),
                "dims_missing_draft_track_days": tot("dims_missing_draft"),
                "dims_inconsistent_track_days": tot("dims_inconsistent_a_b_length"),
                "transits_northbound_tanker": {
                    "complete_by_gates": sum(1 for t in transits if t["status"] == "complete_by_gates"),
                    "partial": sum(1 for t in transits if t["status"] == "partial")},
                "daily": [{"date": s["date"], "positions": s["positions_total"], "usable": s["positions_usable"],
                           "vessels": s["vessels"], "tankers": s["tankers"], "duplicates": s["flags"]["duplicate"],
                           "conflicts": s["flags"]["conflict_same_ts"], "jumps": s["flags"]["jump"],
                           "processing_s": s.get("processing_s"), "hourly_positions": s["hourly_positions"],
                           "transits_complete": sum(1 for t in transits if t["date"] == s["date"] and t["status"] == "complete_by_gates")}
                          for s in per],
                "linkage": {k: v for k, v in self.linkage().items() if not k.startswith("_")},
            }
        return self._cached("quality", run, force)

    # ---------- empirical safety domain ----------
    def empirical_domain(self, force: bool = False) -> dict:
        return self._cached("empirical_domain", lambda: empirical_domain_from(self), force)

    # ---------- measured tanker behaviour ----------
    def tanker_profile(self, force: bool = False) -> dict:
        def run():
            rows = []
            dims = []
            for t in self.all_transits():
                if t["status"] != "complete_by_gates":
                    continue
                d = t["date"]
                p = self.store.positions(d, t0=t["t_south"], t1=t["t_north"], track_ids=[t["track_id"]])
                if t["spans_midnight"]:
                    days = self.store.days()
                    i = days.index(d)
                    if i + 1 < len(days):
                        p = pd.concat([p, self.store.positions(days[i + 1], t0=t["t_south"], t1=t["t_north"], track_ids=[t["track_id"]])])
                p = p.sort_values("ts")
                dt = np.diff(p["ts"].to_numpy().astype(float))
                ds = np.diff(p["sog"].to_numpy().astype(float))
                ok = (dt > 0) & (dt <= 30)
                acc = (ds[ok] * 1852 / 3600) / dt[ok]
                rows.append(pd.DataFrame({"sog": p["sog"].to_numpy(), "rot": p["rot"].to_numpy()}))
                rows.append(pd.DataFrame({"acc": acc}))
                dims.append({k: t[k] for k in ("length_m", "beam_m", "draft_m", "duration_s", "sog_median")})
            if not dims:
                return {"n_transits": 0}
            allr = pd.concat(rows, ignore_index=True)
            D = pd.DataFrame(dims)
            q = lambda s, qs=(0.05, 0.25, 0.5, 0.75, 0.95, 0.99): {str(x): float(s.dropna().quantile(x)) for x in qs} if s.notna().any() else None  # noqa: E731
            return {
                "source": "measured from official AIS, northbound tanker transits classified complete_by_gates",
                "n_transits": len(D), "n_positions": int(allr["sog"].notna().sum()),
                "sog_kn": q(allr["sog"]), "abs_rot_deg_min": q(allr["rot"].abs()),
                "accel_mps2": q(allr["acc"]), "transit_duration_min": q(D["duration_s"] / 60),
                "length_m": q(D["length_m"]), "beam_m": q(D["beam_m"]), "draft_m": q(D["draft_m"]),
                "notes": "ROT excludes saturated (+/-127) and unavailable values; acceleration from consecutive SOG with dt<=30 s (noisy).",
            }
        return self._cached("tanker_profile", run, force)


def empirical_domain_from(analytics: "OfficialAnalytics", bin_s: float = 30.0, max_range_m: float = 2000.0,
                          min_target_sog_kn: float = 1.0, quantile: float = 0.05) -> dict:
    """Empirical ship domain learned from official AIS around tankers on complete northbound transits.
    For every (tanker, moving other vessel) pair, the minimum distance per relative sector (fore/aft/port/starboard
    in the tanker's heading frame) is taken; the domain semi-axis of a sector is the `quantile` of those minima,
    expressed in own lengths. Moving targets only (anchored/moored craft along the quays excluded)."""
    store = analytics.store
    recs = []
    by_day: dict[str, list[dict]] = {}
    for t in analytics.all_transits():
        if t["status"] == "complete_by_gates" and t.get("length_m"):
            by_day.setdefault(t["date"], []).append(t)
    for day, trs in by_day.items():
        P = store.positions(day)
        P = P.assign(b=np.round(P["ts"].to_numpy() / bin_s).astype(np.int64))
        P = P.drop_duplicates(["track_id", "b"])
        vs = store.vessels(day).set_index("track_id")
        for t in trs:
            own = P[(P.track_id == t["track_id"]) & (P.ts >= t["t_south"]) & (P.ts <= t["t_north"])]
            if len(own) < 10:
                continue
            oth = P[(P.track_id != t["track_id"]) & P.b.isin(own.b) & (P.sog >= min_target_sog_kn)]
            if oth.empty:
                continue
            m = oth.merge(own[["b", "lat", "lon", "cog", "heading"]], on="b", suffixes=("", "_o"))
            hd = np.where(np.isnan(m["heading_o"].to_numpy(dtype=float)), m["cog_o"].to_numpy(dtype=float), m["heading_o"].to_numpy(dtype=float))
            ok = ~np.isnan(hd)
            m, hd = m[ok], hd[ok]
            lat0 = np.radians(m["lat_o"].to_numpy())
            dx = np.radians(m["lon"].to_numpy() - m["lon_o"].to_numpy()) * 6371008.8 * np.cos(lat0)
            dy = np.radians(m["lat"].to_numpy() - m["lat_o"].to_numpy()) * 6371008.8
            d = np.hypot(dx, dy)
            sel = d <= max_range_m
            if not sel.any():
                continue
            h = np.radians(hd[sel])
            ahead = dx[sel] * np.sin(h) + dy[sel] * np.cos(h)
            stbd = dx[sel] * np.cos(h) - dy[sel] * np.sin(h)
            rel = (np.degrees(np.arctan2(stbd, ahead)) + 360) % 360
            sector = np.select([(rel < 45) | (rel >= 315), rel < 135, rel < 225], ["fore", "starboard", "aft"], "port")
            df = pd.DataFrame({"tid": m["track_id"].to_numpy()[sel], "sector": sector, "d": d[sel]})
            g = df.groupby(["tid", "sector"])["d"].min().reset_index()
            g["tgt_L"] = g["tid"].map(vs["length_m"]) if "length_m" in vs else np.nan
            g["own_L"] = float(t["length_m"])
            recs.append(g)
    if not recs:
        return {"n_pairs": 0}
    R = pd.concat(recs, ignore_index=True)
    R["ratio"] = R["d"] / R["own_L"]
    small = R["tgt_L"] < 20
    out = {"source": "measured from official AIS (moving targets around tankers on complete northbound transits)",
           "quantile": quantile, "bin_s": bin_s, "n_pair_sectors": int(len(R)), "n_transits": int(sum(len(v) for v in by_day.values())),
           "sectors_L": {}, "sectors_m": {}, "small_craft_sectors_m": {}}
    for sec in ("fore", "aft", "starboard", "port"):
        a = R[(R.sector == sec) & ~small]
        b = R[(R.sector == sec) & small]
        out["sectors_L"][sec] = {"q": round(float(a["ratio"].quantile(quantile)), 3) if len(a) else None, "n": int(len(a))}
        out["sectors_m"][sec] = {"q": round(float(a["d"].quantile(quantile)), 1) if len(a) else None,
                                 "median": round(float(a["d"].median()), 1) if len(a) else None, "n": int(len(a))}
        out["small_craft_sectors_m"][sec] = {"q": round(float(b["d"].quantile(quantile)), 1) if len(b) else None, "n": int(len(b))}
    big = [out["sectors_m"][s]["q"] for s in out["sectors_m"] if out["sectors_m"][s]["q"]]
    sm = [out["small_craft_sectors_m"][s]["q"] for s in out["small_craft_sectors_m"] if out["small_craft_sectors_m"][s]["q"]]
    out["small_craft_factor"] = round(float(np.mean(sm) / np.mean(big)), 3) if big and sm else None
    return out


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    raise TypeError(type(o))
