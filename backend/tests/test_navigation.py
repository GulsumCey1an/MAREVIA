"""COLREG classification, tanker dynamics bounds, route geometry, risk/domain, deterministic captain behaviour."""
import numpy as np
import pytest

from marevia.dynamics.tanker import KN, ShipState, TankerParams, step, stopping_distance_m
from marevia.navigation.captain import Captain, CaptainConfig, MapView, OwnKin, Targets
from marevia.navigation.colreg import classify
from marevia.navigation.route import Route
from marevia.risk.scoring import SafetyDomain, level_of, predict_ctrv, risk_score


# ---------------- COLREG ----------------
@pytest.mark.parametrize("own_c,brg,tgt_c,tgt_s,own_s,enc,role", [
    (0, 0, 180, 10, 10, "head_on", "both_give_way"),
    (0, 45, 270, 10, 10, "crossing_give_way", "give_way"),
    (0, 315, 90, 10, 10, "crossing_stand_on", "stand_on"),
    (0, 0, 0, 5, 12, "overtaking", "give_way"),
    (0, 180, 0, 15, 8, "overtaken", "stand_on"),
    (0, 30, 0, 0.1, 10, "stationary", "give_way"),
])
def test_colreg_classes(own_c, brg, tgt_c, tgt_s, own_s, enc, role):
    e = classify(own_c, own_s, brg, tgt_c, tgt_s)
    assert (e.encounter, e.own_role) == (enc, role)


def test_colreg_unknown_motion():
    e = classify(0, 10, 20, None, None)
    assert e.encounter == "unknown" and "COLREG-7" in e.rules


# ---------------- dynamics ----------------
def test_dynamics_respects_rot_and_speed_limits():
    p = TankerParams()
    s = ShipState(0, 0, 0, 0, 10 * KN)
    rots, dus = [], []
    for _ in range(600):
        n = step(s, 90.0, 14.0, p, 1.0)
        rots.append(abs(n.r))
        dus.append(n.u - s.u)
        s = n
    assert max(rots) <= p.r_max_deg_s(10 * KN) + 1e-9 + 1e-3
    assert max(dus) <= p.accel_mps2.value * 1.0 + 1e-12
    assert abs(((s.psi - 90 + 180) % 360) - 180) < 2.0  # converges to the commanded heading
    s2 = ShipState(0, 0, 0, 0, 10 * KN)
    n = step(s2, 0.0, 0.0, p, 1.0, emergency=True)
    assert s2.u - n.u <= p.decel_mps2.value * p.emergency_decel_factor.value + 1e-12
    assert stopping_distance_m(10 * KN, p, True) < stopping_distance_m(10 * KN, p, False)


def test_params_sources_labelled():
    prof = {"n_transits": 10, "abs_rot_deg_min": {"0.99": 20.0}, "accel_mps2": {"0.95": 0.01, "0.05": -0.02},
            "sog_kn": {"0.99": 13.0}}
    p = TankerParams.from_sources(150, 25, 8, prof)
    d = p.describe()
    assert d["length_m"]["source"] == "ais_static" and d["rot_max_deg_min"]["source"] == "measured_ais"
    assert d["decel_mps2"]["value"] == 0.02 and d["turn_radius_L"]["source"] == "assumed"


# ---------------- route ----------------
def test_route_project_xte_sign_and_pursuit():
    r = Route(np.array([[0, 0], [0, 1000], [1000, 1000]]))
    s, xte, i = r.project(np.array([50.0, -50.0]), np.array([500.0, 500.0]))
    assert np.allclose(s, 500) and xte[0] > 0 > xte[1]  # + = starboard of a northbound leg
    crs, s2, _ = r.pursuit(0.0, 900.0, 300.0)
    assert 0 < crs[0] < 90
    assert r.length == 2000 and np.allclose(r.point_at(1500), (500, 1000))


# ---------------- risk / domain ----------------
def test_risk_monotonic_and_levels():
    dom = SafetyDomain()
    a = risk_score(50, 60, 2000, 400, dom)
    b = risk_score(300, 60, 2000, 400, dom)
    c = risk_score(50, 800, 4000, 400, dom)
    assert a > b and a > c and risk_score(50, -10, 3000, 400, dom) == 0.0
    assert risk_score(500, 600, 100, 400, dom) == 1.0  # inside critical range
    assert level_of(0.9).value == "critical" and level_of(0.0, uncertain=True).value == "unknown" and level_of(0.0).value == "none"


def test_domain_asymmetry_small_craft_and_empirical():
    dom = SafetyDomain()
    L = 180.0
    assert dom.index(2.5 * L, 0, L) == pytest.approx(1.0)
    assert dom.index(0, -0.9 * L, L) < 1.0
    assert dom.index(0, 200, L, tgt_L=10) > dom.index(0, 200, L, tgt_L=0.0)  # small craft: smaller domain -> higher index
    emp = {"quantile": 0.05, "n_transits": 3, "sectors_L": {k: {"q": v} for k, v in
                                                          {"fore": 1.5, "aft": 1.0, "starboard": 0.9, "port": 0.7}.items()}}
    e = SafetyDomain.from_empirical(emp)
    assert (e.fore_L, e.port_L) == (1.5, 0.7) and e.source.startswith("measured_ais")
    assert SafetyDomain.from_empirical({}).fore_L == dom.fore_L


def test_ctrv_prediction():
    X, Y = predict_ctrv(np.array([0.0]), np.array([0.0]), np.array([90.0]), np.array([10.0]), np.array([np.nan]), np.array([60.0]))
    assert X[0, 0] == pytest.approx(10 * KN * 60) and abs(Y[0, 0]) < 1e-6
    X2, Y2 = predict_ctrv(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([10.0]), np.array([20.0]), np.array([120.0]))
    assert X2[0, 0] > 0  # turning to starboard


