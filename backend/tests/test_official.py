"""Regression tests for the official competition integration (skipped when the official package is absent)."""
from __future__ import annotations

import copy
import json
import socket

import numpy as np
import pandas as pd
import pytest

from marevia.official.package import find_package_dir

PKG = find_package_dir()
pytestmark = pytest.mark.skipif(PKG is None, reason="official package (paket_v1_kalan) not extracted under data/official")


@pytest.fixture(scope="module")
def pkg():
    from marevia.official.package import get_package
    return get_package()


@pytest.fixture(scope="module")
def raw01(pkg):
    return json.loads((pkg.dir / "senaryolar" / "acik_01.json").read_text(encoding="utf-8"))


class StubPolicy:
    """Deterministic stand-in for the trained policy in mechanics tests: steers toward the axis and depends on
    traffic features (so leakage would change its output)."""
    name, variant, algo, meta = "stub", "axis", "stub", {}
    version = "stub"

    def predict(self, X, axis_dir, prev_cog, prev_sog):
        from marevia.official.features import FEATURES
        X = np.asarray(X)
        e = X[:, FEATURES.index("e_m")]
        rmin = X[:, FEATURES.index("r_min")]
        cog = (np.asarray(axis_dir) - np.clip(e / 20.0, -20, 20) + (rmin % 7.0) * 0.01) % 360
        return cog, np.asarray(prev_sog, float) + 0.0


def _short(raw, seconds=600, **kw):
    r = copy.deepcopy(raw)
    r["bitis"]["max_sure_sn"] = seconds
    r.update(kw)
    return r


# ---------------- package / statistics ----------------
def test_package_statistics_recomputed(pkg):
    from marevia.official.dataset import catalog
    cat = catalog(pkg)
    assert len(cat) == 461 and int(cat.egitime_uygun.sum()) == 377
    assert int((cat.egitime_uygun & cat.veri_hatasi).sum()) == 3
    cut = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", usecols=["passage_id"], dtype={"passage_id": str})
    assert len(cut) == 233_592 and cut.passage_id.nunique() == 377
    assert len(pkg.map_geojson()["features"]) == 832


# ---------------- AIS validation / duplicates ----------------
def test_clean_ais_sentinels():
    from marevia.official.scenario import clean_ais
    df = clean_ais(pd.DataFrame({"lat": [91, 41.0], "lon": [181, 29.0], "sog": [102.3, 5.0], "cog": [360, 10.0], "heading": [511, 10]}))
    assert df.lat.isna().tolist() == [True, False] and df.lon.isna()[0] and df.sog.isna()[0] and df.cog.isna()[0] and df.heading.isna()[0]


def test_duplicate_timestamp_last_record_wins():
    from marevia.official.scenario import CausalTraffic
    recs = [{"track_id": 1, "ts": 100, "lat": 41.05, "lon": 29.03, "sog": 5, "cog": 10},
            {"track_id": 1, "ts": 100, "lat": 41.06, "lon": 29.04, "sog": 6, "cog": 20}]
    snap = CausalTraffic(recs, 180).snapshot(100)
    assert len(snap) == 1 and snap.lat[0] == 41.06 and snap.sog[0] == 6


def test_missing_optional_ais_fields():
    from marevia.official.scenario import CausalTraffic
    snap = CausalTraffic([{"track_id": 2, "ts": 10, "lat": 41.05, "lon": 29.03}], 180).snapshot(20)
    assert len(snap) == 1 and snap.age_s[0] == 10


# ---------------- causality / leakage ----------------
def test_snapshot_never_returns_future_or_stale_records():
    from marevia.official.scenario import CausalTraffic
    recs = [{"track_id": i % 3, "ts": float(t), "lat": 41.05, "lon": 29.03} for i, t in enumerate(range(0, 1000, 7))]
    tr = CausalTraffic(recs, 180)
    for t in (0, 50, 333, 999):
        s = tr.snapshot(t)
        assert (s.ts <= t).all() and (s.age_s <= 180).all()


