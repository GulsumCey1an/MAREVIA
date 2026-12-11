"""Leakage-safe training data for the imitation policy.

Source: veri/kesilmis_gecisler.csv (own tanker, 377 eligible passages) + daily official AIS v1.0 (traffic).
Decision points every 30 s from the entry gate (relative_ts 0), with 3 phase offsets (0/10/20 s) for more samples.
Own state at t is interpolated from the passage's own AIS records; the LABEL is the action the real tanker took over
[t, t+30] expressed in the official movement semantics: geodesic course and speed from pos(t) to pos(t+30), i.e. the
(cog, sog) that `ilerlet(..., dt=30)` would need to reproduce the real track. Features use only data <= t.

Split (by passage, vessel and time): days sorted; last 8 days -> test, previous 8 -> validation, rest -> train;
passages of vessels (track_id) that appear in a later split are removed from the earlier split; the three open
scenario passages and every passage overlapping their time window are excluded entirely; passages flagged
veri_hatasi are excluded.
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Geod

from ..config import Settings
from ..data.official_ais import OfficialStore
from .features import FEATURES, MAX_AGE_S, KNOT, extrapolate_targets, own_features, traffic_features
from .geo import Axis, forbidden_raster, wrap180
from .package import get_package
from .scenario import CausalTraffic, clean_ais

GEOD = Geod(ellps="WGS84")
STEP = 30.0
PHASES = (0.0, 10.0, 20.0)
MAX_BRACKET_GAP = 90.0
MAX_IMPLIED_KN = 30.0
N_TEST_DAYS = 8
N_VAL_DAYS = 8
DATASET_VERSION = "d2"
BBOX = (28.90, 40.95, 29.25, 41.30)


def catalog(pkg=None) -> pd.DataFrame:
    pkg = pkg or get_package()
    return pd.read_csv(pkg.veri / "gecis_katalogu.csv", dtype={"passage_id": str})


def open_scenario_windows(pkg=None) -> list[dict]:
    pkg = pkg or get_package()
    out = []
    for f in pkg.scenario_files():
        s = json.loads(f.read_text(encoding="utf-8"))
        out.append({"senaryo_id": s["senaryo_id"], "t0": float(s["t0_ts"]), "t1": float(s["t0_ts"]) + float(s["bitis"]["max_sure_sn"]),
                    "gemi": s["gemi"]})
    return out


def make_split(cat: pd.DataFrame, windows: list[dict]) -> pd.DataFrame:
    df = cat[["passage_id", "track_id", "gun", "giris_ts", "cikis_ts", "egitime_uygun", "veri_hatasi", "length_m"]].copy()
    df["split"] = ""
    df["reason"] = ""
    df.loc[~df.egitime_uygun, ["split", "reason"]] = ["excluded", "not egitime_uygun (no cut records)"]
    df.loc[df.egitime_uygun & df.veri_hatasi, ["split", "reason"]] = ["excluded", "veri_hatasi flag"]
    for w in windows:
        own = (df.giris_ts - w["t0"]).abs() <= 60
        df.loc[own, ["split", "reason"]] = ["excluded", f"open scenario passage {w['senaryo_id']}"]
        ov = (df.split == "") & (df.giris_ts - 300 < w["t1"]) & (df.cikis_ts > w["t0"] - 300)
        df.loc[ov, ["split", "reason"]] = ["excluded", f"time-overlaps open scenario {w['senaryo_id']}"]
    live = df.split == ""
    days = sorted(df.loc[live, "gun"].unique())
    test_days, val_days = set(days[-N_TEST_DAYS:]), set(days[-N_TEST_DAYS - N_VAL_DAYS:-N_TEST_DAYS])
    df.loc[live, "split"] = df.loc[live, "gun"].map(lambda d: "test" if d in test_days else "val" if d in val_days else "train")
    later_t = set(df.track_id[df.split == "test"])
    later_v = set(df.track_id[df.split == "val"])
    m = (df.split == "train") & df.track_id.isin(later_t | later_v)
    df.loc[m, ["split", "reason"]] = ["excluded", "vessel also in val/test (vessel leakage)"]
    m = (df.split == "val") & df.track_id.isin(later_t)
    df.loc[m, ["split", "reason"]] = ["excluded", "vessel also in test (vessel leakage)"]
    return df


def clean_own(g: pd.DataFrame) -> pd.DataFrame:
    g = clean_ais(g).dropna(subset=["lat", "lon", "ts"])
    g = g.drop_duplicates("ts", keep="last").sort_values("ts")
    # drop physically implausible position jumps (implied speed > 30 kn)
    for _ in range(3):
        if len(g) < 3:
            break
        _, _, d = GEOD.inv(g.lon.values[:-1], g.lat.values[:-1], g.lon.values[1:], g.lat.values[1:])
        dt = np.diff(g.ts.values).astype(float)
        bad = np.r_[False, d / np.maximum(dt, 1.0) / KNOT > MAX_IMPLIED_KN]
        if not bad.any():
            break
        g = g[~bad]
    return g.reset_index(drop=True)


def interp_pos(ts, lat, lon, t):
    """Linear interpolation at times t; NaN outside the records or where the bracketing gap > MAX_BRACKET_GAP."""
    t = np.asarray(t, float)
    j = np.clip(np.searchsorted(ts, t, side="right"), 1, len(ts) - 1)
    a, b = ts[j - 1], ts[j]
    f = np.clip((t - a) / np.maximum(b - a, 1e-9), 0.0, 1.0)
    la = lat[j - 1] + f * (lat[j] - lat[j - 1])
    lo = lon[j - 1] + f * (lon[j] - lon[j - 1])
    ok = (t >= ts[0]) & (t <= ts[-1]) & (((b - a) <= MAX_BRACKET_GAP) | (t == a) | (t == b))
    return np.where(ok, la, np.nan), np.where(ok, lo, np.nan)


def action(lat1, lon1, lat2, lon2, dt=STEP):
    az, _, d = GEOD.inv(lon1, lat1, lon2, lat2)
    return np.asarray(az) % 360.0, np.asarray(d) / dt / KNOT


def _traffic_for(store: OfficialStore, days: list[str], t0: float, t1: float, own_tid: int) -> CausalTraffic:
    parts = []
    for d in days:
        try:
            p = store.positions(d, t0=t0, t1=t1, bbox=BBOX, usable_only=False)
            v = store.vessels(d)[["track_id", "ship_type", "length_m", "beam_m", "draft_m"]]
        except KeyError:
            continue
        parts.append(p.merge(v, on="track_id", how="left"))
    if not parts:
        return CausalTraffic([], MAX_AGE_S)
    df = pd.concat(parts, ignore_index=True)
    df = df[df.track_id != own_tid]
    df = df.rename(columns={"rot": "rot_deg_min"})
    return CausalTraffic(df.to_dict("records"), MAX_AGE_S)


def passage_samples(pid: str, recs: pd.DataFrame, meta: dict, store: OfficialStore) -> pd.DataFrame:
    pkg = get_package(); axis = Axis(pkg); raster = forbidden_raster()
    g = clean_own(recs)
    if len(g) < 10:
        return pd.DataFrame()
    t_entry = float(meta["giris_ts"])
    ts, lat, lon = g.ts.to_numpy(float), g.lat.to_numpy(float), g.lon.to_numpy(float)
    exit_t = float(g.ts[g.phase == "gecis"].max())
    t = np.concatenate([np.arange(t_entry + ph, exit_t - STEP + 1e-6, STEP) for ph in PHASES])
    P = [interp_pos(ts, lat, lon, t + k * STEP) for k in (-2, -1, 0, 1)]
    ok = np.all([np.isfinite(p[0]) for p in P], axis=0)
    t = t[ok]; P = [(p[0][ok], p[1][ok]) for p in P]
    if len(t) == 0:
        return pd.DataFrame()
    (la2, lo2), (la1, lo1), (la0, lo0), (lan, lon_n) = P
    pc2, ps2 = action(la2, lo2, la1, lo1)
    pc, ps = action(la1, lo1, la0, lo0)
    yc, ys = action(la0, lo0, lan, lon_n)
    keep = la0 < 41.22
    S, E, H = axis.s_e(la0, lo0)
    x, y = pkg.xy(la0, lo0)
    L, B, T = (meta.get(k) for k in ("length_m", "beam_m", "draft_m"))
    L, B, T = (np.nan if v is None or pd.isna(v) else float(v) for v in (L, B, T))
    pre = g[(g.ts < t_entry) & (g.ts >= t_entry - 300)]
    at0 = g[g.ts == t_entry]
    sog_entry = float(at0.sog.iloc[-1]) if len(at0) and pd.notna(at0.sog.iloc[-1]) else np.nan
    sog_hist = float(pre.sog.mean()) if len(pre) and pre.sog.notna().any() else np.nan
    Fo = own_features(x, y, S, E, H, pc, ps, wrap180(pc - pc2), ps - ps2, L, B, T, axis, raster, sog_entry, sog_hist)
    days = sorted({pd.to_datetime(v, unit="s").strftime("%Y-%m-%d") for v in (t.min() - 400, t.max() + 60)})
    tr = _traffic_for(store, days, t.min() - MAX_AGE_S - 5, t.max() + 1, int(meta["track_id"]))
    Ft = np.zeros((len(t), 15))
    for i, ti in enumerate(t):
        snap = tr.snapshot(ti)
        if len(snap):
            tx, ty = pkg.xy(snap.lat.to_numpy(float), snap.lon.to_numpy(float))
            ex, ey = extrapolate_targets(tx, ty, snap.sog.to_numpy(float), snap.cog.to_numpy(float), snap.age_s.to_numpy(float))
            Ft[i] = traffic_features(x[i:i + 1], y[i:i + 1], pc[i:i + 1], ps[i:i + 1], ex, ey, snap.cog.to_numpy(float),
                                     snap.sog.to_numpy(float), snap.length_m.to_numpy(float))[0]
        else:
            Ft[i] = traffic_features(x[i:i + 1], y[i:i + 1], pc[i:i + 1], ps[i:i + 1], [], [], [], [], [])[0]
    df = pd.DataFrame(np.hstack([Fo, Ft]), columns=FEATURES)
    df["y_course_axis"] = wrap180(yc - H)
    df["y_dcourse"] = wrap180(yc - pc)
    df["y_sog"] = ys
    df["y_dsog"] = ys - ps
    df["axis_dir"] = H; df["prev_cog"] = pc; df["prev_sog"] = ps; df["y_cog"] = yc
    df["t_rel"] = t - t_entry
    df["passage_id"] = pid; df["track_id"] = int(meta["track_id"]); df["gun"] = meta["gun"]
    return df[keep].reset_index(drop=True)


def _work(args):
    pids, metas, recs_by = args
    s = Settings()
    store = OfficialStore(s.official_dir / "v1.0", s.derived_dir / "official.v1.0")
    out = []
    for pid in pids:
        out.append(passage_samples(pid, recs_by[pid], metas[pid], store))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def build_dataset(out_dir: Path | None = None, workers: int = 4, limit: int | None = None) -> dict:
    pkg = get_package()
    s = Settings()
    out_dir = out_dir or s.derived_dir / "official_ml"
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = catalog(pkg)
    split = make_split(cat, open_scenario_windows(pkg))
    use = split[split.split.isin(["train", "val", "test"])]
    if limit:
        use = use.groupby("split").head(limit)
    cut = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", dtype={"passage_id": str})
    cut = cut[cut.passage_id.isin(set(use.passage_id))]
    recs_by = {k: v for k, v in cut.groupby("passage_id")}
    metas = cat.set_index("passage_id").to_dict("index")
    pids = [p for p in use.passage_id if p in recs_by]
    forbidden_raster()  # build cache before forking
    chunks = [pids[i::workers] for i in range(workers)]
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_work, [(c, {p: metas[p] for p in c}, {p: recs_by[p] for p in c}) for c in chunks]))
    data = pd.concat(parts, ignore_index=True).merge(split[["passage_id", "split"]], on="passage_id")
    data.to_parquet(out_dir / f"dataset_{DATASET_VERSION}.parquet", index=False)
    split.to_csv(out_dir / f"split_{DATASET_VERSION}.csv", index=False)
    info = {"version": DATASET_VERSION, "rows": len(data), "features": FEATURES,
            "rows_by_split": data.split.value_counts().to_dict(),
            "passages_by_split": data.groupby("split").passage_id.nunique().to_dict(),
            "excluded": split[split.split == "excluded"].reason.value_counts().to_dict(),
            "split_rule": f"last {N_TEST_DAYS} days test, previous {N_VAL_DAYS} val, vessel-disjoint, open scenarios excluded",
            "fingerprint": pkg.fingerprint(), "phases_s": PHASES, "step_s": STEP, "traffic_max_age_s": MAX_AGE_S}
    (out_dir / f"dataset_{DATASET_VERSION}.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    return info
