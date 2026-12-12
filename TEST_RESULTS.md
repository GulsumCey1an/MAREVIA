# TEST_RESULTS (real output only)

## 2026-12-12 (final day, afternoon) — final release
| Check | Result |
|---|---|
| pytest (backend) | **136 passed** (new: hull-gap lower-bound geometry test) |
| tsc + vite build | OK |
| UI E2E (`tools/e2e_ui.py`) | **69/69 passed** (new: domain legend, Turkish action label, 3 bridge names + VERCLR, place names with OSM attribution) |
| Final submission `data/derived/teslim/` (et_delta + shield v4) | kontrol.py 7/7 "puanlanır"; min sep 85–122 m; 14/14 CSV byte-identical to checkpoint 1; determinism 7/7; 45–53 s/final |
| CPA verifier on final | coverage/accuracy 1.0 ×7; max ΔCPA 1.96e-6 nm, ΔTCPA 0.133 s |
| Hull diagnostics (`tools/govde_tani.py`, unofficial, centre-reference assumption) | final output: hull-rectangle overlap 7 steps (final_01 1, final_10 1, final_11 5) |
| Shield v5 (hull 25 m) val/test | val off<50m 7/5 (= v4), hull-contact 248→123; **test 7/6 vs v4 3/3**; final_07 18 m in kontrol.py → REJECTED |
| Shield v5.1 (hull secondary) val/test | val 6/6; **test 9/8** → REJECTED |

## 2026-12-12 (final day) — final package, 7 finals, jury evidence
| Check | Result |
|---|---|
| pytest (backend) | **135 passed** (incl. `tests/test_final.py`, 7 tests) |
| tsc + vite build | OK |
| UI E2E (`tools/e2e_ui.py`) | **65/65 passed** (after fixing default dataset selection in RealDataPanel; scenario-switch test updated to the locked-list + cancel flow) |
| Original `kontrol.py` on 7 finals (et_delta + shield v4) | 7/7 "1-3. maddeler: puanlanır"; 0 collision, 0 grounding, 0 physics; min separation 85–122 m |
| Independent CPA verifier (rules §8.4) | coverage 1.0 / accuracy 1.0 on all 7; max ΔCPA ≈ 1e-6 nm, max ΔTCPA 0.13 s |
| Determinism (2 runs) | identical on 7/7 |
| Example captain (`ornek/calistir.py`) on finals | <50 m on 4/7 (final_06 31 m, final_10 25 m, final_11 30 m, final_12 7 m) |
| Shielded val (59) delta vs hybrid | collisions 7/5 vs 7/5; time err 215 vs 151 s; speed 0.85 vs 0.63 kn; route 96.9 vs 100.5 m |
| Shielded test (56) delta vs hybrid | collisions 3/3 vs 16/4; p05 sep 54.3 vs 40.9 m → hybrid NOT selected |
| Performance (final_01) | 15.9 ms/decision, 312 ms/step, 49 s/final, 464 MB peak, CPU only |
| Deck validate.py | PASSED (8 slides) |

## 2026-12-12 (evening) — Final release & critical recovery
| Check | Result |
|---|---|
| `scripts\test.ps1` | **128 passed**; tsc OK; launcher `derle` (vite build) OK; `ALL CHECKS PASSED` |
| UI E2E (`tools/e2e_ui.py`, real Chrome, external hosts blocked) | **56/56 passed**. Covered: official state machine, every player control, scenario switch during calculation (no stale result after 45 s), tab switch, refresh, 2D/3D same step, CPA/TCPA time-series click-to-seek, risk-event jump, competition centre (20 rows, no 100/100, SHA-256), 1366×768 without overflow, official mode without OSM attribution, 0 external requests |
| Launcher (`scripts/marevia_launcher.py`, run earlier the same day) | reuse of a healthy instance; stop; port 8000 held by a foreign app → 8001; restart; second concurrent launcher refused; `.bat` rc = 0 |
| Test split (`cli test --tag final`, 56 passages, 638 s) | AI + shield: 56/56 completed, 0 grounding, 0 physical violations, **3** passages with official collision (< 50 m), 53/56 valid for criteria 1–3, route/time/speed error 90.4 m / 220 s / 0.97 kn, override rate 2.4 %, 60 no-admissible steps. AI raw: 8 collision passages, 48 valid, 83.6 m / 222 s / 0.95 kn. Official baseline: 29 collision passages, 27 valid, 85.1 m / 375 s / 1.33 kn |
| Open scenarios (`tools/kriterler.py`) | AI + shield: 0 collision / 0 grounding / 0 physical violations on acik_01/02/03; min official separation 73 / 171 / 76 m. Local K1–K3 estimates: 0.34/0.00/1.11, 1.36/3.13/0.81, 0.00/0.00/0.00. AI raw collides on acik_01 and acik_03; baseline collides on acik_03 |
| Submission (`tools/teslim.py`) | 3 scenarios in 20–27 s each; second run: identical rows, coordinate diff 0.0°; local format check OK; official `kontrol.py` absent (not fabricated); ZIP 76.5 MB, 90 files, testzip OK, root = cikti/ kod/ video/ sunum/; no absolute user paths in the reports |
| Video (`tools/video_kayit.py`) | acik_01, 99.1 s, 25 FPS, H.264, 1920×1080, 60× visible, 0 external requests (measured with ffmpeg) |
| Presentation (`tools/sunum_olustur.js`) | 8 slides; skill validator passed; rendered in PowerPoint and inspected |

