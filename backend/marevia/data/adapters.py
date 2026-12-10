"""AIS field adapters: alias-based mapping proposal + vectorized normalization to the canonical schema.

Canonical AIS columns: mmsi(str) ts(UTC datetime) lat lon sog_kn cog_deg heading_deg rot nav_status
name imo callsign ship_type length_m beam_m draught_m to_bow_m to_stern_m to_port_m to_starboard_m destination
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

CANONICAL = (
    "mmsi", "timestamp", "lat", "lon", "sog", "cog", "heading", "rot", "nav_status", "name", "imo",
    "callsign", "ship_type", "length", "beam", "draught", "to_bow", "to_stern", "to_port", "to_starboard",
    "destination",
)

# normalized-key aliases (lowercase, alnum only). Exact = confidence 1.0, suffix match = 0.7
ALIASES: dict[str, tuple[str, ...]] = {
    "mmsi": ("mmsi", "userid", "mmsino", "mmsinumber"),
    "timestamp": ("timestamp", "basedatetime", "datetime", "time", "ts", "timeutc", "utc", "date",
                  "receivedat", "msgtime", "epoch", "unixtime", "timestamputc", "zaman"),
    "lat": ("lat", "latitude", "y", "enlem"),
    "lon": ("lon", "lng", "long", "longitude", "x", "boylam"),
    "sog": ("sog", "speed", "speedoverground", "sogkn", "sogknots", "hiz"),
    "cog": ("cog", "course", "courseoverground", "rota"),
    "heading": ("heading", "hdg", "trueheading", "pruva"),
    "rot": ("rot", "rateofturn"),
    "nav_status": ("navstatus", "navigationalstatus", "status", "navstat"),
    "name": ("name", "shipname", "vesselname", "gemiadi"),
    "imo": ("imo", "imonumber"),
    "callsign": ("callsign", "callsignal"),
    "ship_type": ("shiptype", "vesseltype", "type", "shipandcargotype"),
    "length": ("length", "loa", "lengthm", "boy"),
    "beam": ("beam", "width", "breadth", "widthm", "genislik"),
    "draught": ("draught", "draft", "draughtm", "drafte", "taban", "su_cekimi", "sucekimi"),
    "to_bow": ("tobow", "dima", "a"),
    "to_stern": ("tostern", "dimb", "b"),
    "to_port": ("toport", "dimc", "c"),
    "to_starboard": ("tostarboard", "dimd", "d"),
    "destination": ("destination", "dest", "varis"),
}

# AIS "not available" sentinels (ITU-R M.1371)
SENTINELS = {"sog": 102.3, "cog": 360.0, "heading": 511.0, "lat": 91.0, "lon": 181.0}


def _norm(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


def propose_mapping(paths: list[str]) -> tuple[dict[str, str], dict[str, float]]:
    """Map canonical field -> source path. GeoJSON Point coordinates (.0=lon, .1=lat) are recognised."""
    mapping: dict[str, str] = {}
    conf: dict[str, float] = {}
    used: set[str] = set()
    normed = {p: _norm(p) for p in paths}
    leaf = {p: _norm(p.split(".")[-1]) for p in paths}
    for canon, aliases in ALIASES.items():
        best, best_c = None, 0.0
        for p in paths:
            if p in used:
                continue
            c = 0.0
            if normed[p] in aliases:
                c = 1.0
            elif leaf[p] in aliases and len(leaf[p]) > 1:
                c = 0.8
            elif any(normed[p].endswith(a) for a in aliases if len(a) >= 4):
                c = 0.6
            if c > best_c:
                best, best_c = p, c
        if best is not None:
            mapping[canon], conf[canon] = best, best_c
            used.add(best)
    if ("lat" not in mapping or "lon" not in mapping) and "geometry.coordinates.0" in paths:
        mapping["lon"], conf["lon"] = "geometry.coordinates.0", 0.9
        mapping["lat"], conf["lat"] = "geometry.coordinates.1", 0.9
    return mapping, conf


@dataclass
class UnitHints:
    sog_unit: str = "kn"  # kn | mps | kmh
    position_unit: str = "auto"  # auto | deg | ais_1e4min
    time_unit: str = "auto"  # auto | iso | s | ms | us


@dataclass
class NormalizeStats:
    rows_in: int = 0
    rows_out: int = 0
    dropped: dict[str, int] = field(default_factory=dict)
    sentinel_nulls: dict[str, int] = field(default_factory=dict)
    invalid_mmsi: int = 0
    transforms: list[str] = field(default_factory=list)

    def add_drop(self, reason: str, n: int) -> None:
        if n:
            self.dropped[reason] = self.dropped.get(reason, 0) + int(n)


def parse_timestamps(s: pd.Series, unit: str = "auto") -> tuple[pd.Series, str]:
    if unit == "iso" or (unit == "auto" and s.dtype == object and not _mostly_numeric(s)):
        return pd.to_datetime(s, utc=True, errors="coerce", format="mixed"), "iso"
    num = pd.to_numeric(s, errors="coerce")
    if unit == "auto":
        med = float(np.nanmedian(num.to_numpy(dtype=float))) if num.notna().any() else 0.0
        unit = "us" if med > 1e14 else "ms" if med > 1e11 else "s"
    return pd.to_datetime(num, unit=unit, utc=True, errors="coerce"), f"epoch_{unit}"


def _mostly_numeric(s: pd.Series) -> bool:
    sample = s.dropna().head(200)
    if sample.empty:
        return False
    return pd.to_numeric(sample, errors="coerce").notna().mean() > 0.95


def normalize_frame(raw: pd.DataFrame, mapping: dict[str, str], hints: UnitHints, stats: NormalizeStats) -> pd.DataFrame:
    """Vectorized: flattened raw records -> canonical AIS frame. Rows without usable time/position are dropped
    and counted; MMSI validity is flagged (not dropped)."""
    stats.rows_in += len(raw)
    out = pd.DataFrame(index=raw.index)

    def col(c: str):
        src = mapping.get(c)
        return raw[src] if src and src in raw.columns else pd.Series(np.nan, index=raw.index)

    mm = col("mmsi")
    mm_num = pd.to_numeric(mm, errors="coerce")
    out["mmsi"] = mm_num.astype("Int64").astype("string")
    out["mmsi_valid"] = mm_num.between(100_000_000, 999_999_999) & (mm_num % 1 == 0)
    stats.invalid_mmsi += int((~out["mmsi_valid"]).sum())

    ts, tkind = parse_timestamps(col("timestamp"), hints.time_unit)
    out["ts"] = ts
    if f"time:{tkind}" not in stats.transforms:
        stats.transforms.append(f"time:{tkind}")

    lat = pd.to_numeric(col("lat"), errors="coerce")
    lon = pd.to_numeric(col("lon"), errors="coerce")
    pos_unit = hints.position_unit
    if pos_unit == "auto":
        med = float(np.nanmedian(np.abs(lat.to_numpy(dtype=float)))) if lat.notna().any() else 0.0
        pos_unit = "ais_1e4min" if med > 90 else "deg"
    if pos_unit == "ais_1e4min":
        lat, lon = lat / 600_000.0, lon / 600_000.0
        if "position:ais_1e4min->deg" not in stats.transforms:
            stats.transforms.append("position:ais_1e4min->deg")
    for c, ser in (("lat", lat), ("lon", lon)):
        sent = ser == SENTINELS[c]
        stats.sentinel_nulls[c] = stats.sentinel_nulls.get(c, 0) + int(sent.sum())
        ser = ser.mask(sent)
        out[c] = ser
    bad_pos = out["lat"].isna() | out["lon"].isna() | ~out["lat"].between(-90, 90) | ~out["lon"].between(-180, 180)
    bad_ts = out["ts"].isna()

    sog = pd.to_numeric(col("sog"), errors="coerce")
    if hints.sog_unit == "mps":
        sog = sog * 3600.0 / 1852.0
    elif hints.sog_unit == "kmh":
        sog = sog / 1.852
    for c, ser, lo, hi in (("sog", sog, 0, 102.2), ("cog", pd.to_numeric(col("cog"), errors="coerce"), 0, 359.99),
                           ("heading", pd.to_numeric(col("heading"), errors="coerce"), 0, 359.99)):
        sent = ser >= SENTINELS[c] - 1e-9
        stats.sentinel_nulls[c] = stats.sentinel_nulls.get(c, 0) + int(sent.sum())
        ser = ser.mask(sent | (ser < lo) | (ser > hi + 1e-9))
        out[{"sog": "sog_kn", "cog": "cog_deg", "heading": "heading_deg"}[c]] = ser

    for c, dst in (("rot", "rot"), ("nav_status", "nav_status"), ("ship_type", "ship_type"), ("length", "length_m"),
                   ("beam", "beam_m"), ("draught", "draught_m"), ("to_bow", "to_bow_m"), ("to_stern", "to_stern_m"),
                   ("to_port", "to_port_m"), ("to_starboard", "to_starboard_m"), ("imo", "imo")):
        out[dst] = pd.to_numeric(col(c), errors="coerce")
    for c in ("name", "callsign", "destination"):
        s = col(c)
        out[c] = s.astype("string").str.strip() if s.notna().any() else pd.Series(pd.NA, index=raw.index, dtype="string")

    stats.add_drop("bad_or_missing_position", int(bad_pos.sum()))
    stats.add_drop("bad_or_missing_timestamp", int((bad_ts & ~bad_pos).sum()))
    out = out[~(bad_pos | bad_ts)]
    stats.rows_out += len(out)
    return out.reset_index(drop=True)
