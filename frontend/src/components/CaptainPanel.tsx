import { useRef } from "react";
import type { CaptainDecision, PredPoint, VizFrame } from "../api/types";
import { fmt } from "../geo";
import { SAFETY_TR } from "../ui";

export const ACTION_TR: Record<string, string> = {
  keep_course: "Rota ve hızı koru", resume_route: "Rotaya dön", alter_starboard: "Sancağa dön", alter_port: "İskeleye dön",
  slow_down: "Yavaşla", alter_starboard_slow: "Sancağa dön + yavaşla", alter_port_slow: "İskeleye dön + yavaşla",
  emergency: "ACİL: tam sancak + tam yol tornistan", insufficient_data: "Veri yetersiz",
  hold_no_better_option: "DAHA İYİ SEÇENEK YOK — rota/hız korunuyor · operatör müdahalesi gerekli",
};
const FACTOR_TR: Record<string, string> = {
  own_data: "Kendi gemi verisi", target_data: "Hedef verisi", map: "Harita kapsamı",
};
export const RULE_TIP: Record<string, string> = {
  "COLREG-2": "Sorumluluk; yakın tehlikede kurallardan sapma", "COLREG-5": "Gözcülük", "COLREG-6": "Emniyetli hız",
  "COLREG-7": "Çatışma riski", "COLREG-8": "Çatışmadan kaçınma eylemi", "COLREG-9": "Dar kanallar (9(b): <20 m tekne engel olmaz)",
  "COLREG-10": "Trafik ayırım düzenleri", "COLREG-13": "Yetişme", "COLREG-14": "Baş başa durum", "COLREG-15": "Kesişme",
  "COLREG-16": "Yol veren geminin eylemi", "COLREG-17": "Yol hakkı olan geminin eylemi",
};

