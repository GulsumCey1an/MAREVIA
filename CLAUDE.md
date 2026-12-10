# CLAUDE.md

Follow @AGENTS.md (all rules apply). Session continuity: read PROJECT_STATUS.md, then TEST_RESULTS.md.

- Reports to the user: concise Turkish. Minimize tokens: targeted reads, no full code dumps.
- Work phase-by-phase (P1→P4); stop for user approval between phases.
- Before `scripts\setup.ps1` / `npm ci`, stop running Vite/uvicorn (Windows file locks break npm ci).
- Run backend from `backend/` (`python -m uvicorn marevia.api.app:app`) or via `scripts\start.ps1`.
- Python: `.venv` (3.11, --system-site-packages). Global default `python` is also 3.11.6.
