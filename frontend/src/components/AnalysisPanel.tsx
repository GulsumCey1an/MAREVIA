import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AuditItem, Comparison, Metrics, ParamInfo, SessionInfo, TimelinePoint, VizFrame, WhatIf } from "../api/types";
import { fmt, mmss } from "../geo";
import { ACTION_TR, PredChart } from "./CaptainPanel";
import { waitJob } from "./RealDataPanel";

type Tab = "timeline" | "compare" | "whatif" | "audit" | "params";

const METRIC_ROWS: [string, string, string, string][] = [
  ["min_distance_m", "Min. mesafe", "m", "Kendi gemi ile herhangi bir hedef arasındaki en küçük merkez-merkez mesafe"],
  ["min_domain_index", "Min. domen indeksi", "", "<1: hedef emniyet domenine girdi; küçük = daha kötü"],
  ["critical_risk_s", "Kritik risk süresi", "sn", "Risk skoru ≥0.8 olan toplam süre"],
  ["high_risk_s", "Yüksek risk süresi", "sn", "Risk skoru ≥0.5 olan toplam süre"],
  ["collision_events", "Çatışma (gövde teması)", "", "Gövde poligonları kesişti (pilot/römorkör/liman teknesi hariç; onlar ayrı satırda)"],
  ["service_craft_contacts", "Hizmet teknesi teması", "", "AIS tip 50/52/53 (pilot, römorkör, liman teknesi) ile gövde teması: gerçekte tankere yanaşırlar; tarihsel trafik tepki vermez"],
  ["uncertain_contacts", "Belirsiz temas", "", "Konumu eski/veri boşluğu tahmini olan hedefle gövde örtüşmesi: kanıt değildir, çatışma sayılmaz"],
  ["min_distance_non_service_m", "Min. mesafe (hizmet/eski hariç)", "m", "Pilot/römorkör/liman teknesi ve eski verili hedefler hariç en küçük mesafe"],
  ["near_miss_events", "Yakın geçiş", "", "Domen indeksi kritik eşiğin altına indi"],
  ["route_deviation_max_m", "Maks. rota sapması", "m", "Plan/kayıtlı izden en büyük yanal sapma"],
  ["route_completed_t_s", "Geçiş süresi", "sn", "Rotanın sonuna ulaşma zamanı (— = ulaşmadı)"],
  ["manoeuvre_changes", "Karar değişikliği", "", "Seçilen manevranın değiştiği an sayısı"],
  ["emergencies", "Acil manevra", "", "Tam sancak + tornistan seçilme sayısı"],
];

function RiskTimeline({ data, now }: { data: TimelinePoint[]; now: number }) {
  if (!data.length) return <div className="empty">Henüz zaman çizelgesi yok: simülasyonu oynatın.</div>;
  const W = 600, H = 110, T = Math.max(data[data.length - 1].t, now, 1);
  const pts = data.map((p) => `${(p.t / T) * W},${H - p.max_risk * (H - 6)}`).join(" ");
  const maxR = Math.max(...data.map((p) => p.min_range_m ?? 0), 1);
  const rng = data.filter((p) => p.min_range_m != null).map((p) => `${(p.t / T) * W},${H - (p.min_range_m! / maxR) * (H - 6)}`).join(" ");
  return (
    <svg className="chart big" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Risk zaman çizelgesi">
      <rect x="0" y="0" width={W} height={H * 0.2} className="band-crit" />
      <rect x="0" y={H * 0.2} width={W} height={H * 0.3} className="band-high" />
      <polyline points={rng} className="line2" />
      <polyline points={pts} className="line" />
      <line x1={(now / T) * W} x2={(now / T) * W} y1="0" y2={H} className="now" />
    </svg>
  );
}

const mv = (m: Metrics | null | undefined, k: string) => {
  const v = m?.[k];
  return v == null ? "—" : typeof v === "number" ? (k.endsWith("_s") && k !== "critical_risk_s" && k !== "high_risk_s" ? mmss(v) : fmt(v, k.includes("index") ? 2 : 0)) : String(v);
};

