// Helpers for the official-scenario view: turn backend run results into the dashboard's VizFrame (no client-side
// physics or risk math — every number shown comes from the backend run).
import type { CpaResult, OfficialPolicy, OfficialRun, OfficialScenarioSummary, VesselState, VizFrame } from "./api/types";

export const POLICY_TR: Record<OfficialPolicy, [string, string]> = {
  ai: ["Eğitilmiş AI + güvenlik kalkanı", "Resmî veriden eğitilmiş model rota/hız önerir; deterministik kalkan önerinin ufuk boyunca karaya oturma/kapsam dışı/kritik yaklaşma üretip üretmediğini denetler."],
  ai_raw: ["Eğitilmiş AI (kalkansız)", "Yalnızca eğitilmiş model + fiziksel limitler. Kalkanın etkisini ölçmek için."],
  baseline: ["Yardımsız temel çizgi", "Resmî temel çizgi tanımı: hedef hız 9.1 kn, rota = eksen yönü − atan(e / 300 m), fiziksel limitler; model ve trafik farkındalığı yok."],
  recorded: ["Kayıtlı iz (gercek_iz)", "Gerçek geminin kaydı adım ızgarasına örneklenmiş hali. Yalnızca değerlendirme/karşılaştırma içindir; final senaryolarda bulunmayabilir."],
};

export const REASON_TR: Record<string, string> = {
  hull: "Model önerisi resmî kuralları sağlıyordu ama kısa ufukta gövdeler arası aralık (yöne göre dikdörtgen gövde, alt sınır) 25 m altına iniyordu; resmî kuralları da sağlayan en yakın seçenek uygulandı (mühendislik payı, resmî değil).",
  collision: "Model önerisi kısa ufukta (≤ 2 dk) ya resmî trafik konumuna 50 m + 30 m tampon içinde yaklaşıyor ; en yakın uygun seçenek uygulandı. 30 m tampon mühendislik varsayımıdır.",
  grounding: "Model önerisi ufuk içinde resmî yasak alana (kara veya DRVAL2 ≤ 10 m) ya da kapsam dışına giriyordu; en yakın uygun seçenek uygulandı.",
  traffic: "Model önerisi ufuk içinde bir hedefle öngörülen ayrımı kritik eşiğin altına düşürüyordu; en yakın uygun seçenek uygulandı.",
  traffic_advisory: "UYARI (danışma): model önerisi ufuk içinde bir hedefle öngörülen ayrımı ölçülmüş kritik mesafenin altına düşürüyor. Trafik payı validasyonda fayda göstermediği için zorlayıcı değil; öneri uygulandı. Hedefler reaktif değildir (varsayım).",
  no_admissible_action: "Değerlendirilen hiçbir seçenek tüm koşulları sağlamıyor; en az kötü seçenek uygulandı (güvenli değildir).",
  no_admissible_action_proposal_kept: "Değerlendirilen hiçbir seçenek tüm koşulları sağlamıyor; alternatifler anlamlı iyileşme sağlamadığı için model önerisi korundu (güvenli değildir).",
};

