"""Official scenario runner (headless, offline, deterministic).

Loop per adim_sn step (all limits read from the scenario):
 1. causal traffic snapshot: records with ts <= t0+t and age <= min(kayit_yasi_max_sn, training age)
 2. causal features  3. trained policy proposal (raw output logged)
 4. physical limits (course change, speed change, sog min/max) + safety shield
 5. apply final action, advance with the OFFICIAL `ilerlet`  6. record  7. stop at cikis_enlemi or max_sure_sn
Policies: "ai" (trained model + shield), "ai_raw" (trained model, physical limits only), "baseline" (official
baseline from the rules text: 9.1 kn, course = axis direction - atan(e/300 m), physical limits, no traffic), "recorded"
(gercek_iz resampled to the step; evaluation only, absent in final scenarios).
All metrics except the official grounding count are UNOFFICIAL (the rules document with the official scoring /
CPA definition / submission schema was not supplied).
"""
from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Geod

from .dataset import MAX_BRACKET_GAP, action, interp_pos
from .features import KNOT, MAX_AGE_S, extrapolate_targets, own_features, traffic_features
from .geo import Axis, forbidden_raster, wrap180
from .model import Policy, load_policy
from .package import get_package
from .rules import BASELINE_E_SCALE_M, BASELINE_SOG_KN, OfficialTraffic, iz_from_trajectory, safety_report
from .safety import Shield, ShieldConfig, Targets, clip_action
from .scenario import CausalTraffic, Scenario, load_scenario

GEOD = Geod(ellps="WGS84")
RUNNER_VERSION = "o1"
POLICIES = ("ai", "ai_raw", "baseline", "recorded")


@dataclass
class Ctx:
    pkg: object
    axis: Axis
    raster: object
    policy: Policy | None
    phys: dict
    dt: float
    L: float
    B: float
    T: float
    sog_entry: float = float("nan")
    sog_hist: float = float("nan")


def _f(v):
    try:
        v = float(v)
        return v if np.isfinite(v) and v > 0 else np.nan
    except (TypeError, ValueError):
        return np.nan


def initial_prev_action(sc: Scenario):
    """Previous realized action from gecmis (same definition as training): course/speed pos(t-30)->pos(t)."""
    st = sc.start
    h = sc.history
    if len(h) >= 2:
        ts = np.r_[h.ts.to_numpy(float), float(st.get("ts", sc.t0))]
        la = np.r_[h.lat.to_numpy(float), float(st["lat"])]
        lo = np.r_[h.lon.to_numpy(float), float(st["lon"])]
        t = ts[-1]
        (a2, o2), (a1, o1) = [interp_pos(ts, la, lo, np.array([t - k * sc.dt])) for k in (2, 1)]
        if np.isfinite(a1[0]) and np.isfinite(a2[0]):
            c1, s1 = action(a1, o1, la[-1:], lo[-1:], sc.dt)
            c2, s2 = action(a2, o2, a1, o1, sc.dt)
            return float(c1[0]), float(s1[0]), float(wrap180(c1[0] - c2[0])), float(s1[0] - s2[0]), "gecmis"
    return float(st["cog"]), float(st["sog"]), 0.0, 0.0, "baslangic"


def _targets(ctx: Ctx, snap: pd.DataFrame) -> Targets:
    if len(snap) == 0:
        e = np.array([])
        return Targets(e, e, e, e, e, e, e, [])
    tx, ty = ctx.pkg.xy(snap.lat.to_numpy(float), snap.lon.to_numpy(float))
    sog, cog, age = snap.sog.to_numpy(float), snap.cog.to_numpy(float), snap.age_s.to_numpy(float)
    ex, ey = extrapolate_targets(tx, ty, sog, cog, age)
    v = np.nan_to_num(sog, nan=0.0) * KNOT
    c = np.radians(np.nan_to_num(cog, nan=0.0))
    return Targets(np.asarray(ex), np.asarray(ey), v * np.sin(c), v * np.cos(c), cog, sog,
                   snap.length_m.to_numpy(float) if "length_m" in snap else np.full(len(snap), np.nan),
                   snap.track_id.tolist(),
                   beam=snap.beam_m.to_numpy(float) if "beam_m" in snap else None,
                   hdg=np.where(np.isfinite(hd := snap.heading.to_numpy(float)), hd, cog) if "heading" in snap else cog)


