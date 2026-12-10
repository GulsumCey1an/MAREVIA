"""Official nested AIS ingestion: validation, sentinels, flags, store resumability (SYNTHETIC samples of the real shape)."""
import json

import numpy as np
import pytest

from marevia.data import official_ais as oa
from marevia.data.schema import inspect_file
from official_synth import DATE, T0, day, standard_day, vessel, write_dataset


def _p(ts, lat=41.1, lon=29.05, sog=8.0, cog=10.0, hdg=10.0, rr=0, rot=0.0):
    return {"ts": ts, "lat": lat, "lon": lon, "sog": sog, "cog": cog, "heading": hdg, "rot_raw": rr, "rot_deg_min": rot}


def test_schema_detection_and_rejection():
    d = standard_day()
    assert oa.is_official_nested(d)
    assert not oa.is_official_nested({"date": DATE, "vessels": []})  # time_format missing
    assert not oa.is_official_nested({"date": DATE, "time_format": "x", "vessels": [{"mmsi": 1}]})
    with pytest.raises(ValueError):
        oa.parse_day({"rows": []}, "bad.json")
    bad_tf = dict(d, time_format="iso8601")
    with pytest.raises(ValueError, match="time_format"):
        oa.parse_day(bad_tf, "x.json")


def test_schema_role_detection_from_sample(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps(day([vessel(1, 80, [_p(T0 + 10)])])), encoding="utf-8")
    assert inspect_file(p).role_guess == "official_ais_nested"


def test_ship_type_class():
    assert [oa.ship_type_class(c) for c in (80, 84, 89)] == ["tanker"] * 3
    assert oa.ship_type_class(79) == "non_tanker" and oa.ship_type_class(90) == "non_tanker"
    assert oa.ship_type_class(None) == "unknown" and oa.ship_type_class(0) == "unknown" and oa.ship_type_class(15) == "unknown"
    assert oa.ship_type_class(-1) == "invalid" and oa.ship_type_class(100) == "invalid" and oa.ship_type_class("x") == "invalid"
    assert oa.ship_type_class(float("nan")) == "unknown"


def test_sentinels_invalid_values_and_missing_fields():
    pos = [
        _p(T0 + 0),
        _p(T0 + 10, lat=91.0, lon=181.0),  # position not available
        _p(T0 + 20, sog=102.3, cog=360.0, hdg=511, rr=-128, rot=None),  # all unavailable sentinels
        _p(T0 + 30, sog=-3.0, cog=400.0, hdg=370.0),  # invalid values
        _p(T0 + 40, rr=127, rot=708.0),  # saturated ROT
        {"ts": T0 + 50, "lat": 41.1, "lon": 29.05},  # missing fields
        {"lat": 41.1, "lon": 29.05},  # missing timestamp
        _p(T0 + 86400 + 5),  # outside the daily window
    ]
    r = oa.parse_day(day([vessel(7, 80, pos)]), "t.json")
    st, df = r.stats, r.positions.set_index("ts")
    qf = lambda ts: int(df.loc[ts, "q"])  # noqa: E731
    assert st["positions_total"] == 8 and st["positions_missing_ts"] == 1 and len(r.positions) == 7
    assert st["sentinels_as_unavailable"] == {"position_91_181": 1, "sog_102_3": 1, "cog_360": 1, "heading_511": 1,
                                              "rot_raw_minus128": 1}
    assert np.isnan(df.loc[T0 + 10, "lat"]) and qf(T0 + 10) & oa.Q_POS_INVALID
    assert np.isnan(df.loc[T0 + 20, "sog"]) and np.isnan(df.loc[T0 + 20, "cog"]) and np.isnan(df.loc[T0 + 20, "heading"])
    assert qf(T0 + 20) & (oa.Q_SOG_INVALID | oa.Q_COG_INVALID) == 0  # sentinel = unavailable, not invalid
    row = df.loc[T0 + 30]
    assert qf(T0 + 30) & oa.Q_SOG_INVALID and qf(T0 + 30) & oa.Q_COG_INVALID and qf(T0 + 30) & oa.Q_HDG_INVALID
    assert np.isnan(row["sog"]) and np.isnan(row["cog"])
    assert qf(T0 + 40) & oa.Q_ROT_SATURATED and np.isnan(df.loc[T0 + 40, "rot"]) and df.loc[T0 + 40, "rot_raw"] == 127
    assert st["missing_fields"]["sog"] == 2 and st["missing_fields"]["ts"] == 1
    assert qf(T0 + 86405) & oa.Q_TS_OUTSIDE_WINDOW
    # unusable = outside window, invalid position; sentinel-only rows stay usable
    assert st["positions_usable"] == 5


