"""P3 tests: audit fixes (COG-based CPA, route-aware risk, COLREG following case, ghost targets), safety status,
OSM basemap alignment, dataset compatibility, anomaly rules, current input, determinism. Data is SYNTHETIC unless
the test reads the bundled OSM basemap asset."""
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from marevia.analytics import anomalies as anom
from marevia.api.app import create_app
from marevia.data.discovery import compatibility, inspect_file
from marevia.data.official_ais import OfficialStore, parse_day
from marevia.dynamics.tanker import KN, ShipState, TankerParams, step
from marevia.geo.basemap import fixed_obstacles, load_basemap
from marevia.navigation.captain import Captain, OwnKin, Targets
from marevia.navigation.colreg import classify
from marevia.navigation.route import Route
from marevia.risk.cpa import cpa_tcpa_xy
from marevia.risk.scoring import position_uncertainty_m
from marevia.simulation.engine import Session
from marevia.simulation.metrics import Metrics
from marevia.simulation.replay import build_replay_spec, current_vector
from marevia.risk.scoring import SafetyDomain
from official_synth import DATE, NORTH, SOUTH, T0, day, line_track, standard_day, vessel, write_dataset

P = TankerParams.from_sources(180.0, 30.0, 10.0)


def tg(rows):
    """rows: (id, x, y, cog, sog, length[, quality, age])"""
    f = lambda i, d=np.nan: np.array([r[i] if len(r) > i and r[i] is not None else d for r in rows], float)  # noqa: E731
    return Targets(ids=[r[0] for r in rows], x=f(1), y=f(2), cog=f(3), sog=f(4), rot=np.zeros(len(rows)), length=f(5),
                   quality=[r[6] if len(r) > 6 else "measured" for r in rows], age=f(7, 0.0), names=[r[0] for r in rows])


# ---------------- COLREG ----------------
@pytest.mark.parametrize("own_c,own_s,brg,tc,ts,enc", [
    (0, 10, 0, 180, 10, "head_on"),
    (0, 10, 45, 270, 10, "crossing_give_way"),
    (0, 10, 315, 90, 10, "crossing_stand_on"),
    (0, 12, 0, 0, 6, "overtaking"),
    (0, 6, 180, 0, 12, "overtaken"),
    (0, 10, 10, 0, 0.1, "stationary"),
    (0, 8, 2, 0, 14, "none"),  # P3 fix: faster target ahead on the same course (opening) is not a crossing
])
def test_colreg_cases(own_c, own_s, brg, tc, ts, enc):
    assert classify(own_c, own_s, brg, tc, ts).encounter == enc


def test_colreg_unknown_motion():
    e = classify(0, 10, 30, None, None)
    assert e.encounter == "unknown" and e.own_role == "unknown"


# ---------------- CPA uses COG ----------------
def test_assess_uses_course_over_ground():
    cap = Captain(P)
    own = OwnKin(0, 0, psi=0.0, r=0, u=5.0, quality="measured", cog=20.0)
    t = tg([("A", 500, 3000, 200.0, 5.0, 100.0)])
    a = cap.assess(own, t, 0.0)[0]
    vo = (5 * np.sin(np.radians(20)), 5 * np.cos(np.radians(20)))
    vt = (5 * 0.5144 * 0 + 5.0 * KN * np.sin(np.radians(200)), 5.0 * KN * np.cos(np.radians(200)))
    cpa, tcpa, _ = cpa_tcpa_xy((0, 0), vo, (500, 3000), vt)
    assert abs(a.cpa_m - cpa) < 1e-6 and abs(a.tcpa_s - tcpa) < 1e-6


# ---------------- route-aware risk ----------------
def test_route_aware_risk_ignores_target_beyond_bend():
    cap = Captain(P)
    route = Route(np.array([[0, 0], [0, 2000], [3000, 2000]]))
    own = OwnKin(0, 0, 0.0, 0, 7.0)
    t = tg([("M", 0, 2700, 0.0, 0.0, 30.0)])  # moored craft straight ahead of the bow, beyond the bend
    lin = cap.assess(own, t, 0.0)[0]
    ra = cap.assess(own, t, 0.0, route)[0]
    assert lin.encounter == "stationary" and lin.risk_level.value in ("high", "critical")  # straight-line CPA = 0
    assert ra.predicted_min_dist_m > 600 and ra.risk_level.value in ("none", "low")
    # a target ON the route after the bend stays a risk
    t2 = tg([("B", 1500, 2000, np.nan, 0.0, 30.0)])
    assert cap.assess(own, t2, 0.0, route)[0].risk_level.value in ("high", "critical")


