"""Official scenario JSON (format_surumu 1.0) + causal traffic access.

Every parameter is read from the file (adim_sn, fizik, bitis, cpa_kontrol...). `gercek_iz` is optional and is
only exposed for evaluation/visualisation through `Scenario.recorded`, never to the decision pipeline.
Traffic: the file contains the full traffic, but `CausalTraffic.snapshot(t)` returns only records with
ts <= t0 + t (no interpolation forward, no future records); duplicates of (vessel, ts) keep the record that
appears LAST in the file (README rule).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

SUPPORTED_FORMATS = ("1.0",)
REQUIRED = ("format_surumu", "senaryo_id", "adim_sn", "t0_ts", "gemi", "baslangic", "fizik", "bitis", "cpa_kontrol", "trafik")

# AIS "not available"/invalid values (ITU-R M.1371): lat 91, lon 181, sog 102.3, cog 360, heading 511
def clean_ais(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ("lat", "lon", "sog", "cog", "heading", "rot_deg_min", "length_m", "beam_m", "draft_m", "ship_type"):
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "lat" in df:
        df.loc[(df["lat"].abs() > 90), "lat"] = np.nan
    if "lon" in df:
        df.loc[(df["lon"].abs() > 180), "lon"] = np.nan
    if "sog" in df:
        df.loc[(df["sog"] >= 102.2) | (df["sog"] < 0), "sog"] = np.nan
    if "cog" in df:
        df.loc[(df["cog"] >= 360) | (df["cog"] < 0), "cog"] = np.nan
    if "heading" in df:
        df.loc[(df["heading"] >= 360) | (df["heading"] < 0), "heading"] = np.nan
    if "rot_deg_min" in df:
        df.loc[df["rot_deg_min"].abs() > 720, "rot_deg_min"] = np.nan
    for c in ("length_m", "beam_m", "draft_m"):
        if c in df:
            df.loc[df[c] <= 0, c] = np.nan
    return df


@dataclass
class Scenario:
    raw: dict
    path: str = ""
    warnings: list = field(default_factory=list)

    @property
    def id(self) -> str: return str(self.raw["senaryo_id"])
    @property
    def dt(self) -> float: return float(self.raw["adim_sn"])
    @property
    def t0(self) -> float: return float(self.raw["t0_ts"])
    @property
    def ship(self) -> dict: return self.raw["gemi"]
    @property
    def start(self) -> dict: return self.raw["baslangic"]
    @property
    def phys(self) -> dict: return self.raw["fizik"]
    @property
    def end(self) -> dict: return self.raw["bitis"]
    @property
    def cpa_cfg(self) -> dict: return self.raw["cpa_kontrol"]
    @property
    def history(self) -> pd.DataFrame:
        h = clean_ais(pd.DataFrame(self.raw.get("gecmis") or []))
        if len(h):
            h = h.dropna(subset=["lat", "lon"]).drop_duplicates("ts", keep="last").sort_values("ts")
        return h.reset_index(drop=True)
    @property
    def has_recorded(self) -> bool: return bool(self.raw.get("gercek_iz"))
    @property
    def recorded(self) -> pd.DataFrame | None:
        """EVALUATION / VISUALISATION ONLY. Never pass to the policy."""
        if not self.raw.get("gercek_iz"):
            return None
        g = clean_ais(pd.DataFrame(self.raw["gercek_iz"]))
        return g.dropna(subset=["lat", "lon"]).drop_duplicates("ts", keep="last").sort_values("ts").reset_index(drop=True)

    def summary(self) -> dict:
        return {"senaryo_id": self.id, "format_surumu": self.raw["format_surumu"], "tur": self.raw.get("tur"),
                "adim_sn": self.dt, "t0_ts": self.t0, "gemi": self.ship, "baslangic": self.start, "fizik": self.phys,
                "bitis": self.end, "cpa_kontrol": self.cpa_cfg, "n_trafik": len(self.raw["trafik"]),
                "n_gecmis": len(self.raw.get("gecmis") or []), "gercek_iz_var": self.has_recorded,
                "n_gemi_trafik": int(pd.Series([r.get("track_id") for r in self.raw["trafik"]]).nunique()),
                "path": self.path, "warnings": self.warnings}


def parse_scenario(obj: dict, path: str = "") -> Scenario:
    missing = [k for k in REQUIRED if k not in obj]
    if missing:
        raise ValueError(f"scenario missing fields: {missing}")
    w = []
    if str(obj["format_surumu"]) not in SUPPORTED_FORMATS:
        w.append(f"format_surumu {obj['format_surumu']} not verified (supported: {SUPPORTED_FORMATS}); fields read by name")
    for k in ("rota_degisim_max_derece", "hiz_degisim_max_kn", "sog_min_kn", "sog_max_kn"):
        if k not in obj["fizik"]:
            raise ValueError(f"fizik.{k} missing")
    for k in ("cikis_enlemi", "max_sure_sn"):
        if k not in obj["bitis"]:
            raise ValueError(f"bitis.{k} missing")
    for k in ("lat", "lon", "sog", "cog"):
        if obj["baslangic"].get(k) is None:
            raise ValueError(f"baslangic.{k} missing")
    if float(obj["adim_sn"]) <= 0:
        raise ValueError("adim_sn must be > 0")
    return Scenario(obj, path, w)


def load_scenario(path: Path | str) -> Scenario:
    p = Path(path)
    return parse_scenario(json.loads(p.read_text(encoding="utf-8")), str(p))


class CausalTraffic:
    """Traffic records with strictly causal access.

    Internally the full table is held (it is in the input file), but the only query API is `snapshot(t_abs)`:
    for each vessel the latest record with ts <= t_abs and age <= max_age_s. Positions are NOT extrapolated here.
    """

    def __init__(self, records, max_age_s: float):
        df = pd.DataFrame(records)
        if len(df) == 0:
            df = pd.DataFrame(columns=["track_id", "ts", "lat", "lon", "sog", "cog", "heading", "length_m", "beam_m", "ship_type"])
        df["_ord"] = np.arange(len(df))
        df = clean_ais(df)
        df = df.dropna(subset=["lat", "lon", "ts"])
        # duplicates (same vessel, same ts): the record appearing later in the file wins
        df = df.sort_values(["ts", "_ord"]).drop_duplicates(["track_id", "ts"], keep="last")
        self.max_age_s = float(max_age_s)
        self._ts = df["ts"].to_numpy(float)
        self._df = df.reset_index(drop=True)
        self.n_duplicates_dropped = len(records) - len(df) if records is not None else 0
        self.queries: list[float] = []  # audit: every time queried (leakage test checks monotone & causal)

    def snapshot(self, t_abs: float) -> pd.DataFrame:
        self.queries.append(float(t_abs))
        hi = np.searchsorted(self._ts, t_abs, side="right")  # records with ts <= t_abs only
        lo = np.searchsorted(self._ts, t_abs - self.max_age_s, side="left")
        sub = self._df.iloc[lo:hi]
        if len(sub) == 0:
            return sub.assign(age_s=[])
        sub = sub.drop_duplicates("track_id", keep="last")
        return sub.assign(age_s=t_abs - sub["ts"].to_numpy(float)).reset_index(drop=True)

    # evaluation-only: full-information traffic positions (never used by the policy)
    def eval_positions_at(self, t_abs: float, max_gap_s: float = 120.0) -> pd.DataFrame:
        df = self._df
        w = df[(df["ts"] >= t_abs - max_gap_s) & (df["ts"] <= t_abs + max_gap_s)]
        out = []
        for tid, g in w.groupby("track_id"):
            ts = g["ts"].to_numpy(float)
            if ts[0] > t_abs or ts[-1] < t_abs:
                continue
            j = np.searchsorted(ts, t_abs)
            if ts[j] == t_abs:
                r = g.iloc[j]; out.append((tid, r.lat, r.lon, r.length_m)); continue
            a, b = g.iloc[j - 1], g.iloc[j]
            f = (t_abs - a.ts) / (b.ts - a.ts)
            out.append((tid, a.lat + f * (b.lat - a.lat), a.lon + f * (b.lon - a.lon), b.length_m))
        return pd.DataFrame(out, columns=["track_id", "lat", "lon", "length_m"])
