# PROJECT_STATUS — MAREVIA

Last update: 2026-12-10 · Phase: **P1 complete (fixes verified, repository pushed), waiting for approval for P2**

## Environment (measured)
Win10 Pro · i7-13620H · 15.7 GB RAM · RTX 4060 Laptop 8 GB (driver 596.21; no CUDA toolkit/nvcc; torch 2.8.0+**cpu**)
· **17 GB free disk (low)** · Python 3.11.6 (+3.13) · Node 26.13 / npm 11.20 · Docker 29.9 · Git 2.50 · `gh` not installed
(GitHub auth through Git Credential Manager, account GulsumCey1an).

## P1 — done
- Modular backend: core / data / geo / analytics / risk / simulation, plus P2–P3 extension points.
- Data: streaming JSON reader (NDJSON, top-level array, object+list, gzip), schema inspection, alias-based AIS mapping
  proposals with confidence and override support, unit/sentinel/AIS-raw-coordinate handling, MMSI flagging,
  batched parquet normalization, validation report, sha256 provenance, version folders, safe zip extraction.
- Nautical map: GeoJSON adapter, STRtree queries; outside coverage and uncharted depth are reported as `unknown`.
- Simulation: deterministic fixed-dt session, constant-velocity kinematics, exact CPA/TCPA, map checks
  (land / depth < draught / separation zone / obstacle), JSONL log, play/pause/step/reset.
- Dashboard: offline MapLibre (no tiles, glyphs or CDN), vessel arrows with true-scale hull, 6-minute vectors, CPA lines,
  dataset upload/schema/normalize/track view, scenario selection, simulation controls, vessel panel, CPA/TCPA + risk event panel,
  base Three.js bridge view (relative positions match the 2D map), data-origin badges, error toasts, loading states.
- Scripts: setup/start(demo|dev)/test. Pinned Python requirements and package-lock.

## Architecture decisions
1. Raw data is read-only. Derived output goes to `data/derived`. New versions go in new folders (v1.0 → v1.1 → final), with no code changes.
2. Data origin is set by folder location, not by file content. The UI always shows the origin.
3. Official schemas are not assumed. Unknown scenario files are listed as `needs_adapter`, and unknown map formats return a 422 error.
4. Frames come from polling (200 ms). One `VizFrame` contract feeds both 2D and 3D.
5. Sim time advances in fixed dt steps, so a run is reproducible regardless of wall-clock speed.
6. Demo runs as one process: FastAPI serves `frontend/dist`.
7. Internet access is allowed and offline operation is optional (user decision). For realism, an online basemap or bathymetry layer can be added in P3, with an offline fallback.
8. Git: private `GulsumCey1an/MAREVIA`, branch `main`. Datasets, secrets, node_modules, .venv and dist are excluded.

## Open issues / risks
- Official data schema is still unknown (V1.0 pending). Adapter aliases will need extending when it arrives.
- Deduplication happens within each 200k-row batch; full deduplication per track will be done in P2 analytics.
- Large-data throughput: 1M records (142 MB) normalized in 5.9 s, peak RSS ~500 MB. 53 days of data → estimated minutes.
- Low disk space (17 GB): watch derived parquet size.
- JS bundle is ~1.9 MB (three + maplibre). Not a problem offline; code-splitting can be done in P4.
- CUDA torch is not installed. Do not install it until P2 needs it (disk).
- ~~npm ci broke when dev servers held file locks~~ → FIXED: `setup.ps1` stops the servers itself and retries once.
- The synthetic scenario's ferry runs aground on the bank around t≈240 s. This is intentional: it demonstrates detection under constant velocity.

## Next (P2, awaiting approval)
AIS behaviour learning (tanker speed/lane profiles), tanker manoeuvring model (`Dynamics`), AI captain (`Controller`:
COLREG + TSS + grounding/bridge clearance), COLREG-aware risk scoring, official scenario adapter.