# ---------------- safety status ----------------
def test_safety_status_clear_and_no_risk():
    cap = Captain(P)
    route = Route(np.array([[0, 0], [0, 20000]]))
    d = cap.decide(OwnKin(0, 0, 0, 0, 5.0), tg([]), 0.0, route, None, 0.0, 10.0)
    assert d.safety_status == "no_risk"
    cap.reset()
    d = cap.decide(OwnKin(0, 0, 0, 0, 5.0), tg([("F", 1500, 4000, 0.0, 3.0, 50.0)]), 0.0, route, None, 0.0, 10.0)
    assert d.safety_status in ("clear", "no_risk")


def test_no_safe_option_is_reported():
    """Own ship boxed in by converging vessels close aboard: every evaluated option intrudes critically."""
    cap = Captain(P)
    route = Route(np.array([[0, 0], [0, 20000]]))
    rows = [("H", 0, 400, 180.0, 12.0, 200.0), ("S", 250, 150, 270.0, 10.0, 200.0), ("Pt", -250, 150, 90.0, 10.0, 200.0),
            ("A", 0, -300, 0.0, 14.0, 200.0)]
    d = cap.decide(OwnKin(0, 0, 0, 0, 5.0), tg(rows), 0.0, route, None, 0.0, 10.0)
    assert d.safety_status == "no_safe_option"
    assert any("GÜVENLİ SEÇENEK YOK" in w for w in d.warnings)
    # best index is taken only over hazard-free options (None = every option predicts contact/map hazard)
    assert d.best_clearance_index is None or d.best_clearance_index < cap.dom.critical_fraction
    assert d.selected_clearance_index is not None and d.n_options_hazard_free <= d.n_options
    if d.best_clearance_index is None:
        assert d.n_options_hazard_free == 0
    assert d.n_options >= 10 and len(d.rejected) > 0
    assert d.action != "keep_course"  # never a plain 'keep course' while an emergency is predicted


def test_multiple_threats_all_assessed_and_missing_data_flagged():
    cap = Captain(P)
    rows = [("A", 0, 3000, 180.0, 10.0, 150.0), ("B", 2000, 2000, 270.0, 10.0, 100.0), ("C", -800, 1500, None, None, None, "stale", 400)]
    ass = cap.assess(OwnKin(0, 0, 0, 0, 5.0), tg(rows), 0.0)
    assert [a.target_id for a in ass] == ["A", "B", "C"]
    c = ass[2]
    assert c.uncertain and c.encounter == "unknown" and c.note
    assert ass[0].encounter == "head_on" and ass[1].encounter == "crossing_give_way"


# ---------------- ghost / stale targets ----------------
def test_stale_target_overlap_is_not_a_collision():
    m = Metrics(SafetyDomain(), 180.0, 30.0)
    m.update(0, 1, (0, 0), 0.0, np.array([0.0, 500.0]), np.array([10.0, 0.0]), np.array([0.0, 0.0]), np.array([50.0, 50.0]),
             np.array([10.0, 10.0]), ["G", "X"], 1.0, None, None, ["stale", "measured"])
    s = m.summary()
    assert s["collision_events"] == 0 and s["uncertain_contacts"] == 1
    m.update(1, 1, (0, 0), 0.0, np.array([10.0]), np.array([0.0]), np.array([0.0]), np.array([50.0]), np.array([10.0]),
             ["R"], 1.0, None, None, ["measured"])
    assert m.summary()["collision_events"] == 1


# ---------------- dynamics: optional current ----------------
def test_current_input_drifts_and_is_validated():
    s0 = ShipState(0, 0, 0.0, 0.0, 5.0)
    a = step(s0, 0.0, 5.0, P, 10.0)
    b = step(s0, 0.0, 5.0, P, 10.0, current=(1.0, 0.0))
    assert abs((b.x - a.x) - 10.0) < 1e-9 and abs(b.y - a.y) < 1e-9
    (e, n), src = current_vector({"set_deg": 90, "speed_kn": 2.0})
    assert abs(e - 2 * KN) < 1e-9 and abs(n) < 1e-9 and src == "operator_input"
    assert current_vector(None) == (None, None) and current_vector({"speed_kn": 0}) == (None, None)
    with pytest.raises(ValueError):
        current_vector({"set_deg": 10, "speed_kn": 20})


