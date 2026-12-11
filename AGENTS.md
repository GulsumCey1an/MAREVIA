# AGENTS.md — rules for any coding agent on MAREVIA

Competition: EGETHON 2026. Final vessel + scenarios Saturday 09:00, submission 18:30. Read PROJECT_STATUS.md first.

## Hard rules
- Never modify files in `data/official/**` or `data/uploads/**` (raw data + provenance). Derived output -> `data/derived/`.
- Never commit `data/`, credentials, parquet, zips. Repo must stay PRIVATE. Ask before any push/upload.
- Synthetic data lives only in `backend/fixtures/synthetic/` and must be labelled SYNTHETIC. Never mix with official.
- Do not assume undocumented official schemas: extend adapters (`data/adapters.py` ALIASES, `geo/nautical_map.py`
  LAYER_ALIASES, scenario adapter) and add a test with a minimal sample of the real shape.
- Missing map coverage / missing depth = `unknown`, never safe.
- Safety-critical math (CPA/TCPA, geodesy, map checks, dynamics) must be deterministic and unit-tested.
- No fabricated metrics, results or test passes. UI shows only computed values; unimplemented features say so.
- Internet access is allowed (decision of 2026-12-10). Offline operation is optional, but the demo must not depend on a single online service.
- No LLM APIs / paid services. No model training before official data.
- Official AIS (v1.0, nested daily JSON) is ingested only through `data/official_ais.py` (bounded, resumable, disk check).
  Never load whole daily files into an LLM context or print raw records; use compact aggregates.
- Historical AIS is never presented as live. Replay = advisory captain only; counterfactual = simulated own ship,
  non-reactive historical targets. Label both in UI, reports and docs.
- Never combine a synthetic map with official AIS (`build_replay_spec` refuses it).
- Every model parameter carries a source label: `measured_ais` | `ais_static` | `assumed`.
- AI vs baseline comparisons must use identical initial conditions and the same metric code; report results as they are.

- OSM basemap = display + land contact only. Depth/shoal stays UNKNOWN until an official chart arrives; never present OSM as a nautical chart.
- Reactive targets are an ASSUMPTION (sensitivity only, off by default); always label them so.
- Never assume the v1.1/final schema: `data/discovery.py` must report compatibility; ingest refuses `needs_adapter`.

## Conventions
- Units: knots, degrees true, metres, UTC; sim time = seconds since scenario epoch.
- Interfaces: `backend/marevia/core/models.py` <-> `frontend/src/api/types.ts` (keep in sync).
- P2 modules: `dynamics/tanker.py` (ship model), `navigation/{colreg,route,captain}.py` (explainable captain),
  `risk/scoring.py` (domain + risk), `simulation/{engine,traffic,replay,metrics,analysis}.py`, `geo/environment.py`
  (bathymetry/current/weather adapters, unknown by default), `analytics/{transits,official_reports}.py`, `api/p2_routes.py`.
- P3 modules: `geo/basemap.py` (+ `geo/assets/`), `analytics/anomalies.py`, `data/discovery.py`, `api/p3_routes.py`,
  `frontend/src/ui.ts` (shared Turkish labels/colours). Tools: `backend/tools/{audit_real,eval_counterfactual,e2e_ui,fetch_basemap}.py`.
- Captain tuning: change `CaptainConfig` defaults only with a re-run of the synthetic regression (tests) and the real
  counterfactual evaluation; record the numbers in P2_REPORT.md / TEST_RESULTS.md.
- Verify: `scripts\test.ps1` (pytest + tsc + vite build); UI changes also `backend/tools/e2e_ui.py` (needs running server + requirements-dev). Update TEST_RESULTS.md with real output only.
- Keep PROJECT_STATUS.md current (done / open issues / next steps) at the end of each session.
