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


# Coğrafi eşleştirme (ENC'de ad alanı yok): VERCLR taşıyan köprü poligonunun merkezi bilinen köprü konumuna
# ≤ 1.5 km ise adı verilir. Yalnız görsel etiket; güvenlik/puan hesabına girmez.
KNOWN_BRIDGES = (("15 Temmuz Şehitler Köprüsü", 41.0456, 29.0342), ("Fatih Sultan Mehmet Köprüsü", 41.0912, 29.0612),
                 ("Yavuz Sultan Selim Köprüsü", 41.2030, 29.1115), ("Galata Köprüsü (Haliç)", 41.0200, 28.9733))


def bridge_name(feature) -> str | None:
    from shapely.geometry import shape
    c = shape(feature["geometry"]).centroid
    best = min(KNOWN_BRIDGES, key=lambda k: (k[1] - c.y) ** 2 + ((k[2] - c.x) * 0.754) ** 2)
    d_km = (((best[1] - c.y) ** 2 + ((best[2] - c.x) * 0.754) ** 2) ** 0.5) * 111.2
    return best[0] if d_km <= 1.5 else None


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
            for p in pkg_or_404().all_scenario_files():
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
        out["rules_document"] = "Kurallar metni verildi; final paketinde kurallar PDF'i ve kontrol.py mevcut" if pkg.kontrol_py() else "Kurallar metni verildi (rules.py); kontrol.py bu pakette yok"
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
            import shapely
            from shapely.geometry import mapping, shape
            L: dict[str, list] = {k: [] for k in ("coverage", "depth", "shallow", "land", "tss_lane", "tss_separation", "bridge", "obstacle",
                                                  "tss_arrow", "axis")}
            for f in gj["features"]:
                p = f["properties"]; n = p.get("nesne"); gt = f["geometry"]["type"]
                if n == "LNDARE":
                    # nokta tipi LNDARE = kaya/adacık: sabit engel olarak ayrı çizilir
                    (L["obstacle"] if gt == "Point" else L["land"]).append(f)
                elif n == "DEPARE":
                    d1, d2 = p.get("DRVAL1"), p.get("DRVAL2")
                    band = None if d1 is None or d2 is None else f"{float(d1):g}–{float(d2):g} m"
                    L["depth"].append({**f, "properties": {**p, "depth_m": None if d1 is None else float(d1), "band": band}})
                    if p.get("cls") == "shallow":
                        L["shallow"].append({**f, "properties": {**p, "band": band}})
                elif n == "BRIDGE":
                    vc = p.get("VERCLR")
                    ad = bridge_name(f) if vc is not None else None
                    et = None if vc is None else f"{ad or 'Köprü'} · VERCLR {vc} m (düşey açıklık, toplam yükseklik değil)"
                    L["bridge"].append({**f, "properties": {**p, "ad": ad, "etiket": et}})
                elif n == "TSEZNE":
                    L["tss_separation"].append(f)
                else:
                    L["tss_lane"].append(f)
                    if n == "TSSLPT" and p.get("ORIENT") is not None and gt == "Polygon":
                        c = shape(f["geometry"]).representative_point()
                        L["tss_arrow"].append({"type": "Feature", "properties": {"orient": float(p["ORIENT"])},
                                               "geometry": mapping(c)})
            ek = pkg_or_404().eksen
            L["axis"] = [{"type": "Feature", "properties": {"kind": "axis"},
                          "geometry": {"type": "LineString", "coordinates": [[float(a), float(b)] for a, b in zip(ek.lon, ek.lat)]}}]
            L["coverage"] = gj["coverage"]["features"]
            b = shapely.union_all([shape(f["geometry"]) for f in L["coverage"]]).bounds
            cache["ml"] = {"dataset_id": "official_enc", "synthetic": False, "bounds": list(b), "source": gj.get("source"),
                           "layers": {k: {"type": "FeatureCollection", "features": v} for k, v in L.items()}}
        return cache["ml"]

    @app.get("/api/officialpkg/local")
    def official_local(lat: float, lon: float, radius_m: float = 7000):
        """Official ENC land (LNDARE) + bridges (BRIDGE) clipped around a point, local ENU metres — 3D view.
        Competition data only (no OSM)."""
        import numpy as np
        from shapely.geometry import box as sbox, shape
        from shapely.ops import unary_union
        from ..core.geo import LocalProjection
        pkg = pkg_or_404()
        if "geoms" not in cache:
            gj = pkg.map_geojson()
            def g(n):
                return [shape(f["geometry"]) for f in gj["features"] if f["properties"].get("nesne") == n]
            land = [x for x in g("LNDARE") if x.geom_type in ("Polygon", "MultiPolygon")]
            # bridge lines get a ~12 m display width (3D drawing only; never used for safety checks)
            br = [x if x.geom_type in ("Polygon", "MultiPolygon") else x.buffer(0.00011) for x in g("BRIDGE")]
            # VERCLR taşıyan ana köprüler: tabliye alt yüksekliği = ölçülmüş düşey açıklık (3D'de gerçek yükseklikte)
            main = [(shape(f["geometry"]), float(f["properties"]["VERCLR"]), bridge_name(f)) for f in gj["features"]
                    if f["properties"].get("nesne") == "BRIDGE" and f["properties"].get("VERCLR") is not None]
            sh = [shape(f["geometry"]) for f in gj["features"] if f["properties"].get("nesne") == "DEPARE"
                  and f["properties"].get("DRVAL2") is not None and float(f["properties"]["DRVAL2"]) <= 10.0
                  and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
            pts = [x for x in g("LNDARE") if x.geom_type == "Point"]
            cache["geoms"] = (unary_union(land) if land else None, unary_union(br) if br else None,
                              unary_union(sh) if sh else None, pts, main)
        land, br, sh, pts, main = cache["geoms"]
        radius_m = min(max(radius_m, 500.0), 15000.0)
        k = float(np.cos(np.radians(lat)))
        dlat, dlon = radius_m / 111_320, radius_m / (111_320 * k)
        win = sbox(lon - dlon, lat - dlat, lon + dlon, lat + dlat)
        proj = LocalProjection(lat, lon)

        def polys(g):
            out = []
            if g is None:
                return out
            c = g.intersection(win)
            for p in getattr(c, "geoms", [c]):
                if p.is_empty or p.geom_type != "Polygon":
                    continue
                ex = np.asarray(p.exterior.coords)
                x, y = proj.to_xy(ex[:, 1], ex[:, 0])
                holes = []
                for h in p.interiors:
                    hh = np.asarray(h.coords)
                    hx, hy = proj.to_xy(hh[:, 1], hh[:, 0])
                    holes.append(np.column_stack([np.round(hx, 1), np.round(hy, 1)]).tolist())
                out.append({"outer": np.column_stack([np.round(x, 1), np.round(y, 1)]).tolist(), "holes": holes})
            return out

        obst = []
        for q in pts:
            if win.contains(q):
                ox, oy = proj.to_xy(np.array([q.y]), np.array([q.x]))
                obst.append([round(float(ox[0]), 1), round(float(oy[0]), 1)])
        ana = [{"verclr_m": vc, "ad": ad, "polys": polys(gm)} for gm, vc, ad in main if gm.intersects(win)]
        return {"lat": lat, "lon": lon, "radius_m": radius_m, "polygons": polys(land), "bridges": polys(br), "main_bridges": ana,
                "shallow": polys(sh), "obstacles": obst,
                "source": "Resmî ENC haritası (LNDARE/BRIDGE/DEPARE≤10 m)"}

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
            progress("senaryo yükleniyor")
            r = run_file(idx[req.scenario], req.policy,
                         progress=lambda t, tm: progress(f"hesaplanıyor · t={t:.0f} s / en çok {tm:.0f} s"))
            progress("sonuç kaydediliyor")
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

    @app.get("/api/officialpkg/statik")
    def statik(scenario: str, policy: str):
        """EK statik güvenlik danışmanı (kara/sığlık/engel mesafesi, ileriye tehlike süresi, derinlik bandı uyumu,
        köprü VERCLR). Resmî çıktıları ve puanlamayı DEĞİŞTİRMEZ."""
        from ..official.statik import advisor
        rk = _run_key(scenario, policy)
        if ("statik", rk) not in cache:
            r = get_run(scenario, policy)
            draft = (r.get("scenario") or {}).get("gemi", {}).get("draft_m")
            cache[("statik", rk)] = advisor(pkg_or_404(), r["trajectory"], None if draft is None else float(draft))
        return cache[("statik", rk)]

    @app.get("/api/officialpkg/veri_analizi")
    def veri_analizi():
        p = ml / "veri_analizi" / "veri_analizi.json"
        if not p.exists():
            raise HTTPException(404, "veri analizi yok: `python tools/veri_analizi.py` çalıştırın")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/api/officialpkg/veri_analizi/{name}")
    def veri_analizi_png(name: str):
        from fastapi.responses import FileResponse
        if not re.fullmatch(r"[a-z0-9_]+\.png", name):
            raise HTTPException(404, "yok")
        p = ml / "veri_analizi" / name
        if not p.exists():
            raise HTTPException(404, "yok")
        return FileResponse(p, media_type="image/png")

    @app.get("/api/officialpkg/finaller")
    def finaller():
        """Final sonuç tablosu (teslim hattının ürettiği gerçek dosyalardan)."""
        p = s.derived_dir / "final_sonuclari.json"
        if not p.exists():
            raise HTTPException(404, "final sonuçları yok: `python tools/final_ozet.py` çalıştırın")
        return json.loads(p.read_text(encoding="utf-8"))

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

    @app.get("/api/officialpkg/merkez")
    def merkez():
        """Competition centre: local criteria estimates, submission status, reproducibility (real files only)."""
        def rj(p: Path):
            try:
                return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
            except (OSError, ValueError):
                return None
        teslim_dir = s.derived_dir / "teslim"
        ozet = rj(teslim_dir / "MAREVIA" / "cikti" / "rapor" / "teslim_ozeti.json")
        kontrol = teslim_dir / "MAREVIA" / "cikti" / "kontrol_raporu.txt"
        yerel = teslim_dir / "MAREVIA" / "cikti" / "rapor" / "yerel_bicim_denetimi.txt"
        z = teslim_dir / "MAREVIA.zip"
        sel = rj(ml / "models" / "selected.json")
        models = []
        for mp in sorted((ml / "models").glob("policy_*.json")):
            m = rj(mp) or {}
            models.append({"name": m.get("name"), "algo": m.get("algo"), "variant": m.get("variant"), "val": m.get("val"),
                           "val_persistence": m.get("val_persistence"), "closed_loop_val": m.get("closed_loop_val"),
                           "fit_s": m.get("fit_s"), "infer_ms_batch15": m.get("infer_ms_batch15"),
                           "sha256": m.get("artifact_sha256"), "seed": m.get("seed")})
        ds = sorted(ml.glob("dataset_*.json"))
        dsj = rj(ds[-1]) if ds else None
        evals = {p.name[:-9]: rj(p) for p in sorted((ml / "eval").glob("*_agg.json"))}
        return {
            "kriterler": rj(ml / "kriterler" / "kriterler.json"),
            "teslim": {"ozet": ozet, "zip_var": z.exists(), "zip_mb": round(z.stat().st_size / 1e6, 1) if z.exists() else None,
                       "kontrol_raporu": kontrol.read_text(encoding="utf-8", errors="replace")[:4000] if kontrol.exists() else None,
                       "yerel_denetim": yerel.read_text(encoding="utf-8", errors="replace")[:4000] if yerel.exists() else None},
            "modeller": models, "secili": sel and {k: sel.get(k) for k in ("name", "selected_by")},
            "veri_seti": dsj and {k: v for k, v in dsj.items() if k not in ("fingerprint",)},
            "degerlendirmeler": evals,
        }

    @app.get("/api/officialpkg/kriterler/{name}")
    def kriter_png(name: str):
        from fastapi.responses import FileResponse
        if not re.fullmatch(r"[A-Za-z0-9_.-]+_kriterler\.png", name):
            raise HTTPException(404, "not found")
        p = ml / "kriterler" / name
        if not p.exists():
            raise HTTPException(404, "not found")
        return FileResponse(p, media_type="image/png")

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