def test_duplicates_conflicts_jumps_gaps():
    pos = [_p(T0 + 0), _p(T0 + 0),  # exact duplicate
           _p(T0 + 10, lat=41.1005), _p(T0 + 10, lat=41.1010),  # conflict (same ts, different position)
           _p(T0 + 20, lat=41.1010), _p(T0 + 30, lat=41.30),  # 22 km in 10 s -> jump
           _p(T0 + 40, lat=41.1015),  # back on track (compared to last accepted point)
           _p(T0 + 1000, lat=41.1100)]  # gap > 600 s
    r = oa.parse_day(day([vessel(9, 80, pos)]), "t.json")
    q = r.positions["q"].to_numpy()
    assert ((q & oa.Q_DUPLICATE) != 0).sum() == 1 and ((q & oa.Q_CONFLICT) != 0).sum() == 1
    jumped = r.positions[(q & oa.Q_JUMP) != 0]
    assert list(jumped["ts"]) == [T0 + 30]
    assert ((q & oa.Q_GAP_BEFORE) != 0).sum() == 1
    assert r.stats["positions_usable"] == len(pos) - 3


def test_vessel_table_dims_and_classes():
    vs = [vessel(1, 80, [_p(T0)]), vessel(2, 70, [_p(T0)]), vessel(3, None, [_p(T0)], length=0, beam=0, draft=0),
          {"ship_type": 80, "positions": []}]  # malformed: no track_id
    vs[1]["a"], vs[1]["b"] = 50, 20  # inconsistent with length 180
    r = oa.parse_day(day(vs), "t.json")
    v = r.vessels.set_index("track_id")
    assert v.loc[1, "type_class"] == "tanker" and v.loc[2, "type_class"] == "non_tanker" and v.loc[3, "type_class"] == "unknown"
    assert np.isnan(v.loc[3, "length_m"]) and bool(v.loc[2, "dims_inconsistent"])
    assert r.stats["vessels_malformed"] == 1 and r.stats["tankers"] == 1


def test_store_ingest_resumable_errors_and_queries(tmp_path):
    raw = write_dataset(tmp_path / "raw", [standard_day()])
    (raw / "broken.json").write_text("{not json", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in raw.iterdir()}
    st = oa.OfficialStore(raw, tmp_path / "derived")
    assert len(st.pending()) == 2
    r = st.ingest(min_free_gb=0.0)
    assert r["processed"] == 2
    m = st.manifest()["files"]
    assert m["broken.json"]["status"] == "error" and m[f"ais_{DATE}.json"]["status"] == "ok"
    assert len(m[f"ais_{DATE}.json"]["sha256"]) == 64
    assert {p.name: p.read_bytes() for p in raw.iterdir()} == before  # raw files untouched
    assert [p.name for p in st.pending()] == ["broken.json"]  # ok file not reprocessed (resumable)
    assert st.days() == [DATE]
    q = st.positions(DATE, t0=T0 + 3600, t1=T0 + 3700, track_ids=[101])
    assert set(q["track_id"]) == {101} and q["ts"].between(T0 + 3600, T0 + 3700).all()
    assert st.positions(DATE, bbox=(28.0, 40.0, 28.5, 40.5)).empty
    with pytest.raises(KeyError):
        st.positions("2030-01-01")


def test_ingest_stops_on_low_disk(tmp_path):
    st = oa.OfficialStore(write_dataset(tmp_path / "raw", [standard_day()]), tmp_path / "d")
    with pytest.raises(RuntimeError, match="free disk"):
        st.ingest(min_free_gb=1e9)