def _axis_point(axis: Axis, s: float):
    e = axis.e
    s = float(np.clip(s, 0, axis.length))
    i = int(np.clip(np.searchsorted(e.s0, s, side="right") - 1, 0, len(e.L) - 1))
    f = (s - e.s0[i]) / e.L[i]
    return e.lat[i] + f * (e.lat[i + 1] - e.lat[i]), e.lon[i] + f * (e.lon[i + 1] - e.lon[i])


def cpa_linear(ox, oy, ocog, osog, tg: Targets):
    if len(tg.x) == 0:
        return np.array([]), np.array([]), np.array([])
    ovx, ovy = osog * KNOT * np.sin(np.radians(ocog)), osog * KNOT * np.cos(np.radians(ocog))
    rx, ry = tg.x - ox, tg.y - oy
    wx, wy = tg.vx - ovx, tg.vy - ovy
    w2 = np.maximum(wx * wx + wy * wy, 1e-9)
    tcpa = -(rx * wx + ry * wy) / w2
    cpa = np.hypot(rx + wx * np.clip(tcpa, 0, None), ry + wy * np.clip(tcpa, 0, None))
    return np.hypot(rx, ry), cpa, tcpa


def run_scenario(sc: Scenario, policy: str = "ai", model: Policy | None = None, shield_cfg: ShieldConfig | None = None,
                 record_frames: bool = True, frame_radius_m: float = 3704.0, progress=None) -> dict:
    if policy not in POLICIES:
        raise ValueError(policy)
    pkg = get_package()
    axis, raster = Axis(pkg), forbidden_raster()
    g = sc.ship
    ctx = Ctx(pkg, axis, raster, None, sc.phys, sc.dt, _f(g.get("length_m")), _f(g.get("beam_m")), _f(g.get("draft_m")))
    if policy in ("ai", "ai_raw"):
        ctx.policy = model or load_policy()
    hist = sc.history
    ctx.sog_entry = _f(sc.start.get("sog")) if sc.start.get("sog") is not None else np.nan
    ctx.sog_hist = float(hist.sog.mean()) if len(hist) and "sog" in hist and hist.sog.notna().any() else np.nan
    shield = Shield(ctx, shield_cfg or ShieldConfig(enabled=(policy == "ai")))
    max_age = min(float(sc.cpa_cfg.get("kayit_yasi_max_sn", MAX_AGE_S)), MAX_AGE_S)
    traffic = CausalTraffic(sc.raw["trafik"], max_age)
    cpa_r = float(sc.cpa_cfg.get("yaricap_nm", 2.0)) * 1852.0
    exit_lat, t_max = float(sc.end["cikis_enlemi"]), float(sc.end["max_sure_sn"])
    st = sc.start
    lat, lon = float(st["lat"]), float(st["lon"])
    cog, sog = float(st["cog"]), float(st["sog"])  # official state at t=0 (limits apply relative to this)
    pcog, psog, dcog_prev, dsog_prev, prev_src = initial_prev_action(sc)
    base_sog = float(np.clip(sog, sc.phys["sog_min_kn"], sc.phys["sog_max_kn"]))
    rec = None
    if policy == "recorded":
        rec = sc.recorded
        if rec is None or len(rec) < 2:
            raise ValueError("scenario has no gercek_iz (recorded track)")
    rows, frames, lat_ms = [], [], []
    t, status = 0.0, "running"
    while True:
        if progress is not None:   # may raise to cancel (UI job)
            progress(t, t_max)
        t_abs = sc.t0 + t
        snap = traffic.snapshot(t_abs)
        tg = _targets(ctx, snap)
        x, y = pkg.xy(np.array([lat]), np.array([lon]))
        S, E, Hd = axis.s_e(lat, lon)
        info: dict = {}
        t1 = time.perf_counter()
        if policy in ("ai", "ai_raw"):
            Fo = own_features(x, y, S, E, Hd, pcog, psog, dcog_prev, dsog_prev, ctx.L, ctx.B, ctx.T, axis, raster,
                              ctx.sog_entry, ctx.sog_hist)
            Ft = traffic_features(x, y, [pcog], [psog], tg.x, tg.y, tg.cog, tg.sog, tg.length)
            raw_c, raw_s = ctx.policy.predict(np.hstack([Fo, Ft]), Hd, [pcog], [psog])
            raw_c, raw_s = float(raw_c[0]), float(raw_s[0])
            pc_, ps_ = clip_action(cog, sog, raw_c, raw_s, sc.phys)
            pc_, ps_ = float(pc_), float(ps_)
            info.update(model_cog=raw_c, model_sog=raw_s, limited_cog=pc_, limited_sog=ps_,
                        phys_limited=bool(abs(wrap180(pc_ - raw_c)) > 1e-3 or abs(ps_ - raw_s) > 1e-3))
            if policy == "ai":
                d = shield.decide(lat, lon, cog, sog, pcog if t > 0 else pcog, psog, pc_, ps_, tg)
                new_c, new_s = d.pop("cog"), d.pop("sog")
                info.update(shield=d)
            else:
                new_c, new_s = pc_, ps_
        elif policy == "baseline":
            # official baseline (rules text): target 9.1 kn, course = axis direction - atan(e / 300 m),
            # physical limits, no traffic awareness, no ML
            tgt_c = (float(Hd[0]) - np.degrees(np.arctan(float(E[0]) / BASELINE_E_SCALE_M))) % 360.0
            new_c, new_s = clip_action(cog, sog, tgt_c, BASELINE_SOG_KN, sc.phys)
            new_c, new_s = float(new_c), float(new_s)
        else:  # recorded: positions of gercek_iz interpolated at the step grid (evaluation only)
            # Linear interpolation across the whole record. A bracket gap longer than the training limit (90 s) is
            # bridged linearly and flagged; it must NOT fall back to the last point (that would teleport the ship to
            # the exit, as happened with a 140 s gap in acik_03 before this fix).
            ts_r = rec.ts.to_numpy(float)
            tq = min(t_abs + sc.dt, ts_r[-1])
            la1 = np.array([np.interp(tq, ts_r, rec.lat.to_numpy(float))])
            lo1 = np.array([np.interp(tq, ts_r, rec.lon.to_numpy(float))])
            j = int(np.clip(np.searchsorted(ts_r, tq, side="right"), 1, len(ts_r) - 1))
            gap = ts_r[j] - ts_r[j - 1]
            if gap > 90.0:
                info["recorded_gap_bridged_s"] = float(gap)
            c_, s_ = action(np.array([lat]), np.array([lon]), la1, lo1, sc.dt)
            new_c, new_s = float(c_[0]), float(s_[0])
        lat_ms.append((time.perf_counter() - t1) * 1000)
        # unofficial decision-time traffic metrics (causal observations within the scenario's CPA radius)
        rng, cpa, tcpa = cpa_linear(float(x[0]), float(y[0]), new_c, new_s, tg)
        inr = rng <= cpa_r if len(rng) else np.array([], bool)
        fut = inr & (tcpa >= 0) if len(rng) else inr
        row = {"t": t, "ts": t_abs, "lat": lat, "lon": lon, "cog": new_c, "sog": new_s, "s_m": float(S[0]), "e_m": float(E[0]),
               "axis_dir": float(Hd[0]), "n_obs_2nm": int(inr.sum()),
               "min_range_m": float(rng[inr].min()) if inr.any() else None,
               "min_cpa_m": float(cpa[fut].min()) if fut.any() else None,
               "tcpa_at_min_cpa_s": float(tcpa[fut][np.argmin(cpa[fut])]) if fut.any() else None, **info}
        rows.append(row)
        if record_frames:
            near = rng <= frame_radius_m if len(rng) else np.array([], bool)
            brg = (np.degrees(np.arctan2(tg.x - x[0], tg.y - y[0])) % 360.0) if len(rng) else np.array([])
            fr = snap[near] if len(snap) else snap
            dr_lon, dr_lat = (pkg.bogaz._UTM.transform(tg.x[near], tg.y[near], direction="INVERSE") if near.any() else ([], []))
            frames.append({"t": t, "targets": [
                {"id": int(r.track_id), "lat": float(r.lat), "lon": float(r.lon), "lat_dr": float(dr_lat[i]), "lon_dr": float(dr_lon[i]),
                 "sog": None if pd.isna(r.sog) else float(r.sog),
                 "cog": None if pd.isna(r.cog) else float(r.cog), "age_s": float(r.age_s),
                 "len": None if "length_m" not in fr or pd.isna(r.length_m) else float(r.length_m),
                 "beam": None if "beam_m" not in fr or pd.isna(r.beam_m) else float(r.beam_m),
                 "hdg": None if "heading" not in fr or pd.isna(r.heading) else float(r.heading),
                 "type": None if "ship_type" not in fr or pd.isna(r.ship_type) else int(r.ship_type),
                 "range_m": float(rng[near][i]), "cpa_m": float(cpa[near][i]), "tcpa_s": float(tcpa[near][i]),
                 "bearing_deg": float(brg[near][i])}
                for i, r in enumerate(fr.itertuples())]})
        # advance with the official movement function
        la2, lo2 = pkg.ilerlet(lat, lon, new_c, new_s, sc.dt)
        dcog_prev, dsog_prev = float(wrap180(new_c - pcog)), new_s - psog
        pcog, psog = new_c, new_s
        cog, sog = new_c, new_s
        lat, lon = float(la2), float(lo2)
        t += sc.dt
        if lat >= exit_lat:
            status = "completed"
        elif t >= t_max:
            status = "timeout"
        if status != "running":
            rows.append({"t": t, "ts": sc.t0 + t, "lat": lat, "lon": lon, "cog": cog, "sog": sog, "final": True})
            break
    traj = pd.DataFrame(rows)
    res = {"runner_version": RUNNER_VERSION, "scenario": sc.summary(), "policy": policy, "status": status,
           "prev_action_source": prev_src, "axis_length_m": float(axis.length), "traffic_max_age_used_s": max_age,
           "duplicates_dropped": traffic.n_duplicates_dropped,
           "model": None if ctx.policy is None else {"name": ctx.policy.name, "version": ctx.policy.version,
                                                     "algo": ctx.policy.algo, "variant": ctx.policy.variant},
           "shield": None if policy != "ai" else shield.cfg.__dict__,
           "trajectory": traj.replace({np.nan: None}).to_dict("records"), "frames": frames if record_frames else None,
           "latency_ms": {"mean": float(np.mean(lat_ms)), "p95": float(np.percentile(lat_ms, 95)), "max": float(np.max(lat_ms))}}
    res["metrics"] = evaluate(sc, traj, traffic, ctx, status, res)
    # official-rules block (rules text 2026-12-12): submission track, official CPA table, 50 m collision, limits
    iz = iz_from_trajectory(res, sc)
    rep = safety_report(sc, iz, pkg.hk, OfficialTraffic(sc.raw["trafik"], pkg.ilerlet,
                                                         float(sc.cpa_cfg.get("kayit_yasi_max_sn", 180.0))))
    cpa_df, min_sep = rep.pop("_cpa"), rep.pop("_min_sep")
    res["metrics"]["official_rules"] = rep
    res["iz"] = iz.to_dict("records")
    res["cpa"] = cpa_df.to_dict("records")
    for k, row in enumerate(res["trajectory"]):
        row["official_min_sep_m"] = float(min_sep[k]) if k < len(min_sep) and np.isfinite(min_sep[k]) else None
    return res


