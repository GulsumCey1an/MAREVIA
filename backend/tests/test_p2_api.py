"""P2 end-to-end API flow on a SYNTHETIC dataset in the official nested shape + synthetic AI-vs-baseline regression."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from marevia.api.app import create_app
from marevia.core.models import Scenario
from marevia.geo.nautical_map import NauticalMap
from marevia.simulation.analysis import compare
from marevia.simulation.engine import synthetic_spec
from official_synth import DATE, standard_day, write_dataset


def _wait(client, job, timeout=300):
    t0 = time.time()
    while job["status"] == "running":
        assert time.time() - t0 < timeout, job
        time.sleep(0.2)
        job = client.get(f"/api/jobs/{job['id']}").json()
    assert job["status"] == "done", job.get("error")
    return job


@pytest.fixture
def client(settings):
    write_dataset(settings.official_dir / "v1.0", [standard_day()])
    return TestClient(create_app(settings))


def test_official_flow(client, settings):
    off = client.get("/api/official").json()
    ds = off[0]["dataset_id"]
    assert off[0]["pending_files"] == 1 and off[0]["ingested_days"] == 0
    assert client.get(f"/api/official/{ds}/days").status_code == 409  # actionable: not ingested yet
    assert client.post(f"/api/datasets/{ds}/normalize", params={"file": f"ais_{DATE}.json"}, json={}).status_code == 422
    _wait(client, client.post(f"/api/official/{ds}/ingest").json())
    days = client.get(f"/api/official/{ds}/days").json()
    assert [d["date"] for d in days] == [DATE] and days[0]["transits_complete"] == 1
    q = client.get(f"/api/official/{ds}/quality").json()
    assert q["positions_total"] > 0
    tk = client.get(f"/api/official/{ds}/days/{DATE}/tankers").json()
    rows = tk["tankers"]
    t101 = next(r for r in rows if r["track_id"] == 101)
    assert t101["transit"]["status"] == "complete_by_gates"
    tr = client.get(f"/api/official/{ds}/days/{DATE}/track/101", params={"max_points": 50}).json()
    assert tr  # bounded track geometry

    r = client.post("/api/replay/load", json={"dataset_id": ds, "date": DATE, "track_id": 101, "mode": "historical_replay"})
    assert r.status_code == 200, r.text
    fr = r.json()["frame"]
    assert fr["mode"] == "historical_replay" and "canlı" in fr["notice"].lower()
    assert client.post("/api/sim/ai", json={"enabled": True}).status_code == 409
    assert client.get("/api/health").json()["session_mode"] == "historical_replay"

    r = client.post("/api/replay/load", json={"dataset_id": ds, "date": DATE, "track_id": 101, "mode": "counterfactual", "ai_enabled": True})
    assert r.status_code == 200
    assert client.post("/api/sim/ai", json={"enabled": False}).status_code == 200
    for path in ("/api/sim/info", "/api/sim/timeline", "/api/sim/audit", "/api/sim/route", "/api/sim/heatmap", "/api/sim/params"):
        assert client.get(path).status_code == 200, path
    w = client.post("/api/sim/whatif", json={"offset_deg": 10, "speed_kn": 8}).json()
    assert w
    job = _wait(client, client.post("/api/sim/compare").json())
    res = job["result"]
    assert len(res["variants"] if "variants" in res else res["summary"]) == 3
    assert (settings.derived_dir / "reports" / res["saved_as"]).exists()
    md = client.get("/api/sim/report", params={"format": "md"})
    assert md.status_code == 200 and "MAREVIA" in md.text
    js = json.loads(client.get("/api/sim/report").text)
    assert js
    assert client.post("/api/replay/load", json={"dataset_id": ds, "date": "2030-01-01", "track_id": 101}).status_code in (404, 422)
    assert client.post("/api/replay/load", json={"dataset_id": ds, "date": DATE, "track_id": 101, "mode": "live"}).status_code == 422


def test_synthetic_ai_vs_baseline_regression(fixtures_dir, settings):
    """Synthetic scenarios s02 (head-on on collision course) and s03 (multi-threat): with identical initial conditions,
    the unassisted baseline has collision events and the AI captain has none. Regression guard, synthetic only."""
    nmap = NauticalMap.from_files([fixtures_dir / "synthetic_map.geojson"], synthetic=True, name="syn")
    for n in ("02", "03"):
        sc = Scenario.model_validate(json.loads((fixtures_dir / f"synthetic_scenario_{n}.json").read_text()))
        r = compare([("base", lambda: synthetic_spec(sc, nmap, False)), ("ai", lambda: synthetic_spec(sc, nmap, True))],
                    settings.logs_dir)
        summ = {v["label"]: v["metrics"] for v in r["variants"]} if "variants" in r else r["summary"]
        assert summ["base"]["collision_events"] >= 1, n
        assert summ["ai"]["collision_events"] == 0, n
        assert summ["ai"]["min_distance_m"] > summ["base"]["min_distance_m"], n
