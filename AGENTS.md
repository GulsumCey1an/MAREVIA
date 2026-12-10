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

## Conventions
- Units: knots, degrees true, metres, UTC; sim time = seconds since scenario epoch.
- Interfaces: `backend/marevia/core/models.py` <-> `frontend/src/api/types.ts` (keep in sync).
- Extension points: `simulation.engine.Dynamics` (P2 ship model), `simulation.engine.Controller` (P2 AI captain).
- Verify: `scripts\test.ps1` (pytest + tsc + vite build). Update TEST_RESULTS.md with real output only.
- Keep PROJECT_STATUS.md current (done / open issues / next steps) at the end of each session.
