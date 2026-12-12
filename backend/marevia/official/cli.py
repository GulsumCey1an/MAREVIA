"""Offline command line interface (run from backend/):

  python -m marevia.official.cli info                      package + statistics (recomputed)
  python -m marevia.official.cli dataset                   build the leakage-safe training table
  python -m marevia.official.cli train [--algos hgb,et,mlp] [--variants axis,delta] [--val-passages N]
                                                           train candidates, closed-loop validation, select model
  python -m marevia.official.cli test                      closed-loop test-set evaluation of the selected model
  python -m marevia.official.cli run SCENARIO.json [--policy ai|ai_raw|baseline|recorded] [--out DIR]
  python -m marevia.official.cli open [--out DIR]          all official open scenarios x all policies + report
  python -m marevia.official.cli export SCENARIO.json OUT.csv   (PROVISIONAL schema)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

from ..config import Settings


def _ml_dir() -> Path:
    d = Settings().derived_dir / "official_ml"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cmd_info(a):
    from .dataset import catalog
    from .package import get_package
    pkg = get_package()
    cat = catalog(pkg)
    cut = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", dtype={"passage_id": str}, usecols=["passage_id", "phase"])
    gj = pkg.map_geojson()
    from collections import Counter
    out = {"package_dir": str(pkg.dir), "catalog_passages": len(cat), "egitime_uygun": int(cat.egitime_uygun.sum()),
           "veri_hatasi": int(cat.veri_hatasi.sum()), "eligible_and_flagged": int((cat.egitime_uygun & cat.veri_hatasi).sum()),
           "cut_records": len(cut), "cut_passages": int(cut.passage_id.nunique()), "cut_phases": cut.phase.value_counts().to_dict(),
           "map_features": len(gj["features"]), "map_by_type": dict(Counter(f["properties"]["nesne"] for f in gj["features"])),
           "map_source": gj.get("kaynak"), "scenarios": [p.name for p in pkg.scenario_files()],
           "rules_document": "NOT SUPPLIED (README refers to a separate kurallar belgesi)", "fingerprint": pkg.fingerprint()}
    print(json.dumps(out, indent=1, ensure_ascii=False))
    (_ml_dir() / "package_info.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


def cmd_dataset(a):
    from .dataset import build_dataset
    info = build_dataset(workers=a.workers)
    print(json.dumps({k: v for k, v in info.items() if k not in ("features", "fingerprint")}, indent=1))


def _score(row) -> tuple:
    """Closed-loop selection key (lower is better): safety first, then tracking quality, then latency."""
    return (row.passages_grounded, row.cov_out_steps, row.n - row.completed, row.passages_with_contact,
            round(row.mean_abs_e_m, 0), row.latency_ms)


def cmd_train(a):
    from .dataset import DATASET_VERSION, build_dataset
    from .evaluate import aggregate, evaluate_passages, save
    from .model import feature_importance, load_policy, models_dir, save_policy, train_candidate
    p = _ml_dir() / f"dataset_{DATASET_VERSION}.parquet"
    if not p.exists() or a.rebuild:
        build_dataset(workers=a.workers)
    data = pd.read_parquet(p)
    cands = []
    for algo in a.algos.split(","):
        for v in a.variants.split(","):
            _, m = train_candidate(data, algo, v)
            cands.append(m)
            print(f"{m['name']}: val course MAE {m['val']['course_mae_deg']:.2f} deg (persistence "
                  f"{m['val_persistence']['course_mae_deg']:.2f}), speed MAE {m['val']['speed_mae_kn']:.3f} kn "
                  f"(persistence {m['val_persistence']['speed_mae_kn']:.3f}), latency {m['infer_ms_batch15']} ms", flush=True)
    val_p = sorted(data[data.split == "val"].passage_id.unique())[: a.val_passages]
    pols = [("ai_raw", m["name"]) for m in cands] + [("baseline", None), ("recorded", None)]
    t = time.time()
    rows = evaluate_passages(val_p, pols, workers=a.workers)
    agg = aggregate(rows)
    save(rows, agg, "val_closed_loop")
    print(f"closed-loop validation on {len(val_p)} passages ({time.time() - t:.0f} s):")
    print(agg.to_string())
    ml = agg[agg.index.str.startswith("ai_raw:")]
    best = min(ml.itertuples(), key=_score)
    name = best.Index.split(":", 1)[1]
    pol = load_policy(name)
    fi = feature_importance(pol, data)
    sel = {"name": name, "selected_by": "closed-loop validation: grounded passages, coverage exits, incomplete, passages "
           "with contact proxy, mean |e|, latency (lexicographic); open-loop MAE reported for reference",
           "closed_loop_val": json.loads(agg.loc[best.Index].to_json()), "n_val_passages": len(val_p),
           "candidates": [c["name"] for c in cands], "feature_importance": fi}
    meta = pol.meta
    save_policy(pol, {k: v for k, v in meta.items() if k not in ("artifact", "artifact_sha256", "features", "seed", "format")},
                {"closed_loop_val": sel["closed_loop_val"], "feature_importance": fi})
    sel["artifact_sha256"] = load_policy(name).meta["artifact_sha256"]
    (models_dir() / "selected.json").write_text(json.dumps(sel, indent=1, default=float), encoding="utf-8")
    print("SELECTED:", name)
    cmd_calibrate(a)


def cmd_compose(a):
    """İki eğitilmiş adayın rota ve hız modellerini yeniden eğitmeden birleştirir (variant 'hybrid':
    rota = delta adayının rota modeli, hız = axis adayının mutlak hız modeli). Doğrulama MAE'si gerçek veriyle hesaplanır."""
    import hashlib
    from .dataset import DATASET_VERSION
    from .features import FEATURES
    from .model import Policy, _metrics, load_policy, models_dir, save_policy
    c, s_ = load_policy(a.course), load_policy(a.speed)
    assert c.variant == "delta" and s_.variant == "axis", "rota delta, hız axis adayından gelmeli"
    pol = Policy(a.name, "hybrid", c.algo if c.algo == s_.algo else f"{c.algo}+{s_.algo}", c.course_model, s_.speed_model, {})
    data = pd.read_parquet(_ml_dir() / f"dataset_{DATASET_VERSION}.parquet")
    va = data[data.split == "val"]
    t = time.time()
    cog, sog = pol.predict(va[FEATURES].to_numpy(float), va.axis_dir.to_numpy(), va.prev_cog.to_numpy(), va.prev_sog.to_numpy())
    m = {"name": a.name, "algo": pol.algo, "variant": "hybrid", "fit_s": 0.0, "composed_from": {"course": c.name, "speed": s_.name},
         "infer_ms_batch15": round(1000 * (time.time() - t) / max(1, len(va)) * 15, 3), "val": _metrics(va, cog, sog),
         "n_train": c.meta.get("n_train"), "n_val": int(len(va)), "n_train_passages": c.meta.get("n_train_passages"),
         "n_val_passages": c.meta.get("n_val_passages"), "seed": c.meta.get("seed")}
    p = save_policy(pol, m)
    print("yazıldı:", p, m["val"])


