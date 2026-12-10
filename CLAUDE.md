# CLAUDE.md

Follow @AGENTS.md (all rules apply). Session continuity: read PROJECT_STATUS.md, then TEST_RESULTS.md.

- Reports to the user: concise Turkish. Minimize tokens: targeted reads, no full code dumps.
- Work phase-by-phase (P1→P4); stop for user approval between phases.
- `scripts\setup.ps1` stops dev servers on ports 5173/8000 itself before `npm ci`. If you run `npm ci` by hand, stop them first.
- Run backend from `backend/` (`python -m uvicorn marevia.api.app:app`) or via `scripts\start.ps1`.
- Remote: private repository github.com/GulsumCey1an/MAREVIA (branch main). Never change its visibility.
- Python: `.venv` (3.11, --system-site-packages). Global default `python` is also 3.11.6.
