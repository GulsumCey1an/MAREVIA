# LIMITATIONS — MAREVIA (v0.3.0-p3)

This is a competition prototype and **not a certified navigation system**. Historical AIS data is never live.

## Data
- **v1.1 and the final vessel/scenarios have not been received.** Their schemas are not assumed. Discovery reports compatibility, and ingest refuses versions that need an adapter.
- **No official nautical map.** The map in use is the OSM coastline (ODbL), which shows land only.
  - Depth, shoals, TSS lanes, piers and anchorages are **unknown**.
  - Grounding risk is shown as UNKNOWN. A point is never declared safe because data is missing.
- OSM coastline accuracy is not certified. 0.22 % of moving AIS fixes fall "on land" (creeks and marinas).
  - Tanker fixes on land: 0 of 103,502.
- **No measured current or weather.** The Bosphorus current is strong and layered.
  - The system only accepts an optional uniform operator input. Without it, the current is unknown and not modelled.
- Official AIS has no MMSI or names, so tracks are pseudonymous. Data gaps exist and are flagged.

## Models
- The tanker model is reduced-order (bounded ROT/acceleration and a Nomoto lag). It has no hydrodynamics, bank or squat effects, wind or current coupling, and no engine or rudder failure modes.
- Targets are historical and **non-reactive** by default. The reactive mode is an **assumption** (slow to 40 % when danger is close) and is used for sensitivity analysis only.
- The risk score is a heuristic in [0, 1], **not a probability**.
- The ship domain defaults are assumed values for a narrow channel. The empirical domain was measured but is not used by default.
- The prediction uncertainty radius is an assumed model and has not been calibrated against prediction errors.
- Speed limit anomaly (tankers > 10 kn): the 10 kn reference must be verified against current regulations.
- 3D land uses a nominal height of 25 m and is not measured terrain.

## Results
- **On real data the AI captain is not better than the unassisted baseline overall.** On 12 transits:
  - Non-reactive: contacts went from 8 to 12.
  - Reactive assumption: contacts went from 0 to 8.
  - See P3_REPORT §5.
- Decision instability: one transit had 363 decision changes and did not finish.
- The evaluation covers 12 of 466 complete transits, at about 2–6 minutes per transit pair.

## Engineering
- The JS bundle is about 2 MB (three.js and maplibre) and has no code splitting.
- There is a single global simulation session in the server (one operator at a time).
- E2E tests need Chrome and Playwright (`backend/requirements-dev.txt`).

## Official scenarios (paket_v1_kalan) — added 2026-12-12
- **The rules document (task, CPA/TCPA definition, submission format, scoring) was NOT supplied.**
  - No official score is computed (`official_score = None`).
  - The export format is PROVISIONAL.
  - All metrics except grounding are unofficial.
- The official ENC map (1:22,000) now covers the strait corridor. Outside its coverage the status is `kapsam_disi`, which is unknown and never safe.
  - The map has no bridge clearance.
- The trained policy imitates recorded AIS behaviour, including its noise. Traffic features have weak influence: collision avoidance is not learned well.
- The safety shield enforces grounding and coverage only, in **advisory traffic mode** (chosen on validation).
  - Predicted separation below the measured d_crit (79.6 m, train-split 2nd percentile) is a logged WARNING, not a hard constraint.
  - Targets are **non-reactive** (lane-following or straight-line prediction).
- "Contact proxy" (centre distance < L/2 + Lt/2) is crude. Recorded real tracks trigger it too, because of AIS antenna offset and noise.
- Own-ship motion is the official kinematic `ilerlet`. There is no current, wind, squat or bank effect.
- The recorded track (`gercek_iz`) may have gaps larger than 90 s (acik_03: 140 s). These are bridged linearly and flagged.
