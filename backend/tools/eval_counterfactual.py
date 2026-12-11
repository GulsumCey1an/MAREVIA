"""Reproducible AI-assisted vs unassisted counterfactual evaluation on REAL official AIS transits.

Both variants: identical initial state (first recorded own sample), identical historical traffic, identical domain,
identical metric code (Metrics); only the controller differs:
  baseline = route follower (pure pursuit on the recorded track at recorded speeds, no collision avoidance)
  ai       = explainable captain (navigation/captain.py, current CaptainConfig defaults)
Historical targets do NOT react to the simulated own ship (stated limitation).

Usage (from backend/): python tools/eval_counterfactual.py DATES PER_DATE OUT.json [workers] [domain: def|emp] [reactive]
  reactive = sensitivity run with the reactive-target ASSUMPTION (targets slow down on their recorded path), same for both variants
  DATES = comma list or "spread:N" (N dates evenly over the dataset)
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[2]
KEYS = ("min_distance_m", "min_distance_non_service_m", "service_craft_contacts", "uncertain_contacts", "reactive_yields", "min_domain_index",
        "critical_risk_s", "high_risk_s", "collision_events", "near_miss_events", "route_deviation_max_m",
        "route_completed_t_s", "manoeuvre_changes", "emergencies", "emergency_warnings")


def _store():
    from marevia.analytics.official_reports import OfficialAnalytics
    from marevia.data.official_ais import OfficialStore
    st = OfficialStore(ROOT / "data/official/v1.0", ROOT / "data/derived/official.v1.0")
    return st, OfficialAnalytics(st)


def run_one(date: str, track_id: int, dom_name: str, reactive: bool = False) -> dict:
    from marevia.risk.scoring import SafetyDomain
    from marevia.simulation.engine import Session
    from marevia.simulation.replay import build_replay_spec
    st, A = _store()
    prof, emp = A.tanker_profile(), A.empirical_domain()
    tr = next(t for t in A.transits(date) if t["track_id"] == track_id)
    row = {"date": date, "track_id": track_id, "length_m": tr.get("length_m"), "domain": dom_name, "reactive_targets": reactive}
    t0 = time.time()
    for ai in (False, True):
        dom = SafetyDomain.from_empirical(emp) if dom_name == "emp" else SafetyDomain()
        spec = build_replay_spec(st, "official.v1.0", date, track_id, "counterfactual", tr, profile=prof, ai_enabled=ai, domain=dom,
                                  reactive_targets=reactive)
        s = Session(spec, ROOT / "data/logs/eval")
        m = s.run_to_end()
        row["ai" if ai else "base"] = {k: m.get(k) for k in KEYS}
    row["wall_s"] = round(time.time() - t0, 1)
    return row


def main():
    dates_arg, per, out = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    dom = sys.argv[5] if len(sys.argv) > 5 else "def"
    reactive = len(sys.argv) > 6 and sys.argv[6] == "reactive"
    st, A = _store()
    days = st.days()
    if dates_arg.startswith("spread:"):
        n = int(dates_arg.split(":")[1])
        dates = [days[int(i)] for i in np.linspace(0, len(days) - 1, n)]
    else:
        dates = dates_arg.split(",")
    jobs = []
    for d in dates:
        trs = [t for t in A.transits(d) if t["status"] == "complete_by_gates"][:per]
        jobs += [(d, t["track_id"]) for t in trs]
    print(f"{len(jobs)} transits, {workers} workers", flush=True)
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(run_one, d, tid, dom, reactive): (d, tid) for d, tid in jobs}
        for f in as_completed(futs):
            r = f.result()
            rows.append(r)
            b, a = r["base"], r["ai"]
            print(r["date"], r["track_id"], "crit", b["critical_risk_s"], "->", a["critical_risk_s"], "coll", b["collision_events"], "->",
                  a["collision_events"], "minNS", b["min_distance_non_service_m"], "->", a["min_distance_non_service_m"],
                  "done", b["route_completed_t_s"], "->", a["route_completed_t_s"], "chg", a["manoeuvre_changes"], f"{r['wall_s']}s", flush=True)
            out.write_text(json.dumps(sorted(rows, key=lambda x: (x["date"], x["track_id"])), indent=1))
    print(json.dumps(summarise(rows)), flush=True)


def summarise(rows: list[dict]) -> dict:
    s = {"n": len(rows)}
    for k in ("critical_risk_s", "high_risk_s", "collision_events", "service_craft_contacts", "uncertain_contacts", "near_miss_events"):
        s[k] = {"base": round(sum(r["base"][k] or 0 for r in rows), 1), "ai": round(sum(r["ai"][k] or 0 for r in rows), 1)}
    s["completed"] = {"base": sum(r["base"]["route_completed_t_s"] is not None for r in rows),
                      "ai": sum(r["ai"]["route_completed_t_s"] is not None for r in rows)}
    better = sum((r["ai"]["critical_risk_s"] or 0) < (r["base"]["critical_risk_s"] or 0) for r in rows)
    worse = sum((r["ai"]["critical_risk_s"] or 0) > (r["base"]["critical_risk_s"] or 0) for r in rows)
    s["critical_ai_better_worse_equal"] = [better, worse, len(rows) - better - worse]
    return s


if __name__ == "__main__":
    main()
