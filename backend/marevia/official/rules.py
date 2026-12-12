"""EGETHON 2026 official rules, implemented from the published rules text supplied by the team (2026-12-12).

The rules PDF itself is not on this machine; the definitions below follow the text given to us verbatim and must be
re-verified against the organisers' kontrol.py / ornek/calistir.py when they arrive. Until then every score produced
here is a LOCAL ESTIMATE (never a jury score).

Definitions implemented
- Official traffic position at time T: drop records with invalid lat/lon; per track_id take the latest record with
  ts in [T-180, T] (duplicate timestamps: last occurrence in file order); exclude it if SOG/COG is missing,
  SOG >= 102.2 or COG >= 360; propagate it to T with the official `ilerlet`.
- CPA/TCPA: local east/north tangent plane at own latitude (R = 6371008.8 m, x = R*dlon*cos(lat0), y = R*dlat);
  v = SOG*1852/3600*(sin COG, cos COG); r, v relative (target - own); |v| = 0 -> TCPA = 0, CPA = |r|;
  else TCPA = -r.v/|v|^2 (negative kept) and CPA = |r + v*max(0, TCPA)|. CPA in nm, TCPA in s. Every eligible
  vessel within 2 nm, every step including step 0.
- Collision: distance to an official traffic position < 50 m at any step.
- Grounding: official HaritaKontrol (segment touches LNDARE or DEPARE with DRVAL2 <= 10 m).
- Physical limits from the scenario JSON (course change, speed change, SOG range) between consecutive iz rows.
- Collision, grounding, physical violation or not reaching the exit invalidate criteria 1-3 for that scenario.
- Criteria 1-3: s/e comparison on a 100 m grid over the common s range (first arrival, backward motion ignored);
  route = mean |e_model - e_real| (m), time = mean |t_model - t_real| (s), speed = mean |sog_model - sog_real| (kn);
  score = 5 * max(0, 1 - err_model / max(err_baseline, floor)), floors 25 m, 30 s, 0.2 kn.
- Official baseline: target 9.1 kn, course = axis direction - atan(e / 300 m), physical limits, no traffic.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

R_EARTH_M = 6371008.8
NM_M = 1852.0
KN_MS = 1852.0 / 3600.0
COLLISION_M = 50.0
MAX_AGE_S = 180.0
RADIUS_NM = 2.0
SOG_INVALID = 102.2
COG_INVALID = 360.0
GRID_M = 100.0
FLOORS = {"route_m": 25.0, "time_s": 30.0, "speed_kn": 0.2}
BASELINE_SOG_KN = 9.1
BASELINE_E_SCALE_M = 300.0
EPS = 1e-6


def wrap180(a):
    return (np.asarray(a, float) + 180.0) % 360.0 - 180.0


class OfficialTraffic:
    """Official traffic-position definition. Uses only records with ts <= T (causal by construction)."""

    def __init__(self, records, ilerlet, max_age_s: float = MAX_AGE_S):
        df = pd.DataFrame(list(records))
        if len(df) == 0:
            df = pd.DataFrame(columns=["track_id", "ts", "lat", "lon", "sog", "cog"])
        df = df.reset_index(drop=True)
        df["_ord"] = np.arange(len(df))
        for c in ("ts", "lat", "lon", "sog", "cog"):
            df[c] = pd.to_numeric(df.get(c), errors="coerce")
        ok = df.lat.notna() & df.lon.notna() & df.ts.notna() & (df.lat.abs() <= 90) & (df.lon.abs() <= 180)
        self.n_invalid_position = int((~ok).sum())
        df = df[ok].sort_values(["ts", "_ord"], kind="mergesort").reset_index(drop=True)
        self.df = df
        self.ts = df.ts.to_numpy(float)
        self.ilerlet = ilerlet
        self.max_age = float(max_age_s)

    def at(self, T: float) -> pd.DataFrame:
        lo = np.searchsorted(self.ts, T - self.max_age, side="left")
        hi = np.searchsorted(self.ts, T, side="right")
        w = self.df.iloc[lo:hi]
        if len(w) == 0:
            return w.assign(plat=[], plon=[])
        last = w.drop_duplicates("track_id", keep="last")          # sorted by (ts, file order): latest, last occurrence
        bad = last.sog.isna() | last.cog.isna() | (last.sog >= SOG_INVALID) | (last.cog >= COG_INVALID)
        sel = last[~bad]
        if len(sel) == 0:
            return sel.assign(plat=[], plon=[])
        la, lo_ = self.ilerlet(sel.lat.to_numpy(float), sel.lon.to_numpy(float), sel.cog.to_numpy(float),
                               sel.sog.to_numpy(float), T - sel.ts.to_numpy(float))
        return sel.assign(plat=np.asarray(la, float), plon=np.asarray(lo_, float))


def cpa_tcpa(own_lat, own_lon, own_cog, own_sog, t_lat, t_lon, t_cog, t_sog):
    """Official CPA/TCPA. Returns (range_m, cpa_nm, tcpa_s) arrays over targets."""
    t_lat, t_lon = np.asarray(t_lat, float), np.asarray(t_lon, float)
    lat0 = np.radians(own_lat)
    rx = R_EARTH_M * np.radians(t_lon - own_lon) * np.cos(lat0)
    ry = R_EARTH_M * np.radians(t_lat - own_lat)
    ovx, ovy = own_sog * KN_MS * np.sin(np.radians(own_cog)), own_sog * KN_MS * np.cos(np.radians(own_cog))
    tc, ts_ = np.radians(np.asarray(t_cog, float)), np.asarray(t_sog, float) * KN_MS
    vx, vy = ts_ * np.sin(tc) - ovx, ts_ * np.cos(tc) - ovy
    v2 = vx * vx + vy * vy
    with np.errstate(divide="ignore", invalid="ignore"):
        tcpa = np.where(v2 == 0.0, 0.0, -(rx * vx + ry * vy) / np.where(v2 == 0.0, 1.0, v2))
    tp = np.maximum(0.0, tcpa)
    cpa = np.hypot(rx + vx * tp, ry + vy * tp) / NM_M
    return np.hypot(rx, ry), cpa, tcpa


def iz_from_trajectory(res: dict, sc) -> pd.DataFrame:
    """Submission track: row 0 = baslangic exactly; row k = position after k steps with the course/speed used for
    step k (runner rows hold the action applied FROM that row, so actions are shifted by one)."""
    tr = pd.DataFrame(res["trajectory"])
    st = sc.start
    cog = np.r_[float(st["cog"]), tr.cog.to_numpy(float)[:-1]]
    sog = np.r_[float(st["sog"]), tr.sog.to_numpy(float)[:-1]]
    iz = pd.DataFrame({"t": tr.t.to_numpy(float), "ts": sc.t0 + tr.t.to_numpy(float), "lat": tr.lat.to_numpy(float),
                       "lon": tr.lon.to_numpy(float), "cog": cog % 360.0, "sog": sog})
    iz.loc[0, ["lat", "lon"]] = [float(st["lat"]), float(st["lon"])]
    return iz


def cpa_table(iz: pd.DataFrame, traffic: OfficialTraffic, radius_nm: float = RADIUS_NM) -> tuple[pd.DataFrame, np.ndarray]:
    """cpa_<id>.csv rows (ts, track_id, cpa_nm, tcpa_sn) for every eligible vessel within radius at every iz row,
    and the per-row minimum official separation in metres (all eligible vessels, for the 50 m collision rule)."""
    rows, min_sep = [], np.full(len(iz), np.inf)
    for k, r in enumerate(iz.itertuples()):
        tp = traffic.at(float(r.ts))
        if len(tp) == 0:
            continue
        rng, cpa, tcpa = cpa_tcpa(r.lat, r.lon, r.cog, r.sog, tp.plat.to_numpy(), tp.plon.to_numpy(),
                                  tp.cog.to_numpy(float), tp.sog.to_numpy(float))
        min_sep[k] = float(rng.min())
        inr = rng <= radius_nm * NM_M
        for tid, c, tt in zip(tp.track_id.to_numpy()[inr], cpa[inr], tcpa[inr]):
            rows.append((r.ts, tid, float(c), float(tt)))
    return pd.DataFrame(rows, columns=["ts", "track_id", "cpa_nm", "tcpa_sn"]), min_sep


def physical_violations(iz: pd.DataFrame, phys: dict) -> dict:
    dc = np.abs(wrap180(np.diff(iz.cog.to_numpy(float))))
    ds = np.abs(np.diff(iz.sog.to_numpy(float)))
    s = iz.sog.to_numpy(float)[1:]
    return {"course_change": int((dc > phys["rota_degisim_max_derece"] + EPS).sum()),
            "speed_change": int((ds > phys["hiz_degisim_max_kn"] + EPS).sum()),
            "sog_range": int(((s < phys["sog_min_kn"] - EPS) | (s > phys["sog_max_kn"] + EPS)).sum())}


def safety_report(sc, iz: pd.DataFrame, hk, traffic: OfficialTraffic) -> dict:
    cpa, min_sep = cpa_table(iz, traffic, float(sc.cpa_cfg.get("yaricap_nm", RADIUS_NM)))
    fl = hk.adim_kontrol(iz.lat.to_numpy(float), iz.lon.to_numpy(float))
    ground = int(np.asarray(fl["karaya_oturma"]).sum())
    cov = int(np.asarray(fl["kapsam_disi"]).sum())
    phys = physical_violations(iz, sc.phys)
    coll = min_sep < COLLISION_M
    exit_lat, t_max = float(sc.end["cikis_enlemi"]), float(sc.end["max_sure_sn"])
    reached = bool(iz.lat.iloc[-1] >= exit_lat)
    first_exit = int(np.argmax(iz.lat.to_numpy(float) >= exit_lat)) if reached else None
    term_ok = (first_exit == len(iz) - 1) if reached else bool(iz.t.iloc[-1] >= t_max - EPS)
    reasons = []
    if coll.any():
        reasons.append("çarpışma (<50 m)")
    if ground:
        reasons.append("karaya oturma")
    if sum(phys.values()):
        reasons.append("fiziksel ihlal")
    if not reached:
        reasons.append("çıkışa ulaşılamadı")
    fin = np.isfinite(min_sep)
    return {"collision_steps": int(coll.sum()), "min_official_separation_m": float(min_sep[fin].min()) if fin.any() else None,
            "grounding_steps": ground, "out_of_coverage_steps": cov, "physical_violations": phys,
            "reached_exit": reached, "termination_ok": term_ok, "step0_matches_baslangic": _step0_ok(sc, iz),
            "valid_for_criteria_1_3": not reasons, "invalid_reasons": reasons,
            "cpa_rows": int(len(cpa)), "cpa_tracks": int(cpa.track_id.nunique()) if len(cpa) else 0,
            "_cpa": cpa, "_min_sep": min_sep}


def _step0_ok(sc, iz) -> bool:
    st = sc.start
    r = iz.iloc[0]
    return bool(r.t == 0 and abs(r.lat - float(st["lat"])) < 1e-12 and abs(r.lon - float(st["lon"])) < 1e-12
                and abs(r.cog - float(st["cog"]) % 360.0) < 1e-9 and abs(r.sog - float(st["sog"])) < 1e-9)


def first_arrival(s, vals: dict, grid: np.ndarray) -> dict:
    """Interpolate values at grid s positions using only the first arrival (points that advance the running max)."""
    s = np.asarray(s, float)
    prev = np.maximum.accumulate(np.r_[-np.inf, s[:-1]])
    keep = np.isfinite(s) & (s > prev)
    sk = s[keep]
    return {k: np.interp(grid, sk, np.asarray(v, float)[keep]) for k, v in vals.items()}


def imitation_errors(axis, model_iz: pd.DataFrame, real: pd.DataFrame, t0: float) -> dict:
    """real: gercek_iz with ts, lat, lon, sog (evaluation only)."""
    sm, em, _ = axis.s_e(model_iz.lat.to_numpy(float), model_iz.lon.to_numpy(float))
    sr, er, _ = axis.s_e(real.lat.to_numpy(float), real.lon.to_numpy(float))
    lo = max(np.nanmin(sm), np.nanmin(sr))
    hi = min(np.nanmax(sm), np.nanmax(sr))
    grid = np.arange(np.ceil(lo / GRID_M) * GRID_M, hi + 1e-9, GRID_M)
    if len(grid) < 2:
        return {"n_grid": int(len(grid)), "route_m": None, "time_s": None, "speed_kn": None}
    a = first_arrival(sm, {"e": em, "t": model_iz.t.to_numpy(float), "sog": model_iz.sog.to_numpy(float)}, grid)
    b = first_arrival(sr, {"e": er, "t": real.ts.to_numpy(float) - t0, "sog": real.sog.to_numpy(float)}, grid)
    ok = np.isfinite(b["sog"])
    return {"n_grid": int(len(grid)), "s_from_m": float(grid[0]), "s_to_m": float(grid[-1]),
            "route_m": float(np.mean(np.abs(a["e"] - b["e"]))), "time_s": float(np.mean(np.abs(a["t"] - b["t"]))),
            "speed_kn": float(np.mean(np.abs(a["sog"][ok] - b["sog"][ok]))) if ok.any() else None,
            "_profile": {"s_m": grid.tolist(), "model": {k: v.tolist() for k, v in a.items()}, "real": {k: v.tolist() for k, v in b.items()}}}


def criteria_1_3(model_err: dict, base_err: dict, valid: bool) -> dict:
    out = {}
    for key, name in (("route_m", "1_rota"), ("time_s", "2_zaman"), ("speed_kn", "3_hiz")):
        m, b = model_err.get(key), base_err.get(key)
        if m is None or b is None:
            out[name] = None
            continue
        sc = 5.0 * max(0.0, 1.0 - m / max(b, FLOORS[key]))
        out[name] = round(sc, 3) if valid else 0.0
    out["gecerli"] = valid
    out["not"] = "YEREL TAHMİN (resmî kontrol.py gelmeden); jüri puanı değildir"
    return out
