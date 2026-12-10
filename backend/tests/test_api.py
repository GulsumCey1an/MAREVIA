import io
import json

import pytest
from fastapi.testclient import TestClient

from marevia.api.app import create_app

SID = "synthetic.fixtures/syn_p1_head_on_crossing"


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def test_health(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and all(r["dirs"].values())


def test_dataset_flow(client):
    ds = client.get("/api/datasets").json()
    assert [d["dataset_id"] for d in ds] == ["synthetic.fixtures"]
    q = {"file": "synthetic_ais_array.json"}
    sch = client.get("/api/datasets/synthetic.fixtures/schema", params=q).json()
    assert sch["role_guess"] == "ais"
    assert client.get("/api/datasets/synthetic.fixtures/report", params=q).status_code == 404
    rep = client.post("/api/datasets/synthetic.fixtures/normalize", params=q, json={}).json()
    assert rep["rows_out"] == 272
    assert client.get("/api/datasets/synthetic.fixtures/report", params=q).json()["rows_out"] == 272
    tr = client.get("/api/datasets/synthetic.fixtures/tracks", params=q).json()
    assert len(tr["features"]) == 3
    assert client.get("/api/datasets/synthetic.fixtures/summary", params=q).json()["rows"] == 272
    assert client.get("/api/datasets/nope/schema", params=q).status_code == 404
    assert client.get("/api/datasets/synthetic.fixtures/schema", params={"file": "../x.json"}).status_code == 404


def test_bad_mapping_rejected(client):
    r = client.post("/api/datasets/synthetic.fixtures/normalize", params={"file": "synthetic_ais_array.json"},
                    json={"mapping": {"mmsi": "MMSI"}})
    assert r.status_code == 422


def test_upload(client):
    body = json.dumps([{"mmsi": 271000001, "time": "2026-01-01T00:00:00Z", "lat": 41, "lon": 29}]).encode()
    r = client.post("/api/datasets/upload", files={"file": ("ais.json", io.BytesIO(body), "application/json")})
    assert r.status_code == 200 and r.json()["origin"] == "upload"
    assert client.post("/api/datasets/upload", files={"file": ("x.exe", io.BytesIO(b"x"))}).status_code == 415
    assert client.post("/api/datasets/upload", files={"file": ("e.json", io.BytesIO(b""))}).status_code == 400
    ids = [d["dataset_id"] for d in client.get("/api/datasets").json()]
    assert any(i.startswith("upload.") for i in ids)


def test_maps(client):
    m = client.get("/api/maps").json()
    assert m[0]["dataset_id"] == "synthetic.fixtures"
    lay = client.get("/api/maps/synthetic.fixtures/layers").json()
    assert lay["synthetic"] is True and {"land", "depth", "tss_lane", "bridge", "coverage"} <= set(lay["layers"])
    assert client.get("/api/maps/synthetic.fixtures/point", params={"lat": 10, "lon": 10}).json()["coverage"] == "unknown"


def test_sim_flow(client):
    assert client.post("/api/sim/play", json={}).status_code == 409
    sc = client.get("/api/scenarios").json()
    assert sc[0]["scenario_id"] == SID and sc[0]["status"] == "ok"
    r = client.post("/api/sim/load", json={"scenario_id": SID}).json()
    assert r["map_dataset_id"] == "synthetic.fixtures" and r["frame"]["t"] == 0
    f = client.post("/api/sim/step", json={"n": 60}).json()
    assert f["t"] == 60 and len(f["cpa"]) == 2 and f["origin"] == "synthetic"
    assert client.post("/api/sim/play", json={"speed_factor": 10}).json()["status"] == "running"
    assert client.post("/api/sim/step", json={"n": 1}).status_code == 409
    assert client.post("/api/sim/pause").json()["status"] == "paused"
    assert client.post("/api/sim/reset").json()["t"] == 0
    assert client.post("/api/sim/load", json={"scenario_id": "x/y"}).status_code == 404
