// Mirrors backend/marevia/core/models.py — keep in sync.
export type DataOrigin = "official" | "upload" | "synthetic";

export interface VesselDimensions {
  length_m?: number | null; beam_m?: number | null; draught_m?: number | null;
}
export interface VesselState {
  vessel_id: string; t: number; lat: number; lon: number;
  sog_kn?: number | null; cog_deg?: number | null; heading_deg?: number | null;
  is_own_ship: boolean; name?: string | null; dims?: VesselDimensions | null; source: DataOrigin;
  rot_deg_min?: number | null; ship_type?: number | null;
  quality?: "measured" | "interpolated" | "stale" | "simulated"; age_s?: number | null;
  track_id?: string | null; ship_class?: string | null;
}
export type SimStatus = "idle" | "ready" | "running" | "paused" | "finished";
export interface SimClockState {
  t: number; dt_s: number; duration_s: number; speed_factor: number; status: SimStatus; epoch_utc?: string | null; note?: string | null;
}
export interface CpaResult {
  own_id: string; target_id: string; t: number; range_m: number; bearing_deg: number;
  cpa_m: number; tcpa_s: number; diverging: boolean;
}
export type RiskLevel = "none" | "low" | "medium" | "high" | "critical" | "unknown";
export interface RiskEvent {
  t: number; kind: string; level: RiskLevel; score?: number | null; vessel_id: string; other_id?: string | null; message: string;
}
export interface NavigationDecision { t: number; vessel_id: string; action: string; rationale: string; }
export type SessionMode = "synthetic_sim" | "historical_replay" | "counterfactual" | "official_scenario";
export interface TargetAssessment {
  target_id: string; range_m: number; bearing_deg: number; relative_bearing_deg: number; cpa_m: number; tcpa_s: number;
  predicted_min_dist_m?: number | null; predicted_t_min_s?: number | null; domain_index?: number | null;
  encounter: string; own_role: string; rules: string[]; risk_score: number; risk_level: RiskLevel;
  data_quality: string; uncertain: boolean; note?: string | null;
}
export interface RejectedOption { label: string; cost: number | null; reason: string; }
export interface PredPoint { tau: number; risk: number; min_dist_m?: number | null; }
export interface CaptainDecision {
  t: number; action: string; course_offset_deg: number; target_heading_deg: number | null; target_sog_kn: number | null;
  situation: string; why_it_matters: string; rules: string[]; selected_reason: string; rejected: RejectedOption[];
  confidence: number; confidence_factors: Record<string, number>; uncertainties: string[]; warnings: string[];
  advisory_only: boolean; prediction: PredPoint[]; cost?: number | null;
  safety_status?: "clear" | "marginal" | "no_safe_option" | "no_risk" | "unknown"; safety_note?: string | null;
  best_clearance_index?: number | null; selected_clearance_index?: number | null; n_options_hazard_free?: number; n_options?: number;
}
/** Predicted path with ASSUMED uncertainty radius: pts = [lat, lon, tau_s, radius_m]. */
export interface Prediction { id: string; kind: "own" | "target"; level: RiskLevel | null; pts: [number, number, number, number][]; }
export interface Environment {
  map: { status: "known" | "synthetic" | "land_only" | "unknown"; source: string | null }; depth: "known" | "unknown";
  current: { status: "input" | "unknown"; source: string | null; value: { speed_kn: number; set_deg: number } | null };
  wind: { status: "unknown"; source: string | null };
}
export type Metrics = Record<string, number | string | null | string[]>;
export interface VizFrame {
  t: number; clock: SimClockState; vessels: VesselState[]; cpa: CpaResult[]; risks: RiskEvent[];
  decisions: NavigationDecision[]; origin: DataOrigin;
  mode?: SessionMode; notice?: string | null; assessments?: TargetAssessment[]; captain?: CaptainDecision | null;
  metrics?: Metrics | null; predictions?: Prediction[]; environment?: Environment | null;
}
export interface ParamInfo { value: number; source: string; note: string; }
export interface SessionInfo {
  session_id: string; title: string; mode: SessionMode; origin: DataOrigin; ai_enabled: boolean; notice: string | null;
  duration_s: number; epoch_utc: string; meta: Record<string, unknown>;
  own: { id: string; name: string | null; params: Record<string, ParamInfo> }; map: "synthetic" | "official" | "osm_land_only" | "none";
  environment?: Environment;
}
export interface AnomalyEvent {
  type: string; severity: "low" | "medium" | "high"; rule: string; track_id: number; ship_type?: number | null; type_class?: string | null;
  length_m?: number | null; t_start: number | null; t_end: number | null; lat: number | null; lon: number | null; detail: string; date?: string;
}
export interface Anomalies { date: string; counts: Record<string, number>; rules: Record<string, string>; severity: Record<string, string>;
  events: AnomalyEvent[]; truncated: boolean; notice: string; compute_s?: number; }
