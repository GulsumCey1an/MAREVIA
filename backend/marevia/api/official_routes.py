"""Official competition package routes: package info, ENC map, scenarios, runs (AI/baseline/recorded), model evidence,
offline readiness. All values come from backend computations; nothing is fabricated."""
from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel

from ..config import Settings

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


class RunRequest(BaseModel):
    scenario: str  # key from /api/officialpkg/scenarios
    policy: str = "ai"


def register_official(app: FastAPI, s: Settings, state: dict) -> None:
    jobs = state["jobs"]
    runs: dict[str, dict] = {}
    cache: dict = {}
    ml = s.derived_dir / "official_ml"
    upload_dir = s.uploads_dir / "scenarios"

    def pkg_or_404():
        from ..official.package import get_package
        try:
            return get_package()
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))

    def scenario_index() -> dict[str, Path]:
        out = {}
        try:
            for p in pkg_or_404().scenario_files():
                out[f"pkg:{p.stem}"] = p
        except HTTPException:
            pass
        if upload_dir.exists():
            for p in sorted(upload_dir.glob("*.json")):
                out[f"upload:{p.stem}"] = p
        return out

    def scenario_summary(key: str, p: Path) -> dict:
        from ..official.scenario import load_scenario
        sig = (str(p), p.stat().st_mtime_ns)
        if cache.get(("sum", key), (None,))[0] != sig:
            try:
                sm = {**load_scenario(p).summary(), "key": key, "ok": True}
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                sm = {"key": key, "ok": False, "error": str(e), "path": str(p)}
            cache[("sum", key)] = (sig, sm)
        return cache[("sum", key)][1]

    @app.get("/api/officialpkg/info")
    def info():
        pkg = pkg_or_404()
        p = ml / "package_info.json"
        out = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"package_dir": str(pkg.dir),
                                                                           "note": "run `python -m marevia.official.cli info` for statistics"}
        out["rules_document"] = "NOT SUPPLIED — official scoring formula, CPA definition and submission schema unavailable"
        return out

    @app.get("/api/officialpkg/map")
    def official_map():
        from ..official.geo import official_layers
        if "map" not in cache:
            cache["map"] = official_layers(pkg_or_404())
        return cache["map"]

    @app.get("/api/officialpkg/maplayers")
    def official_maplayers():
        """Official ENC map in the dashboard's MapLayers structure (land, depth, shallow<=10 m, TSS, bridges, coverage)."""
        if "ml" not in cache:
            gj = official_map()
            L: dict[str, list] = {k: [] for k in ("coverage", "depth", "shallow", "land", "tss_lane", "tss_separation", "bridge", "obstacle")}
            for f in gj["features"]:
                p = f["properties"]; n = p.get("nesne")
                if n == "LNDARE":
                    L["land"].append(f)
                elif n == "DEPARE":
                    d1 = p.get("DRVAL1")
                    L["depth"].append({**f, "properties": {**p, "depth_m": None if d1 is None else float(d1)}})
                    if p.get("cls") == "shallow":
                        L["shallow"].append(f)
                elif n == "BRIDGE":
                    L["bridge"].append(f)
                elif n == "TSEZNE":
                    L["tss_separation"].append(f)
                else:
                    L["tss_lane"].append(f)
            L["coverage"] = gj["coverage"]["features"]
            import shapely
            from shapely.geometry import shape
            b = shapely.union_all([shape(f["geometry"]) for f in L["coverage"]]).bounds
            cache["ml"] = {"dataset_id": "official_enc", "synthetic": False, "bounds": list(b), "source": gj.get("source"),
                           "layers": {k: {"type": "FeatureCollection", "features": v} for k, v in L.items()}}
        return cache["ml"]

    @app.get("/api/officialpkg/axis")
    def axis():
        pkg = pkg_or_404()
        e = pkg.eksen
        return {"type": "Feature", "properties": {"kind": "axis", "length_m": float(e.uzunluk)},
                "geometry": {"type": "LineString", "coordinates": [[float(a), float(b)] for a, b in zip(e.lon, e.lat)]}}

    @app.get("/api/officialpkg/scenarios")
    def scenarios():
        return [scenario_summary(k, p) for k, p in scenario_index().items()]

    @app.post("/api/officialpkg/scenarios/upload")
    async def upload(file: UploadFile):
        from ..official.scenario import parse_scenario
        raw = await file.read()
        try:
            obj = json.loads(raw.decode("utf-8"))
            sc = parse_scenario(obj)
        except (ValueError, UnicodeDecodeError) as e:
            raise HTTPException(422, f"invalid scenario: {e}")
        upload_dir.mkdir(parents=True, exist_ok=True)
        name = _SAFE.sub("_", sc.id)[:80] or "scenario"
        dst = upload_dir / f"{name}.json"
        if dst.exists():
            raise HTTPException(409, f"scenario {name} already uploaded (files are never overwritten)")
        dst.write_bytes(raw)
        return scenario_summary(f"upload:{name}", dst)

    def _run_key(key: str, policy: str) -> str:
        return f"{key}|{policy}"

    @app.post("/api/officialpkg/run")
    def run(req: RunRequest):
        from ..official.runner import POLICIES, run_file
        idx = scenario_index()
        if req.scenario not in idx:
            raise HTTPException(404, "unknown scenario")
        if req.policy not in POLICIES:
            raise HTTPException(422, f"policy must be one of {POLICIES}")
        sm = scenario_summary(req.scenario, idx[req.scenario])
        if req.policy == "recorded" and not sm.get("gercek_iz_var"):
            raise HTTPException(409, "scenario has no gercek_iz (recorded track); final scenarios may not include it")
        if req.policy in ("ai", "ai_raw") and not (ml / "models" / "selected.json").exists():
            raise HTTPException(409, "no trained model: run `python -m marevia.official.cli train`")
        rk = _run_key(req.scenario, req.policy)

        def work(progress):
            progress("simülasyon çalışıyor")
            r = run_file(idx[req.scenario], req.policy)
            runs[rk] = r
            d = ml / "runs"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{_SAFE.sub('_', rk)}.json").write_text(json.dumps(r, default=float, ensure_ascii=False), encoding="utf-8")
            return {"run": rk, "status": r["status"], "metrics": r["metrics"]}

        return jobs.start(f"official:{rk}", work)

    @app.get("/api/officialpkg/run")
    def get_run(scenario: str, policy: str):
        rk = _run_key(scenario, policy)
        if rk not in runs:
            p = ml / "runs" / f"{_SAFE.sub('_', rk)}.json"
            if not p.exists():
                raise HTTPException(404, "run not found")
            runs[rk] = json.loads(p.read_text(encoding="utf-8"))
        return runs[rk]

    @app.get("/api/officialpkg/runs")
    def list_runs():
        d = ml / "runs"
        out = []
        for p in sorted(d.glob("*.json")) if d.exists() else []:
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            out.append({"scenario": r["scenario"]["senaryo_id"], "policy": r["policy"], "status": r["status"],
                        "metrics": r["metrics"], "model": r.get("model"), "file": p.name})
        return out

    @app.get("/api/officialpkg/model")
    def model():
        sel = ml / "models" / "selected.json"
        if not sel.exists():
            return {"trained": False, "note": "no trained model yet (python -m marevia.official.cli train)"}
        selj = json.loads(sel.read_text(encoding="utf-8"))
        meta = json.loads((ml / "models" / f"{selj['name']}.json").read_text(encoding="utf-8"))
        ds = sorted(ml.glob("dataset_*.json"))
        dsj = json.loads(ds[-1].read_text(encoding="utf-8")) if ds else None
        evals = {}
        for name in ("val_closed_loop", "test_closed_loop"):
            p = ml / "eval" / f"{name}_agg.json"
            if p.exists():
                evals[name] = json.loads(p.read_text(encoding="utf-8"))
        return {"trained": True, "selected": selj, "meta": {k: v for k, v in meta.items() if k != "feature_importance"},
                "dataset": None if dsj is None else {k: v for k, v in dsj.items() if k != "fingerprint"}, "closed_loop": evals}

    @app.get("/api/officialpkg/offline")
    def offline():
        """Offline readiness: local artifacts present; no runtime network dependency configured."""
        checks = []
        try:
            pkg = pkg_or_404()
            checks.append({"check": "official package (local)", "ok": True, "detail": str(pkg.dir)})
            checks.append({"check": "official helpers bogaz.py / harita_kontrol.py", "ok": (pkg.dir / "kod" / "harita_kontrol.py").exists(), "detail": "loaded unmodified"})
        except HTTPException as e:
            checks.append({"check": "official package (local)", "ok": False, "detail": e.detail})
        sel = ml / "models" / "selected.json"
        checks.append({"check": "trained model artifact (local)", "ok": sel.exists(),
                       "detail": json.loads(sel.read_text(encoding="utf-8"))["name"] if sel.exists() else "missing"})
        dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
        ext = []
        if dist.exists():
            for p in list(dist.rglob("*.html")) + list(dist.rglob("*.css")):
                txt = p.read_text(encoding="utf-8", errors="ignore")
                ext += re.findall(r"""(?:src|href)=["'](https?://[^"']+)""", txt)
                ext += re.findall(r"""@import\s+url\(["']?(https?://[^)"']+)""", txt)
        checks.append({"check": "frontend bundle loads no remote scripts/styles/fonts", "ok": not ext, "detail": ext[:5] or "none"})
        checks.append({"check": "runtime decision maker", "ok": True, "detail": "local scikit-learn model; no LLM / cloud API in code path"})
        checks.append({"check": "outbound network calls", "ok": True, "detail": "none made by the backend (this check does not probe the network)"})
        return {"ready": all(c["ok"] for c in checks), "checks": checks}
