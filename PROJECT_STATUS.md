# PROJECT_STATUS — MAREVIA

Last update: 2026-12-11 · Phase: **P2 complete, waiting for approval for P3** · Version `0.2.0-p2` (config `p2.0`)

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

## Architecture decisions (P2 additions)
9. Official daily files are not normalized through the P1 path (422); they go through `OfficialStore` (bounded, resumable).
10. Historical data is never "live": replay = advisory captain; counterfactual labelled in UI, reports and API notice.
11. Synthetic map + official AIS is refused. Without an official chart, grounding = UNKNOWN; the captain treats water outside
    ±200 m of the recorded (sailed) track as unknown (penalised), never as safe.
12. Each parameter carries `measured_ais` / `ais_static` / `assumed`. Comparisons run variants with identical initial
    conditions and the same metric code; results are reported as they are (including AI-worse cases).
13. Long work (ingest, comparison) runs as background jobs (`/api/jobs/{id}`); the UI polls.

## Open issues / risks
- **Real-data AI is worse than the unassisted baseline on aggregate** (12 transits: critical-risk time +27 %, collisions 8 → 13; P2_REPORT.md §4): historical targets do not react, so the unassisted run (which
  follows the recorded track) is structurally favoured; AI deviations can create artificial encounters. Needs reactive targets (P3).
- No official map/bathymetry/current yet → grounding UNKNOWN; the Bosphorus current is not modelled.
- Default domain is larger ahead than measured practice (2.5L vs 5th percentile 1.52L); small-craft factor 0.5 is not supported
  by the measurement (ratio 1.03). Kept as assumed; calibrate in P3.
- Comparison costs ~1.5–3 min per real transit; evaluation so far covers 12 transits.
- Disk: ~11.6 GB free; derived official data is small (parquet), logs grow per session (`data/logs`, safe to delete).
- JS bundle ~1.9 MB (three + maplibre); code-splitting in P4.
- Synthetic s02 shows a Rule 2(b) port turn (starboard predicted shallow water on the synthetic map); shown with an explicit warning.

## Next (P3, awaiting approval)
Official map/scenario adapters when provided; current model; reactive COLREG target agents for fair counterfactuals;
domain calibration from the empirical measurement; batch evaluation over all 466 transits; AR overlays in the bridge view.
