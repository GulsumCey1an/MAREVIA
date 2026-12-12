"""FastAPI application. All endpoints under /api; the built frontend (frontend/dist) is served at / when present,
so the demo runs as a single offline process."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__
from ..analytics import ais as ais_analytics
from ..config import CONFIG_VERSION, REPO_ROOT, Settings, settings as default_settings
from ..data.adapters import UnitHints
from ..data.normalize import ValidationReport, normalize_ais_file
from ..data.registry import Registry
from ..data.schema import SchemaReport, inspect_file
from ..geo.nautical_map import NauticalMap, PointStatus
from ..simulation import scenarios as scen
from ..simulation.engine import Session, synthetic_spec
from .p2_routes import _session_info, register_p2


class NormalizeRequest(BaseModel):
    mapping: dict[str, str] | None = None
    hints: dict[str, str] | None = None


class LoadRequest(BaseModel):
    scenario_id: str
    ai_enabled: bool = False


class PlayRequest(BaseModel):
    speed_factor: float | None = None


class StepRequest(BaseModel):
    n: int = 1


def _is_map_file(rel: str) -> bool:
    n = rel.lower()
    return n.endswith(".geojson") or any(k in n for k in ("map", "harita", "chart"))


def create_app(s: Settings | None = None) -> FastAPI:
    s = s or default_settings
    reg = Registry(s)
    app = FastAPI(title="MAREVIA API", version=__version__)
    app.add_middleware(CORSMiddleware, allow_origins=list(s.cors_origins), allow_methods=["*"], allow_headers=["*"])
    state: dict = {"session": None, "map_ds": None}
    map_cache: dict[str, NauticalMap] = {}
    lock = threading.Lock()

    def ds_or_404(dataset_id: str):
        try:
            return reg.get(dataset_id)
        except KeyError:
            raise HTTPException(404, f"dataset not found: {dataset_id}")

    def file_or_404(dataset_id: str, rel: str) -> Path:
        try:
            return reg.file_path(dataset_id, rel)
        except KeyError:
            raise HTTPException(404, f"file not found: {rel}")

    def load_map(dataset_id: str) -> NauticalMap | None:
        if dataset_id in map_cache:
            return map_cache[dataset_id]
        ds = ds_or_404(dataset_id)
        files = [Path(ds.root) / f.rel_path for f in ds.files if _is_map_file(f.rel_path) and f.suffix in (".geojson", ".json")]
        if not files:
            return None
        try:
            nm = NauticalMap.from_files(files, synthetic=ds.origin == "synthetic", name=dataset_id)
        except Exception as e:  # unknown official format -> explicit error, never silent "safe" map
            raise HTTPException(422, f"map files not parseable by GeoJSON adapter: {e}")
        map_cache[dataset_id] = nm
        return nm

    # ---------- health ----------
    @app.get("/api/health")
    def health():
        dirs = {}
        for name in ("official", "uploads", "derived", "logs"):
            d = getattr(s, f"{name}_dir")
            dirs[name] = d.exists() and d.is_dir()
        bj = REPO_ROOT / "frontend" / "dist" / "build.json"
        try:
            fb = json.loads(bj.read_text(encoding="utf-8")).get("fp") if bj.exists() else None
        except (OSError, ValueError):
            fb = None
        return {"status": "ok", "app": "MAREVIA", "root": str(REPO_ROOT), "pid": os.getpid(), "frontend_build": fb,
                "version": __version__, "config_version": CONFIG_VERSION,
                "python": platform.python_version(), "dirs": dirs,
                "session": state["session"].spec.session_id if state["session"] else None,
                "session_mode": state["session"].spec.mode if state["session"] else None,
                "session_map": state["map_ds"]}

    # ---------- datasets ----------
    @app.get("/api/datasets")
    def list_datasets():
        return [d.model_dump(mode="json") for d in reg.list()]

    @app.post("/api/datasets/upload")
    async def upload(file: UploadFile = File(...), note: str | None = Form(None)):
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in (".json", ".jsonl", ".ndjson", ".geojson", ".gz", ".zip"):
            raise HTTPException(415, f"unsupported file type: {suffix or 'none'}")
        h = hashlib.sha256()
        size = 0
        with tempfile.NamedTemporaryFile(delete=False, dir=s.uploads_dir, suffix=".part") as tmp:
            while chunk := await file.read(1 << 22):
                size += len(chunk)
                if size > s.max_upload_bytes:
                    tmp.close()
                    Path(tmp.name).unlink(missing_ok=True)
                    raise HTTPException(413, "file too large; place official data in data/official/<version>/")
                h.update(chunk)
                tmp.write(chunk)
        if size == 0:
            Path(tmp.name).unlink(missing_ok=True)
            raise HTTPException(400, "empty file")
        try:
            info = reg.store_upload(Path(tmp.name), file.filename or "upload.json", h.hexdigest(), note)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return info.model_dump(mode="json")

    @app.get("/api/datasets/{dataset_id}/schema", response_model=SchemaReport)
    def schema(dataset_id: str, file: str = Query(...)):
        p = file_or_404(dataset_id, file)
        try:
            return inspect_file(p, s.schema_sample)
        except (ValueError, UnicodeDecodeError) as e:
            raise HTTPException(422, f"cannot parse {file}: {e}")

    @app.post("/api/datasets/{dataset_id}/normalize", response_model=ValidationReport)
    def normalize(dataset_id: str, body: NormalizeRequest, file: str = Query(...)):
        p = file_or_404(dataset_id, file)
        sha = next(f.sha256 for f in ds_or_404(dataset_id).files if f.rel_path == file)
        with open(p, "rb") as fh:
            head = fh.read(8192)
        if b'"vessels"' in head and b'"positions"' in head and b'"track_id"' in head:
            raise HTTPException(422, "Resmî iç içe AIS şeması: bu dosya 'Gerçek AIS' sekmesindeki 'İçe aktar' ile işlenir.")
        try:
            hints = UnitHints(**(body.hints or {}))
            return normalize_ais_file(p, dataset_id, sha, reg.dataset_dir(dataset_id), s, body.mapping, hints)
        except (ValueError, TypeError) as e:
            raise HTTPException(422, str(e))

    @app.get("/api/datasets/{dataset_id}/report", response_model=ValidationReport)
    def report(dataset_id: str, file: str = Query(...)):
        rp = reg.dataset_dir(dataset_id) / "ais" / Path(file).stem / "report.json"
        if not rp.exists():
            raise HTTPException(404, "Doğrulama raporu yok: dosya henüz normalize edilmedi.")
        return ValidationReport.model_validate_json(rp.read_text(encoding="utf-8"))

    @app.get("/api/datasets/{dataset_id}/tracks")
    def tracks(dataset_id: str, file: str = Query(...), mmsi: str | None = None, max_tracks: int = Query(200, le=2000)):
        try:
            return ais_analytics.tracks_geojson(reg.dataset_dir(dataset_id), Path(file).stem, max_tracks, mmsi=mmsi)
        except FileNotFoundError:
            raise HTTPException(409, "Bu dosya henüz normalize edilmedi: önce 'Normalize et' düğmesini kullanın.")

    @app.get("/api/datasets/{dataset_id}/summary")
    def ais_summary(dataset_id: str, file: str = Query(...)):
        try:
            return ais_analytics.summary(reg.dataset_dir(dataset_id), Path(file).stem)
        except FileNotFoundError:
            raise HTTPException(409, "Bu dosya henüz normalize edilmedi: önce 'Normalize et' düğmesini kullanın.")

    # ---------- maps ----------
    @app.get("/api/maps")
    def maps():
        return [{"dataset_id": d.dataset_id, "origin": d.origin,
                 "files": [f.rel_path for f in d.files if _is_map_file(f.rel_path)]}
                for d in reg.list() if any(_is_map_file(f.rel_path) for f in d.files)]

    @app.get("/api/maps/{dataset_id}/layers")
    def map_layers(dataset_id: str):
        nm = load_map(dataset_id)
        if nm is None:
            raise HTTPException(404, "no map files in dataset")
        return {"dataset_id": dataset_id, "synthetic": nm.synthetic, "bounds": nm.bounds(), "layers": nm.layers_geojson()}

    @app.get("/api/maps/{dataset_id}/point", response_model=PointStatus)
    def map_point(dataset_id: str, lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
        nm = load_map(dataset_id)
        if nm is None:
            raise HTTPException(404, "no map files in dataset")
        return nm.point_status(lat, lon)

    # ---------- scenarios & simulation ----------
    @app.get("/api/scenarios")
    def list_scenarios():
        entries, _ = scen.discover(reg.list())
        return [e.model_dump() for e in entries]

    def session() -> SimSession:
        if state["session"] is None:
            raise HTTPException(409, "no scenario loaded")
        return state["session"]

    @app.post("/api/sim/load")
    def sim_load(body: LoadRequest):
        entries, loaded = scen.discover(reg.list())
        sc = loaded.get(body.scenario_id)
        if sc is None:
            e = next((x for x in entries if x.scenario_id == body.scenario_id), None)
            raise HTTPException(422 if e else 404, f"scenario not loadable: {e.error if e else 'not found'}")
        map_ds = sc.map_dataset_id or body.scenario_id.split("/")[0]
        nm = load_map(map_ds)
        prof = state["profile_any"]()

        def factory(mode="synthetic_sim", ai=None):
            return synthetic_spec(sc, nm, body.ai_enabled if ai is None else ai, prof)
        with lock:
            state["session"] = Session(factory(), s.logs_dir)
            state["map_ds"] = map_ds if nm else None
            state["factory"] = factory
            state["comparison"] = None
        return {"scenario": sc.model_dump(mode="json"), "map_dataset_id": map_ds if nm else None,
                "session": _session_info(state["session"]), "frame": state["session"].frame().model_dump(mode="json")}

    @app.post("/api/sim/play")
    def sim_play(body: PlayRequest):
        session().play(body.speed_factor)
        return session().clock()

    @app.post("/api/sim/pause")
    def sim_pause():
        session().pause()
        return session().clock()

    @app.post("/api/sim/step")
    def sim_step(body: StepRequest):
        ss = session()
        if ss.status.value == "running":
            raise HTTPException(409, "pause before stepping")
        ss.step(max(1, min(body.n, 3600)))
        return ss.frame()

    @app.post("/api/sim/reset")
    def sim_reset():
        session().reset()
        return session().frame()

    @app.get("/api/sim/frame")
    def sim_frame():
        return session().frame()

    register_p2(app, s, reg, state, load_map, ds_or_404)
    from .p3_routes import register_p3
    register_p3(app, s, reg, state)
    from .official_routes import register_official
    register_official(app, s, state)

    dist = REPO_ROOT / "frontend" / "dist"

    @app.middleware("http")
    async def no_stale_dashboard(request, call_next):
        # index.html / API must never be served from browser cache (stale dashboards); hashed /assets/* may be cached
        resp = await call_next(request)
        if not request.url.path.startswith("/assets/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


app = create_app()
