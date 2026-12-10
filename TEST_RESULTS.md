# TEST_RESULTS (real output only)

## 2026-12-11 — P2
| Check | Result |
|---|---|
| `scripts\test.ps1` | **70 passed** (31 P1 + 39 P2) in 26 s, tsc + vite build OK, `ALL CHECKS PASSED` |
| Official ingest v1.0 | 53/53 files OK, 0 errors; 14,999,522 positions, 14,981,205 usable; 466 complete + 38 partial northbound tanker transits (reports r1.3) |
| E2E API smoke (`start.ps1` server, real data) | health 0.2.0-p2; official days 53; 2026-09-02: 15 tankers / 13 complete; historical replay load 0.1 s, advisory captain, `POST /api/sim/ai` → 409; counterfactual load + 600 s; timeline/audit/route/heatmap/params/info 200; what-if 200; quality 200; compare job done in 91 s (3 variants); report md 200 |
| E2E synthetic | load s02 + step 120 s: captain `alter_port_slow` with Rule 2(b) warning (starboard predicts synthetic shallow water); 404s for unknown dataset/job |
| Headless Chrome | dashboard with counterfactual session (2026-09-12 #2468, t=1150 s): map, notice banner, captain panel, risk timeline, vessel panel rendered |
| Synthetic regression (pytest) | s02, s03: unassisted ≥1 hull contact, AI 0 |
| Real counterfactual AI vs unassisted (12 transits, final config) | critical-risk time 9,063 → 11,471 s; collisions (excl. service craft) 8 → 13; AI better on 3, worse on 8, equal on 1; routes completed 12 → 11. **AI not better on real data** (non-reactive traffic). Details: P2_REPORT.md §4 |
| Before captain tuning (2 transits) | #15316 critical 236 → 602 s; #14673 contacts 0 → 2, route not completed |


## 2026-12-10 — P1 fix verification (npm ci)
| Check | Result |
|---|---|
| `setup.ps1` while Vite :5173 is running (reproduces the lock) | servers stopped automatically, `npm ci` OK, 24 `.bin` links, build OK |
| `scripts\test.ps1` | **31 passed**, tsc + vite build OK, `ALL CHECKS PASSED` |
| `start.ps1` (demo) | `/api/health` ok, `/` 200, sim load 200, step t=60 s, 2 CPA results |
| `start.ps1 -Mode dev` | `/api/health` through the Vite proxy (:5173) ok, `/` 200 |
| GitHub | `GulsumCey1an/MAREVIA` created, `visibility: private` (API 201) |

## 2026-12-10 — P1
| Check | Command | Result |
|---|---|---|
| Backend unit+API tests | `.venv\Scripts\python -m pytest` (backend/) | **31 passed** in 0.96 s |
| Frontend typecheck + build | `npm run build` | tsc OK, vite build OK (worker bundled locally) |
| Full script | `scripts\test.ps1` | `ALL CHECKS PASSED` |
| Setup script | `scripts\setup.ps1` | venv + pip (pinned) + npm ci + build OK |
| Demo startup | `scripts\start.ps1` | `/api/health` ok, `/` 200 (dist served) |
| Dev startup | uvicorn :8000 + vite :5173 | `/api/health` reachable through the proxy |
| API smoke | load → play(20×) → frame | t=45 s; CPA bulker 311 m / TCPA 382 s; ferry 1213 m / 154 s |
| Headless Chrome render | screenshot of dashboard with loaded scenario | map layers, vessels, vectors, CPA table and 3D view rendered; no console errors |
| Large-data benchmark (synthetic) | normalize 1,000,000-record JSON array (142 MB) | 5.9 s, peak RSS ~502 MB, 1,000,000 rows out |

Coverage of the tests: geodesy/units, analytic CPA cases, JSON streaming across chunk boundaries (array/NDJSON/object/gzip/invalid),
mapping proposals (NOAA-style, nested, GeoJSON), normalization defects (duplicate, lat=91, MMSI=123, missing time, SOG 102.3,
heading 511, epoch-ms, AIS 1/10000-minute coordinates), registry versions and provenance, path traversal in file access and zips,
map unknown/land/depth/TSS/bridge/obstacle, simulation determinism, finish, reset and log, no-map → unknown, API flows and error codes (404/409/415/422/400).

All test data is SYNTHETIC. No official data has been tested yet.