def test_prediction_uncertainty_grows():
    r = position_uncertainty_m(10.0, np.array([0, 60, 300, 600]))
    assert np.all(np.diff(r) > 0) and r[0] == pytest.approx(10.0)
    assert position_uncertainty_m(10.0, 0.0, 300.0) > position_uncertainty_m(10.0, 0.0, 0.0) + 1000


# ---------------- OSM basemap ----------------
def test_basemap_alignment_landmarks():
    bm = load_basemap()
    assert bm is not None and "ODbL" in bm.meta.get("license", "")
    water = [(41.03, 29.0073), (41.06, 29.0463), (41.10, 29.0619), (41.14, 29.0671), (41.18, 29.0819), (41.21, 29.122)]
    # ^ median longitude of real tanker transits at these latitudes (fairway)
    land = [(41.025, 28.975), (41.08, 29.07), (41.06, 29.02), (41.03, 29.05)]  # Galata, Anadoluhisarı/Kandilli, Beşiktaş inland, Üsküdar inland
    assert not bm.on_land([p[0] for p in water], [p[1] for p in water]).any()
    assert bm.on_land([p[0] for p in land], [p[1] for p in land]).all()
    assert bm.covered(41.1, 29.05)[0] and not bm.covered(42.0, 29.05)[0]
    obs = fixed_obstacles(bm)
    assert all(o.area > 0 for o in obs)


def test_basemap_api_and_session_environment(settings, tmp_path):
    c = TestClient(create_app(settings))
    r = c.get("/api/basemap")
    assert r.status_code == 200
    layers = {f["properties"]["layer"] for f in r.json()["features"]}
    assert {"land", "place"} <= layers
    st = OfficialStore(write_dataset(tmp_path / "raw", [standard_day()]), tmp_path / "derived")
    st.ingest(min_free_gb=0.0)
    from marevia.analytics.official_reports import OfficialAnalytics
    t = next(x for x in OfficialAnalytics(st).transits(DATE) if x["track_id"] == 101)
    spec = build_replay_spec(st, "ds", DATE, 101, "counterfactual", t, ai_enabled=True, current={"set_deg": 20, "speed_kn": 1.5})
    s = Session(spec, tmp_path / "l")
    s.step(30)
    f = s.frame()
    env = f.environment
    assert env["map"]["status"] == "land_only" and env["depth"] == "unknown"
    assert env["current"]["status"] == "input" and env["current"]["source"] == "operator_input"
    assert f.predictions and f.predictions[0]["kind"] == "own" and len(f.predictions[0]["pts"]) > 5
    rr = [p[3] for p in f.predictions[0]["pts"]]
    assert rr == sorted(rr)


# ---------------- dataset compatibility (future v1.1 readiness) ----------------
def _w(p, obj):
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def test_compatibility_statuses(tmp_path):
    ok = inspect_file(_w(tmp_path / "a.json", standard_day()))
    assert compatibility([ok])["status"] == "compatible"
    d = standard_day()
    d["vessels"][0]["mmsi"] = 271000000
    d["vessels"][0]["positions"][0]["nav_status"] = 0
    r = compatibility([inspect_file(_w(tmp_path / "b.json", d))])
    assert r["status"] == "compatible_with_extras" and "mmsi" in r["extra"]["vessel"] and "nav_status" in r["extra"]["position"]
    bad = {"day": "2026-09-02", "ships": []}
    r = compatibility([inspect_file(_w(tmp_path / "c.json", bad))])
    assert r["status"] == "needs_adapter" and "vessels" in r["missing"]["root"]
    d2 = standard_day()
    d2["time_format"] = "iso8601"
    assert compatibility([inspect_file(_w(tmp_path / "d.json", d2))])["status"] == "needs_adapter"
    (tmp_path / "e.json").write_text("{not json", encoding="utf-8")
    r = compatibility([inspect_file(tmp_path / "e.json")])
    assert r["status"] == "needs_adapter" and r["errors"]


def test_versions_api_and_ingest_guard(settings):
    write_dataset(settings.official_dir / "v1.0", [standard_day()])
    (settings.official_dir / "v1.1").mkdir(parents=True)
    _w(settings.official_dir / "v1.1" / "ais_x.json", {"foo": 1})
    c = TestClient(create_app(settings))
    v = {x["version"]: x for x in c.get("/api/official/versions").json()}
    assert v["v1.0"]["compatibility"]["status"] == "compatible"
    assert v["v1.1"]["compatibility"]["status"] == "needs_adapter"
    r = c.post("/api/official/official.v1.1/ingest")
    assert r.status_code == 409


