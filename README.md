# MAREVIA — Bosphorus Autonomous Tanker Captain (EGETHON 2026)

Simulation and decision-support platform for a tanker transiting the Istanbul Bosphorus from south to north.
**Competition prototype. It is not a certified navigation system.**

Turkish user guide (commands, panels, jury demo, troubleshooting): **[USER_GUIDE_TR.md](USER_GUIDE_TR.md)**. Phase 2 report: **[P2_REPORT.md](P2_REPORT.md)**.

## Quick start (Windows, offline after setup)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # once: .venv + npm ci + frontend build
powershell -ExecutionPolicy Bypass -File scripts\start.ps1   # demo: http://127.0.0.1:8000 (single process)
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Mode dev   # dev: API :8000 + Vite :5173
powershell -ExecutionPolicy Bypass -File scripts\test.ps1    # pytest + typecheck + build
```

`setup.ps1` stops MAREVIA's own dev servers (node/python on ports 5173/8000) before `npm ci`, so Windows file locks do not break the install. If `npm ci` still fails, it removes `node_modules` and retries once.

## Data

| Location | Content | Git |
|---|---|---|
| `data/official/<version>/` | Official competition files (v1.0, v1.1, final). Copy them in by hand; the system never modifies them | ignored |
| `data/derived/official.<version>/ais_v1/` | Validated official AIS: per-day parquet (positions with quality flags, vessels), stats, manifest (sha256), cached reports | ignored |
| `data/derived/reports/` | Saved AI-vs-baseline comparison results | ignored |
| `data/uploads/<sha12>/` | Files uploaded from the dashboard, with a `_provenance.json` sidecar | ignored |
| `data/derived/<dataset_id>/` | Manifest (sha256), normalized parquet files, validation reports. Can be regenerated | ignored |
| `data/logs/` | One JSONL log per simulation session (seed, config version, events) | ignored |
| `backend/fixtures/synthetic/` | **SYNTHETIC** test and demo data. Not real geography. MMSIs use MID 999 | committed |

To add a new data version, create a new folder. Nothing existing is rewritten. Dataset origin (`official` / `upload` / `synthetic`) is set by the folder the data sits in, and the UI labels each origin.

## Official AIS (P2)

Daily nested JSON (`date`, `time_format`, `window_*_utc`, `vessels[]` → `track_id`, `ship_type`, dimensions, `positions[]`
with `ts`, `lat`, `lon`, `sog`, `cog`, `heading`, `rot_raw`, `rot_deg_min`). No MMSI or names: tracks are pseudonymous.

- Ingest: dashboard **Gerçek AIS → İçe aktar ve doğrula**, or `cd backend; ..\.venv\Scripts\python -m marevia.data.official_ais v1.0`.
  One file at a time, resumable (signature + ingest version), stops below 2 GB free disk; raw files are never modified.
- Validation: AIS sentinels (91/181, 102.3, 360, 511, −128) → unavailable; out-of-range → invalid; duplicates, same-time
  conflicts, physically implausible jumps, gaps, out-of-window timestamps flagged per record (bitmask). Tankers = AIS type 80–89.
- Transits: northbound gate evidence (south 41.015°N, north 41.200°N), gap ≤10 min, plausible duration/progress →
  `complete_by_gates`, otherwise `partial` with reasons. Cross-midnight passages are linked by continuity evidence.
- Modes: **historical replay** (recorded tracks, advisory captain, never presented as live) and **counterfactual**
  (own tanker simulated from the recorded initial state; other vessels replayed, non-reactive).

## Architecture

```
backend/marevia/
  core/        canonical models (VesselState, Scenario, CpaResult, RiskEvent, VizFrame), units, geodesy
  data/        streaming JSON reader, schema inspection, AIS adapters, normalization, registry/provenance
  geo/         NauticalMap: land/depth/TSS/bridge/obstacle/coverage; anything outside coverage = UNKNOWN
  data/official_ais.py   official nested AIS ingestion, validation, quality flags, parquet store
  analytics/   AIS summaries, transit detection, quality report, measured tanker profile, empirical ship domain
  risk/        exact CPA/TCPA, safety domain, risk score, CTRV target prediction
  dynamics/    reduced-order tanker model (bounded ROT/accel/decel, Nomoto lag; parameters source-labelled)
  navigation/  COLREG encounter classification, route geometry, explainable deterministic captain
  simulation/  deterministic session (synthetic / historical replay / counterfactual), historical traffic,
               metrics, heatmap, what-if, AI-vs-baseline comparison, reports, JSONL log + audit trail
  geo/environment.py  bathymetry / current / weather adapters (unknown when absent)
  api/app.py + api/p2_routes.py   FastAPI; serves frontend/dist at / when it exists
frontend/src/  React + TS + MapLibre (offline style) + Three.js
```

Details and decisions: [PROJECT_STATUS.md](PROJECT_STATUS.md). Test results: [TEST_RESULTS.md](TEST_RESULTS.md).

## Main API endpoints

`GET /api/health` · `GET /api/datasets` · `POST /api/datasets/upload` · `GET /api/datasets/{id}/schema?file=` ·
`POST /api/datasets/{id}/normalize?file=` (body: `{mapping?, hints?}`) · `GET /api/datasets/{id}/report|tracks|summary?file=` ·
`GET /api/maps` · `GET /api/maps/{id}/layers` · `GET /api/maps/{id}/point?lat=&lon=` · `GET /api/scenarios` ·
`POST /api/sim/load|play|pause|step|reset` · `GET /api/sim/frame`

P2: `GET /api/official` · `POST /api/official/{ds}/ingest` (job) · `GET /api/official/{ds}/quality|profile|days` ·
`GET /api/official/{ds}/days/{date}/tankers` · `GET /api/official/{ds}/days/{date}/track/{track_id}` · `POST /api/replay/load` ·
`GET /api/sim/info|timeline|audit|route|heatmap|params` · `POST /api/sim/ai` · `POST /api/sim/whatif` · `POST /api/sim/compare` (job) ·
`GET /api/jobs/{id}` · `GET /api/sim/report?format=json|md`
