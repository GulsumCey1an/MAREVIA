import math

import pytest

from marevia.core.geo import LocalProjection, bearing_deg, haversine_m, velocity_en
from marevia.core.units import angle_diff, kn_to_mps, norm_deg
from marevia.risk.cpa import cpa_tcpa_xy, compute_cpa
from marevia.core.models import VesselState


def test_haversine_one_minute_lat_is_about_one_nm():
    assert haversine_m(41.0, 29.0, 41.0 + 1 / 60, 29.0) == pytest.approx(1853.2, abs=2.0)


def test_bearing_cardinals():
    assert bearing_deg(41, 29, 41.1, 29) == pytest.approx(0, abs=1e-6)
    assert bearing_deg(41, 29, 41, 29.1) == pytest.approx(90, abs=0.1)
    assert bearing_deg(41, 29, 40.9, 29) == pytest.approx(180, abs=1e-6)


def test_projection_roundtrip_and_accuracy():
    p = LocalProjection(41.05, 29.03)
    x, y = p.to_xy(41.15, 29.10)
    lat, lon = p.to_latlon(x, y)
    assert float(lat) == pytest.approx(41.15, abs=1e-12) and float(lon) == pytest.approx(29.10, abs=1e-12)
    # projected distance vs haversine within 0.1% over ~12 km
    assert math.hypot(float(x), float(y)) == pytest.approx(haversine_m(41.05, 29.03, 41.15, 29.10), rel=1e-3)


def test_units():
    assert kn_to_mps(1) == pytest.approx(0.514444, rel=1e-5)
    assert norm_deg(-10) == 350 and norm_deg(720) == 0
    assert angle_diff(10, 350) == 20 and angle_diff(350, 10) == -20 and angle_diff(180, 0) == 180


def test_velocity_en():
    ve, vn = velocity_en(10, 90)
    assert ve == pytest.approx(5.1444, rel=1e-4) and vn == pytest.approx(0, abs=1e-9)


def test_cpa_head_on():
    cpa, tcpa, div = cpa_tcpa_xy((0, 0), (0, 5), (0, 1000), (0, -5))
    assert cpa == pytest.approx(0) and tcpa == pytest.approx(100) and not div


def test_cpa_parallel_same_speed():
    cpa, tcpa, div = cpa_tcpa_xy((0, 0), (0, 5), (300, 400), (0, 5))
    assert cpa == pytest.approx(500) and tcpa == 0 and not div


def test_cpa_crossing_offset_and_diverging():
    # target crosses ahead from west: passes 200 m ahead when own reaches crossing
    cpa, tcpa, _ = cpa_tcpa_xy((0, 0), (0, 0), (-1000, 200), (10, 0))
    assert cpa == pytest.approx(200) and tcpa == pytest.approx(100)
    cpa, tcpa, div = cpa_tcpa_xy((0, 0), (0, 0), (1000, 200), (10, 0))
    assert div and tcpa < 0


def test_compute_cpa_latlon():
    own = VesselState(vessel_id="1", t=0, lat=41.0, lon=29.0, sog_kn=10, cog_deg=0)
    tgt = VesselState(vessel_id="2", t=0, lat=41.05, lon=29.0, sog_kn=10, cog_deg=180)
    r = compute_cpa(own, tgt)
    assert r.cpa_m == pytest.approx(0, abs=1)
    assert r.tcpa_s == pytest.approx(r.range_m / (2 * kn_to_mps(10)), rel=1e-6)
    assert r.bearing_deg == pytest.approx(0, abs=1e-6)