def test_malformed_records_are_counted_not_fatal():
    d = standard_day()
    d["vessels"].append("garbage")
    d["vessels"].append({"ship_type": 80})  # no track_id
    d["vessels"][0]["positions"].append({"lat": 41.0, "lon": 29.0})  # no ts
    d["vessels"][0]["positions"].append({"ts": T0 + 100, "lat": 91.0, "lon": 181.0, "sog": 102.3, "cog": 360, "heading": 511})
    r = parse_day(d, "x")
    assert r.stats["vessels_malformed"] == 2 and r.stats["positions_missing_ts"] == 1
    assert r.stats["sentinels_as_unavailable"]["position_91_181"] == 1


# ---------------- anomalies (bonus) ----------------
def test_anomaly_rules(tmp_path):
    t = T0 + 3600
    stop = [{"ts": int(t + k * 30), "lat": 41.06, "lon": 29.0463, "sog": 0.1, "cog": 0.0, "heading": 0.0, "rot_raw": 0,
             "rot_deg_min": 0.0} for k in range(40)]  # 20 min stopped mid-channel
    fast = line_track(t, (41.03, 29.0), (41.15, 29.06), 13.0)
    gap = line_track(t, (41.02, 29.0), (41.18, 29.08), 9.0)
    gap = [p for p in gap if not (t + 600 <= p["ts"] < t + 1500)]
    dd = day([vessel(301, 70, stop, length=150), vessel(302, 80, fast), vessel(303, 70, gap, length=120)])
    st = OfficialStore(write_dataset(tmp_path / "raw", [dd]), tmp_path / "der")
    st.ingest(min_free_gb=0.0)
    r = anom.detect_day(st, DATE, load_basemap())
    kinds = {(e["type"], e["track_id"]) for e in r["events"]}
    assert ("unexpected_stop", 301) in kinds
    assert ("speed_limit", 302) in kinds
    assert ("ais_gap", 303) in kinds
    assert all(e["rule"] and e["detail"] for e in r["events"])


# ---------------- determinism ----------------
def test_counterfactual_is_deterministic(tmp_path):
    st = OfficialStore(write_dataset(tmp_path / "raw", [standard_day()]), tmp_path / "derived")
    st.ingest(min_free_gb=0.0)
    from marevia.analytics.official_reports import OfficialAnalytics
    t = next(x for x in OfficialAnalytics(st).transits(DATE) if x["track_id"] == 101)
    out = []
    for _ in range(2):
        s = Session(build_replay_spec(st, "ds", DATE, 101, "counterfactual", t, ai_enabled=True), tmp_path / "l")
        s.step(400)
        o = s.own_vessel()
        out.append((round(o.lat, 9), round(o.lon, 9), json.dumps(s.metrics.summary(), sort_keys=True), len(s.audit)))
    assert out[0] == out[1]


def test_reactive_target_assumption_slows_on_recorded_path(tmp_path):
    """Cargo 201 meets tanker 101 head-on in the standard SYNTHETIC day; with the reactive ASSUMPTION it yields
    (time delay on its own recorded path), without it the traffic is exactly as recorded."""
    st = OfficialStore(write_dataset(tmp_path / "raw", [standard_day()]), tmp_path / "derived")
    st.ingest(min_free_gb=0.0)
    from marevia.analytics.official_reports import OfficialAnalytics
    t = next(x for x in OfficialAnalytics(st).transits(DATE) if x["track_id"] == 101)
    res = {}
    for reactive in (False, True):
        spec = build_replay_spec(st, "ds", DATE, 101, "counterfactual", t, ai_enabled=False, reactive_targets=reactive, use_basemap=False)
        s = Session(spec, tmp_path / "l")
        s.run_to_end()
        res[reactive] = (dict(spec.traffic.delay), s.metrics.summary())
    assert res[False][0] == {} and res[False][1]["reactive_yields"] == 0
    assert res[True][0].get("T201", 0) > 0 and res[True][1]["reactive_yields"] >= 1
    assert "VARSAYILAN" in build_replay_spec(st, "ds", DATE, 101, "counterfactual", t, reactive_targets=True).notice