## 2026-12-12 — Official compliance upgrade
| Check | Result |
|---|---|
| `scripts\test.ps1` | **120 passed** (0 skipped; 25 in `tests/test_official.py`, model present); tsc and vite build OK; `ALL CHECKS PASSED` |
| UI E2E (`tools/e2e_ui.py`, external hosts blocked) | **30/30 passed**: includes the default official tab, 3 official scenarios, baseline run through the UI job, decision panel, official ENC banner, player, results table, model evidence, **0 external requests attempted** |
| Frontend bundle URL audit | Only XML namespaces and error-message links (w3.org, react.dev/errors, maplibre.org, github issue, osm wiki); no fetch targets |
| Offline AI run | `test_trained_ai_runs_offline_with_network_blocked` passed (socket.connect blocked) |
| Training (`cli train`) | 6 candidates; open-loop val course MAE 1.53–1.69° (persistence 2.52°), speed 0.335–0.457 kn (0.463); closed-loop val on 59 passages took 971 s; selected `policy_et_delta` |
| Shield validation (59 val passages) | v2 enforce: override 4.4 %, 37 contact passages, mean abs(e) 70 m, 115 no-admissible steps. v3 advisory: 0 %, 33, 53 m, 0 (selected) |
| Test split (`cli test`, 56 passages, 993 s) | AI 56/56 completed, 0 grounding, contact steps / passages 225/36, mean abs(e) 48 m. Baseline 410/36, 37 m. Recorded 55/56, 582/27 |
| Open scenarios (`cli open`) | 12 runs, 0 official grounding. AI min actual separation 38 / 165 / 28 m vs recorded 106 / 137 / 108 m (acik_01/02/03); 0 shield overrides |

## 2026-12-11 — P3
| Check | Result |
|---|---|
| `scripts\test.ps1` | **95 passed** in 40 s (24 new P3 tests); tsc and vite build OK; `ALL CHECKS PASSED` |
| UI E2E (`tools/e2e_ui.py`, Playwright and Chrome, external hosts **blocked**) | **22/22 passed**: offline load (0.4 s), offline OSM basemap, default jury mode, help modal, demo plan (4 steps), synthetic demo and mode badge, synthetic map hides the real coastline, captain safety status, advanced-mode tabs, replay badge, loaded-session box, "not live" notice, own-tanker label, CPA table (122 rows), row selection, follow, fit route, layer toggle, anomalies (253), version compatibility, no uncaught page errors, 0 blocked requests. The 3D view is checked only visually in screenshots, not by an assertion |
| Real-data audit (`tools/audit_real.py`, 3 dates) | Replay position error 0 m; counterfactual initial state difference 0. CPA vs independent `compute_cpa`, median (p95): 37–52 m (222–383 m) before, 0.3 m (~2 m) after the COG fix. High or critical risk on stationary targets: 113/228/312 before, 0/0/7 after. The T82 ghost collision is gone |
| Basemap alignment (`/api/basemap/validation`) | Tanker transit fixes on OSM land: **0 / 103,502**. Moving fixes on land: 0.22 % (small craft in creeks and marinas; median 238 m inland) |
| Counterfactual, 12 transits, non-reactive (`tools/eval_counterfactual.py`, 4 workers) | Critical-risk time 11,449 → 11,195 s; high-risk time 16,753 → 17,495 s; collisions 8 → 12; service-craft contacts 4 → 0; uncertain contacts 4 → 3; near misses 26 → 35; completed 12 → 11; AI better/worse/equal 6/4/2 |
| Same 12 transits, reactive-target **assumption** | Critical-risk time 8,135 → 10,452 s; high-risk time 13,415 → 15,687 s; collisions 0 → 8; near misses 7 → 23; completed 12 → 11; AI better/worse/equal 5/5/2. **AI is not better on real data** |
| Performance (demo server, 2026-09-28 #8995, 237 targets) | Replay or counterfactual load 0.17–0.19 s; 600 × 1 s steps in 7.6 s (12.7 ms per simulated second, about 79× real time); `/api/sim/frame` 34 ms; `/api/basemap` 29 ms; anomaly detection 0.87 s per day; server RSS 238 MB after the E2E run |
| Wall time per transit pair (eval) | 126–347 s, with 4 workers in parallel |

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

## 2026-12-12 — Immersive 3D bridge view (BridgeView, visualization only)
- `npx tsc --noEmit` clean; `npx vite build` OK; port 8000 serves the new bundle (`index-Dm43fLVs.js`).
- Playwright (Chrome, headless, external requests blocked) on final_01: scene rendered before Start (preview) and during playback;
  cockpit / external / starboard / fullscreen screenshots checked. 0 page errors, 0 external requests.
  Headless RAF ≈ 140 fps (on the headless Intel UHD ANGLE; RTX 4060 not measured).
  Scenery for final_01: 9000 buildings, 14000 trees, 4 illustrative towers (instanced).
- `tools/e2e_ui.py`: 69/69 UI checks passed (incl. "3D bridge heading == applied course of the same step").
- No AI, safety, scoring, physics or data files were changed.