export interface Compatibility {
  status: "compatible" | "compatible_with_extras" | "needs_adapter" | "no_json";
  missing?: Record<string, string[]>; extra?: Record<string, string[]>; time_formats?: string[]; notes: string[]; errors?: { file: string; error: string }[];
}
export interface VersionInfo {
  version: string; dataset_id: string; files: number; bytes: number; kinds: Record<string, number>; compatibility: Compatibility;
  non_json: { file: string; kind: string; adapter: string }[]; ingest: { days: number; pending_files: number } | null;
}
export interface BasemapValidation {
  basemap_source: string; days_sampled: number; days_total: number; moving_fixes: number; moving_fixes_on_land: number;
  moving_on_land_pct: number | null; tanker_transit_fixes: number; tanker_transit_fixes_on_land: number; interpretation: string;
}
export interface LocalLand { lat: number; lon: number; radius_m: number; polygons: { outer: [number, number][]; holes: [number, number][][] }[]; bridges?: { outer: [number, number][]; holes: [number, number][][] }[];
  shallow?: { outer: [number, number][]; holes: [number, number][][] }[]; obstacles?: [number, number][]; main_bridges?: { verclr_m: number; ad: string | null; polys: { outer: [number, number][]; holes: [number, number][][] }[] }[]; source: string; }
export interface DemoStep { id: string; kind: "synthetic" | "historical_replay" | "counterfactual"; title: string; say: string;
  scenario_hint?: string; ai?: boolean; dataset_id?: string; date?: string; track_id?: number; }
export interface OfficialDataset { dataset_id: string; version: string; raw_files: number; ingested_days: number; pending_files: number; raw_bytes: number; }
export interface OfficialDay { date: string; vessels: number; tankers: number; positions: number; usable: number; transits_complete: number; transits_partial: number; }
export interface Transit {
  date: string; track_id: number; status: "complete_by_gates" | "partial"; reasons: string[]; t_south: number | null; t_north: number | null;
  duration_s: number | null; max_gap_s: number | null; northward_fraction: number | null; sog_median: number | null; spans_midnight: boolean;
}
export interface TankerRow {
  track_id: number; ship_type: number | null; ais_class: string | null; length_m: number | null; beam_m: number | null; draft_m: number | null;
  n_points: number; t_first: number; t_last: number; transit: Transit | null;
}
export interface Job<T = unknown> { id: string; kind: string; status: "running" | "done" | "error" | "cancelled"; progress: string; result: T | null; error: string | null; seconds?: number; }
export interface TimelinePoint { t: number; max_risk: number; min_range_m: number | null; n_targets: number; lat?: number; lon?: number; xte_m?: number | null; }
export interface Variant { label: string; mode: SessionMode; ai_enabled: boolean; metrics: Metrics; decision_changes: number; timeline: TimelinePoint[]; track: [number, number][]; compute_s: number; log: string; }
export interface Comparison { created_utc: string; variants: Variant[]; summary: string[]; fairness: string; limitations: string[]; session_id: string; saved_as?: string; }
export interface WhatIfPlan {
  label: string; offset_deg: number; speed_kn: number; min_domain_index: number | null; min_dist_m: number | null;
  targets: { target_id: string; min_dist_m: number; t_min_s: number; min_domain_index: number }[];
  timeline: PredPoint[]; map: { known_fraction: number; hazard: boolean | null; separation_zone: boolean | null; note?: string }; track: [number, number][];
}
export interface WhatIf { t: number; horizon_s: number; hold_s: number; plans: WhatIfPlan[]; assumptions: string; }
export interface Heatmap { t: number; cell_m: number; horizon_s: number; cells: [number, number, number][]; note: string; }
export interface AuditItem { t: number; type: string; [k: string]: unknown; }
export interface FileInfo { rel_path: string; size_bytes: number; sha256: string; suffix: string; }
export interface DatasetInfo {
  dataset_id: string; origin: DataOrigin; version: string; root: string; files: FileInfo[];
  provenance: { sha256: string; registered_at: string; note?: string | null };
}
export interface FieldStat { path: string; present: number; null: number; types: Record<string, number>; examples: unknown[]; }
export interface SchemaReport {
  file: string; layout: string; list_key: string | null; sampled: number; fields: FieldStat[];
  proposed_mapping: Record<string, string>; mapping_confidence: Record<string, number>; role_guess: string; notes: string[];
}
export interface ValidationReport {
  file: string; rows_in: number; rows_out: number; dropped: Record<string, number>; duplicates_removed: number;
  sentinel_nulls: Record<string, number>; invalid_mmsi: number; transforms: string[]; unique_mmsi: number;
  time_start: string | null; time_end: string | null; bbox: number[] | null;
}
export interface ScenarioEntry {
  scenario_id: string; title: string; dataset_id: string; file: string; origin: DataOrigin; status: "ok" | "needs_adapter"; error?: string | null;
}
export interface MapLayers {
  dataset_id: string; synthetic: boolean; bounds: number[] | null; layers: Record<string, GeoJSON.FeatureCollection>;
}
export interface Health { status: string; app?: string; pid?: number; frontend_build?: string | null; version: string; config_version: string; python: string; session: string | null; session_mode?: SessionMode | null; session_map: string | null; }