export function PredChart({ data, h = 70 }: { data: PredPoint[]; h?: number }) {
  if (!data.length) return null;
  const W = 360, T = data[data.length - 1].tau || 1;
  const pts = data.map((p) => `${(p.tau / T) * W},${h - p.risk * (h - 4)}`).join(" ");
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${h}`} preserveAspectRatio="none" role="img" aria-label="Öngörülen risk">
      <rect x="0" y="0" width={W} height={h * 0.2} className="band-crit" />
      <rect x="0" y={h * 0.2} width={W} height={h * 0.3} className="band-high" />
      <polyline points={pts} className="line" />
    </svg>
  );
}

export function CaptainPanel({ frame, simple }: { frame: VizFrame | null; simple?: boolean }) {
  const d: CaptainDecision | null | undefined = frame?.captain;
  const off = frame && !d;
  // alert grouping (no hiding): remember when each warning kind first appeared in the current continuous episode
  const seen = useRef<Map<string, number>>(new Map());
  const now = frame?.t ?? 0;
  const keyOf = (w: string) => w.split(":")[0];
  const active = new Set((d?.warnings ?? []).map(keyOf));
  for (const k of [...seen.current.keys()]) if (!active.has(k) || now < (seen.current.get(k) ?? 0)) seen.current.delete(k);
  for (const k of active) if (!seen.current.has(k)) seen.current.set(k, now);
  return (
    <section className="card captain">
      <h3>AI Kaptan Kararı {d?.advisory_only && <span className="tag tag-partial" title="Tarihsel replay: kayıtlı gemi bu öneriyi izlemedi">DANIŞMAN</span>}</h3>
      {!frame && <div className="empty">Oturum yüklenmedi.</div>}
      {off && <div className="empty">AI kaptan kapalı (yardımsız temel çizgi). Açmak için kontrol çubuğundaki “AI” düğmesini kullanın.</div>}
      {d && (
        <>
          {d.safety_status && (
            <div className={`safety safety-${d.safety_status}`} title={SAFETY_TR[d.safety_status]?.[1]}>
              <b>{SAFETY_TR[d.safety_status]?.[0] ?? d.safety_status}</b>
              <span className="small">{d.safety_note ?? SAFETY_TR[d.safety_status]?.[1]}
              </span>
              <span className="small dim" title="Domen indeksi: ufuk boyunca öngörülen en küçük (mesafe / emniyet domeni yarıçapı). 1'in altı domen ihlali, 0.5'in altı kritik. Temas veya harita tehlikesi öngörülen seçenekler 'en iyi' hesabına alınmaz.">
                Seçilen plan min domen indeksi <b>{fmt(d.selected_clearance_index, 2)}</b> ·
                tehlikesiz en iyi seçenek {d.best_clearance_index == null ? "YOK" : <b>{fmt(d.best_clearance_index, 2)}</b>} ·
                {" "}{d.n_options_hazard_free ?? "?"}/{d.n_options} seçenek temas/harita tehlikesiz</span>
            </div>
          )}
          {d.warnings.filter((w) => !w.startsWith("GÜVENLİ SEÇENEK YOK")).map((w, i) => {
            const since = seen.current.get(keyOf(w)) ?? now; const dur = now - since;
            return <div key={i} className={`alert ${dur > 10 ? "continuing" : ""}`}>
              <span className="tag">{dur > 10 ? `DEVAM EDİYOR · t=${fmt(since, 0)} s'den beri (${fmt(dur, 0)} s)` : "YENİ"}</span> {w}</div>; })}
          <div className={`decision act-${d.action}`}>
            <b>{ACTION_TR[d.action] ?? d.action}</b>
            <span className="mono">{d.course_offset_deg ? `${d.course_offset_deg > 0 ? "+" : ""}${d.course_offset_deg}°` : ""}
              {d.target_heading_deg != null && ` → ${fmt(d.target_heading_deg, 0)}°`}{d.target_sog_kn != null && ` · ${fmt(d.target_sog_kn)} kn`}</span>
          </div>
          <dl className="expl">
            <dt title="Değerlendirme menzilindeki en riskli hedefler">Durum</dt><dd>{d.situation}</dd>
            <dt title="Plan korunursa öngörülen sonuç">Neden önemli</dt><dd>{d.why_it_matters}</dd>
            <dt>Seçim gerekçesi</dt><dd>{d.selected_reason}</dd>
            <dt>Kurallar</dt>
            <dd className="rules">{d.rules.map((r) => <span key={r} className="rule" title={RULE_TIP[r] ?? r}>{r.replace("COLREG-", "K")}</span>)}</dd>
          </dl>
          {d.rejected.length > 0 && (
            <details open={!simple}>
              <summary>Reddedilen seçenekler ({d.rejected.length})</summary>
              <table><tbody>{d.rejected.map((r, i) => (
                <tr key={i}><td>{r.label}</td><td className="dim">{r.reason}</td><td className="mono">{r.cost == null ? "—" : fmt(r.cost)}</td></tr>))}
              </tbody></table>
            </details>
          )}
          <div className="row-between">
            <span className="small dim" title="Kendi gemi verisi, hedef verisi ve harita kapsamından türetilen göstergeler. İstatistiksel olarak kalibre edilmemiştir; bir olasılık ya da doğruluk yüzdesi DEĞİLDİR.">
              Veri göstergeleri <span className="tag">kalibre değil · olasılık değil</span></span>
            <span className="small dim">t={fmt(d.t, 0)} s</span>
          </div>
          {<div className="factors">{Object.entries(d.confidence_factors).map(([k, v]) => (
            <div key={k} title={FACTOR_TR[k] ?? k}><label>{FACTOR_TR[k] ?? k}</label><div className="bar"><div style={{ width: `${v * 100}%` }} /></div></div>))}
          </div>}
          {d.prediction.length > 0 && (<><label className="lbl">Seçilen plan için öngörülen risk (8 dk)</label><PredChart data={d.prediction} /></>)}
          {d.uncertainties.length > 0 && <ul className="unc">{d.uncertainties.map((u, i) => <li key={i}>{u}</li>)}</ul>}
        </>
      )}
    </section>
  );
}