def cmd_calibrate(a):
    from .safety import calibrate_d_crit
    print("shield calibration (train split only):", calibrate_d_crit())


def cmd_test(a):
    from .dataset import DATASET_VERSION
    from .evaluate import aggregate, evaluate_passages, save
    from .model import load_policy
    data = pd.read_parquet(_ml_dir() / f"dataset_{DATASET_VERSION}.parquet", columns=["passage_id", "split"])
    pids = sorted(data[data.split == a.split].passage_id.unique())[: a.n]
    names = a.models.split(",") if a.models else [load_policy().name]
    pols = []
    for q in a.policies.split(","):
        pols += [(q, n) for n in names] if q.startswith("ai") else [(q, None)]
    t = time.time()
    rows = evaluate_passages(pids, pols, workers=a.workers)
    agg = aggregate(rows)
    save(rows, agg, f"{a.split}_closed_loop{a.tag}")
    print(f"closed-loop {a.split} on {len(pids)} passages ({time.time() - t:.0f} s):")
    print(agg.to_string())


def _run_one(path, policy, out_dir: Path | None):
    from .runner import export_trajectory, run_file
    r = run_file(path, policy)
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        sid = r["scenario"]["senaryo_id"]
        export_trajectory(r, out_dir / f"{sid}_{policy}_trajectory.csv")
        slim = {k: v for k, v in r.items() if k != "frames"}
        (out_dir / f"{sid}_{policy}_result.json").write_text(json.dumps(slim, default=float, ensure_ascii=False), encoding="utf-8")
    return r