def test_future_data_leakage_regression(raw01):
    """Decisions up to step k must be identical whether or not traffic records after t0+k*dt exist,
    and gercek_iz must not influence decisions."""
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    base = _short(raw01, 300)
    full = run_scenario(parse_scenario(base), "ai_raw", model=StubPolicy(), record_frames=False)
    k = 5
    cut_t = base["t0_ts"] + k * base["adim_sn"]
    trunc = copy.deepcopy(base)
    trunc["trafik"] = [r for r in base["trafik"] if r["ts"] <= cut_t]
    trunc.pop("gercek_iz")
    part = run_scenario(parse_scenario(trunc), "ai_raw", model=StubPolicy(), record_frames=False)
    for a, b in zip(full["trajectory"][: k + 1], part["trajectory"][: k + 1]):
        assert a["cog"] == b["cog"] and a["sog"] == b["sog"] and a["lat"] == b["lat"]


# ---------------- angles / limits / steps ----------------
@pytest.mark.parametrize("cur,prop,exp", [(355.0, 5.0, 5.0), (5.0, 340.0, (5.0 - 14.9) % 360), (350.0, 170.0, None)])
def test_angular_wraparound_and_course_limit(cur, prop, exp):
    from marevia.official.geo import wrap180
    from marevia.official.safety import clip_action
    phys = {"rota_degisim_max_derece": 14.9, "hiz_degisim_max_kn": 0.8, "sog_min_kn": 0.5, "sog_max_kn": 13.3}
    c, s = clip_action(cur, 10.0, prop, 20.0, phys)
    assert abs(wrap180(c - cur)) <= 14.9 and s <= 10.8 + 1e-9
    if exp is not None:
        assert abs(wrap180(c - exp)) < 1e-3


def test_speed_limits():
    from marevia.official.safety import clip_action
    phys = {"rota_degisim_max_derece": 14.9, "hiz_degisim_max_kn": 0.8, "sog_min_kn": 0.5, "sog_max_kn": 13.3}
    assert clip_action(0.0, 13.0, 0.0, 20.0, phys)[1] <= 13.3
    assert clip_action(0.0, 1.0, 0.0, -5.0, phys)[1] >= 0.5


def test_official_steps_limits_and_scenario_values(raw01):
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    r = run_scenario(parse_scenario(_short(raw01, 900)), "ai_raw", model=StubPolicy(), record_frames=False)
    t = np.array([x["t"] for x in r["trajectory"]])
    assert np.allclose(np.diff(t), raw01["adim_sn"])
    assert sum(r["metrics"]["unofficial"]["physical_violations"].values()) == 0
    alt = _short(raw01, 200, adim_sn=20)  # step read from the file, not hardcoded
    r2 = run_scenario(parse_scenario(alt), "baseline", record_frames=False)
    assert np.allclose(np.diff([x["t"] for x in r2["trajectory"]]), 20)


def test_geodesic_movement_uses_official_ilerlet(pkg):
    from pyproj import Geod
    la, lo = pkg.ilerlet(41.05, 29.03, 45.0, 10.0, 30.0)
    az, _, d = Geod(ellps="WGS84").inv(29.03, 41.05, lo, la)
    assert abs(d - 10 * 1852 / 3600 * 30) < 1e-6 and abs(az - 45) < 1e-6


def test_cpa_tcpa_head_on():
    from marevia.official.runner import cpa_linear
    from marevia.official.safety import Targets
    kn = 1852 / 3600
    tg = Targets(np.array([0.0]), np.array([1000.0]), np.array([0.0]), np.array([-5 * kn]), np.array([180.0]), np.array([5.0]), np.array([100.0]))
    rng, cpa, tcpa = cpa_linear(0.0, 0.0, 0.0, 5.0, tg)
    assert abs(rng[0] - 1000) < 1e-9 and cpa[0] < 1e-6 and abs(tcpa[0] - 1000 / (10 * kn)) < 1e-6