def evaluate(sc: Scenario, traj: pd.DataFrame, traffic: CausalTraffic, ctx: Ctx, status: str, res: dict) -> dict:
    """Metrics. 'official' only where the supplied helper defines it (grounding); everything else UNOFFICIAL."""
    pkg = ctx.pkg
    la, lo = traj.lat.to_numpy(float), traj.lon.to_numpy(float)
    fl = pkg.hk.adim_kontrol(la, lo)
    dc = np.abs(wrap180(np.diff(traj.cog.to_numpy(float))))
    ds = np.abs(np.diff(traj.sog.to_numpy(float)))
    sog = traj.sog.to_numpy(float)
    ph = sc.phys
    # step-to-step limits, including the first step relative to the official start state
    c0, s0 = float(sc.start["cog"]), float(sc.start["sog"])
    dc_all = np.r_[abs(wrap180(traj.cog.iloc[0] - c0)), dc[:-1]] if len(dc) else np.array([])
    ds_all = np.r_[abs(traj.sog.iloc[0] - s0), ds[:-1]] if len(ds) else np.array([])
    eps = 1e-6
    viol = {"course_change": int((dc_all > ph["rota_degisim_max_derece"] + eps).sum()),
            "speed_change": int((ds_all > ph["hiz_degisim_max_kn"] + eps).sum()),
            "sog_range": int(((sog[:-1] < ph["sog_min_kn"] - eps) | (sog[:-1] > ph["sog_max_kn"] + eps)).sum())}
    # evaluation-only actual separation (full traffic interpolated at step times; NOT available to the policy)
    L = ctx.L if np.isfinite(ctx.L) else 100.0
    seps, contacts, close = [], 0, {"lt_100m": 0, "lt_200m": 0, "lt_0_25nm": 0}
    for r in traj.itertuples():
        tp = traffic.eval_positions_at(float(r.ts))
        if len(tp) == 0:
            seps.append(np.nan); continue
        _, _, d = GEOD.inv(np.full(len(tp), r.lon), np.full(len(tp), r.lat), tp.lon.to_numpy(float), tp.lat.to_numpy(float))
        d = np.asarray(d)
        seps.append(float(d.min()))
        hull = 0.5 * L + 0.5 * np.nan_to_num(tp.length_m.to_numpy(float), nan=20.0)
        contacts += int((d < hull).any())
        close["lt_100m"] += int((d < 100).any()); close["lt_200m"] += int((d < 200).any()); close["lt_0_25nm"] += int((d < 463).any())
    seps = np.array(seps)
    m = {
        "official": {"karaya_oturma_adimi": int(np.asarray(fl["karaya_oturma"]).sum()),
                     "note": "official helper HaritaKontrol.karaya_oturma_adimi on the 30 s trajectory (sig_su_m=10)"},
        "unofficial": {
            "status": status, "duration_s": float(traj.t.iloc[-1]), "steps": int(len(traj) - 1),
            "kara_ihlali_adim": int(np.asarray(fl["kara_ihlali"]).sum()), "sig_su_ihlali_adim": int(np.asarray(fl["sig_su_ihlali"]).sum()),
            "kapsam_disi_adim": int(np.asarray(fl["kapsam_disi"]).sum()),
            "physical_violations": viol,
            "min_cpa_m_decision_time": None if traj.get("min_cpa_m") is None or traj.min_cpa_m.dropna().empty else float(traj.min_cpa_m.dropna().min()),
            "steps_cpa_lt_0_25nm": int((traj.get("min_cpa_m", pd.Series(dtype=float)).dropna() < 463).sum()),
            "steps_cpa_lt_0_1nm": int((traj.get("min_cpa_m", pd.Series(dtype=float)).dropna() < 185.2).sum()),
            "min_actual_separation_m": None if np.all(np.isnan(seps)) else float(np.nanmin(seps)),
            "steps_with_contact_proxy": contacts, "steps_actual_sep": close,
            "mean_abs_e_m": float(np.nanmean(np.abs(traj.e_m.dropna()))) if "e_m" in traj else None,
            "max_abs_e_m": float(np.nanmax(np.abs(traj.e_m.dropna()))) if "e_m" in traj else None,
            "mean_abs_dcog_deg": float(dc.mean()) if len(dc) else 0.0, "mean_abs_dsog_kn": float(ds.mean()) if len(ds) else 0.0,
            "mean_sog_kn": float(np.mean(sog)),
            "latency_ms_mean": res["latency_ms"]["mean"], "latency_ms_p95": res["latency_ms"]["p95"],
        },
    }
    if "shield" in traj:
        sh = [s for s in traj.shield.tolist() if isinstance(s, dict)]
        ov = [s for s in sh if s.get("override")]
        crit = np.array([(s.get("selected_margin_m") is not None and s["selected_margin_m"] < 0) for s in sh])
        ev, run = [], 0
        for c in list(crit) + [False]:
            if c:
                run += 1
            elif run:
                ev.append(run); run = 0
        m["unofficial"].update({
            "shield_overrides": len(ov), "shield_override_rate": len(ov) / max(len(sh), 1),
            "override_reasons": pd.Series([s["reason"] for s in ov]).value_counts().to_dict() if ov else {},
            "no_admissible_steps": int(sum(s.get("no_admissible", False) for s in sh)),
            "critical_risk_events": len(ev), "critical_risk_steps": int(crit.sum()),
            "critical_risk_event_durations_s": [int(e * sc.dt) for e in ev]})
    if "phys_limited" in traj:
        m["unofficial"]["model_proposals_phys_limited"] = int(traj.phys_limited.astype("boolean").fillna(False).sum())
    m["unofficial"]["official_score"] = None
    m["unofficial"]["official_score_note"] = "scored by the jury (criteria 1-3 need the hidden real track); not computed here"
    return m


def export_trajectory(res: dict, out: Path) -> dict:
    """PROVISIONAL export (official submission schema not supplied): one row per adim_sn step."""
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"senaryo_id": res["scenario"]["senaryo_id"], "t": r["t"], "ts": r["ts"], "lat": round(r["lat"], 7),
             "lon": round(r["lon"], 7), "sog": round(r["sog"], 3), "cog": round(r["cog"], 3)} for r in res["trajectory"]]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    meta = {"PROVISIONAL": "official submission schema not available; columns chosen by MAREVIA",
            "policy": res["policy"], "status": res["status"], "model": res["model"], "rows": len(rows)}
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def run_file(path, policy="ai", **kw) -> dict:
    return run_scenario(load_scenario(path), policy, **kw)