def cmd_run(a):
    r = _run_one(a.scenario, a.policy, Path(a.out) if a.out else None)
    print(json.dumps({"status": r["status"], "model": r["model"], "metrics": r["metrics"]}, indent=1, default=float, ensure_ascii=False))


def cmd_open(a):
    from .package import get_package
    pkg = get_package()
    out = Path(a.out) if a.out else _ml_dir() / "open_scenarios"
    table = []
    for f in pkg.scenario_files():
        for pol in ("recorded", "baseline", "ai_raw", "ai"):
            t = time.time()
            r = _run_one(f, pol, out)
            u = r["metrics"]["unofficial"]
            table.append({"scenario": r["scenario"]["senaryo_id"], "policy": pol, "status": r["status"],
                          "karaya_oturma_adimi(official)": r["metrics"]["official"]["karaya_oturma_adimi"],
                          "duration_s": u["duration_s"], "phys_viol": sum(u["physical_violations"].values()),
                          "kapsam_disi": u["kapsam_disi_adim"], "min_cpa_m": u["min_cpa_m_decision_time"],
                          "cpa_lt_0.1nm_steps": u["steps_cpa_lt_0_1nm"], "min_actual_sep_m": u["min_actual_separation_m"],
                          "contact_proxy_steps": u["steps_with_contact_proxy"], "mean_abs_e_m": u["mean_abs_e_m"],
                          "max_abs_e_m": u["max_abs_e_m"], "mean_abs_dcog": u["mean_abs_dcog_deg"], "mean_abs_dsog": u["mean_abs_dsog_kn"],
                          "overrides": u.get("shield_overrides"), "override_rate": u.get("shield_override_rate"),
                          "no_admissible": u.get("no_admissible_steps"), "crit_events": u.get("critical_risk_events"),
                          "crit_steps": u.get("critical_risk_steps"), "latency_ms": u["latency_ms_mean"], "wall_s": round(time.time() - t, 1)})
            print(table[-1], flush=True)
    df = pd.DataFrame(table)
    df.to_csv(out / "open_scenarios_summary.csv", index=False)
    print(df.to_string())


def cmd_export(a):
    from .runner import export_trajectory, run_file
    r = run_file(a.scenario, a.policy, record_frames=False)
    print(json.dumps(export_trajectory(r, Path(a.out)), indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="marevia.official.cli")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("info").set_defaults(fn=cmd_info)
    p = sp.add_parser("dataset"); p.add_argument("--workers", type=int, default=4); p.set_defaults(fn=cmd_dataset)
    p = sp.add_parser("train"); p.add_argument("--algos", default="hgb,et,mlp"); p.add_argument("--variants", default="axis,delta")
    p.add_argument("--val-passages", type=int, default=59); p.add_argument("--workers", type=int, default=4)
    p.add_argument("--rebuild", action="store_true"); p.set_defaults(fn=cmd_train)
    sp.add_parser("calibrate").set_defaults(fn=cmd_calibrate)
    p = sp.add_parser("test"); p.add_argument("--split", default="test"); p.add_argument("--n", type=int, default=1000)
    p.add_argument("--policies", default="ai,ai_raw,baseline,recorded"); p.add_argument("--tag", default="")
    p.add_argument("--models", default="", help="virgülle model adları (varsayılan: seçili model)")
    p.add_argument("--workers", type=int, default=4); p.set_defaults(fn=cmd_test)
    p = sp.add_parser("compose"); p.add_argument("--course", required=True); p.add_argument("--speed", required=True)
    p.add_argument("--name", required=True); p.set_defaults(fn=cmd_compose)
    p = sp.add_parser("run"); p.add_argument("scenario"); p.add_argument("--policy", default="ai"); p.add_argument("--out")
    p.set_defaults(fn=cmd_run)
    p = sp.add_parser("open"); p.add_argument("--out"); p.set_defaults(fn=cmd_open)
    p = sp.add_parser("export"); p.add_argument("scenario"); p.add_argument("out"); p.add_argument("--policy", default="ai")
    p.set_defaults(fn=cmd_export)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
