# REQUIREMENTS_MATRIX — MAREVIA (2026-12-11, v0.3.0-p3)

Status values:
- **Met**: implemented, tested, and backed by evidence.
- **Partial**: implemented with a stated limitation.
- **Data-dependent**: waits on an official input that has not arrived (v1.1, final map or scenarios).
- **Not met**.

Evidence: tests are in `backend/tests/`. E2E refers to `backend/tools/e2e_ui.py`, and the reports are P2_REPORT.md and P3_REPORT.md.

## Mandatory

| # | Requirement | Implementation | Evidence | Status |
|---|---|---|---|---|
| M1 | Realistic tanker behaviour from historical AIS | `dynamics/tanker.py`. ROT, acceleration, deceleration and max speed are measured over 466 transits (`measured_ais`); dimensions come from `ais_static`; everything else is labelled `assumed` | `test_p2_*` dynamics tests; params panel; P2_REPORT §2 | Met (reduced-order model, no hydrodynamics) |
| M2 | Collision avoidance | `navigation/captain.py`: COLREG 8/13–17 with domain, rollouts and an explanation; route-aware CPA | Synthetic s02/s03: unassisted run has ≥1 contact, AI has 0 (pytest). Real data: AI is **not better** on aggregate (P3_REPORT §5) | Partial |
| M3 | Grounding avoidance | Land contact uses OSM land polygons. Depth is **unknown**, so the system penalises unknown water off the recorded corridor. Charted depth plus UKC is supported once a map provides it (`geo/nautical_map.py`) | `test_p3` basemap and land tests; synthetic shallow-water test (s02) | Partial / Data-dependent (official bathymetry) |
| M4 | Fixed-obstacle avoidance | Map obstacles and bridges (`nautical_map`); OSM buoys and beacons buffered 25 m (assumed) | Map tests; `fixed_obstacles` | Partial / Data-dependent (official obstacle layer) |
| M5 | 3D / AR bridge view | `BridgeView.tsx` (Three.js): OSM land, risk colours, AR labels, CPA rings, HUD, 4 camera views; labelled SIMULATED | Visual check of E2E screenshots (3D view is rendered in the synthetic and replay sessions; not an automated assertion) | Met |
| M6 | CPA/TCPA visualisation | Map CPA lines (medium risk and above); table with linear CPA plus route-CPA; tooltips | `test_cpa*`; audit shows a median difference of 0.3 m from the independent CPA; E2E | Met |
| M7 | Risk scoring | `risk/scoring.py`: domain index, CPA/TCPA factor, uncertainty; levels none/low/medium/high/critical/unknown | Unit tests; risk timeline and heatmap | Met (heuristic score, not a probability) |
| M8 | Reproducible scenario execution on the laptop | Deterministic engine (fixed dt, seed, config version in log); `scripts\setup.ps1` / `start.ps1`; offline basemap; one-click demo plan | Determinism tests; E2E offline 22/22 | Met |
| M9 | Run official practice and final scenarios | Scenario adapter plus discovery and compatibility check; ingest refuses `needs_adapter` | `test_p3` compatibility tests | Data-dependent (scenarios not received) |
| M10 | Use the official static nautical map (land, depth, TSS, bridges) | `geo/nautical_map.py` with LAYER_ALIASES; missing coverage is treated as unknown | Map tests on a synthetic sample | Data-dependent (map not received) |

## Bonus

| # | Item | Implementation | Evidence | Status |
|---|---|---|---|---|
| B1 | Anomaly detection and visualisation | `analytics/anomalies.py`: 8 deterministic rules; map markers; Anomaly tab | `test_p3` anomaly rules and determinism; E2E (253 events) | Met |
| B2 | Explainable AI decisions | Captain panel shows rules, rejected options, uncertainty and safety status; audit trail | Tests; E2E | Met |
| B3 | AI vs unassisted comparison | `simulation/analysis.py`, `tools/eval_counterfactual.py`; identical initial conditions and shared metric code | Real 12-transit numbers (P3_REPORT §5) | Met (results reported as measured) |
| B4 | Prediction with uncertainty, heatmap, corridor, what-if | `_predictions`, `position_uncertainty_m`, heatmap, whatif | Tests; E2E | Met |
| B5 | Data quality dashboard and future data versions | `QualityPanel`, `VersionsPanel`, `data/discovery.py` | Tests; E2E | Met |
| B6 | Current / weather input | Optional operator current (uniform); weather adapter returns unknown | `test_p3` current | Partial (no measured data) |

## Non-functional

| Item | Evidence | Status |
|---|---|---|
| Offline operation | Bundled basemap; E2E with external hosts blocked | Met |
| No paid APIs or LLM APIs | Dependency list | Met |
| Raw data immutability and provenance | `data/official/**` is never written; sha256 manifests | Met |
| Performance | Replay step ~12.7 ms per simulated second with 237 targets; frame 34 ms; RSS ~238 MB | Met for the demo |
| Presentation (≤12 slides, 7–10 min) | JURY_DEMO_TR.md flow | Slides pending (P4) |

> Official EGETHON package requirements (paket_v1_kalan) are traced separately in **RESMI_GEREKSINIM_KONTROLU.md** (2026-12-12).