def test_lane_following_target_prediction_follows_axis(pkg):
    """A target moving along the strait is predicted along the axis (keeps its lateral offset through bends);
    a crossing target stays on a straight line."""
    from marevia.official.geo import AxisXY
    from marevia.official.safety import Targets
    ax = AxisXY(pkg)
    kn = 1852 / 3600
    s0, e0 = np.array([8000.0, 8000.0]), np.array([-150.0, 0.0])
    x, y = ax.point(s0, e0)
    _, _, i = ax.project(x, y)
    hd = ax.heading(i)
    cog = np.array([hd[0], (hd[1] + 90.0) % 360.0])          # 0: along the lane, 1: crossing
    v = 10 * kn
    tg = Targets(x, y, v * np.sin(np.radians(cog)), v * np.cos(np.radians(cog)), cog, np.array([10.0, 10.0]),
                 np.array([100.0, 30.0])).with_lanes(ax)
    assert tg.lane.tolist() == [True, False]
    px, py = tg.at(600.0)
    s1, e1, _ = ax.project(px[:1], py[:1])
    assert abs(s1[0] - (8000 + 600 * v)) < 5 and abs(e1[0] - (-150)) < 5
    assert np.hypot(px[1] - (x[1] + tg.vx[1] * 600), py[1] - (y[1] + tg.vy[1] * 600)) < 1e-6


def test_shield_d_crit_is_measured_or_labelled_assumed():
    from marevia.official.safety import D_CRIT_FALLBACK_M, load_d_crit
    d, src = load_d_crit()
    assert src in ("measured_ais", "assumed") and d > 0
    if src == "assumed":
        assert d == D_CRIT_FALLBACK_M


# ---------------- map / grounding ----------------
def test_grounding_counts_segments_not_only_endpoints(pkg):
    import shapely
    hk = pkg.hk
    forb = shapely.union(hk.kara, hk.sig_su)
    shapely.prepare(forb)
    found = None
    for d in ((0.01, 0.0), (0.0, 0.01), (0.01, 0.01), (0.01, -0.01), (0.02, 0.0), (0.0, 0.02)):
        for la in np.arange(41.00, 41.22, 0.003):
            for lo in np.arange(28.97, 29.15, 0.003):
                a, b = (lo, la), (lo + d[0], la + d[1])
                seg = shapely.LineString([a, b])
                if (not forb.intersects(shapely.Point(a)) and not forb.intersects(shapely.Point(b))
                        and hk.kapsam.covers(seg) and forb.intersects(seg)):
                    found = (la, lo, d); break
            if found:
                break
        if found:
            break
    assert found, "no water-forbidden-water segment found for the test"
    la, lo, d = found
    # both endpoints are in admissible water, the straight step crosses land/shallow water -> counted
    assert hk.karaya_oturma_adimi([la, la + d[1]], [lo, lo + d[0]]) == 1


def test_map_coverage_flag(pkg):
    fl = pkg.hk.adim_kontrol([41.10, 41.10], [27.0, 27.01])
    assert bool(fl["kapsam_disi"][0])


def test_raster_unknown_outside_coverage_is_not_safe():
    from marevia.official.geo import forbidden_raster
    r = forbidden_raster()
    assert r.clearance(np.array([0.0]), np.array([0.0]))[0] == 0.0  # far outside grid -> 0 clearance (not safe)


# ---------------- scenario handling ----------------
def test_missing_gercek_iz_runs_and_recorded_refused(raw01):
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    r = _short(raw01, 120); r.pop("gercek_iz")
    sc = parse_scenario(r)
    assert run_scenario(sc, "baseline", record_frames=False)["status"] == "timeout"
    with pytest.raises(ValueError):
        run_scenario(sc, "recorded", record_frames=False)


