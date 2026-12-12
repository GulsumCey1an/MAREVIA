"""Supervised imitation policy: (features at t) -> (course, speed) for the next official 30 s step.

Target representations (course is circular; both use wrapped differences, never raw 0..360 regression):
  "axis":  course relative to the reference-axis direction at the ship (wrap180), speed absolute (kn)
  "delta": course change vs the previous applied course (wrap180), speed change (kn)
Algorithms (CPU): HistGradientBoosting (GBDT), ExtraTrees, MLP. Selected by validation (open-loop MAE vs a
persistence baseline) AND closed-loop behaviour on validation passages (see runner.evaluate_policy_closed_loop).
Artifacts: data/derived/official_ml/models/<name>.joblib + <name>.json (metrics, features, fingerprints, seed).
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..config import Settings
from .features import FEATURES
from .geo import wrap180

SEED = 20260
MODEL_FORMAT = "m1"
TARGETS = {"axis": ("y_course_axis", "y_sog"), "delta": ("y_dcourse", "y_dsog")}


def models_dir() -> Path:
    d = Settings().derived_dir / "official_ml" / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _single_thread(est) -> None:
    """Inference runs per decision on ~1-40 rows: a thread pool (n_jobs=-1) costs more than it saves and contends with
    evaluation worker processes. Measured: 5.3 ms vs 14.3 ms for 30 rows; predictions differ only by floating-point
    summation order (max |diff| 8.9e-16 deg), and single-thread inference is bit-reproducible."""
    steps = getattr(est, "steps", None)
    for _, s in (steps or [(None, est)]):
        if hasattr(s, "n_jobs"):
            s.n_jobs = 1


def make_estimator(algo: str):
    if algo == "hgb":
        return HistGradientBoostingRegressor(max_iter=400, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40,
                                             l2_regularization=1.0, early_stopping=False, random_state=SEED)
    if algo == "et":
        return make_pipeline(SimpleImputer(strategy="median"),
                             ExtraTreesRegressor(n_estimators=120, min_samples_leaf=20, max_features=0.5, n_jobs=-1, random_state=SEED))
    if algo == "mlp":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             MLPRegressor(hidden_layer_sizes=(64, 64), alpha=1e-3, learning_rate_init=1e-3, max_iter=200,
                                          early_stopping=True, n_iter_no_change=8, random_state=SEED))
    raise ValueError(algo)


@dataclass
class Policy:
    """Loaded trained policy. predict() returns raw model proposals (course deg true, speed kn)."""
    name: str
    variant: str
    algo: str
    course_model: object
    speed_model: object
    meta: dict

    def predict(self, X: np.ndarray, axis_dir, prev_cog, prev_sog):
        yc = self.course_model.predict(X)
        ys = self.speed_model.predict(X)
        if self.variant == "axis":
            cog = (np.asarray(axis_dir) + yc) % 360.0
            sog = ys
        elif self.variant == "hybrid":  # rota: delta modeli (değişim), hız: mutlak hız modeli (kapalı döngüde birikmez)
            cog = (np.asarray(prev_cog) + yc) % 360.0
            sog = ys
        else:
            cog = (np.asarray(prev_cog) + yc) % 360.0
            sog = np.asarray(prev_sog) + ys
        return cog, sog

    @property
    def version(self) -> str:
        return f"{self.name}@{self.meta.get('artifact_sha256', '')[:10]}"


def _metrics(df: pd.DataFrame, cog, sog) -> dict:
    ec = np.abs(wrap180(cog - df.y_cog.to_numpy()))
    es = np.abs(sog - df.y_sog.to_numpy())
    return {"course_mae_deg": float(ec.mean()), "course_p90_deg": float(np.percentile(ec, 90)),
            "speed_mae_kn": float(es.mean()), "speed_p90_kn": float(np.percentile(es, 90)), "n": int(len(df))}


def persistence_metrics(df: pd.DataFrame) -> dict:
    """Trivial baseline: repeat the previous action."""
    return _metrics(df, df.prev_cog.to_numpy(), df.prev_sog.to_numpy())


def train_candidate(data: pd.DataFrame, algo: str, variant: str, save: bool = True) -> tuple[Policy, dict]:
    tr, va = data[data.split == "train"], data[data.split == "val"]
    yc, ys = TARGETS[variant]
    t0 = time.time()
    mc = make_estimator(algo).fit(tr[FEATURES].to_numpy(), tr[yc].to_numpy())
    ms = make_estimator(algo).fit(tr[FEATURES].to_numpy(), tr[ys].to_numpy())
    fit_s = time.time() - t0
    name = f"policy_{algo}_{variant}"
    pol = Policy(name, variant, algo, mc, ms, {})
    X = va[FEATURES].to_numpy()
    cog, sog = pol.predict(X, va.axis_dir.to_numpy(), va.prev_cog.to_numpy(), va.prev_sog.to_numpy())
    Xs = X[:15]
    t1 = time.perf_counter()
    for _ in range(20):
        pol.predict(Xs, va.axis_dir.to_numpy()[:15], va.prev_cog.to_numpy()[:15], va.prev_sog.to_numpy()[:15])
    lat_ms = (time.perf_counter() - t1) / 20 * 1000
    trc, trs = pol.predict(tr[FEATURES].to_numpy()[:20000], tr.axis_dir.to_numpy()[:20000], tr.prev_cog.to_numpy()[:20000],
                           tr.prev_sog.to_numpy()[:20000])
    m = {"name": name, "algo": algo, "variant": variant, "fit_s": round(fit_s, 1), "infer_ms_batch15": round(lat_ms, 2),
         "val": _metrics(va, cog, sog), "val_persistence": persistence_metrics(va),
         "train_subset": _metrics(tr.iloc[:20000], trc, trs),
         "n_train": int(len(tr)), "n_val": int(len(va)),
         "n_train_passages": int(tr.passage_id.nunique()), "n_val_passages": int(va.passage_id.nunique())}
    if save:
        save_policy(pol, m)
    return pol, m


def save_policy(pol: Policy, metrics: dict, extra: dict | None = None) -> Path:
    d = models_dir()
    p = d / f"{pol.name}.joblib"
    joblib.dump({"format": MODEL_FORMAT, "name": pol.name, "variant": pol.variant, "algo": pol.algo,
                 "course_model": pol.course_model, "speed_model": pol.speed_model, "features": FEATURES}, p, compress=3)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    meta = {**metrics, **(extra or {}), "artifact": p.name, "artifact_sha256": sha, "features": FEATURES, "seed": SEED,
            "format": MODEL_FORMAT}
    (d / f"{pol.name}.json").write_text(json.dumps(meta, indent=1, default=float), encoding="utf-8")
    pol.meta = meta
    return p


def load_policy(name: str | None = None) -> Policy:
    d = models_dir()
    if name is None:
        sel = d / "selected.json"
        if not sel.exists():
            raise FileNotFoundError("no trained model selected: run `python -m marevia.official.cli train`")
        name = json.loads(sel.read_text(encoding="utf-8"))["name"]
    obj = joblib.load(d / f"{name}.joblib")
    if obj.get("features") != FEATURES:
        raise ValueError("model feature schema does not match the code (retrain)")
    meta = json.loads((d / f"{name}.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((d / f"{name}.joblib").read_bytes()).hexdigest()
    if sha != meta.get("artifact_sha256"):
        raise ValueError("model artifact checksum mismatch")
    for m in (obj["course_model"], obj["speed_model"]):
        _single_thread(m)
    return Policy(obj["name"], obj["variant"], obj["algo"], obj["course_model"], obj["speed_model"], meta)


def feature_importance(pol: Policy, data: pd.DataFrame, n: int = 6000) -> dict:
    from sklearn.inspection import permutation_importance
    va = data[data.split == "val"].sample(min(n, (data.split == "val").sum()), random_state=SEED)
    yc, ys = TARGETS[pol.variant]
    out = {}
    for key, mdl, y in (("course", pol.course_model, yc), ("speed", pol.speed_model, ys)):
        r = permutation_importance(mdl, va[FEATURES].to_numpy(), va[y].to_numpy(), n_repeats=3, random_state=SEED,
                                   scoring="neg_mean_absolute_error")
        order = np.argsort(-r.importances_mean)
        out[key] = [{"feature": FEATURES[i], "mae_increase": float(r.importances_mean[i])} for i in order[:12]]
    return out
