// Mirrors backend/marevia/core/models.py — keep in sync.
export type DataOrigin = "official" | "upload" | "synthetic";

export interface VesselDimensions {
  length_m?: number | null; beam_m?: number | null; draught_m?: number | null;
}
export interface VesselState {
  vessel_id: string; t: number; lat: number; lon: number;
  sog_kn?: number | null; cog_deg?: number | null; heading_deg?: number | null;
  is_own_ship: boolean; name?: string | null; dims?: VesselDimensions | null; source: DataOrigin;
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
export interface VizFrame {
  t: number; clock: SimClockState; vessels: VesselState[]; cpa: CpaResult[]; risks: RiskEvent[];
  decisions: NavigationDecision[]; origin: DataOrigin;
}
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
export interface Health { status: string; version: string; config_version: string; python: string; session: string | null; session_map: string | null; }