def test_recorded_track_gap_is_bridged_not_teleported(raw01):
    """Regression: a >90 s gap in gercek_iz (acik_03 has 140 s) must not jump the recorded ship to the track's end."""
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    r = _short(raw01, 600)
    t0 = r["t0_ts"]
    r["gercek_iz"] = [p for p in r["gercek_iz"] if not (t0 + 100 < p["ts"] < t0 + 260)]  # 160 s hole
    out = run_scenario(parse_scenario(r), "recorded", record_frames=False)
    tr = out["trajectory"]
    assert out["status"] == "timeout"
    step = [abs(b["lat"] - a["lat"]) * 111_000 for a, b in zip(tr, tr[1:])]
    assert max(step) < 30 * 15 * 0.5144  # never more than 15 kn x 30 s between steps
    assert any(row.get("recorded_gap_bridged_s") for row in tr)


def test_invalid_scenario_rejected(raw01):
    from marevia.official.scenario import parse_scenario
    r = copy.deepcopy(raw01); r.pop("fizik")
    with pytest.raises(ValueError):
        parse_scenario(r)


def test_timeout_and_completion(raw01):
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    r = run_scenario(parse_scenario(_short(raw01, 300)), "baseline", record_frames=False)
    assert r["status"] == "timeout" and r["trajectory"][-1]["t"] == 300
    full = run_scenario(parse_scenario(raw01), "baseline", record_frames=False)
    assert full["status"] == "completed" and full["trajectory"][-1]["lat"] >= raw01["bitis"]["cikis_enlemi"]


# ---------------- model artifacts ----------------
def _has_model():
    from marevia.official.model import models_dir
    return (models_dir() / "selected.json").exists()


@pytest.mark.skipif(not _has_model(), reason="no trained model yet")
def test_model_artifact_loads_and_infers(raw01):
    from marevia.official.features import FEATURES
    from marevia.official.model import load_policy
    pol = load_policy()
    assert pol.meta["features"] == FEATURES and len(pol.meta["artifact_sha256"]) == 64
    X = np.zeros((3, len(FEATURES)))
    c, s = pol.predict(X, np.array([30.0] * 3), np.array([30.0] * 3), np.array([9.0] * 3))
    assert np.all(np.isfinite(c)) and np.all(np.isfinite(s))


@pytest.mark.skipif(not _has_model(), reason="no trained model yet")
def test_trained_ai_runs_offline_with_network_blocked(raw01, monkeypatch):
    """Air-gap check: any non-loopback socket connection raises during a full AI decision loop."""
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    real = socket.socket.connect

    def guard(self, addr):
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise OSError(f"network blocked in test: {addr}")
        return real(self, addr)

    monkeypatch.setattr(socket.socket, "connect", guard)
    r = run_scenario(parse_scenario(_short(raw01, 300)), "ai", record_frames=False)
    assert r["status"] == "timeout" and r["model"]["name"]
    sh = [x.get("shield") for x in r["trajectory"] if isinstance(x.get("shield"), dict)]
    assert sh and all("override" in x for x in sh)
    assert all("model_cog" in x for x in r["trajectory"][:-1])  # raw model output logged every step


# ---------------- API ----------------
def test_official_api(tmp_path):
    from fastapi.testclient import TestClient
    from marevia.api.app import create_app
    c = TestClient(create_app())
    sc = c.get("/api/officialpkg/scenarios").json()
    keys = [x["key"] for x in sc]
    assert "pkg:acik_01" in keys and all(x["ok"] for x in sc if x["key"].startswith("pkg:"))
    m = c.get("/api/officialpkg/map").json()
    assert len(m["features"]) == 832 and m["coverage"]["features"]
    assert c.post("/api/officialpkg/run", json={"scenario": "nope", "policy": "ai"}).status_code == 404
    off = c.get("/api/officialpkg/offline").json()
    assert any(ch["check"].startswith("official package") and ch["ok"] for ch in off["checks"])
    # 3D land/bridges from the official ENC only (no OSM), in local metres around the point
    loc = c.get("/api/officialpkg/local?lat=41.04&lon=29.0&radius_m=5000").json()
    assert "ENC" in loc["source"] and "OSM" not in loc["source"]
    assert loc["polygons"] and all(abs(x) <= 5100 and abs(y) <= 5100 for p in loc["polygons"] for x, y in p["outer"])
    assert "bridges" in loc
    mz = c.get("/api/officialpkg/merkez").json()
    assert set(mz) >= {"kriterler", "teslim", "modeller", "secili", "degerlendirmeler"}
    assert c.get("/api/officialpkg/kriterler/..%2Fsecret.png").status_code == 404


