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
  t: number; dt_s: number; duration_s: number; speed_factor: number; status: SimStatus; epoch_utc?: string | null;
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
export type SessionMode = "synthetic_sim" | "historical_replay" | "counterfactual";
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
  best_clearance_index?: number | null; n_options?: number;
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
export interface LocalLand { lat: number; lon: number; radius_m: number; polygons: { outer: [number, number][]; holes: [number, number][][] }[]; source: string; }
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
export interface Job<T = unknown> { id: string; kind: string; status: "running" | "done" | "error"; progress: string; result: T | null; error: string | null; seconds?: number; }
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
export interface Health { status: string; version: string; config_version: string; python: string; session: string | null; session_mode?: SessionMode | null; session_map: string | null; }
