import json

import pytest

from marevia.core.models import RiskKind, RiskLevel, Scenario, SimStatus
from marevia.geo.nautical_map import NauticalMap, features_from_geojson
from marevia.simulation.engine import SimSession


@pytest.fixture
def nmap(fixtures_dir):
    return NauticalMap.from_files([fixtures_dir / "synthetic_map.geojson"], synthetic=True, name="syn")


@pytest.fixture
def scenario(fixtures_dir):
    return Scenario.model_validate(json.loads((fixtures_dir / "synthetic_scenario_01.json").read_text()))


def test_unknown_outside_coverage_is_not_safe(nmap):
    s = nmap.point_status(40.5, 28.5)
    assert s.coverage == "unknown" and s.on_land is None and s.depth_m is None


def test_land_depth_tss_bridge_obstacle(nmap):
    assert nmap.point_status(41.000, 28.970).on_land is True
    c = nmap.point_status(41.020, 29.000)  # on centerline of first leg
    assert c.coverage == "known" and c.on_land is False and c.depth_m == 40.0 and c.in_separation_zone
    east = nmap.point_status(41.020, 29.002)
    assert east.in_tss == "northbound"
    assert nmap.point_status(41.045, 29.003).bridge_clearance_m == 64.0
    assert nmap.point_status(41.079, 29.033).near_obstacles == ["synthetic wreck"]


def test_no_coverage_layer_means_unknown_outside_depth():
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"layer": "depth", "depth_m": 20},
         "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}}]}
    m = NauticalMap(features_from_geojson(fc), synthetic=True, name="t")
    assert m.point_status(0.5, 0.5).depth_m == 20
    assert m.point_status(2, 2).coverage == "unknown"
    empty = NauticalMap([], synthetic=True, name="e")
    assert empty.point_status(0.5, 0.5).coverage == "unknown"


def test_sim_deterministic_and_cpa(scenario, nmap, settings):
    a = SimSession(scenario, nmap, settings.logs_dir)
    b = SimSession(scenario, nmap, settings.logs_dir)
    a.step(300)
    b.step(100); b.step(200)
    fa, fb = a.frame(), b.frame()
    assert fa.t == fb.t == 300
    assert [(v.lat, v.lon) for v in fa.vessels] == [(v.lat, v.lon) for v in fb.vessels]
    assert len(fa.cpa) == 2 and all(c.own_id == "999000001" for c in fa.cpa)
    head_on = next(c for c in a.frame().cpa if c.target_id == "999000002")
    assert head_on.cpa_m < 400 and head_on.tcpa_s > 0


def test_sim_finish_reset_and_log(scenario, nmap, settings):
    s = SimSession(scenario, nmap, settings.logs_dir)
    s.step(5000)
    assert s.t == scenario.duration_s and s.status == SimStatus.finished
    s.reset()
    assert s.t == 0 and s.status == SimStatus.ready
    assert s.log_path.exists() and '"event": "reset"' in s.log_path.read_text()


def test_sim_without_map_reports_unknown(scenario, settings):
    f = SimSession(scenario, None, settings.logs_dir).frame()
    assert f.risks and all(r.level == RiskLevel.unknown and r.kind == RiskKind.coverage for r in f.risks)