# ---------------- official rules (rules text 2026-12-12) ----------------
def _ot(records, pkg):
    from marevia.official.rules import OfficialTraffic
    return OfficialTraffic(records, pkg.ilerlet)


def _rec(tid, ts, lat=41.1, lon=29.05, sog=10.0, cog=0.0):
    return {"track_id": tid, "ts": ts, "lat": lat, "lon": lon, "sog": sog, "cog": cog}


def test_official_traffic_window_boundaries_and_duplicates(pkg):
    ot = _ot([_rec(1, 820), _rec(2, 819), _rec(3, 1000), _rec(4, 1001),
              _rec(5, 900, lat=41.10), _rec(5, 900, lat=41.11)], pkg)       # duplicate ts: last occurrence wins
    s = ot.at(1000.0).set_index("track_id")
    assert set(s.index) == {1, 3, 5}                 # ts=820 (T-180) included, 819 excluded, 1001 is future
    assert s.loc[5, "lat"] == 41.11
    # propagation with the official ilerlet from ts to T
    la, lo = pkg.ilerlet(41.1, 29.05, 0.0, 10.0, 180.0)
    assert abs(s.loc[1, "plat"] - la) < 1e-12 and abs(s.loc[1, "plon"] - lo) < 1e-12


def test_official_traffic_invalid_selected_record_excludes_vessel(pkg):
    ot = _ot([_rec(1, 900), _rec(1, 950, sog=102.3), _rec(2, 900), _rec(2, 950, cog=360.0),
              _rec(3, 900), _rec(3, 950, sog=None), _rec(4, 950, lat=91.0), _rec(4, 940)], pkg)
    s = ot.at(1000.0)
    # 1,2,3: the LATEST record is invalid -> vessel excluded (no fallback to older record); 4: invalid lat dropped first
    assert set(s.track_id) == {4} and float(s.ts.iloc[0]) == 940


def test_official_cpa_tcpa_edge_cases():
    from marevia.official.rules import cpa_tcpa, NM_M
    # stationary relative velocity: same course/speed -> TCPA 0, CPA = |r|
    rng, cpa, tcpa = cpa_tcpa(41.0, 29.0, 10.0, 8.0, [41.01], [29.0], [10.0], [8.0])
    assert tcpa[0] == 0.0 and abs(cpa[0] - rng[0] / NM_M) < 1e-12
    # both stopped
    _, cpa, tcpa = cpa_tcpa(41.0, 29.0, 0.0, 0.0, [41.0], [29.01], [0.0], [0.0])
    assert tcpa[0] == 0.0
    # head-on: target 1 nm north heading south at 10 kn, own north at 10 kn -> TCPA = 1852/(20 kn), CPA ~ 0
    dlat = np.degrees(1852.0 / 6371008.8)
    _, cpa, tcpa = cpa_tcpa(41.0, 29.0, 0.0, 10.0, [41.0 + dlat], [29.0], [180.0], [10.0])
    assert abs(tcpa[0] - 1852.0 / (20 * 1852 / 3600)) < 1e-6 and cpa[0] < 1e-9
    # opening: target astern moving away -> negative TCPA preserved, CPA = current range
    rng, cpa, tcpa = cpa_tcpa(41.0, 29.0, 0.0, 10.0, [41.0 - dlat], [29.0], [180.0], [10.0])
    assert tcpa[0] < 0 and abs(cpa[0] - rng[0] / 1852.0) < 1e-12


