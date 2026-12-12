# CLAUDE.md

Follow @AGENTS.md (all rules apply). Session continuity: read PROJECT_STATUS.md, then TEST_RESULTS.md.

- Reports to the user: concise Turkish. Minimize tokens: targeted reads, no full code dumps.
- Work phase-by-phase (P1→P4); stop for user approval between phases.
- `scripts\setup.ps1` stops dev servers on ports 5173/8000 itself before `npm ci`. If you run `npm ci` by hand, stop them first.
- Run backend from `backend/` (`python -m uvicorn marevia.api.app:app`) or via `scripts\start.ps1`.
- Remote: private repository github.com/GulsumCey1an/MAREVIA (branch main). Never change its visibility.
- Python: `.venv` (3.11, --system-site-packages). Global default `python` is also 3.11.6.
- Official data: `data/official/v1.0/` (53 daily files, ~1.9 GB). Derived parquet + reports in `data/derived/official.v1.0/ais_v1/`
  (`REPORT_VERSION` in `analytics/official_reports.py` invalidates cached reports). Full real-data comparisons take ~2–3 min per transit.
- User-facing guide: USER_GUIDE_TR.md; jury: JURY_DEMO_TR.md, TECHNICAL_DEFENSE_TR.md. Phase reports: P2_REPORT.md, P3_REPORT.md.
  Traceability: REQUIREMENTS_MATRIX.md; limits: LIMITATIONS.md.
- Real AI-vs-baseline eval: `backend/tools/eval_counterfactual.py` (12 transits ≈ 15 min with 4 workers). E2E UI: `backend/tools/e2e_ui.py`.
- Official scenarios: `backend/marevia/official/` + `python -m marevia.official.cli`. Results: DENEY_SONUCLARI.md, MODEL_CARD.md;
  traceability RESMI_GEREKSINIM_KONTROLU.md (rules document NOT supplied). `cli test` ≈ 17 min, `cli open` ≈ 3 min.
- 2026-12-12 evening: the official rules TEXT was supplied (supersedes "rules document NOT supplied"; PDF not on disk).
  - Implementation: `official/rules.py`. Shield v4 enforces the 50 m collision rule.
  - Launcher: `scripts/marevia_launcher.py` + root `MAREVIA_*.bat`.
  - Submission: `backend/tools/teslim.py`. Video: `tools/video_kayit.py`. Slides: `tools/sunum_olustur.js`. Local K1–K3: `tools/kriterler.py`.
  - Final summary: SON_CIKTI_TR.md. Deadline per rules text: 17:30.
