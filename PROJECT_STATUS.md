# PROJECT_STATUS — MAREVIA

Last update: 2026-12-12 · Phase: **Official compliance upgrade (trained AI captain) done; not committed to remote** · Version `0.3.0-p3` + official ML

## Environment (measured)
Win10 Pro · i7-13620H · 15.7 GB RAM · RTX 4060 Laptop 8 GB (no CUDA toolkit; torch CPU) · **~11.6 GB free disk** ·
Python 3.11.6 · Node 26.13 / npm 11.20 · Git 2.50 · `gh` not installed (GitHub auth through Git Credential Manager).

## P1 — done (see git history)
Data registry/provenance, streaming JSON + schema inspection + AIS normalization, GeoJSON nautical map (unknown outside
coverage), deterministic simulation, CPA/TCPA, offline MapLibre + Three.js dashboard, scripts.

## P2 — done
- **Official AIS v1.0** (53 daily nested JSON, 2.02 GB): `data/official_ais.py` ingestion (per file, resumable, disk guard,
  sha256 manifest), record quality bitmask, sentinels → unavailable, tanker = type 80–89. Output `data/derived/official.v1.0/ais_v1/`.
  Result: 14,999,522 positions (99.88 % usable), 3,038 tracks, 498 tanker tracks.
- **Transits** (`analytics/transits.py`): gate evidence + gap/duration/progress → 466 complete, 38 partial northbound tanker transits.
- **Reports** (`analytics/official_reports.py`, cached by `REPORT_VERSION` r1.3): quality, track-id linkage, measured tanker
  profile (466 transits), empirical ship domain (465 transits).
- **Simulation** (`simulation/engine.py` Session): modes `synthetic_sim`, `historical_replay` (advisory captain), `counterfactual`
  (simulated own tanker, non-reactive historical traffic); fixed dt; JSONL log + audit trail; metrics (`metrics.py`, service craft
  50/52/53 counted separately); heatmap / what-if / comparison / reports (`analysis.py`).
- **Tanker model** `dynamics/tanker.py` (source-labelled params); **captain** `navigation/captain.py` (COLREG + domain + map +
  unknown-water corridor + minimal intervention + hysteresis, full explanation); `navigation/colreg.py`, `navigation/route.py`,
  `risk/scoring.py`; environment adapters `geo/environment.py` (unknown by default).
- **API** `api/p2_routes.py` (official, replay, jobs, analysis, report). **Dashboard**: Sentetik / Gerçek AIS / Kalite / Veri tabs,
  captain panel, analysis drawer (timeline, AI vs baseline, what-if, audit, params/report), risk field, route, optional OSM basemap.
- Docs: README, USER_GUIDE_TR.md (Turkish operator/jury guide), P2_REPORT.md (Turkish phase report).

## P3 — done (details: P3_REPORT.md, REQUIREMENTS_MATRIX.md)
- **Audit and fixes** (`tools/audit_real.py`):
  - Own-ship velocity now comes from COG.
  - Route-aware CPA is used for risk.
  - Data gaps are interpolated with stale handling: moving targets are dropped after 120 s, and stale contacts are counted separately as `uncertain_contacts`.
  - COLREG now classifies following targets that are not faster than own ship as "none".
- **Basemap:** OSM coastline, places, bridges and seamarks are bundled in `geo/assets/bosphorus_basemap.geojson` (offline, ODbL).
  - `geo/basemap.py` provides land contact checks and fixed obstacles.
  - Alignment was validated against AIS: 0 of 103,502 tanker fixes fall on land.
  - Depth stays unknown.
- **Captain:**
  - Safety status: clear / marginal / no_safe_option / no_risk / unknown.
  - Uncertainty model `risk/scoring.position_uncertainty_m`.
  - Optional operator current (`step_batch(current=...)`).
  - The OSM land MapView is used with unknown depth.
- **Simulation:** reactive-target ASSUMPTION for sensitivity analysis (`engine._react`, off by default); predictions with uncertainty in VizFrame; environment block.
- **Anomalies** (`analytics/anomalies.py`, 8 rules); **dataset discovery and compatibility** (`data/discovery.py`). Ingest is refused for `needs_adapter`.
- **API** (`api/p3_routes.py`): basemap, validation, local land, versions, anomalies, demo plan.
- **UI:**
  - Jury and advanced modes; a mode, AI and UTC indicator.
  - Help modal; jury demo panel; anomaly and versions panels.
  - New map: own-ship halo and label, risk colouring and dimming, limited CPA lines, layer panel, follow / go-to / fit, predictions, corridor, tooltips.
  - 3D view: OSM land, AR labels, camera views.
