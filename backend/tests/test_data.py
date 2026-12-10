import gzip
import json
import shutil
import zipfile

import pytest

from marevia.data import json_stream
from marevia.data.adapters import propose_mapping
from marevia.data.json_stream import detect_layout, iter_records
from marevia.data.normalize import load_normalized, normalize_ais_file
from marevia.data.registry import Registry, safe_extract_zip, sha256_file
from marevia.data.schema import inspect_file

RECS = [{"mmsi": 271000000 + i, "lat": 41.0 + i / 1000, "lon": 29.0, "s": "a,]}" * (i % 3)} for i in range(500)]


def test_array_streaming_small_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(json_stream, "_CHUNK", 37)  # force records to span chunk boundaries
    p = tmp_path / "a.json"
    p.write_text(json.dumps(RECS, indent=1))
    assert detect_layout(p)[0] == "array"
    assert list(iter_records(p)) == RECS
    assert len(list(iter_records(p, limit=7))) == 7


def test_ndjson_object_list_gz_and_invalid(tmp_path):
    nd = tmp_path / "a.ndjson"
    nd.write_text("\n".join(json.dumps(r) for r in RECS))
    assert detect_layout(nd)[0] == "ndjson" and list(iter_records(nd)) == RECS
    ob = tmp_path / "o.json"
    ob.write_text(json.dumps({"meta": {"v": 1}, "data": RECS}))
    assert detect_layout(ob) == ("object_list", "data") and list(iter_records(ob)) == RECS
    gz = tmp_path / "a.json.gz"
    with gzip.open(gz, "wt") as f:
        json.dump(RECS, f)
    assert list(iter_records(gz)) == RECS
    bad = tmp_path / "bad.json"
    bad.write_text("hello")
    with pytest.raises(ValueError):
        list(iter_records(bad))


def test_mapping_proposals():
    m, c = propose_mapping(["MMSI", "BaseDateTime", "LAT", "LON", "SOG", "COG", "Heading", "Draft", "Width"])
    assert m == {"mmsi": "MMSI", "timestamp": "BaseDateTime", "lat": "LAT", "lon": "LON", "sog": "SOG", "cog": "COG",
                 "heading": "Heading", "beam": "Width", "draught": "Draft"}
    m, _ = propose_mapping(["mmsi", "msgtime", "position.latitude", "position.longitude", "speedOverGround"])
    assert m["lat"] == "position.latitude" and m["lon"] == "position.longitude" and m["sog"] == "speedOverGround"
    m, _ = propose_mapping(["properties.mmsi", "geometry.coordinates.0", "geometry.coordinates.1"])
    assert m["lon"] == "geometry.coordinates.0" and m["lat"] == "geometry.coordinates.1"


def test_schema_inspection_fixture(fixtures_dir):
    r = inspect_file(fixtures_dir / "synthetic_ais_array.json")
    assert r.layout == "array" and r.role_guess == "ais" and r.sampled == 275
    assert {"mmsi", "timestamp", "lat", "lon"} <= set(r.proposed_mapping)
    assert inspect_file(fixtures_dir / "synthetic_map.geojson").role_guess == "nautical_map"


def test_normalize_array_fixture_validation(settings, fixtures_dir):
    src = fixtures_dir / "synthetic_ais_array.json"
    before = sha256_file(src)
    rep = normalize_ais_file(src, "synthetic.fixtures", before, settings.derived_dir / "t", settings)
    assert rep.rows_in == 275
    assert rep.dropped == {"bad_or_missing_position": 1, "bad_or_missing_timestamp": 1}
    assert rep.duplicates_removed == 1
    assert rep.rows_out == 272
    assert rep.invalid_mmsi == 1
    assert rep.sentinel_nulls["heading"] == 1 and rep.sentinel_nulls["sog"] == 1 and rep.sentinel_nulls["lat"] == 1
    assert rep.unique_mmsi == 4  # 3 vessels + invalid '123' (flagged, kept)
    assert sha256_file(src) == before  # raw untouched
    df = load_normalized(settings.derived_dir / "t", src.stem)
    assert len(df) == 272 and str(df["ts"].dt.tz) == "UTC"
    assert df["draught_m"].notna().all()


def test_normalize_ndjson_epoch_ms(settings, fixtures_dir):
    src = fixtures_dir / "synthetic_ais_stream.ndjson"
    rep = normalize_ais_file(src, "x", "0", settings.derived_dir / "t", settings)
    assert rep.rows_out == 270 and "time:epoch_ms" in rep.transforms
    assert rep.time_start.isoformat().startswith("2026-01-01T06:00:00")
    assert rep.field_null_ratio["heading_deg"] == 1.0  # all 511 -> null


def test_normalize_ais_raw_position_units(settings, tmp_path):
    p = tmp_path / "raw.json"
    p.write_text(json.dumps([{"mmsi": 271000001, "ts": 1767247200, "lat": 41.0 * 600000, "lon": 29.0 * 600000}]))
    rep = normalize_ais_file(p, "x", "0", settings.derived_dir / "t", settings)
    assert "position:ais_1e4min->deg" in rep.transforms and rep.bbox == pytest.approx([29.0, 41.0, 29.0, 41.0])


def test_normalize_requires_core_fields(settings, tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps([{"foo": 1}]))
    with pytest.raises(ValueError):
        normalize_ais_file(p, "x", "0", settings.derived_dir / "t", settings)


def test_registry_versions_and_provenance(settings, fixtures_dir):
    v10 = settings.official_dir / "v1.0"
    v10.mkdir()
    shutil.copy(fixtures_dir / "synthetic_ais_array.json", v10 / "ais.json")
    reg = Registry(settings)
    ids = [d.dataset_id for d in reg.list()]
    assert ids == ["official.v1.0", "synthetic.fixtures"]
    (settings.official_dir / "v1.1").mkdir()
    shutil.copy(fixtures_dir / "synthetic_ais_stream.ndjson", settings.official_dir / "v1.1" / "ais.ndjson")
    ds = {d.dataset_id: d for d in reg.list()}
    assert set(ds) == {"official.v1.0", "official.v1.1", "synthetic.fixtures"}
    assert ds["official.v1.0"].origin == "official" and ds["synthetic.fixtures"].origin == "synthetic"
    assert ds["synthetic.fixtures"].provenance.note.startswith("SYNTHETIC")
    assert ds["official.v1.0"].files[0].sha256 == sha256_file(v10 / "ais.json")
    with pytest.raises(KeyError):
        reg.file_path("official.v1.0", "../v1.1/ais.ndjson")


def test_zip_traversal_rejected(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../escape.json", "{}")
    with pytest.raises(ValueError):
        safe_extract_zip(z, tmp_path / "out")
    assert not (tmp_path / "escape.json").exists()
