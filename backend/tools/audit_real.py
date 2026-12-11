"""P3 audit of the P2 pipeline on REAL official AIS (compact aggregates only; no raw records are printed).

Usage (from backend/):  python tools/audit_real.py [n_dates] [out.json]
Checks
  A. raw timestamp / unit sanity on one daily file (fractional ts, rot_raw -> rot_deg_min formula, heading vs COG drift)
  B. historical replay fidelity: replayed own position vs independent interpolation of the recorded samples
  C. counterfactual initial state equals the first recorded own sample
  D. CPA/TCPA consistency: captain assessment vs independent lat/lon CPA (compute_cpa with COG/SOG)
  E. zero-risk inside the safety domain; stationary-target share; target overlap (< 30 m for > 60 s)
"""
from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from marevia.analytics.official_reports import OfficialAnalytics  # noqa: E402
from marevia.core.geo import LocalProjection  # noqa: E402
from marevia.data.official_ais import OfficialStore  # noqa: E402
from marevia.risk.cpa import compute_cpa  # noqa: E402
from marevia.simulation.engine import Session  # noqa: E402
from marevia.simulation.replay import build_replay_spec  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/official/v1.0"
DER = ROOT / "data/derived/official.v1.0"
LOG = ROOT / "data/logs/audit"


def raw_checks() -> dict:
    import orjson
    f = sorted(RAW.glob("*.json"))[len(list(RAW.glob("*.json"))) // 2]
    obj = orjson.loads(f.read_bytes())
    frac = n = 0
    rot_err = []
    drift = []
    for v in obj["vessels"]:
        tanker = v.get("ship_type") is not None and 80 <= int(v["ship_type"]) <= 89
        for p in v.get("positions") or ():
            n += 1
            ts = p.get("ts")
            if ts is not None and float(ts) != int(float(ts)):
                frac += 1
            rr, rd = p.get("rot_raw"), p.get("rot_deg_min")
            if rr is not None and rd is not None and abs(rr) < 127 and rr != -128:
                exp = math.copysign((rr / 4.733) ** 2, rr)
                rot_err.append(abs(exp - rd))
            h, c, s = p.get("heading"), p.get("cog"), p.get("sog")
            if tanker and h is not None and c is not None and s is not None and h != 511 and c < 360 and s > 3:
                drift.append(abs(((c - h + 180) % 360) - 180))
    d = np.array(drift)
    return {"file": f.name, "positions": n, "fractional_ts": frac,
            "rot_formula_max_abs_err_deg_min": round(float(max(rot_err)), 4) if rot_err else None,
            "tanker_cog_heading_diff_deg": {"n": len(d), "median": round(float(np.median(d)), 2),
                                            "p90": round(float(np.percentile(d, 90)), 2), "p99": round(float(np.percentile(d, 99)), 2)}}


def audit_transit(st, A, prof, date, tr) -> dict:
    out = {"date": date, "track_id": tr["track_id"]}
    spec = build_replay_spec(st, "official.v1.0", date, tr["track_id"], "historical_replay", tr, profile=prof)
    s = Session(spec, LOG)
    own_raw = st.positions(date, t0=spec.meta["t0_unix"], t1=spec.meta["t1_unix"], track_ids=[tr["track_id"]]) \
        if "track_ids" in st.positions.__code__.co_varnames else None
    ts = own_raw["ts"].to_numpy(float) - spec.meta["t0_unix"]
    la, lo = own_raw["lat"].to_numpy(float), own_raw["lon"].to_numpy(float)
    proj = LocalProjection(la[0], lo[0])
    errs, cpa_d, tcpa_d, zero_in_dom, n_ass, enc = [], [], [], 0, 0, Counter()
    stationary_hi, hi = 0, 0
    close = Counter()
    gap_ok = np.diff(ts) <= 180
    t_wall = time.time()
    while s.status != "finished":
        s.step(10)
        ov = s.own_vessel()
        if ov is None:
            break
        i = np.searchsorted(ts, s.t, side="right") - 1
        if 0 <= i < len(ts) - 1 and gap_ok[i]:
            f = (s.t - ts[i]) / (ts[i + 1] - ts[i])
            elat, elon = la[i] + f * (la[i + 1] - la[i]), lo[i] + f * (lo[i + 1] - lo[i])
            x0, y0 = proj.to_xy(elat, elon)
            x1, y1 = proj.to_xy(ov.lat, ov.lon)
            errs.append(math.hypot(x1 - x0, y1 - y0))
        fr = s.frame()
        tg = {v.vessel_id: v for v in fr.vessels}
        for a in fr.assessments:
            n_ass += 1
            enc[a.encounter] += 1
            tv = tg.get(a.target_id)
            if tv is not None and ov.sog_kn is not None and ov.cog_deg is not None and tv.sog_kn is not None and tv.cog_deg is not None:
                c = compute_cpa(ov, tv)
                if a.tcpa_s >= 0 and c.tcpa_s >= 0 and a.range_m < 3000:
                    cpa_d.append(abs(c.cpa_m - a.cpa_m))
                    tcpa_d.append(abs(c.tcpa_s - a.tcpa_s))
            L = s.spec.own.params.length_m.value
            if a.range_m < s.spec.domain.min_m and a.risk_score == 0:
                zero_in_dom += 1
            if a.risk_level.value in ("high", "critical"):
                hi += 1
                if a.encounter == "stationary":
                    stationary_hi += 1
            if a.range_m < 30:
                close[a.target_id] += 10
    m = s.metrics.summary()
    e = np.array(errs) if errs else np.array([np.nan])
    out.update({
        "replay_pos_err_m": {"max": round(float(np.nanmax(e)), 3), "median": round(float(np.nanmedian(e)), 3)},
        "cpa_vs_independent_abs_diff_m": {"n": len(cpa_d), "median": round(float(np.median(cpa_d)), 1) if cpa_d else None,
                                          "p95": round(float(np.percentile(cpa_d, 95)), 1) if cpa_d else None},
        "tcpa_vs_independent_abs_diff_s": {"median": round(float(np.median(tcpa_d)), 1) if tcpa_d else None,
                                           "p95": round(float(np.percentile(tcpa_d, 95)), 1) if tcpa_d else None},
        "assessments": n_ass, "zero_risk_inside_min_domain": zero_in_dom, "high_or_critical": hi,
        "high_critical_on_stationary": stationary_hi, "encounters": dict(enc),
        "overlap_targets_lt30m_ge60s": {k: v for k, v in close.items() if v >= 60},
        "metrics": {k: m.get(k) for k in ("collision_events", "min_distance_m", "critical_risk_s", "service_craft_contacts")},
        "wall_s": round(time.time() - t_wall, 1)})
    # counterfactual initial state
    cspec = build_replay_spec(st, "official.v1.0", date, tr["track_id"], "counterfactual", tr, profile=prof, ai_enabled=False)
    cs = Session(cspec, LOG)
    o = cs.own_vessel()
    x0, y0 = proj.to_xy(o.lat, o.lon)
    out["counterfactual_init_err_m"] = round(math.hypot(x0, y0), 3)
    out["counterfactual_init_sog_diff_kn"] = round(abs((o.sog_kn or 0) - float(own_raw["sog"].iloc[0])), 3)
    return out


def main():
    n_dates = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    outp = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    st = OfficialStore(RAW, DER)
    A = OfficialAnalytics(st)
    prof = A.tanker_profile()
    days = st.days()
    pick = [days[int(i)] for i in np.linspace(0, len(days) - 1, n_dates)]
    res = {"raw": raw_checks(), "transits": []}
    print(json.dumps(res["raw"]), flush=True)
    for d in pick:
        trs = [t for t in A.transits(d) if t["status"] == "complete_by_gates"]
        if not trs:
            continue
        r = audit_transit(st, A, prof, d, trs[0])
        res["transits"].append(r)
        print(json.dumps(r), flush=True)
    if outp:
        outp.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