// ---- official competition package (EGETHON 2026) ----
export type OfficialPolicy = "ai" | "ai_raw" | "baseline" | "recorded";
export interface OfficialScenarioSummary {
  key: string; ok: boolean; error?: string; senaryo_id: string; format_surumu: string; tur?: string | null; adim_sn: number; t0_ts: number;
  gemi: { length_m: number | null; beam_m: number | null; draft_m: number | null };
  baslangic: { lat: number; lon: number; sog: number; cog: number };
  fizik: { rota_degisim_max_derece: number; hiz_degisim_max_kn: number; sog_min_kn: number; sog_max_kn: number };
  bitis: { cikis_enlemi: number; max_sure_sn: number }; cpa_kontrol: { yaricap_nm: number; kayit_yasi_max_sn: number };
  n_trafik: number; n_gecmis: number; gercek_iz_var: boolean; n_gemi_trafik: number; path: string; warnings: string[];
}
export interface ShieldInfo {
  n_candidates: number; n_admissible: number; horizon_s: number; override: boolean; reason: string | null;
  proposal_ground_step: number | null; proposal_margin_m: number | null; selected_margin_m: number | null;
  selected_ground_step: number | null; best_margin_m: number | null; no_admissible: boolean; pred_path: [number, number][];
  d_crit_m?: number; d_crit_source?: string; traffic_mode?: string; traffic_warning?: boolean;
}
export interface OfficialStep {
  t: number; ts: number; lat: number; lon: number; cog: number; sog: number; s_m?: number; e_m?: number; axis_dir?: number;
  n_obs_2nm?: number; min_range_m?: number | null; min_cpa_m?: number | null; tcpa_at_min_cpa_s?: number | null;
  model_cog?: number; model_sog?: number; limited_cog?: number; limited_sog?: number; phys_limited?: boolean;
  shield?: ShieldInfo | null; final?: boolean; official_min_sep_m?: number | null;
}
export interface OfficialRules {
  collision_steps: number; min_official_separation_m: number | null; grounding_steps: number; out_of_coverage_steps: number;
  physical_violations: Record<string, number>; reached_exit: boolean; termination_ok: boolean; step0_matches_baslangic: boolean;
  valid_for_criteria_1_3: boolean; invalid_reasons: string[]; cpa_rows: number; cpa_tracks: number;
}
export interface OfficialTarget {
  id: number; lat: number; lon: number; lat_dr: number; lon_dr: number; sog: number | null; cog: number | null; age_s: number;
  len: number | null; beam?: number | null; hdg?: number | null; type: number | null; range_m: number; cpa_m: number; tcpa_s: number; bearing_deg?: number;
}
export interface OfficialMetrics {
  official: { karaya_oturma_adimi: number; note: string };
  official_rules?: OfficialRules;
  unofficial: Record<string, unknown> & {
    status: string; duration_s: number; steps: number; physical_violations: Record<string, number>; kapsam_disi_adim: number;
    min_cpa_m_decision_time: number | null; steps_cpa_lt_0_1nm: number; steps_cpa_lt_0_25nm: number; min_actual_separation_m: number | null;
    steps_with_contact_proxy: number; mean_abs_e_m: number | null; max_abs_e_m: number | null; mean_abs_dcog_deg: number; mean_abs_dsog_kn: number;
    latency_ms_mean: number; shield_overrides?: number; shield_override_rate?: number; override_reasons?: Record<string, number>;
    no_admissible_steps?: number; critical_risk_events?: number; critical_risk_steps?: number; official_score: null; official_score_note: string;
  };
}
export interface OfficialRun {
  runner_version: string; scenario: OfficialScenarioSummary; policy: OfficialPolicy; status: string;
  model: { name: string; version: string; algo: string; variant: string } | null; shield: Record<string, unknown> | null;
  trajectory: OfficialStep[]; frames: { t: number; targets: OfficialTarget[] }[] | null; metrics: OfficialMetrics;
  latency_ms: { mean: number; p95: number; max: number }; traffic_max_age_used_s: number; axis_length_m: number; duplicates_dropped: number;
  iz?: { t: number; ts: number; lat: number; lon: number; cog: number; sog: number }[];
  cpa?: { ts: number; track_id: number; cpa_nm: number; tcpa_sn: number }[];
}
export interface OfficialRunSummary { scenario: string; policy: OfficialPolicy; status: string; metrics: OfficialMetrics; model: OfficialRun["model"]; file: string; }
export interface OfficialModelInfo {
  trained: boolean; note?: string;
  selected?: { name: string; selected_by: string; n_val_passages: number; candidates: string[]; artifact_sha256: string;
    closed_loop_val: Record<string, number>; feature_importance: Record<string, { feature: string; mae_increase: number }[]> };
  meta?: Record<string, unknown> & { algo: string; variant: string; n_train: number; n_val: number; n_train_passages: number; n_val_passages: number;
    val: { course_mae_deg: number; speed_mae_kn: number; course_p90_deg: number; speed_p90_kn: number };
    val_persistence: { course_mae_deg: number; speed_mae_kn: number }; infer_ms_batch15: number; artifact: string; artifact_sha256: string; seed: number };
  dataset?: Record<string, unknown> & { rows: number; rows_by_split: Record<string, number>; passages_by_split: Record<string, number>; excluded: Record<string, number>; split_rule: string };
  closed_loop?: Record<string, Record<string, Record<string, number>>>;
}
export interface StatikAdim { t: number; kara_m: number; sig_m: number; engel_m: number | null; ileri_tehlike_m: number | null; ileri_tehlike_sn: number | null;
  derinlik_bandi: [number, number | null] | null; derinlik_uyum: string; kopru_verclr_m: number | null; seviye: number; }
