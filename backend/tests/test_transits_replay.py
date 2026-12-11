"""Transit detection (gate evidence), historical traffic interpolation/staleness, replay specs (SYNTHETIC nested samples)."""
import numpy as np
import pandas as pd
import pytest

from marevia.analytics.official_reports import OfficialAnalytics
from marevia.analytics.transits import classify_track, detect_day
from marevia.data.official_ais import OfficialStore
from marevia.geo.nautical_map import NauticalMap
from marevia.simulation.engine import Session
from marevia.simulation.replay import build_replay_spec
from marevia.simulation.traffic import HistoricalTraffic
from official_synth import DATE, NORTH, SOUTH, T0, day, line_track, standard_day, vessel, write_dataset


@pytest.fixture
def store(tmp_path):
    st = OfficialStore(write_dataset(tmp_path / "raw", [standard_day()]), tmp_path / "derived")
    st.ingest(min_free_gb=0.0)
    return st


def test_detect_transits_complete_partial_and_southbound(store):
    tr = {t.track_id: t for t in detect_day(store, DATE)}
    assert tr[101].status == "complete_by_gates" and not tr[101].reasons
    assert 20 * 60 <= tr[101].duration_s <= 4 * 3600 and tr[101].northward_fraction == 1.0
    assert 102 not in tr  # southbound: no northbound gate crossing evidence
    assert 201 not in tr  # non-tanker excluded
    assert tr[103].status == "partial" and any("gap" in r for r in tr[103].reasons)


def test_gate_outside_lon_band_is_not_a_crossing():
    pos = line_track(T0, (41.0, 28.90), (41.21, 28.95), 9.0)  # west of both gate bands
    df = pd.DataFrame(pos)
    assert classify_track(df, DATE, 5, {}) is None


def test_cross_midnight_transit_linked(tmp_path):
    start = T0 + 86400 - 2400  # 40 min before midnight
    pos = line_track(start, SOUTH, NORTH, 9.0)
    d1 = day([vessel(301, 80, [p for p in pos if p["ts"] < T0 + 86400])])
    d2 = day([vessel(301, 80, [p for p in pos if p["ts"] >= T0 + 86400])], date="2026-09-03", t0=T0 + 86400)
    st = OfficialStore(write_dataset(tmp_path / "raw", [d1, d2]), tmp_path / "d")
    st.ingest(min_free_gb=0.0)
    t = detect_day(st, DATE)
    assert len(t) == 1 and t[0].spans_midnight and t[0].status == "complete_by_gates"
    assert detect_day(st, "2026-09-03") == []  # belongs to the south-gate day only


def _ht(rows, **kw):
    df = pd.DataFrame(rows, columns=["track_id", "ts", "lat", "lon", "sog", "cog", "heading", "rot"])
    return HistoricalTraffic(df, {1: {"length_m": 100.0, "type_class": "non_tanker"}}, epoch_unix=0.0, **kw)


def test_interpolation_circular_cog_and_staleness():
    rows = [(1, 0, 41.0, 29.0, 10.0, 350.0, 350.0, 0.0), (1, 60, 41.001, 29.0, 12.0, 10.0, 10.0, 0.0),
            (1, 1000, 41.01, 29.0, 10.0, 0.0, 0.0, 0.0)]  # 940 s gap after t=60
    h = _ht(rows)
    s = h.state_of("T1", 30)
    assert s.quality == "interpolated" and abs(s.lat - 41.0005) < 1e-9 and abs(s.sog_kn - 11.0) < 1e-9
    assert min(abs(s.cog_deg - 0.0), abs(s.cog_deg - 360.0)) < 1e-6  # 350 -> 10 passes through north
    assert h.state_of("T1", 60).quality == "measured"
    assert h.state_of("T1", 100).quality == "measured" and h.state_of("T1", 100).lat == 41.001  # in gap: hold, no extrapolation
    # P3: a MOVING vessel (10-12 kn) is held at most 120 s (its true position drifts away), then removed
    assert h.state_of("T1", 170).quality == "stale"
    assert h.state_of("T1", 200) is None and h.state_of("T1", 700) is None
    assert h.state_of("T1", -5) is None
    assert h.state_of("T1", 1100).quality == "stale" and h.state_of("T1", 1150) is None  # after last sample, moving
    # moored/slow vessel (< 1 kn) is held up to 600 s
    m = _ht([(2, 0, 41.0, 29.0, 0.1, 0.0, 0.0, 0.0), (2, 2000, 41.0, 29.0, 0.1, 0.0, 0.0, 0.0)])
    assert m.state_of("T2", 500).quality == "stale" and m.state_of("T2", 700) is None