export function AnalysisPanel({ frame, info, onWhatIf, onError }: {
  frame: VizFrame | null; info: SessionInfo | null; onWhatIf: (w: WhatIf | null) => void; onError: (e: unknown) => void;
}) {
  const [tab, setTab] = useState<Tab>("timeline");
  const [tl, setTl] = useState<TimelinePoint[]>([]);
  const [audit, setAudit] = useState<AuditItem[] | null>(null);
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [cmpBusy, setCmpBusy] = useState<string | null>(null);
  const [wi, setWi] = useState<WhatIf | null>(null);
  const [off, setOff] = useState(10);
  const [spd, setSpd] = useState<string>("");
  const [params, setParams] = useState<Record<string, unknown> | null>(null);
  const t = frame?.t ?? 0;
  const sid = info?.session_id;

  useEffect(() => { setCmp(null); setWi(null); onWhatIf(null); setAudit(null); setParams(null); }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!frame) return;
    if (tab === "timeline") api.timeline().then((r) => setTl(r.timeline)).catch(() => { /* transient */ });
    if (tab === "audit") api.audit().then((r) => setAudit(r.items)).catch(() => { /* transient */ });
    if (tab === "params" && !params) api.params().then(setParams).catch(onError);
  }, [tab, Math.floor(t / 10), sid]); // eslint-disable-line react-hooks/exhaustive-deps

  const runCompare = async () => {
    setCmpBusy("başlatılıyor");
    try { setCmp(await waitJob(await api.compare(), (p) => setCmpBusy(p || "çalışıyor"))); } catch (e) { onError(e); } finally { setCmpBusy(null); }
  };
  const runWhatIf = async () => {
    try { const w = await api.whatif(off, spd === "" ? null : Number(spd)); setWi(w); onWhatIf(w); } catch (e) { onError(e); }
  };

  if (!frame) return <div className="analysis"><div className="empty pad">Oturum yüklenince analiz araçları burada görünür.</div></div>;
  return (
    <div className="analysis">
      <div className="tabs small-tabs">
        {([["timeline", "Risk zaman çizelgesi"], ["compare", "AI vs yardımsız"], ["whatif", "What-if"], ["audit", "Denetim izi"], ["params", "Parametreler / Rapor"]] as [Tab, string][]).map(([k, l]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>))}
      </div>
      <div className="analysis-body">
        {tab === "timeline" && (
          <>
            <RiskTimeline data={tl} now={t} />
            <p className="hint"><span className="sw-line accent" /> maks. risk skoru (0–1, olasılık değil) · <span className="sw-line dimline" /> en yakın hedef mesafesi (ölçekli) ·
              kırmızı bant = kritik (≥0.8), turuncu = yüksek (≥0.5).</p>
          </>
        )}
        {tab === "compare" && (
          <>
            <div className="row-between">
              <span className="hint">Aynı başlangıç koşulları, aynı trafik ve aynı metrik koduyla {info?.origin === "official" ? "tarihsel kayıt, yardımsız ve AI destekli" : "yardımsız ve AI destekli"} koşular.</span>
              <button className="primary" disabled={!!cmpBusy} onClick={runCompare}>{cmpBusy ? `Çalışıyor… ${cmpBusy}` : "Karşılaştırmayı çalıştır"}</button>
            </div>
            {cmp && (
              <>
                <table className="metrics">
                  <thead><tr><th>Metrik</th>{cmp.variants.map((v) => <th key={v.label}>{v.label}</th>)}</tr></thead>
                  <tbody>{METRIC_ROWS.map(([k, l, u, tip]) => (
                    <tr key={k} title={tip}><td>{l} {u && <span className="dim">{u}</span>}</td>{cmp.variants.map((v) => <td key={v.label} className="mono">{mv(v.metrics, k)}</td>)}</tr>))}
                  </tbody>
                </table>
                <p className="hint">{cmp.fairness}</p>
                <ul className="unc">{cmp.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul>
                {cmp.saved_as && <p className="hint">Kaydedildi: <code>data/derived/reports/{cmp.saved_as}</code></p>}
              </>
            )}
          </>
        )}
        {tab === "whatif" && (
          <>
            <div className="wi-form">
              <label>Rota ofseti <input type="number" step={5} min={-60} max={60} value={off} onChange={(e) => setOff(Number(e.target.value))} />°</label>
              <label>Hız <input type="number" step={1} min={0} max={20} placeholder="plan" value={spd} onChange={(e) => setSpd(e.target.value)} /> kn</label>
              <button className="primary" onClick={runWhatIf}>Tahmin et</button>
              {wi && <button onClick={() => { setWi(null); onWhatIf(null); }}>Temizle</button>}
            </div>
            {wi && (
              <>
                <table className="metrics"><thead><tr><th>Plan</th><th>Min. domen</th><th>Min. mesafe m</th><th>Harita</th><th>Öngörülen risk</th></tr></thead>
                  <tbody>{wi.plans.map((p) => (
                    <tr key={p.label}><td>{p.label}</td><td className="mono">{fmt(p.min_domain_index, 2)}</td><td className="mono">{fmt(p.min_dist_m, 0)}</td>
                      <td className="small">{p.map.hazard == null ? "BİLİNMİYOR" : p.map.hazard ? "TEHLİKE" : `bilinen %${(p.map.known_fraction * 100).toFixed(0)}`}</td>
                      <td style={{ width: 160 }}><PredChart data={p.timeline} h={30} /></td></tr>))}
                  </tbody></table>
                <p className="hint">{wi.assumptions} Haritada kesikli çizgiler tahmini izlerdir (karşı-olgusal, gerçekleşmemiştir).</p>
              </>
            )}
          </>
        )}
        {tab === "audit" && (
          audit === null ? <div className="loading">Yükleniyor…</div> : audit.length === 0 ? <div className="empty">Henüz kayıt yok.</div> : (
            <table className="audit"><thead><tr><th>t</th><th>Tür</th><th>Ayrıntı</th></tr></thead>
              <tbody>{[...audit].reverse().slice(0, 200).map((a, i) => (
                <tr key={i}><td className="mono">{mmss(a.t)}</td><td>{a.type}</td>
                  <td className="small">{a.type === "decision" ? `${ACTION_TR[String(a.action)] ?? a.action} — ${String(a.reason ?? a.selected_reason ?? "")}` :
                    Object.entries(a).filter(([k]) => k !== "t" && k !== "type").map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</td></tr>))}
              </tbody></table>)
        )}
        {tab === "params" && (
          <>
            <div className="row-between">
              <span className="hint">Her parametrenin kaynağı: <b>measured_ais</b> (resmî AIS'ten ölçülen), <b>ais_static</b> (gemi statik verisi), <b>assumed</b> (varsayım).</span>
              <span className="actions">
                <a className="btn" href={api.reportUrl("md")} download>Rapor (MD)</a>
                <a className="btn" href={api.reportUrl("json")} download>Rapor (JSON)</a>
              </span>
            </div>
            {info && (
              <table className="metrics"><thead><tr><th>Parametre</th><th>Değer</th><th>Kaynak</th><th>Not</th></tr></thead>
                <tbody>{Object.entries(info.own.params as Record<string, ParamInfo>).map(([k, p]) => (
                  <tr key={k}><td className="mono small">{k}</td><td className="mono">{fmt(p.value, 4)}</td><td><span className={`src src-${p.source}`}>{p.source}</span></td><td className="dim small">{p.note}</td></tr>))}
                </tbody></table>
            )}
            {params?.domain != null && <p className="hint mono">domen: {JSON.stringify(params.domain)}</p>}
          </>
        )}
      </div>
    </div>
  );
}