- **Tools:** `tools/e2e_ui.py` (Playwright, offline), `tools/eval_counterfactual.py` (parallel, reactive option), `tools/fetch_basemap.py`.
- **Docs:** P3_REPORT, REQUIREMENTS_MATRIX, LIMITATIONS, JURY_DEMO_TR, TECHNICAL_DEFENSE_TR; updated USER_GUIDE_TR.

## Official compliance upgrade — done 2026-12-12 (details: DENEY_SONUCLARI.md, MODEL_CARD.md, RESMI_GEREKSINIM_KONTROLU.md)
- Official package `data/official/v1_kalan/` (unmodified). `kod/bogaz.py` and `kod/harita_kontrol.py` are imported as they are.
  - The **rules document was not supplied**. There is no official score, and the export format is PROVISIONAL.
- `backend/marevia/official/`:
  - `package`, `geo` (forbidden raster, `Axis`, `AxisXY`).
  - `scenario` (parser, causal traffic, duplicates: last record wins).
  - `features`, `dataset` (d2: 169,783 rows; split by time and vessel; open scenarios and overlaps excluded).
  - `model` (6 candidates; **ExtraTrees delta** selected by closed-loop validation).
  - `safety` (shield v3: grounding and coverage enforced; traffic advisory; d_crit 79.6 m measured on train).
  - `runner`, `evaluate`, `pseudo`, `cli` (info/dataset/train/calibrate/test/run/open/export).
- API `api/official_routes.py`.
  - UI "Resmî Senaryolar" tab (default): run and compare policies, player with explicit pause reasons, model → limit → applied action, shield reason, model evidence, upload.
  - Remote OSM tiles removed (air-gapped).
- Captain fixes (section 8):
  - Constant 52 % confidence removed; best-index masking fixed.
  - "Keep course" during an emergency is now labelled `hold_no_better_option`.
  - Alert grouping added; status and pause notes in the simulation clock.
- Results:
  - Test split, 56 passages: AI 0 grounding, 56/56 completed. Contact-proxy steps 225 vs baseline 410 vs recorded 582. Passages with contact proxy 36 / 36 / 27.
  - Open scenarios: 0 grounding for all policies. The AI is weak on acik_03 (min separation 28 m vs recorded 108 m) and best on acik_02 (165 m).
- Fixed bugs:
  - Recorded-track gap teleport (acik_03).
  - Single-thread inference: 5.3 vs 14.3 ms per call, and reproducible.

## Architecture decisions (P2 additions)
9. Official daily files are not normalized through the P1 path (422); they go through `OfficialStore` (bounded, resumable).
10. Historical data is never "live": replay = advisory captain; counterfactual labelled in UI, reports and API notice.
11. Synthetic map + official AIS is refused. Without an official chart, grounding = UNKNOWN; the captain treats water outside
    ±200 m of the recorded (sailed) track as unknown (penalised), never as safe.
12. Each parameter carries `measured_ais` / `ais_static` / `assumed`. Comparisons run variants with identical initial
    conditions and the same metric code; results are reported as they are (including AI-worse cases).
13. Long work (ingest, comparison) runs as background jobs (`/api/jobs/{id}`); the UI polls.

## Open issues / risks
- **On real data the AI is not better than the unassisted baseline on aggregate** (12 transits).
  - Non-reactive: collisions 8 → 12; critical-risk time 11,449 → 11,195 s.
  - Reactive assumption: collisions 0 → 8.
  - Probable causes: the counterfactual setup is structurally biased toward the recorded track, and the captain is unstable on some transits (#6571 made 363 decision changes and did not finish).
- There is no official map, bathymetry, TSS or current yet. Grounding is therefore UNKNOWN beyond OSM land contact.
- v1.1 and the final scenarios have not been received. The discovery and compatibility check is ready, but no format is assumed.
- The domain defaults are assumed. The empirical domain is measured but not used. The uncertainty radius is not calibrated.
- The JS bundle is about 2 MB. There is a single global session.
- Full list: LIMITATIONS.md.

## Next
1. Saturday 09:00: run `cli info` on the final package, then `cli run <final scenario> --policy ai`. Extend `scenario.parse_scenario` if the schema differs, and add a test.
2. If the rules document arrives: implement the official score and the submission format **exactly** as specified, and update R16–R18 in RESMI_GEREKSINIM_KONTROLU.md.
3. Commit is local only. Pushing to the private remote needs user approval.
4. Collision avoidance is weak (traffic features have low importance). Possible next steps: interaction-aware training and target-intent prediction.

## Older plan (P4, superseded)
1. Captain stability: tune the decision hysteresis and the side-switch penalty. Re-run the 12-transit evaluation, then a larger batch.
2. Domain calibration from the empirical measurement, with a sensitivity table.
3. Adapters for the official map and scenarios on Saturday 09:00, plus a run of the 3 practice scenarios.
4. Presentation (≤12 slides) and a rehearsal on the competition laptop.
5. Bundle code-splitting.