def test_gap_interpolation_up_to_600s_is_stale_estimate():
    rows = [(1, 0, 41.0, 29.0, 10.0, 0.0, 0.0, 0.0), (1, 400, 41.02, 29.0, 10.0, 0.0, 0.0, 0.0)]  # 400 s gap
    h = _ht(rows)
    s = h.state_of("T1", 200)
    assert s.quality == "stale" and abs(s.lat - 41.01) < 1e-9  # straight-line estimate between real samples
    a = h.arrays_at(200)
    assert a.quality == ["stale"] and abs(a.lat[0] - 41.01) < 1e-9


def test_arrays_at_matches_state_of():
    rng = np.random.default_rng(0)
    rows = []
    for tid in (1, 2, 3):
        ts = np.sort(rng.choice(np.arange(0, 3000, 7), 60, replace=False))
        for k, t in enumerate(ts):
            rows.append((tid, int(t), 41 + 0.0001 * k, 29 + 0.001 * tid, 8.0 + k % 3, (340 + 7 * k) % 360, np.nan, 0.0))
    h = _ht(rows)
    for t in (0, 13.5, 500, 1777.7, 2990, 3100, 3700):
        arr = h.arrays_at(t)
        objs = {s.vessel_id: s for s in h.states_at(t)}
        assert set(arr.ids) == set(objs)
        for k, vid in enumerate(arr.ids):
            o = objs[vid]
            assert abs(arr.lat[k] - o.lat) < 1e-9 and abs(arr.lon[k] - o.lon) < 1e-9
            assert arr.quality[k] == o.quality
            if o.cog_deg is not None:
                assert abs(((arr.cog[k] - o.cog_deg + 180) % 360) - 180) < 1e-6
        assert "T2" not in h.arrays_at(t, exclude="T2").ids


def test_replay_spec_modes_and_labels(store, tmp_path):
    an = OfficialAnalytics(store)
    t = next(x for x in an.transits(DATE) if x["track_id"] == 101)
    hist = build_replay_spec(store, "ds", DATE, 101, "historical_replay", t)
    s = Session(hist, tmp_path / "logs")
    s.step(120)
    f = s.frame()
    assert f.mode == "historical_replay" and "canlı" in (f.notice or "").lower()
    assert f.captain is None or f.captain.advisory_only
    assert all(v.vessel_id != s.spec.own.vessel_id for v in s.targets())
    cf = build_replay_spec(store, "ds", DATE, 101, "counterfactual", t, ai_enabled=True)
    assert cf.mode == "counterfactual" and cf.duration_s > hist.duration_s and "KARŞI-OLGUSAL" in cf.notice
    sc = Session(cf, tmp_path / "logs2")
    sc.step(30)
    assert cf.own.simulated and cf.own.vessel_id == "T101"
    assert "T101" not in sc._tarr()[0].ids and all(v.vessel_id != "T101" for v in sc.targets())  # recorded own track is never a target
    with pytest.raises(ValueError):
        build_replay_spec(store, "ds", DATE, 101, "live", t)


def test_replay_refuses_synthetic_map(store, fixtures_dir):
    nmap = NauticalMap.from_files([fixtures_dir / "synthetic_map.geojson"], synthetic=True, name="syn")
    t = OfficialAnalytics(store).transits(DATE)[0]
    with pytest.raises(ValueError):
        build_replay_spec(store, "ds", DATE, 101, "counterfactual", t, nmap=nmap)


def test_counterfactual_without_map_is_unknown_not_safe(store, tmp_path):
    t = next(x for x in OfficialAnalytics(store).transits(DATE) if x["track_id"] == 101)
    s = Session(build_replay_spec(store, "ds", DATE, 101, "counterfactual", t, ai_enabled=True, use_basemap=False), tmp_path / "l")
    s.step(60)
    f = s.frame()
    own_cov = [r for r in f.risks if r.vessel_id == s.spec.own.vessel_id and r.kind.value == "coverage"]
    assert own_cov and own_cov[0].level.value == "unknown"
    assert f.captain is not None and any("harita" in u.lower() or "map" in u.lower() for u in f.captain.uncertainties)
    # with the OSM visual basemap: land is known, depth is NOT -> grounding stays UNKNOWN on water (never "safe")
    s2 = Session(build_replay_spec(store, "ds", DATE, 101, "counterfactual", t, ai_enabled=True), tmp_path / "l")
    s2.step(60)
    f2 = s2.frame()
    own = [r for r in f2.risks if r.vessel_id == s2.spec.own.vessel_id and r.kind.value in ("coverage", "grounding")]
    assert own and all(r.level.value in ("unknown", "critical") for r in own)
    assert f2.environment["depth"] == "unknown" and f2.environment["current"]["status"] == "unknown"
    assert any("harita" in u.lower() for u in f2.captain.uncertainties)