# ---------------- captain ----------------
def _tg(rows):
    """rows: (id, x, y, cog, sog, length, quality)"""
    a = lambda k: np.array([r[k] for r in rows], dtype=float)  # noqa: E731
    return Targets(ids=[r[0] for r in rows], x=a(1), y=a(2), cog=a(3), sog=a(4), rot=np.full(len(rows), np.nan),
                   length=a(5), quality=[r[6] for r in rows], age=np.zeros(len(rows)))


ROUTE = Route(np.array([[0.0, -2000.0], [0.0, 20000.0]]))


def _cap():
    return Captain(TankerParams.from_sources(180, 30, 10), CaptainConfig(), SafetyDomain())


def _own(u_kn=10.0):
    return OwnKin(0.0, 0.0, 0.0, 0.0, u_kn * KN)


def test_no_targets_keeps_route():
    d = _cap().decide(_own(), _tg([]), 0.0, ROUTE, None, 0.0, 10.0)
    assert d.action in ("keep_course", "resume_route") and d.course_offset_deg == 0
    assert any("harita" in u.lower() for u in d.uncertainties)  # no map -> grounding unknown, stated


def test_head_on_turns_starboard_with_explanation():
    d = _cap().decide(_own(), _tg([("H", 0.0, 3000.0, 180.0, 10.0, 150.0, "measured")]), 0.0, ROUTE, None, 0.0, 10.0)
    assert d.course_offset_deg > 0, d.action  # never to port in a head-on (Rule 14)
    assert "COLREG-14" in d.rules and d.situation and d.why_it_matters and d.selected_reason
    assert d.rejected and all(r.reason for r in d.rejected)
    assert 0.0 <= d.confidence <= 1.0 and d.prediction


def test_crossing_give_way_acts_and_stand_on_keeps():
    cap = _cap()
    gw = cap.decide(_own(), _tg([("C", 1500.0, 1500.0, 270.0, 10.0, 150.0, "measured")]), 0.0, ROUTE, None, 0.0, 10.0)
    assert gw.action not in ("keep_course", "resume_route") and gw.course_offset_deg >= 0
    so = _cap().decide(_own(), _tg([("S", -3000.0, 3000.0, 90.0, 10.0, 150.0, "measured")]), 0.0, ROUTE, None, 0.0, 10.0)
    assert so.action in ("keep_course", "resume_route", "stand_on") or so.course_offset_deg == 0


def test_multi_threat_and_determinism():
    tg = _tg([("H", 0.0, 3000.0, 180.0, 10.0, 150.0, "measured"), ("C", 1500.0, 1500.0, 270.0, 10.0, 150.0, "measured"),
              ("O", 100.0, 800.0, 0.0, 4.0, 80.0, "measured")])
    a = _cap().decide(_own(), tg, 0.0, ROUTE, None, 0.0, 10.0)
    b = _cap().decide(_own(), tg, 0.0, ROUTE, None, 0.0, 10.0)
    assert a.model_dump() == b.model_dump()
    assert len({r for r in a.rules}) >= 2


def test_insufficient_own_data_is_flagged():
    own = OwnKin(0.0, 0.0, 0.0, 0.0, 5.0, "stale", course_known=False, speed_known=True)
    d = _cap().decide(own, _tg([("H", 0.0, 3000.0, 180.0, 10.0, 150.0, "measured")]), 0.0, ROUTE, None, 0.0, 10.0, advisory=True)
    assert d.warnings and d.confidence < 0.5 and d.advisory_only


def test_hysteresis_holds_decision():
    cap = _cap()
    tg = _tg([("H", 0.0, 3000.0, 180.0, 10.0, 150.0, "measured")])
    d1 = cap.decide(_own(), tg, 0.0, ROUTE, None, 0.0, 10.0)
    assert cap.decide(_own(), tg, 2.0, ROUTE, None, 0.0, 10.0) is d1  # within decide interval
    tg2 = _tg([("H", 0.0, 2900.0, 180.0, 10.0, 150.0, "measured")])
    d2 = cap.decide(_own(), tg2, 10.0, ROUTE, None, 0.0, 10.0)
    assert np.sign(d2.course_offset_deg) == np.sign(d1.course_offset_deg)  # no flip-flop


def test_map_hazard_avoided():
    from shapely.geometry import box
    land = box(200, 1000, 3000, 4000)  # land on the starboard side ahead
    mv = MapView(to_latlon=lambda x, y: (y, x), land=land, coverage=box(-5000, -5000, 5000, 30000))
    d = _cap().decide(_own(), _tg([("H", 0.0, 3000.0, 180.0, 10.0, 150.0, "measured")]), 0.0, ROUTE, mv, 0.0, 10.0)
    assert d.course_offset_deg < 30  # hard starboard would run into charted land


def test_metrics_service_craft_contacts_counted_separately():
    from marevia.simulation.metrics import Metrics
    m = Metrics(SafetyDomain(), 180.0, 30.0, service_ids={"TUG"})
    a = lambda *v: np.array(v, dtype=float)  # noqa: E731
    m.update(0.0, 1.0, (0.0, 0.0), 0.0, a(0.0, 0.0), a(50.0, -50.0), a(0.0, 0.0), a(30.0, 30.0), a(8.0, 8.0), ["TUG", "OTHER"],
             0.9, 0.0, None)
    s = m.summary()
    assert s["collision_events"] == 1 and s["service_craft_contacts"] == 1
    assert s["min_distance_m"] == 50.0 and s["min_distance_non_service_m"] == 50.0 and s["critical_risk_s"] == 1.0