export function officialFrame(run: OfficialRun, step: number): VizFrame {
  const n = run.trajectory.length;
  const i = Math.max(0, Math.min(step, n - 1));
  const r = run.trajectory[i];
  const sc = run.scenario;
  const own: VesselState = {
    vessel_id: "OWN", t: r.t, lat: r.lat, lon: r.lon, sog_kn: r.sog, cog_deg: r.cog, heading_deg: r.cog, is_own_ship: true,
    name: `${sc.senaryo_id} tanker`, dims: { length_m: sc.gemi.length_m, beam_m: sc.gemi.beam_m, draught_m: sc.gemi.draft_m } as VesselState["dims"],
    source: "official", quality: run.policy === "recorded" ? "measured" : "simulated", ship_class: "tanker",
  };
  const fr = run.frames?.[Math.min(i, (run.frames?.length ?? 1) - 1)];
  // official CPA/TCPA (rules definition) for this step when available; same values as cpa_<id>.csv
  const offCpa = new Map<number, { cpa_nm: number; tcpa_sn: number }>();
  const tsStep = run.iz?.[i]?.ts;
  if (tsStep !== undefined) for (const c of run.cpa ?? []) if (c.ts === tsStep) offCpa.set(Number(c.track_id), c);
  const vessels: VesselState[] = [own];
  const cpa: CpaResult[] = [];
  for (const g of fr?.targets ?? []) {
    const id = `T${g.id}`;
    vessels.push({
      vessel_id: id, t: r.t, lat: g.lat_dr, lon: g.lon_dr, sog_kn: g.sog, cog_deg: g.cog, heading_deg: g.hdg ?? g.cog, is_own_ship: false,
      name: `İz ${g.id}`, dims: g.len ? ({ length_m: g.len, beam_m: g.beam ?? undefined } as VesselState["dims"]) : null, source: "official", ship_type: g.type,
      quality: g.age_s > 60 ? "stale" : "measured", age_s: g.age_s, track_id: String(g.id),
    });
    const oc = offCpa.get(g.id);
    const cpaM = oc ? oc.cpa_nm * 1852 : g.cpa_m, tcpa = oc ? oc.tcpa_sn : g.tcpa_s;
    cpa.push({ own_id: "OWN", target_id: id, t: r.t, range_m: g.range_m, bearing_deg: g.bearing_deg ?? 0, cpa_m: cpaM, tcpa_s: tcpa, diverging: tcpa < 0 });
  }
  const label = POLICY_TR[run.policy][0];
  return {
    t: r.t, origin: "official", mode: "official_scenario",
    clock: { t: r.t, dt_s: sc.adim_sn, duration_s: sc.bitis.max_sure_sn, speed_factor: 1, status: i >= n - 1 ? "finished" : "paused", epoch_utc: null },
    vessels, cpa, risks: [], decisions: [], captain: null,
    notice: `RESMİ SENARYO ${sc.senaryo_id} · ${label} · trafik senaryo dosyasındaki kayıtlardır (tepkisiz) · her adımda yalnızca o ana kadar gelmiş kayıtlar kullanılır`,
  };
}

/** Start-state preview of a selected (not yet computed) scenario: own tanker at baslangic, no traffic shown. */
export function previewFrame(sc: OfficialScenarioSummary): VizFrame {
  const b = sc.baslangic;
  const own: VesselState = {
    vessel_id: "OWN", t: 0, lat: b.lat, lon: b.lon, sog_kn: b.sog, cog_deg: b.cog, heading_deg: b.cog, is_own_ship: true,
    name: `${sc.senaryo_id} tanker`, dims: { length_m: sc.gemi.length_m, beam_m: sc.gemi.beam_m, draught_m: sc.gemi.draft_m } as VesselState["dims"],
    source: "official", quality: "measured", ship_class: "tanker",
  };
  return {
    t: 0, origin: "official", mode: "official_scenario",
    clock: { t: 0, dt_s: sc.adim_sn, duration_s: sc.bitis.max_sure_sn, speed_factor: 1, status: "paused", epoch_utc: null },
    vessels: [own], cpa: [], risks: [], decisions: [], captain: null,
    notice: `RESMİ SENARYO ${sc.senaryo_id} · başlangıç konumu · henüz hesaplanmadı: "Simülasyonu Başlat" ile hesaplayın`,
  };
}

export function runTracks(run: OfficialRun, step: number): GeoJSON.FeatureCollection {
  const done = run.trajectory.slice(0, step + 1).map((r) => [r.lon, r.lat]);
  const all = run.trajectory.map((r) => [r.lon, r.lat]);
  const feats: GeoJSON.Feature[] = [
    { type: "Feature", properties: { kind: "planned" }, geometry: { type: "LineString", coordinates: all } },
    { type: "Feature", properties: { kind: "done" }, geometry: { type: "LineString", coordinates: done.length > 1 ? done : all.slice(0, 2) } },
  ];
  const sh = run.trajectory[step]?.shield;
  if (sh?.pred_path?.length) feats.push({ type: "Feature", properties: { kind: "pred" }, geometry: { type: "LineString", coordinates: sh.pred_path.map(([la, lo]) => [lo, la]) } });
  return { type: "FeatureCollection", features: feats };
}

export const fmt = (v: unknown, d = 0) => (v === null || v === undefined || Number.isNaN(v as number) ? "—" : typeof v === "number" ? v.toFixed(d) : String(v));

/** Uygulanan karardan (bir önceki adıma göre) Türkçe eylem etiketi. Eşikler: rota ±1°, hız ±0,1 kn. */
export function actionLabel(dcog: number | null, dsog: number | null): string {
  if (dcog === null || dsog === null) return "Başlangıç";
  const p: string[] = [];
  if (dcog > 1) p.push("Sancağa dön"); else if (dcog < -1) p.push("İskeleye dön");
  if (dsog > 0.1) p.push("Hızlan"); else if (dsog < -0.1) p.push("Yavaşla");
  return p.length ? p.join(" + ") : "Rotayı koru";
}
