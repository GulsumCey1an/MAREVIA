"""Closed-loop evaluation of policies on held-out catalog passages (pseudo scenarios) and official scenarios."""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Settings
from .model import load_policy
from .runner import run_scenario

KEYS = ["duration_s", "mean_abs_e_m", "max_abs_e_m", "kapsam_disi_adim", "steps_with_contact_proxy", "min_actual_separation_m",
        "steps_cpa_lt_0_1nm", "mean_abs_dcog_deg", "mean_abs_dsog_kn", "mean_sog_kn", "latency_ms_mean"]


def _summ(res: dict) -> dict:
    u = res["metrics"]["unofficial"]
    out = {"status": res["status"], "ground": res["metrics"]["official"]["karaya_oturma_adimi"], **{k: u.get(k) for k in KEYS}}
    out["phys_viol"] = sum(u["physical_violations"].values())
    for k in ("shield_overrides", "shield_override_rate", "no_admissible_steps", "critical_risk_events", "critical_risk_steps"):
        if k in u:
            out[k] = u[k]
    o = res["metrics"].get("official_rules")
    if o:
        out.update({"off_coll_steps": o["collision_steps"], "off_min_sep_m": o["min_official_separation_m"],
                    "off_phys": sum(o["physical_violations"].values()), "off_valid": o["valid_for_criteria_1_3"]})
    return out


def _work(args):
    pids, policies, model_names = args
    from .pseudo import build_pseudo
    from .package import get_package
    from ..data.official_ais import OfficialStore
    s = Settings()
    store = OfficialStore(s.official_dir / "v1.0", s.derived_dir / "official.v1.0")
    pkg = get_package()
    cut = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", dtype={"passage_id": str})
    cut = cut[cut.passage_id.isin(pids)]
    models = {m: load_policy(m) for m in model_names if m}
    rows = []
    for pid in pids:
        try:
            sc = build_pseudo(pid, cut, store)
        except ValueError as e:
            rows.append({"passage_id": pid, "error": str(e)}); continue
        for pol, mn in policies:
            t = time.time()
            r = run_scenario(sc, pol, model=models.get(mn), record_frames=False)
            row = {"passage_id": pid, "policy": pol, "model": mn, "wall_s": round(time.time() - t, 1), **_summ(r)}
            rec = sc.recorded
            if rec is not None and len(rec) > 2 and pol != "recorded":
                from .geo import Axis
                from .rules import imitation_errors
                ie = imitation_errors(Axis(pkg), pd.DataFrame(r["iz"]), rec, sc.t0)
                row.update({"im_route_m": ie["route_m"], "im_time_s": ie["time_s"], "im_speed_kn": ie["speed_kn"]})
            rows.append(row)
    return rows


def evaluate_passages(pids: list[str], policies: list[tuple[str, str | None]], workers: int = 4) -> pd.DataFrame:
    names = sorted({m for _, m in policies if m})
    chunks = [pids[i::workers] for i in range(workers) if pids[i::workers]]
    with ProcessPoolExecutor(len(chunks)) as ex:
        parts = list(ex.map(_work, [(c, policies, names) for c in chunks]))
    return pd.DataFrame([r for p in parts for r in p])


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    d = df.dropna(subset=["policy"]).copy()
    d["label"] = d.policy + d.model.fillna("").map(lambda m: f":{m}" if m else "")
    d["completed"] = d.status == "completed"
    rec = d[d.policy == "recorded"].set_index("passage_id").duration_s
    d["dur_ratio"] = d.duration_s / d.passage_id.map(rec)
    g = d.groupby("label")
    agg = pd.DataFrame({
        "n": g.size(), "completed": g.completed.sum(), "ground_steps_total": g.ground.sum(),
        "passages_grounded": g.ground.apply(lambda s: int((s > 0).sum())), "cov_out_steps": g.kapsam_disi_adim.sum(),
        "contact_proxy_steps": g.steps_with_contact_proxy.sum(),
        "passages_with_contact": g.steps_with_contact_proxy.apply(lambda s: int((s > 0).sum())),
        "min_sep_median_m": g.min_actual_separation_m.median(), "mean_abs_e_m": g.mean_abs_e_m.mean(),
        "max_abs_e_m_p90": g.max_abs_e_m.quantile(0.9), "dur_ratio_median": g.dur_ratio.median(),
        "mean_abs_dcog": g.mean_abs_dcog_deg.mean(), "phys_viol": g.phys_viol.sum(), "latency_ms": g.latency_ms_mean.mean()})
    if "off_coll_steps" in d:
        agg["off_coll_steps"] = g.off_coll_steps.sum()
        agg["off_coll_passages"] = g.off_coll_steps.apply(lambda x: int((x > 0).sum()))
        agg["off_min_sep_p05_m"] = g.off_min_sep_m.quantile(0.05)
        agg["off_valid_passages"] = g.off_valid.apply(lambda x: int(x.fillna(False).astype(bool).sum()))
    for k in ("im_route_m", "im_time_s", "im_speed_kn"):
        if k in d:
            agg[k] = g[k].mean()
    if "shield_override_rate" in d:
        agg["override_rate"] = g.shield_override_rate.mean()
        agg["no_admissible_steps"] = g.no_admissible_steps.sum()
    return agg.round(3)


def save(df: pd.DataFrame, agg: pd.DataFrame, name: str) -> Path:
    d = Settings().derived_dir / "official_ml" / "eval"
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / f"{name}_rows.csv", index=False)
    agg.to_csv(d / f"{name}_agg.csv")
    (d / f"{name}_agg.json").write_text(json.dumps(json.loads(agg.to_json(orient="index")), indent=1), encoding="utf-8")
    return d
