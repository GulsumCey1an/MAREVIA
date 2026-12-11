"""P3 API: geographic basemap (OSM, visual) + alignment validation, versioned dataset discovery / compatibility,
AIS anomaly detection, jury demo plan."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query

from ..analytics import anomalies as anom
from ..config import Settings
from ..data.discovery import discover_versions, inspect_version
from ..data.registry import Registry
from ..geo.basemap import ASSET, SOURCE_LABEL, load_basemap, validate_against_ais

ANOMALY_VERSION = "a1.1"


def register_p3(app: FastAPI, s: Settings, reg: Registry, state: dict) -> None:
    official = state["official_store"]  # (dataset_id) -> (OfficialStore, OfficialAnalytics), from P2 routes

    @app.get("/api/basemap")
    def basemap():
        bm = load_basemap()
        if bm is None:
            raise HTTPException(404, "Kıyı altlığı yok (marevia/geo/assets). Çevrimiçi OSM karo katmanı veya şematik görünüm kullanılır.")
        return bm.fc

    @app.get("/api/basemap/validation")
    def basemap_validation(dataset_id: str = "official.v1.0", force: bool = False):
        bm = load_basemap()
        if bm is None:
            raise HTTPException(404, "basemap missing")
        st, an = official(dataset_id)
        days = st.days()
        if not days:
            raise HTTPException(409, "official dataset not ingested")
        cache = st.root / "reports" / "basemap_validation.json"
        if cache.exists() and not force:
            c = json.loads(cache.read_text(encoding="utf-8"))
            if c.get("basemap_fetched") == bm.meta.get("fetched_utc") and c.get("days_total") == len(days):
                return c
        t0 = time.time()
        pick = days[::4]
        tot = on = 0
        tank_n = tank_on = 0
        for d in pick:
            p = st.positions(d)
            r = validate_against_ais(bm, p)
            tot += r["n_moving_fixes"]
            on += r["on_land"]
            ids = [t["track_id"] for t in an.transits(d) if t["status"] == "complete_by_gates"]
            tp = p[p["track_id"].isin(ids)]
            tank_n += len(tp)
            tank_on += int(bm.on_land(tp["lat"].to_numpy(), tp["lon"].to_numpy()).sum())
        out = {"basemap_source": SOURCE_LABEL, "basemap_fetched": bm.meta.get("fetched_utc"), "days_sampled": len(pick),
               "days_total": len(days), "moving_fixes": tot, "moving_fixes_on_land": on,
               "moving_on_land_pct": round(100 * on / tot, 4) if tot else None,
               "tanker_transit_fixes": tank_n, "tanker_transit_fixes_on_land": tank_on,
               "interpretation": "Tanker geçiş konumlarının karaya düşen payı kıyı çizgisi hizalamasını ölçer. Diğer hareketli "
                                 "kayıtlardaki küçük pay, kıyı çizgisi poligonuna girmeyen dere/marina alanlarındaki küçük teknelerdir "
                                 "(ör. Göksu deresi).", "compute_s": round(time.time() - t0, 1)}
        cache.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return out

    @app.get("/api/basemap/local")
    def basemap_local(lat: float = Query(..., ge=40, le=42), lon: float = Query(..., ge=28, le=30), radius_m: float = Query(6000, le=15000)):
        """Land polygons clipped around a point, in local ENU metres (x east, y north) — for the 3D bridge view."""
        bm = load_basemap()
        if bm is None:
            raise HTTPException(404, "basemap missing")
        from shapely.geometry import box as sbox
        from ..core.geo import LocalProjection
        k = float(np.cos(np.radians(lat)))
        dlat, dlon = radius_m / 111_320, radius_m / (111_320 * k)
        clip = bm.land.intersection(sbox(lon - dlon, lat - dlat, lon + dlon, lat + dlat)).simplify(0.00005)
        proj = LocalProjection(lat, lon)
        polys = []
        for g in getattr(clip, "geoms", [clip]):
            if g.is_empty or g.geom_type != "Polygon" or g.area < 1e-8:
                continue
            ex = np.asarray(g.exterior.coords)
            x, y = proj.to_xy(ex[:, 1], ex[:, 0])
            holes = []
            for h in g.interiors:
                hh = np.asarray(h.coords)
                hx, hy = proj.to_xy(hh[:, 1], hh[:, 0])
                holes.append(np.column_stack([np.round(hx, 1), np.round(hy, 1)]).tolist())
            polys.append({"outer": np.column_stack([np.round(x, 1), np.round(y, 1)]).tolist(), "holes": holes})
        return {"lat": lat, "lon": lon, "radius_m": radius_m, "polygons": polys, "source": SOURCE_LABEL}

    # ---------------- versioned discovery / compatibility ----------------
    @app.get("/api/official/versions")
    def versions():
        out = []
        for v in discover_versions(s.official_dir):
            rep = inspect_version(Path(v["path"]), cache_dir=s.derived_dir / "compat")
            ds_id = f"official.{v['version']}"
            ingested = None
            try:
                st, _ = official(ds_id)
                ingested = {"days": len(st.days()), "pending_files": len(st.pending())}
            except HTTPException:
                pass
            out.append({**{k: v[k] for k in ("version", "files", "bytes", "kinds")}, "dataset_id": ds_id,
                        "compatibility": rep["compatibility"], "inspected": rep["inspected"], "non_json": rep["non_json"],
                        "ingest": ingested})
        return out

    state["compat_of"] = lambda raw_dir: inspect_version(Path(raw_dir), cache_dir=s.derived_dir / "compat")

    # ---------------- anomalies (bonus) ----------------
    @app.get("/api/official/{dataset_id}/anomalies")
    def anomalies(dataset_id: str, date: str, types: str | None = None, limit: int = Query(2000, le=20000)):
        st, an = official(dataset_id)
        if date not in st.days():
            raise HTTPException(404, f"date not ingested: {date}")
        cache = st.root / "reports" / f"anomalies_{date}.json"
        d = None
        if cache.exists():
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("_v") != ANOMALY_VERSION:
                d = None
        if d is None:
            t0 = time.time()
            d = anom.detect_day(st, date, load_basemap())
            d["transit_outliers"] = [o for o in anom.transit_speed_outliers(an.all_transits()) if o.get("date") == date]
            d["_v"], d["compute_s"] = ANOMALY_VERSION, round(time.time() - t0, 2)
            cache.write_text(json.dumps(d, default=float), encoding="utf-8")
        ev = d["events"] + d.get("transit_outliers", [])
        if types:
            want = set(types.split(","))
            ev = [e for e in ev if e["type"] in want]
        return {"date": date, "counts": d["counts"] | ({"transit_speed_outlier": len(d.get("transit_outliers", []))} if d.get("transit_outliers") else {}),
                "rules": anom.RULES_TR, "severity": anom.SEVERITY, "events": ev[:limit], "truncated": len(ev) > limit,
                "notice": "Kural tabanlı, açıklanabilir anomali tespiti (eğitilmiş model değildir). Eşikler varsayımdır; her olay "
                          "ölçülen değerleriyle birlikte verilir.", "compute_s": d.get("compute_s")}

    # ---------------- jury demo ----------------
    @app.get("/api/demo/plan")
    def demo_plan():
        """Fixed, reproducible demo: synthetic regression scenarios (AI vs baseline) + one real transit."""
        steps = [
            {"id": "s02", "kind": "synthetic", "scenario_hint": "syn_p2_head_on_collision_course", "ai": True,
             "title": "Sentetik baş-başa: AI kaptan", "say": "Kontrollü senaryo: yardımsız tanker gövde teması yaşar, AI kaptan kaçınır."},
            {"id": "s03", "kind": "synthetic", "scenario_hint": "syn_p2_multi_threat", "ai": True,
             "title": "Sentetik çoklu tehdit", "say": "Birden fazla hedef: kaptan reddedilen seçenekleri ve gerekçesini gösterir."},
        ]
        real = None
        for d in sorted(reg.list(), key=lambda d: d.version, reverse=True):
            if d.origin == "official":
                st, an = official(d.dataset_id)
                if st.days():
                    pref = "2026-09-28" if "2026-09-28" in st.days() else st.days()[len(st.days()) // 2]
                    tr = next((t for t in an.transits(pref) if t["status"] == "complete_by_gates"), None)
                    if tr:
                        real = {"dataset_id": d.dataset_id, "date": pref, "track_id": tr["track_id"]}
                    break
        if real:
            steps.append({"id": "real_replay", "kind": "historical_replay", **real, "title": "Gerçek AIS tarihsel replay",
                          "say": "Kayıt aynen oynatılır; kaptan yalnızca danışmandır. Risk, CPA/TCPA ve anomali katmanı gösterilir."})
            steps.append({"id": "real_cf", "kind": "counterfactual", **real, "title": "Karşı-olgusal: AI vs yardımsız",
                          "say": "Aynı başlangıç koşulları; hedefler tarihsel ve tepkisiz. Sonuç olduğu gibi raporlanır."})
        return {"steps": steps, "seed": 0, "note": "Tüm adımlar deterministiktir (sabit dt, sabit tohum)."}