export interface Statik { not: string; varsayimlar: Record<string, unknown>; ozet: Record<string, unknown> & { min_kara_m: number; min_sig_m: number; min_ileri_tehlike_sn: number | null; adim_seviye2: number; adim_seviye1: number }; adimlar: StatikAdim[]; }
export interface OfflineReport { ready: boolean; checks: { check: string; ok: boolean; detail: unknown }[]; }

// Competition centre (/api/officialpkg/merkez) — real files only; scores are LOCAL ESTIMATES
export interface ImErr { n_grid: number; route_m: number | null; time_s: number | null; speed_kn: number | null; }
export interface KriterSenaryo {
  senaryo_id: string; grafik: string;
  hatalar: Record<"ai" | "ai_raw" | "baseline", ImErr>;
  guvenlik: Record<"ai" | "ai_raw" | "baseline", Partial<OfficialRules> & { sure_s?: number }>;
  kriter_1_3: Record<"ai" | "ai_raw", { "1_rota": number | null; "2_zaman": number | null; "3_hiz": number | null; gecerli: boolean; not: string }>;
}
export interface EvalAgg { [k: string]: number | undefined; }
export interface MerkezModel {
  name: string | null; algo: string | null; variant: string | null; val: Record<string, number> | null; val_persistence: Record<string, number> | null;
  closed_loop_val: Record<string, number> | null; fit_s: number | null; infer_ms_batch15: number | null; sha256: string | null; seed: number | null;
}
export interface Merkez {
  kriterler: { not: string; formul: string; senaryolar: KriterSenaryo[] } | null;
  teslim: { ozet: { senaryolar?: string[]; sure_sn_ilk_calisma?: number; determinizm?: unknown; calistir_rc?: number;
    zip?: { dosya?: number; butunluk?: boolean; klasorler?: string[] } } | null;
    zip_var: boolean; zip_mb: number | null; kontrol_raporu: string | null; yerel_denetim: string | null; };
  modeller: MerkezModel[]; secili: { name: string; selected_by: string } | null;
  veri_seti: { version?: string; rows?: number; features?: string[] } | null;
  degerlendirmeler: Record<string, Record<string, EvalAgg> | null>;
}
