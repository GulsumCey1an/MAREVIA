# MAREVIA — Bosphorus Autonomous Tanker Captain (EGETHON 2026)

Simulation and decision-support platform for a tanker transiting the Istanbul Bosphorus from south to north.
**Competition prototype. It is not a certified navigation system.**

## Jüri için: kurulum ve çalıştırma

Jüriye ayrıca iletilen **`MAREVIA_JURI.zip`** paketini kullanın. Windows 10/11 (64 bit) yeterlidir; Python, Node.js, internet ya da yönetici yetkisi gerekmez.

1. ZIP'i kısa bir klasöre çıkarın, ör. `C:\MAREVIA`. Yaklaşık 1,5 GB boş yer gerekir.
2. `KURULUM.bat` dosyasını bir kez çalıştırın.
3. `BASLAT.bat` dosyasını çalıştırın. Arayüz tarayıcıda açılır (genellikle http://127.0.0.1:8000).

Bir final senaryosunu yeniden çalıştırmak için paket klasöründe `cmd` açın:

```
python kod/calistir.py finaller/final_01.json cikti
```

Sonuç, paketteki `teslim_edilen_cikti/` klasörüyle karşılaştırılabilir.

**Bu depoda yalnızca kaynak kod vardır.** Yarışma verisi (harita, senaryolar, AIS) ve eğitilmiş model burada yayımlanmaz. Bu yüzden depo tek başına indirildiğinde resmî senaryolar çalışmaz.

## Docs
- [USER_GUIDE_TR.md](USER_GUIDE_TR.md): Turkish guide to every screen and button.
- [JURY_DEMO_TR.md](JURY_DEMO_TR.md): timed jury demo.
- [TECHNICAL_DEFENSE_TR.md](TECHNICAL_DEFENSE_TR.md): formulas and likely questions.
- [P3_REPORT.md](P3_REPORT.md) and [P2_REPORT.md](P2_REPORT.md): phase reports.
- [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md): requirements traceability.
- [LIMITATIONS.md](LIMITATIONS.md): known limitations.

**Honest result:** on 12 real transits the AI captain is *not* better than the unassisted baseline in aggregate. Details are in P3_REPORT §5.

## Developer setup (Windows, offline after setup)

Needs Python 3.11, Node.js and internet for the first install. Official scenarios also need the competition package and the trained model (see below).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # once: .venv + npm ci + frontend build
powershell -ExecutionPolicy Bypass -File scripts\start.ps1   # demo: http://127.0.0.1:8000 (single process)
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Mode dev   # dev: API :8000 + Vite :5173
powershell -ExecutionPolicy Bypass -File scripts\test.ps1    # pytest + typecheck + build
# optional UI E2E (server running; external hosts blocked = offline proof)
.venv\Scripts\pip install -r backend\requirements-dev.txt
cd backend; ..\.venv\Scripts\python tools\e2e_ui.py ..\data\derived\e2e
```

Evaluation tools, run from `backend/`:
- `python tools/audit_real.py N out.json`: real-data audit.
- `python tools/eval_counterfactual.py DATES PER_DATE out.json [workers] [def|emp] [reactive]`: AI vs unassisted comparison.
- `python tools/fetch_basemap.py`: rebuild the OSM basemap. This step is optional, needs internet, and the result is already bundled.

`setup.ps1` stops MAREVIA's own dev servers (node/python on ports 5173/8000) before `npm ci`, so Windows file locks do not break the install. If `npm ci` still fails, it removes `node_modules` and retries once.

## Official scenarios and trained AI captain (EGETHON 2026)
The official package goes in `data/official/v1_kalan/` (extracted, never modified). Its `kod/bogaz.py` and `kod/harita_kontrol.py` are imported unchanged.
The final submission files (`iz_<id>.csv`, `cpa_<id>.csv`) follow the official rules document and are produced by `backend/teslim_sablon/calistir.py`, packaged with `backend/tools/teslim.py`. All 7 finals pass the official `kontrol.py`. Criteria 1–3 need the hidden real track, so only the jury can score them.

```powershell
cd backend
..\.venv\Scripts\python -m marevia.official.cli info        # package fingerprint + statistics
..\.venv\Scripts\python -m marevia.official.cli dataset     # leakage-safe dataset (about 45 s)
..\.venv\Scripts\python -m marevia.official.cli train       # 6 candidates + closed-loop validation + shield calibration (about 20 min)
..\.venv\Scripts\python -m marevia.official.cli test        # held-out test split (about 17 min)
..\.venv\Scripts\python -m marevia.official.cli open        # 3 open scenarios x recorded/baseline/ai_raw/ai
..\.venv\Scripts\python -m marevia.official.cli run <scenario.json> --policy ai
..\.venv\Scripts\python -m marevia.official.cli export <scenario.json> <out.csv> --policy ai   # development export, not the submission format
```
The UI tab is **Resmî Senaryolar**, the default tab. Further documentation:
- MODEL_CARD.md
- DENEY_SONUCLARI.md
- RESMI_GEREKSINIM_KONTROLU.md
- OFFLINE_CALISTIRMA.md
- JURI_REHBERI_TR.md
- TEKNIK_SORU_CEVAP_TR.md

## Data

| Location | Content | Git |
|---|---|---|
| `data/official/<version>/` | Official competition files (v1.0, v1.1, final). Copy them in by hand; the system never modifies them | ignored |
| `data/derived/official.<version>/ais_v1/` | Validated official AIS: per-day parquet (positions with quality flags, vessels), stats, manifest (sha256), cached reports | ignored |
| `data/derived/reports/` | Saved AI-vs-baseline comparison results | ignored |
| `data/uploads/<sha12>/` | Files uploaded from the dashboard, with a `_provenance.json` sidecar | ignored |
| `data/derived/<dataset_id>/` | Manifest (sha256), normalized parquet files, validation reports. Can be regenerated | ignored |
| `data/logs/` | One JSONL log per simulation session (seed, config version, events) | ignored |
| `backend/fixtures/synthetic/` | **SYNTHETIC** test and demo data. Not real geography. MMSIs use MID 999 | committed |
| `backend/marevia/geo/assets/bosphorus_basemap.geojson` | OSM coastline, places, bridges and seamarks (© OpenStreetMap contributors, ODbL). Used for display and land contact only; it has **no depth** | committed |

To add a new data version, create a new folder. Nothing existing is rewritten. Dataset origin (`official` / `upload` / `synthetic`) is set by the folder the data sits in, and the UI labels each origin.

## Official AIS (P2)

Daily nested JSON (`date`, `time_format`, `window_*_utc`, `vessels[]` → `track_id`, `ship_type`, dimensions, `positions[]`
with `ts`, `lat`, `lon`, `sog`, `cog`, `heading`, `rot_raw`, `rot_deg_min`). No MMSI or names: tracks are pseudonymous.

- Ingest: dashboard **Gerçek AIS → İçe aktar ve doğrula**, or `cd backend; ..\.venv\Scripts\python -m marevia.data.official_ais v1.0`.
  One file at a time, resumable (signature + ingest version), stops below 2 GB free disk; raw files are never modified.
- Validation: AIS sentinels (91/181, 102.3, 360, 511, −128) → unavailable; out-of-range → invalid; duplicates, same-time
  conflicts, physically implausible jumps, gaps, out-of-window timestamps flagged per record (bitmask). Tankers = AIS type 80–89.
- Transits: northbound gate evidence (south 41.015°N, north 41.200°N), gap ≤10 min, plausible duration/progress →
  `complete_by_gates`, otherwise `partial` with reasons. Cross-midnight passages are linked by continuity evidence.
- Modes: **historical replay** (recorded tracks, advisory captain, never presented as live) and **counterfactual**
  (own tanker simulated from the recorded initial state; other vessels replayed, non-reactive).

## Architecture

```
backend/marevia/
  core/        canonical models (VesselState, Scenario, CpaResult, RiskEvent, VizFrame), units, geodesy
  data/        streaming JSON reader, schema inspection, AIS adapters, normalization, registry/provenance
  geo/         NauticalMap: land/depth/TSS/bridge/obstacle/coverage; anything outside coverage = UNKNOWN
  data/official_ais.py   official nested AIS ingestion, validation, quality flags, parquet store
  analytics/   AIS summaries, transit detection, quality report, measured tanker profile, empirical ship domain
  risk/        exact CPA/TCPA, safety domain, risk score, CTRV target prediction
  dynamics/    reduced-order tanker model (bounded ROT/accel/decel, Nomoto lag; parameters source-labelled)
  navigation/  COLREG encounter classification, route geometry, explainable deterministic captain
  simulation/  deterministic session (synthetic / historical replay / counterfactual), historical traffic,
               metrics, heatmap, what-if, AI-vs-baseline comparison, reports, JSONL log + audit trail
  geo/environment.py  bathymetry / current / weather adapters (unknown when absent)
  geo/basemap.py      bundled OSM basemap: land contact, fixed obstacles, AIS alignment validation
  analytics/anomalies.py   deterministic AIS anomaly rules (bonus)
  data/discovery.py   dataset version discovery, schema inspection, compatibility (v1.1 not assumed)
  api/app.py + api/p2_routes.py + api/p3_routes.py   FastAPI; serves frontend/dist at / when it exists
backend/tools/  audit_real, eval_counterfactual, e2e_ui (Playwright), fetch_basemap
frontend/src/  React + TS + MapLibre (offline style) + Three.js
```

Details and decisions: [PROJECT_STATUS.md](PROJECT_STATUS.md). Test results: [TEST_RESULTS.md](TEST_RESULTS.md).

## Main API endpoints

`GET /api/health` · `GET /api/datasets` · `POST /api/datasets/upload` · `GET /api/datasets/{id}/schema?file=` ·
`POST /api/datasets/{id}/normalize?file=` (body: `{mapping?, hints?}`) · `GET /api/datasets/{id}/report|tracks|summary?file=` ·
`GET /api/maps` · `GET /api/maps/{id}/layers` · `GET /api/maps/{id}/point?lat=&lon=` · `GET /api/scenarios` ·
`POST /api/sim/load|play|pause|step|reset` · `GET /api/sim/frame`

P2: `GET /api/official` · `POST /api/official/{ds}/ingest` (job) · `GET /api/official/{ds}/quality|profile|days` ·
`GET /api/official/{ds}/days/{date}/tankers` · `GET /api/official/{ds}/days/{date}/track/{track_id}` · `POST /api/replay/load` ·
`GET /api/sim/info|timeline|audit|route|heatmap|params` · `POST /api/sim/ai` · `POST /api/sim/whatif` · `POST /api/sim/compare` (job) ·
`GET /api/jobs/{id}` · `GET /api/sim/report?format=json|md`

P3: `GET /api/basemap` · `GET /api/basemap/validation` · `GET /api/basemap/local?lat=&lon=&radius_m=` · `GET /api/official/versions` ·
`GET /api/official/{ds}/anomalies?date=` · `GET /api/demo/plan`. `POST /api/replay/load` also accepts `use_basemap`, `current_set_deg`,
`current_kn` and `reactive_targets`.
