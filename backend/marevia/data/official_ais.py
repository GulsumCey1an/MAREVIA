"""Official EGETHON nested AIS ingestion (schema documented by organizers, v1.0).

Root: date, time_format, window_start_utc, window_end_utc, vessels[]
Vessel: track_id, ship_type, ais_class, a, b, c, d, length_m, beam_m, draft_m, positions[]
Position: ts (unix s UTC), lat, lon, sog (kn), cog (deg true), heading (deg true), rot_raw, rot_deg_min

Design:
- Raw files are read-only. One file (= one UTC day) is processed at a time (bounded memory ~ a few hundred MB).
- Output (compact, columnar, resumable) under data/derived/<dataset_id>/ais_v1/:
    positions/<date>.parquet   one row per position, sorted by (track_id, ts), with quality bit flags
    vessels/<date>.parquet     one row per track (static data + per-track aggregates + tanker class)
    stats/<date>.json          measured per-day quality statistics
    manifest.json              per-file sha256/size/mtime + ingest version -> skip unchanged files on rerun
- No MMSI or vessel names are invented. Vessel identity = (date, track_id) until cross-day linkage is verified.
- "Unavailable" (null / AIS 'not available' sentinel) is distinguished from "invalid" (out-of-range value):
  unavailable -> null; invalid -> null + quality flag. Nothing is imputed.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
import orjson
import pandas as pd

INGEST_VERSION = "ais_v1.3"
REQUIRED_ROOT = {"date", "time_format", "vessels"}
POS_FIELDS = ("ts", "lat", "lon", "sog", "cog", "heading", "rot_raw", "rot_deg_min")
VESSEL_FIELDS = ("track_id", "ship_type", "ais_class", "a", "b", "c", "d", "length_m", "beam_m", "draft_m")

# --- quality flags (bitmask, uint16) ---
Q_TS_OUTSIDE_WINDOW = 1
Q_POS_INVALID = 2
Q_SOG_INVALID = 4
Q_COG_INVALID = 8
Q_HDG_INVALID = 16
Q_ROT_SATURATED = 32  # rot_raw = +/-127: turning > ~5 deg/30 s, exact rate not available
Q_DUPLICATE = 64  # same track & ts as a previous record (identical payload)
Q_CONFLICT = 128  # same track & ts but different position
Q_JUMP = 256  # implied speed from previous position physically implausible
Q_GAP_BEFORE = 512  # > GAP_S since previous position of the same track (informational)
Q_ROT_INVALID = 1024

QUALITY_FLAGS = {
    "ts_outside_window": Q_TS_OUTSIDE_WINDOW, "position_invalid": Q_POS_INVALID, "sog_invalid": Q_SOG_INVALID,
    "cog_invalid": Q_COG_INVALID, "heading_invalid": Q_HDG_INVALID, "rot_saturated": Q_ROT_SATURATED,
    "duplicate": Q_DUPLICATE, "conflict_same_ts": Q_CONFLICT, "jump": Q_JUMP, "gap_before": Q_GAP_BEFORE,
    "rot_invalid": Q_ROT_INVALID,
}
# Records with these flags are excluded from replay/analytics (kept in parquet for audit).
Q_UNUSABLE = Q_TS_OUTSIDE_WINDOW | Q_POS_INVALID | Q_DUPLICATE | Q_CONFLICT | Q_JUMP

JUMP_KN = 50.0  # implied speed threshold (fast ferries in the area reach ~35 kn)
JUMP_MIN_M = 250.0  # ignore implied-speed spikes below this distance (GNSS noise at short dt)
GAP_S = 600.0
TANKER_CODES = range(80, 90)


def is_official_nested(obj: dict) -> bool:
    if not isinstance(obj, dict) or not REQUIRED_ROOT <= set(obj):
        return False
    vs = obj.get("vessels")
    return isinstance(vs, list) and (not vs or (isinstance(vs[0], dict) and "positions" in vs[0] and "track_id" in vs[0]))


def ship_type_class(code) -> str:
    """AIS ship-and-cargo type -> tanker | non_tanker | unknown | invalid (ITU-R M.1371 table 53)."""
    if code is None or (isinstance(code, float) and math.isnan(code)):
        return "unknown"
    try:
        c = int(code)
    except (TypeError, ValueError):
        return "invalid"
    if c == 0:
        return "unknown"  # 0 = not available
    if c < 0 or c > 99:
        return "invalid"
    if 80 <= c <= 89:
        return "tanker"
    if 1 <= c <= 19:
        return "unknown"  # reserved for future use
    return "non_tanker"


def _haversine_np(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * 6_371_008.8 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def _num(v):
    return np.nan if v is None else v


@dataclass
class DayResult:
    date: str
    stats: dict
    positions: pd.DataFrame
    vessels: pd.DataFrame


def parse_day(obj: dict, source_name: str = "") -> DayResult:
    """Validate + flatten one daily file object. Pure function (no I/O) for testability."""
    if not is_official_nested(obj):
        raise ValueError(f"{source_name}: not the official nested AIS schema (need {sorted(REQUIRED_ROOT)} + vessels[].positions)")
    if obj.get("time_format") not in (None, "unix_seconds_utc"):
        raise ValueError(f"{source_name}: unsupported time_format {obj.get('time_format')!r}")
    date = str(obj["date"])
    w0 = _iso_to_unix(obj.get("window_start_utc"))
    w1 = _iso_to_unix(obj.get("window_end_utc"))

    tid, ts, lat, lon, sog, cog, hdg, rraw, rdeg = ([] for _ in range(9))
    missing_pos_fields = {f: 0 for f in POS_FIELDS}
    vrows = []
    bad_vessel = 0
    for v in obj["vessels"]:
        if not isinstance(v, dict) or v.get("track_id") is None:
            bad_vessel += 1
            continue
        t = v["track_id"]
        vrows.append({f: v.get(f) for f in VESSEL_FIELDS})
        for p in v.get("positions") or ():
            for f in POS_FIELDS:
                if p.get(f) is None:
                    missing_pos_fields[f] += 1
            tid.append(t)
            ts.append(_num(p.get("ts")))
            lat.append(_num(p.get("lat")))
            lon.append(_num(p.get("lon")))
            sog.append(_num(p.get("sog")))
            cog.append(_num(p.get("cog")))
            hdg.append(_num(p.get("heading")))
            rraw.append(_num(p.get("rot_raw")))
            rdeg.append(_num(p.get("rot_deg_min")))

    n = len(ts)
    df = pd.DataFrame({
        "track_id": np.asarray(tid, dtype=np.int64), "ts": np.asarray(ts, dtype=np.float64),
        "lat": np.asarray(lat, dtype=np.float64), "lon": np.asarray(lon, dtype=np.float64),
        "sog": np.asarray(sog, dtype=np.float64), "cog": np.asarray(cog, dtype=np.float64),
        "heading": np.asarray(hdg, dtype=np.float64), "rot_raw": np.asarray(rraw, dtype=np.float64),
        "rot": np.asarray(rdeg, dtype=np.float64),
    })
    q = np.zeros(n, dtype=np.uint16)
    sentinels = {}

    # timestamps: unusable if missing; flagged if outside the declared daily window
    ts_nan = np.isnan(df["ts"].to_numpy())
    if w0 is not None and w1 is not None:
        out = ~ts_nan & ((df["ts"].to_numpy() < w0) | (df["ts"].to_numpy() >= w1))
        q[out] |= Q_TS_OUTSIDE_WINDOW
    # positions: AIS sentinels 91/181 = not available; out of range = invalid
    la, lo = df["lat"].to_numpy(), df["lon"].to_numpy()
    s_pos = (la == 91.0) | (lo == 181.0)
    sentinels["position_91_181"] = int(s_pos.sum())
    inv_pos = ~s_pos & ((np.abs(la) > 90) | (np.abs(lo) > 180))
    q[inv_pos | s_pos | np.isnan(la) | np.isnan(lo)] |= Q_POS_INVALID
    df.loc[s_pos | inv_pos, ["lat", "lon"]] = np.nan
    # sog: 102.3 = not available, >102.3 / <0 invalid
    s = df["sog"].to_numpy()
    s_na = np.isclose(s, 102.3)
    sentinels["sog_102_3"] = int(s_na.sum())
    s_inv = ~s_na & ((s < 0) | (s > 102.3))
    q[s_inv] |= Q_SOG_INVALID
    df.loc[s_na | s_inv, "sog"] = np.nan
    # cog: 360 = not available
    c = df["cog"].to_numpy()
    c_na = np.isclose(c, 360.0)
    sentinels["cog_360"] = int(c_na.sum())
    c_inv = ~c_na & ((c < 0) | (c > 360))
    q[c_inv] |= Q_COG_INVALID
    df.loc[c_na | c_inv, "cog"] = np.nan
    # heading: 511 = not available
    h = df["heading"].to_numpy()
    h_na = h == 511
    sentinels["heading_511"] = int(h_na.sum())
    h_inv = ~h_na & ((h < 0) | (h > 359))
    q[h_inv] |= Q_HDG_INVALID
    df.loc[h_na | h_inv, "heading"] = np.nan
    # rot: raw -128 = not available; +/-127 = saturated (direction known, rate not); |raw|>127 invalid
    r = df["rot_raw"].to_numpy()
    r_na = r == -128
    sentinels["rot_raw_minus128"] = int(r_na.sum())
    r_sat = np.abs(r) == 127
    r_inv = ~r_na & (np.abs(r) > 127)
    q[r_sat] |= Q_ROT_SATURATED
    q[r_inv] |= Q_ROT_INVALID
    df.loc[r_na | r_inv, ["rot_raw", "rot"]] = np.nan
    df.loc[r_sat, "rot"] = np.nan  # rate unknown -> unavailable (sign kept in rot_raw)

    # sort + duplicates / conflicts / jumps / gaps (per track)
    df["q"] = q
    df = df[~ts_nan].sort_values(["track_id", "ts"], kind="stable").reset_index(drop=True)
    q = df["q"].to_numpy().copy()
    same_prev = (df["track_id"].to_numpy()[1:] == df["track_id"].to_numpy()[:-1])
    same_ts = same_prev & (df["ts"].to_numpy()[1:] == df["ts"].to_numpy()[:-1])
    if n > 1 and len(df) > 1:
        cols = df[["lat", "lon", "sog", "cog", "heading", "rot_raw"]].to_numpy()
        ident = np.all((cols[1:] == cols[:-1]) | (np.isnan(cols[1:]) & np.isnan(cols[:-1])), axis=1)
        q[1:][same_ts & ident] |= Q_DUPLICATE
        q[1:][same_ts & ~ident] |= Q_CONFLICT
    df["q"] = q
    _flag_jumps_gaps(df)

    flags = df["q"].to_numpy()
    usable = (flags & Q_UNUSABLE) == 0
    vessels = _vessel_table(pd.DataFrame(vrows), df[usable])
    stats = {
        "date": date, "source_file": source_name, "window_start_utc": obj.get("window_start_utc"),
        "window_end_utc": obj.get("window_end_utc"), "vessels": len(vrows), "vessels_malformed": bad_vessel,
        "positions_total": n, "positions_missing_ts": int(ts_nan.sum()), "positions_usable": int(usable.sum()),
        "missing_fields": missing_pos_fields, "sentinels_as_unavailable": sentinels,
        "flags": {k: int(((flags & b) != 0).sum()) for k, b in QUALITY_FLAGS.items()},
        "ship_type_class": vessels["type_class"].value_counts().to_dict(),
        "tankers": int((vessels["type_class"] == "tanker").sum()),
        "tankers_with_positions": int(((vessels["type_class"] == "tanker") & (vessels["n_usable"] > 0)).sum()),
        "ais_class": vessels["ais_class"].fillna("unknown").value_counts().to_dict(),
        "dims_missing_length": int(vessels["length_m"].isna().sum()),
        "dims_missing_draft": int(vessels["draft_m"].isna().sum()),
        "dims_inconsistent_a_b_length": int(vessels["dims_inconsistent"].sum()),
        "duplicate_track_ids": int(pd.Series([r["track_id"] for r in vrows]).duplicated().sum()),
        "bbox": [float(np.nanmin(df["lon"])), float(np.nanmin(df["lat"])), float(np.nanmax(df["lon"])),
                 float(np.nanmax(df["lat"]))] if len(df) and df["lat"].notna().any() else None,
        "ts_min": float(df["ts"].min()) if len(df) else None, "ts_max": float(df["ts"].max()) if len(df) else None,
        "hourly_positions": np.bincount(((df["ts"].to_numpy() % 86400) // 3600).astype(int), minlength=24).tolist() if len(df) else [0] * 24,
    }
    out = df.astype({"track_id": "int32", "ts": "int64", "lat": "float64", "lon": "float64", "sog": "float32",
                     "cog": "float32", "heading": "float32", "rot": "float32", "rot_raw": "float32", "q": "uint16"})
    return DayResult(date=date, stats=stats, positions=out, vessels=vessels)


def _flag_jumps_gaps(df: pd.DataFrame) -> None:
    """Mark implausible jumps relative to the last *accepted* position of the same track (vectorized pass +
    sequential correction only for candidate rows)."""
    if len(df) < 2:
        return
    q = df["q"].to_numpy().copy()
    tid = df["track_id"].to_numpy()
    ts = df["ts"].to_numpy()
    la, lo = df["lat"].to_numpy(), df["lon"].to_numpy()
    same = np.r_[False, tid[1:] == tid[:-1]]
    dt = np.r_[np.nan, np.diff(ts)]
    gap = same & (dt > GAP_S)
    q[gap] |= Q_GAP_BEFORE
    d = np.r_[np.nan, _haversine_np(la[:-1], lo[:-1], la[1:], lo[1:])]
    with np.errstate(divide="ignore", invalid="ignore"):
        v_kn = d / np.where(dt > 0, dt, np.nan) * 3600 / 1852
    cand = np.where(same & (d > JUMP_MIN_M) & (v_kn > JUMP_KN) & ((q & (Q_DUPLICATE | Q_CONFLICT | Q_POS_INVALID)) == 0))[0]
    # sequential confirmation: compare to last accepted point of the track (handles single-point spikes)
    for i in cand:
        j = i - 1
        while j >= 0 and tid[j] == tid[i] and (q[j] & (Q_JUMP | Q_DUPLICATE | Q_CONFLICT | Q_POS_INVALID)):
            j -= 1
        if j < 0 or tid[j] != tid[i]:
            continue
        dd = float(_haversine_np(la[j], lo[j], la[i], lo[i]))
        tt = ts[i] - ts[j]
        if dd > JUMP_MIN_M and (tt <= 0 or dd / tt * 3600 / 1852 > JUMP_KN):
            q[i] |= Q_JUMP
    df["q"] = q


def _vessel_table(vs: pd.DataFrame, pos: pd.DataFrame) -> pd.DataFrame:
    if vs.empty:
        return pd.DataFrame(columns=list(VESSEL_FIELDS) + ["type_class", "dims_inconsistent", "n_usable"])
    vs = vs.drop_duplicates("track_id", keep="first").copy()
    for c in ("a", "b", "c", "d", "length_m", "beam_m", "draft_m", "ship_type"):
        vs[c] = pd.to_numeric(vs[c], errors="coerce")
    # 0 means "not available" for AIS dimensions/draught
    for c in ("length_m", "beam_m", "draft_m"):
        vs.loc[vs[c] <= 0, c] = np.nan
    ab = vs["a"].fillna(0) + vs["b"].fillna(0)
    vs["dims_inconsistent"] = vs["length_m"].notna() & (ab > 0) & ((ab - vs["length_m"]).abs() > 2)
    vs["type_class"] = vs["ship_type"].map(ship_type_class)
    g = pos.groupby("track_id")
    agg = pd.DataFrame({
        "n_usable": g.size(), "t_first": g["ts"].min(), "t_last": g["ts"].max(),
        "lat_min": g["lat"].min(), "lat_max": g["lat"].max(), "lon_min": g["lon"].min(), "lon_max": g["lon"].max(),
        "sog_median": g["sog"].median(), "sog_max": g["sog"].max(),
    })
    first = pos.groupby("track_id").head(1).set_index("track_id")[["lat", "lon"]].rename(columns={"lat": "lat_first", "lon": "lon_first"})
    last = pos.groupby("track_id").tail(1).set_index("track_id")[["lat", "lon"]].rename(columns={"lat": "lat_last", "lon": "lon_last"})
    vs = vs.set_index("track_id").join(agg).join(first).join(last).reset_index()
    vs["n_usable"] = vs["n_usable"].fillna(0).astype(int)
    vs["ais_class"] = vs["ais_class"].astype("string")
    return vs


def _iso_to_unix(s) -> float | None:
    if not s:
        return None
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()


def _file_sig(p: Path) -> dict:
    st = p.stat()
    return {"size": st.st_size, "mtime": st.st_mtime}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()


class OfficialStore:
    """Resumable ingestion + query access for one official dataset version."""

    def __init__(self, raw_dir: Path, out_dir: Path):
        self.raw_dir = raw_dir
        self.root = out_dir / "ais_v1"
        self.root.mkdir(parents=True, exist_ok=True)
        for d in ("positions", "vessels", "stats"):
            (self.root / d).mkdir(exist_ok=True)
        self.manifest_path = self.root / "manifest.json"

    # ----- ingestion -----
    def raw_files(self) -> list[Path]:
        return sorted(p for p in self.raw_dir.glob("*.json") if not p.name.startswith("_"))

    def manifest(self) -> dict:
        if self.manifest_path.exists():
            return json.loads(self.manifest_path.read_text(encoding="utf-8"))
        return {"ingest_version": INGEST_VERSION, "files": {}}

    def _save_manifest(self, m: dict) -> None:
        tmp = self.manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(m, indent=1), encoding="utf-8")
        tmp.replace(self.manifest_path)

    def pending(self) -> list[Path]:
        m = self.manifest()
        out = []
        for p in self.raw_files():
            e = m["files"].get(p.name)
            if not e or e.get("ingest_version") != INGEST_VERSION or e.get("sig") != _file_sig(p) or e.get("status") != "ok":
                out.append(p)
        return out

    def ingest(self, progress: Callable[[int, int, str], None] | None = None, min_free_gb: float = 2.0) -> dict:
        import shutil

        todo = self.pending()
        m = self.manifest()
        m["ingest_version"] = INGEST_VERSION
        t_all = time.time()
        for i, p in enumerate(todo):
            free = shutil.disk_usage(self.root).free / 1e9
            if free < min_free_gb:
                raise RuntimeError(f"free disk {free:.1f} GB < {min_free_gb} GB; stopping (resumable)")
            if progress:
                progress(i, len(todo), p.name)
            t0 = time.time()
            try:
                obj = orjson.loads(p.read_bytes())
                res = parse_day(obj, p.name)
                del obj
                res.positions.to_parquet(self.root / "positions" / f"{res.date}.parquet", index=False, compression="zstd")
                res.vessels.to_parquet(self.root / "vessels" / f"{res.date}.parquet", index=False, compression="zstd")
                res.stats["processing_s"] = round(time.time() - t0, 3)
                (self.root / "stats" / f"{res.date}.json").write_text(json.dumps(res.stats, indent=1), encoding="utf-8")
                m["files"][p.name] = {"status": "ok", "date": res.date, "sig": _file_sig(p), "sha256": _sha256(p),
                                      "ingest_version": INGEST_VERSION, "processing_s": res.stats["processing_s"],
                                      "ingested_at": datetime.now(timezone.utc).isoformat()}
            except Exception as e:  # recorded, other files continue
                m["files"][p.name] = {"status": "error", "error": str(e)[:300], "sig": _file_sig(p),
                                      "ingest_version": INGEST_VERSION}
            self._save_manifest(m)
        if progress:
            progress(len(todo), len(todo), "")
        return {"processed": len(todo), "seconds": round(time.time() - t_all, 1)}

    # ----- queries -----
    def days(self) -> list[str]:
        return sorted(p.stem for p in (self.root / "stats").glob("*.json"))

    def day_stats(self, date: str) -> dict:
        p = self.root / "stats" / f"{date}.json"
        if not p.exists():
            raise KeyError(date)
        return json.loads(p.read_text(encoding="utf-8"))

    def vessels(self, date: str) -> pd.DataFrame:
        p = self.root / "vessels" / f"{date}.parquet"
        if not p.exists():
            raise KeyError(date)
        return pd.read_parquet(p)

    def positions(self, date: str, t0: float | None = None, t1: float | None = None, track_ids=None,
                  bbox: tuple[float, float, float, float] | None = None, usable_only: bool = True) -> pd.DataFrame:
        p = self.root / "positions" / f"{date}.parquet"
        if not p.exists():
            raise KeyError(date)
        filters = []
        if t0 is not None:
            filters.append(("ts", ">=", int(t0)))
        if t1 is not None:
            filters.append(("ts", "<=", int(t1)))
        if track_ids is not None:
            filters.append(("track_id", "in", [int(x) for x in track_ids]))
        df = pd.read_parquet(p, filters=filters or None)
        if usable_only:
            df = df[(df["q"].to_numpy() & Q_UNUSABLE) == 0]
        if bbox:
            df = df[df["lon"].between(bbox[0], bbox[2]) & df["lat"].between(bbox[1], bbox[3])]
        return df.reset_index(drop=True)


if __name__ == "__main__":  # python -m marevia.data.official_ais [version]
    import sys

    from ..config import settings

    ver = sys.argv[1] if len(sys.argv) > 1 else "v1.0"
    store = OfficialStore(settings.official_dir / ver, settings.derived_dir / f"official.{ver}")
    r = store.ingest(lambda i, n, f: print(f"[{i}/{n}] {f}", flush=True))
    print(r)
