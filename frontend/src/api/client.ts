import type {
  Anomalies, BasemapValidation, DemoStep, LocalLand, VersionInfo,
  AuditItem, Comparison, DatasetInfo, Health, Heatmap, Job, MapLayers, OfficialDataset, OfficialDay, ScenarioEntry, SchemaReport,
  SessionInfo, SimClockState, OfficialScenarioSummary, OfficialRun, OfficialRunSummary, OfficialModelInfo, OfflineReport, OfficialPolicy, TankerRow, TimelinePoint, ValidationReport, VizFrame, WhatIf, Merkez, Statik } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, { ...init, headers: init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : undefined });
  } catch {
    throw new ApiError(0, "Backend'e ulaşılamıyor (127.0.0.1:8000)");
  }
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* keep */ }
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

const enc = encodeURIComponent;
const post = <T>(path: string, body: unknown = {}) => req<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  offScenarios: () => req<OfficialScenarioSummary[]>("/api/officialpkg/scenarios"),
  offMapLayers: () => req<MapLayers>("/api/officialpkg/maplayers"),
  offAxis: () => req<GeoJSON.Feature>("/api/officialpkg/axis"),
  offRun: (scenario: string, policy: OfficialPolicy) => post<Job<unknown>>("/api/officialpkg/run", { scenario, policy }),
  offGetRun: (scenario: string, policy: OfficialPolicy) => req<OfficialRun>(`/api/officialpkg/run?scenario=${enc(scenario)}&policy=${enc(policy)}`),
  offRuns: () => req<OfficialRunSummary[]>("/api/officialpkg/runs"),
  offModel: () => req<OfficialModelInfo>("/api/officialpkg/model"),
  offOffline: () => req<OfflineReport>("/api/officialpkg/offline"),
  offUpload: (file: File) => { const fd = new FormData(); fd.append("file", file); return req<OfficialScenarioSummary>("/api/officialpkg/scenarios/upload", { method: "POST", body: fd }); },
  health: () => req<Health>("/api/health"),
  merkez: () => req<Merkez>("/api/officialpkg/merkez"),
  offStatik: (scenario: string, policy: OfficialPolicy) => req<Statik>(`/api/officialpkg/statik?scenario=${enc(scenario)}&policy=${enc(policy)}`),
  veriAnalizi: () => req<Record<string, any>>("/api/officialpkg/veri_analizi"),
  finaller: () => req<Record<string, any>>("/api/officialpkg/finaller"),
  datasets: () => req<DatasetInfo[]>("/api/datasets"),
  schema: (ds: string, file: string) => req<SchemaReport>(`/api/datasets/${enc(ds)}/schema?file=${enc(file)}`),
  normalize: (ds: string, file: string) => post<ValidationReport>(`/api/datasets/${enc(ds)}/normalize?file=${enc(file)}`),
  report: (ds: string, file: string) => req<ValidationReport>(`/api/datasets/${enc(ds)}/report?file=${enc(file)}`),
  tracks: (ds: string, file: string) => req<GeoJSON.FeatureCollection>(`/api/datasets/${enc(ds)}/tracks?file=${enc(file)}`),
  mapLayers: (ds: string) => req<MapLayers>(`/api/maps/${enc(ds)}/layers`),
  scenarios: () => req<ScenarioEntry[]>("/api/scenarios"),
  load: (scenario_id: string, ai_enabled = true) => post<{ frame: VizFrame; map_dataset_id: string | null }>("/api/sim/load", { scenario_id, ai_enabled }),
  // ---- P2: official AIS ----
  official: () => req<OfficialDataset[]>("/api/official"),
  ingest: (ds: string) => post<Job>(`/api/official/${enc(ds)}/ingest`),
  quality: (ds: string) => req<Record<string, unknown>>(`/api/official/${enc(ds)}/quality`),
  profile: (ds: string) => req<Record<string, unknown>>(`/api/official/${enc(ds)}/profile`),
  days: (ds: string) => req<OfficialDay[]>(`/api/official/${enc(ds)}/days`),
  tankers: (ds: string, date: string, includeAll = false) =>
    req<{ date: string; tankers: TankerRow[]; gate_note: string }>(`/api/official/${enc(ds)}/days/${enc(date)}/tankers?include_all=${includeAll}`),
  replay: (body: { dataset_id: string; date: string; track_id: number; mode: string; ai_enabled: boolean;
    use_basemap?: boolean; current_set_deg?: number | null; current_kn?: number | null }) =>
    post<{ session: SessionInfo; frame: VizFrame; map_dataset_id: null }>("/api/replay/load", body),
  // ---- P3 ----
  basemap: () => req<GeoJSON.FeatureCollection & { properties?: Record<string, unknown> }>("/api/basemap"),
  officialLocal: (lat: number, lon: number, radius_m = 7000) => req<LocalLand>(`/api/officialpkg/local?lat=${lat}&lon=${lon}&radius_m=${radius_m}`),
  basemapLocal: (lat: number, lon: number, radius_m = 6000) => req<LocalLand>(`/api/basemap/local?lat=${lat}&lon=${lon}&radius_m=${radius_m}`),
  basemapValidation: (ds = "official.v1.0") => req<BasemapValidation>(`/api/basemap/validation?dataset_id=${enc(ds)}`),
  versions: () => req<VersionInfo[]>("/api/official/versions"),
  anomalies: (ds: string, date: string) => req<Anomalies>(`/api/official/${enc(ds)}/anomalies?date=${enc(date)}`),
  demoPlan: () => req<{ steps: DemoStep[]; note: string }>("/api/demo/plan"),
  job: <T>(id: string) => req<Job<T>>(`/api/jobs/${enc(id)}`),
  jobCancel: (id: string) => post<Job<unknown>>(`/api/jobs/${enc(id)}/cancel`, {}),
  // ---- P2: session analysis ----
  info: () => req<SessionInfo>("/api/sim/info"),
  setAi: (enabled: boolean) => post<SessionInfo>("/api/sim/ai", { enabled }),
  timeline: () => req<{ t: number; duration_s: number; timeline: TimelinePoint[] }>("/api/sim/timeline"),
  audit: () => req<{ t: number; count: number; items: AuditItem[]; log_file: string }>("/api/sim/audit"),
  route: () => req<GeoJSON.FeatureCollection>("/api/sim/route"),
  heatmap: () => req<Heatmap>("/api/sim/heatmap"),
  whatif: (offset_deg: number, speed_kn: number | null) => post<WhatIf>("/api/sim/whatif", { offset_deg, speed_kn }),
  params: () => req<Record<string, unknown>>("/api/sim/params"),
  compare: () => post<Job<Comparison>>("/api/sim/compare"),
  reportUrl: (format: "json" | "md") => `/api/sim/report?format=${format}`,
  play: (speed_factor?: number) => post<SimClockState>("/api/sim/play", { speed_factor }),
  pause: () => post<SimClockState>("/api/sim/pause"),
  step: (n: number) => post<VizFrame>("/api/sim/step", { n }),
  reset: () => post<VizFrame>("/api/sim/reset"),
  frame: () => req<VizFrame>("/api/sim/frame"),
  upload: (file: File, onProgress: (p: number) => void) =>
    new Promise<DatasetInfo>((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open("POST", "/api/datasets/upload");
      x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      x.onload = () => {
        let body: { detail?: string } & DatasetInfo;
        try { body = JSON.parse(x.responseText); } catch { return reject(new ApiError(x.status, "Geçersiz yanıt")); }
        x.status === 200 ? resolve(body) : reject(new ApiError(x.status, String(body.detail ?? x.statusText)));
      };
      x.onerror = () => reject(new ApiError(0, "Yükleme başarısız: ağ hatası"));
      const fd = new FormData();
      fd.append("file", file);
      x.send(fd);
    }),
};
