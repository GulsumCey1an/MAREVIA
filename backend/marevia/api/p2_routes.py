"""P2 API: official AIS (ingest, quality, days, transits, tracks), historical replay / counterfactual sessions,
AI captain control, timeline, audit, heatmap, what-if, comparison jobs, reports."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..analytics.official_reports import OfficialAnalytics
from ..config import Settings
from ..data.official_ais import OfficialStore
from ..data.registry import Registry
from ..navigation.colreg import RULE_TITLES
from ..simulation import analysis
from ..simulation import scenarios as scen
from ..simulation.engine import Session, synthetic_spec
from ..simulation.replay import build_replay_spec


class ReplayRequest(BaseModel):
    dataset_id: str
    date: str
    track_id: int
    mode: str = "historical_replay"  # historical_replay | counterfactual
    ai_enabled: bool = True
    t0_unix: float | None = None
    t1_unix: float | None = None
    use_basemap: bool = True  # OSM coastline land-contact check (visual grade); depth stays UNKNOWN
    current_set_deg: float | None = None  # optional operator input: direction the current flows TOWARDS
    current_kn: float | None = None
    reactive_targets: bool = False  # ASSUMPTION model for sensitivity analysis (counterfactual only)


class AiRequest(BaseModel):
    enabled: bool


class WhatIfRequest(BaseModel):
    offset_deg: float = 0.0
    speed_kn: float | None = None
    hold_s: float | None = None


class JobCancelled(Exception):
    pass


class Jobs:
    def __init__(self):
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    def start(self, kind: str, fn) -> dict:
        with self.lock:
            running = [j for j in self.jobs.values() if j["kind"] == kind and j["status"] == "running"]
            if running:
                return running[0]
            jid = uuid.uuid4().hex[:10]
            job = {"id": jid, "kind": kind, "status": "running", "progress": "", "started_utc": datetime.now(timezone.utc).isoformat(),
                   "result": None, "error": None}
            self.jobs[jid] = job

        def progress(msg):
            if job.get("cancel"):
                raise JobCancelled()
            job["progress"] = msg

        def run():
            t0 = time.time()
            try:
                job["result"] = fn(progress)
                job["status"] = "done"
            except JobCancelled:
                job["status"], job["error"] = "cancelled", "kullanıcı iptal etti"
            except Exception as e:  # reported to UI
                job["status"], job["error"] = "error", f"{type(e).__name__}: {e}"
            job["seconds"] = round(time.time() - t0, 1)

        threading.Thread(target=run, daemon=True).start()
        return job

    def cancel(self, jid: str) -> dict:
        j = self.get(jid)
        if j["status"] == "running":
            j["cancel"] = True
        return j

    def get(self, jid: str) -> dict:
        if jid not in self.jobs:
            raise HTTPException(404, "job not found")
        return self.jobs[jid]


def register_p2(app: FastAPI, s: Settings, reg: Registry, state: dict, load_map, ds_or_404) -> None:
    jobs = Jobs()
    state["jobs"] = jobs
    stores: dict[str, tuple[OfficialStore, OfficialAnalytics]] = {}

    def official(dataset_id: str) -> tuple[OfficialStore, OfficialAnalytics]:
        ds = ds_or_404(dataset_id)
        if ds.origin != "official":
            raise HTTPException(422, f"{dataset_id} is not an official dataset")
        if dataset_id not in stores:
            st = OfficialStore(Path(ds.root), reg.dataset_dir(dataset_id))
            stores[dataset_id] = (st, OfficialAnalytics(st))
        return stores[dataset_id]

    def ingested(dataset_id: str) -> tuple[OfficialStore, OfficialAnalytics]:
        st, an = official(dataset_id)
        if not st.days():
            raise HTTPException(409, "Bu resmî veri seti henüz içe aktarılmadı: 'Gerçek AIS' sekmesinde 'İçe aktar' düğmesini kullanın.")
        return st, an

    def profile_any() -> dict | None:
        """Measured tanker profile from the newest ingested official dataset (labelled measured_ais), if any."""
        for d in sorted(reg.list(), key=lambda d: d.version, reverse=True):
            if d.origin == "official":
                st, an = official(d.dataset_id)
                if st.days():
                    return an.tanker_profile()
        return None

    state["profile_any"] = profile_any
    state["official_store"] = official

    # ---------------- official data ----------------
    @app.get("/api/official")
    def list_official():
        out = []
        for d in reg.list():
            if d.origin != "official":
                continue
            st, _ = official(d.dataset_id)
            out.append({"dataset_id": d.dataset_id, "version": d.version, "raw_files": len(st.raw_files()),
                        "ingested_days": len(st.days()), "pending_files": len(st.pending()),
                        "raw_bytes": sum(f.size_bytes for f in d.files)})
        return out

    @app.post("/api/official/{dataset_id}/ingest")
    def ingest(dataset_id: str):
        st, an = official(dataset_id)
        comp = state.get("compat_of")
        if comp is not None:  # P3: never ingest a release whose schema differs from the documented one
            rep = comp(st.raw_dir)["compatibility"]
            if rep["status"] == "needs_adapter":
                raise HTTPException(409, {"message": "Şema uyumsuz: yeni bir adaptör gerekir (tahmin edilmez).", "compatibility": rep})

        def work(progress):
            r = st.ingest(lambda i, n, f: progress(f"{i}/{n} {f}"))
            progress("raporlar hesaplanıyor")
            an.linkage(force=True)
            q = an.quality(force=True)
            an.tanker_profile(force=True)
            return {"ingest": r, "days": q["days"], "positions_total": q["positions_total"]}

        return jobs.start(f"ingest:{dataset_id}", work)

    @app.get("/api/official/{dataset_id}/quality")
    def quality(dataset_id: str):
        _, an = ingested(dataset_id)
        return an.quality()

    @app.get("/api/official/{dataset_id}/profile")
    def profile(dataset_id: str):
        _, an = ingested(dataset_id)
        return an.tanker_profile()

    @app.get("/api/official/{dataset_id}/days")
    def days(dataset_id: str):
        st, an = ingested(dataset_id)
        out = []
        for d in st.days():
            x = st.day_stats(d)
            trs = an.transits(d)
            out.append({"date": d, "vessels": x["vessels"], "tankers": x["tankers"], "positions": x["positions_total"],
                         "usable": x["positions_usable"],
                         "transits_complete": sum(t["status"] == "complete_by_gates" for t in trs),
                         "transits_partial": sum(t["status"] != "complete_by_gates" for t in trs)})
        return out

    @app.get("/api/official/{dataset_id}/days/{date}/tankers")
    def tankers(dataset_id: str, date: str, include_all: bool = False):
        st, an = ingested(dataset_id)
        try:
            vs = st.vessels(date)
        except KeyError:
            raise HTTPException(404, f"date not ingested: {date}")
        trs = {t["track_id"]: t for t in an.transits(date)}
        vs = vs[(vs["type_class"] == "tanker") & (vs["n_usable"] > 1)]
        rows = []
        for r in vs.to_dict("records"):
            t = trs.get(int(r["track_id"]))
            if not include_all and t is None:
                continue
            nz = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else v  # noqa: E731
            rows.append({"track_id": int(r["track_id"]), "ship_type": nz(r["ship_type"]), "ais_class": nz(r["ais_class"]),
                         "length_m": nz(r["length_m"]), "beam_m": nz(r["beam_m"]), "draft_m": nz(r["draft_m"]),
                         "n_points": int(r["n_usable"]), "t_first": float(r["t_first"]), "t_last": float(r["t_last"]),
                         "transit": t})
        rows.sort(key=lambda x: (x["transit"] is None, (x["transit"] or {}).get("status") != "complete_by_gates",
                                 (x["transit"] or {}).get("t_south") or x["t_first"]))
        return {"date": date, "tankers": rows,
                "gate_note": "Geçiş sınıflaması iz kanıtına dayanır (güney ve kuzey kapı geçişi, veri boşluğu, süre). 'partial' tam geçiş iddia etmez."}

    @app.get("/api/official/{dataset_id}/days/{date}/track/{track_id}")
    def track(dataset_id: str, date: str, track_id: int, t0: float | None = None, t1: float | None = None, max_points: int = Query(1500, le=5000)):
        st, _ = ingested(dataset_id)
        try:
            p = st.positions(date, t0=t0, t1=t1, track_ids=[track_id])
        except KeyError:
            raise HTTPException(404, f"date not ingested: {date}")
        if len(p) < 2:
            raise HTTPException(404, "track has < 2 usable positions in range")
        if len(p) > max_points:
            p = p.iloc[np.linspace(0, len(p) - 1, max_points).astype(int)]
        return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": p[["lon", "lat"]].round(6).values.tolist()},
                "properties": {"track_id": track_id, "points": len(p), "t_first": float(p["ts"].iloc[0]), "t_last": float(p["ts"].iloc[-1])}}

    # ---------------- sessions ----------------
    def session() -> Session:
        if state["session"] is None:
            raise HTTPException(409, "Önce bir senaryo veya tarihsel geçiş yükleyin.")
        return state["session"]

    @app.post("/api/replay/load")
    def replay_load(body: ReplayRequest):
        st, an = ingested(body.dataset_id)
        if body.mode not in ("historical_replay", "counterfactual"):
            raise HTTPException(422, "mode must be historical_replay or counterfactual")
        transit = next((t for t in an.transits(body.date) if t["track_id"] == body.track_id), None) if body.date in st.days() else None
        prof = an.tanker_profile()
        nmap = None  # official map not yet provided; synthetic maps are never combined with official AIS

        cur = None
        if body.current_kn:
            cur = {"set_deg": body.current_set_deg or 0.0, "speed_kn": body.current_kn, "source": "operator_input"}

        def factory(mode=body.mode, ai=body.ai_enabled):
            return build_replay_spec(st, body.dataset_id, body.date, body.track_id, mode, transit, body.t0_unix, body.t1_unix,
                                     prof, nmap, ai, use_basemap=body.use_basemap, current=cur,
                                     reactive_targets=body.reactive_targets)
        try:
            spec = factory()
        except KeyError as e:
            raise HTTPException(404, str(e).strip("'"))
        except ValueError as e:
            raise HTTPException(422, str(e))
        with threading.Lock():
            state["session"] = Session(spec, s.logs_dir)
            state["map_ds"] = None
            state["factory"] = factory
            state["comparison"] = None
        return {"session": _session_info(state["session"]), "map_dataset_id": None, "frame": state["session"].frame().model_dump(mode="json")}

    def _synthetic_factory(scenario_id: str):
        _, loaded = scen.discover(reg.list())
        sc = loaded[scenario_id]
        map_ds = sc.map_dataset_id or scenario_id.split("/")[0]
        nmap = load_map(map_ds)
        prof = profile_any()

        def factory(mode="synthetic_sim", ai=None):
            return synthetic_spec(sc, nmap, state["session"].spec.ai_enabled if ai is None else ai, prof)
        return factory, nmap, map_ds

    state["synthetic_factory"] = _synthetic_factory

    @app.get("/api/sim/info")
    def sim_info():
        return _session_info(session())

    @app.post("/api/sim/ai")
    def sim_ai(body: AiRequest):
        ss = session()
        if ss.spec.mode == "historical_replay":
            raise HTTPException(409, "Tarihsel replay'de kaptan yalnızca danışmandır; kontrol için 'Karşı-olgusal' modu kullanın.")
        ss.set_ai(body.enabled)
        return _session_info(ss)

    @app.get("/api/sim/timeline")
    def sim_timeline(max_points: int = Query(600, le=5000)):
        ss = session()
        with ss.lock:
            return {"t": ss.t, "duration_s": ss.spec.duration_s, "timeline": analysis._downsample(list(ss.timeline), max_points)}

    @app.get("/api/sim/audit")
    def sim_audit(limit: int = Query(300, le=5000)):
        ss = session()
        with ss.lock:
            return {"t": ss.t, "count": len(ss.audit), "items": ss.audit[-limit:], "log_file": ss.log_path.name}

    @app.get("/api/sim/route")
    def sim_route():
        ss = session()
        r = ss.spec.own.route
        if r is None:
            return {"type": "FeatureCollection", "features": []}
        lat, lon = ss.spec.proj.to_latlon(r.xy[:, 0], r.xy[:, 1])
        label = "Kayıtlı iz (geçiş planı olarak)" if ss.spec.origin == "official" else "Planlanan rota"
        feats = [{"type": "Feature", "properties": {"kind": "route", "label": label},
                  "geometry": {"type": "LineString", "coordinates": np.column_stack([np.round(lon, 6), np.round(lat, 6)]).tolist()}}]
        # safety corridor: +/- unknown_water_m around the plan (official data: the actually sailed track). Outside it the
        # water is UNKNOWN without a chart (captain penalises leaving it); inside it is NOT certified safe either.
        from shapely.geometry import LineString
        half = ss.spec.captain_cfg.unknown_water_m if ss.spec.origin == "official" else ss.spec.captain_cfg.corridor_half_m
        poly = LineString(r.xy).buffer(half, cap_style="flat", quad_segs=4).simplify(5.0)
        if not poly.is_empty and poly.geom_type == "Polygon":
            ex = np.asarray(poly.exterior.coords)
            pl, plo = ss.spec.proj.to_latlon(ex[:, 0], ex[:, 1])
            feats.append({"type": "Feature", "properties": {"kind": "corridor", "half_width_m": half,
                          "label": f"Emniyet koridoru ±{half:.0f} m (kayıtlı geçiş; dışı BİLİNMİYOR)" if ss.spec.origin == "official"
                          else f"Rota koridoru ±{half:.0f} m"},
                          "geometry": {"type": "Polygon", "coordinates": [np.column_stack([np.round(plo, 6), np.round(pl, 6)]).tolist()]}})
        return {"type": "FeatureCollection", "features": feats}

    @app.get("/api/sim/heatmap")
    def sim_heatmap():
        return analysis.heatmap(session())

    @app.post("/api/sim/whatif")
    def sim_whatif(body: WhatIfRequest):
        try:
            return analysis.whatif(session(), body.offset_deg, body.speed_kn, body.hold_s)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/sim/params")
    def sim_params():
        ss = session()
        return {"own": ss.spec.own.params.describe(), "domain": ss.spec.domain.to_dict(),
                "captain": {k: v for k, v in ss.spec.captain_cfg.__dict__.items()}, "rules": RULE_TITLES}

    @app.post("/api/sim/compare")
    def sim_compare():
        ss = session()
        fac = state.get("factory")
        if fac is None:
            raise HTTPException(409, "Bu oturum için karşılaştırma fabrikası yok; senaryoyu yeniden yükleyin.")
        sid = ss.spec.session_id
        if ss.spec.origin == "official":
            variants = [("Tarihsel (ölçülen)", lambda: fac("historical_replay", False)),
                        ("Yardımsız simülasyon", lambda: fac("counterfactual", False)),
                        ("AI destekli simülasyon", lambda: fac("counterfactual", True))]
        else:
            variants = [("Yardımsız simülasyon", lambda: fac("synthetic_sim", False)),
                        ("AI destekli simülasyon", lambda: fac("synthetic_sim", True))]

        def work(progress):
            r = analysis.compare(variants, s.logs_dir, progress)
            r["session_id"] = sid
            state["comparison"] = r
            out = s.derived_dir / "reports"
            out.mkdir(parents=True, exist_ok=True)
            fn = out / f"comparison_{_safe(sid)}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
            fn.write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
            r["saved_as"] = fn.name
            return r

        return jobs.start(f"compare:{sid}", work)

    @app.post("/api/jobs/{job_id}/cancel")
    def job_cancel(job_id: str):
        return jobs.cancel(job_id)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        return jobs.get(job_id)

    @app.get("/api/sim/report")
    def sim_report(format: str = Query("json", pattern="^(json|md)$")):
        ss = session()
        cmp = state.get("comparison")
        if cmp and cmp.get("session_id") != ss.spec.session_id:
            cmp = None
        r = analysis.report(ss, cmp)
        name = f"marevia_report_{_safe(ss.spec.session_id)}_t{int(ss.t)}"
        if format == "md":
            return PlainTextResponse(analysis.report_markdown(r), media_type="text/markdown",
                                     headers={"Content-Disposition": f'attachment; filename="{name}.md"'})
        return PlainTextResponse(json.dumps(r, indent=1, default=str), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.json"'})


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in s)


def _session_info(ss: Session) -> dict:
    sp = ss.spec
    return {"session_id": sp.session_id, "title": sp.title, "mode": sp.mode, "origin": sp.origin, "ai_enabled": sp.ai_enabled,
            "notice": sp.notice, "duration_s": sp.duration_s, "epoch_utc": sp.epoch_utc.isoformat(), "meta": sp.meta,
            "own": {"id": sp.own.vessel_id, "name": sp.own.name, "params": sp.own.params.describe()},
            "map": "synthetic" if (sp.nmap is not None and sp.nmap.synthetic) else ("official" if sp.nmap is not None else
                                                                                   ("osm_land_only" if sp.basemap is not None else "none")),
            "environment": ss.environment()}