def test_submission_track_step0_termination_and_cpa_rows(raw01, pkg):
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    sc = parse_scenario(raw01)
    r = run_scenario(sc, "baseline", record_frames=False)
    iz = pd.DataFrame(r["iz"])
    st = raw01["baslangic"]
    assert iz.t.iloc[0] == 0 and iz.lat.iloc[0] == st["lat"] and iz.lon.iloc[0] == st["lon"]
    assert iz.cog.iloc[0] == st["cog"] and iz.sog.iloc[0] == st["sog"]
    assert (iz.lat >= raw01["bitis"]["cikis_enlemi"]).sum() == 1 and iz.lat.iloc[-1] >= raw01["bitis"]["cikis_enlemi"]
    o = r["metrics"]["official_rules"]
    assert o["step0_matches_baslangic"] and o["termination_ok"] and sum(o["physical_violations"].values()) == 0
    cpa = pd.DataFrame(r["cpa"])
    assert (cpa.ts == iz.ts.iloc[0]).any()          # step 0 included
    # each step's position follows from the previous one with the official ilerlet and the row's course/speed
    la, lo = pkg.ilerlet(iz.lat.iloc[0], iz.lon.iloc[0], iz.cog.iloc[1], iz.sog.iloc[1], raw01["adim_sn"])
    assert abs(la - iz.lat.iloc[1]) < 1e-9 and abs(lo - iz.lon.iloc[1]) < 1e-9


def test_relative_timestamps_final_format(raw01):
    """Final scenarios: t0_ts = 0 and all ts relative. Results must equal the Unix-time run shifted by t0."""
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    a = _short(raw01, 600)
    t0 = a["t0_ts"]
    b = copy.deepcopy(a)
    b["t0_ts"] = 0
    b["baslangic"]["ts"] = 0
    for k in ("gecmis", "trafik", "gercek_iz"):
        for rec in b.get(k, []):
            if "ts" in rec:
                rec["ts"] = rec["ts"] - t0
    ra, rb = (run_scenario(parse_scenario(x), "baseline", record_frames=False) for x in (a, b))
    ia, ib = pd.DataFrame(ra["iz"]), pd.DataFrame(rb["iz"])
    assert len(ia) == len(ib) and np.allclose(ia[["lat", "lon"]], ib[["lat", "lon"]], atol=1e-9)
    assert (ib.ts == ib.t).all()
    ca, cb = pd.DataFrame(ra["cpa"]), pd.DataFrame(rb["cpa"])
    assert len(ca) == len(cb) and np.allclose(ca.cpa_nm, cb.cpa_nm, atol=1e-9)


def test_official_baseline_definition(raw01):
    from marevia.official.runner import run_scenario
    from marevia.official.scenario import parse_scenario
    r = run_scenario(parse_scenario(_short(raw01, 3000)), "baseline", record_frames=False)
    sog = pd.DataFrame(r["iz"]).sog.to_numpy()
    assert abs(sog[-1] - 9.1) < 1e-9            # converges to the official 9.1 kn target within the speed limits


def test_imitation_first_arrival_ignores_backward_motion():
    from marevia.official.rules import first_arrival
    s = np.array([0, 100, 250, 200, 300, 400.0])
    t = np.array([0, 10, 25, 30, 40, 50.0])
    out = first_arrival(s, {"t": t}, np.array([100.0, 200, 300]))
    assert np.allclose(out["t"], [10, 10 + 15 * (100 / 150), 40])


def test_criteria_score_formula_and_invalidation():
    from marevia.official.rules import criteria_1_3
    c = criteria_1_3({"route_m": 20, "time_s": 60, "speed_kn": 0.1}, {"route_m": 10, "time_s": 120, "speed_kn": 0.1}, True)
    assert c["1_rota"] == round(5 * (1 - 20 / 25), 3)      # floor 25 m applies
    assert c["2_zaman"] == round(5 * (1 - 60 / 120), 3)
    assert c["3_hiz"] == round(5 * (1 - 0.1 / 0.2), 3)
    assert criteria_1_3({"route_m": 1, "time_s": 1, "speed_kn": 0}, {"route_m": 10, "time_s": 120, "speed_kn": 1}, False)["1_rota"] == 0.0
