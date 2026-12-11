import type { TargetAssessment, VizFrame } from "../api/types";

import { fmt, mmss, nm } from "../geo";
import { ENC_TR, LEVEL_TR } from "../ui";

export function RiskPanel({ frame, onSelect, selected, limit }: { frame: VizFrame | null; onSelect: (id: string) => void; selected?: string | null; limit?: number }) {
  const names = new Map(frame?.vessels.map((v) => [v.vessel_id, v.name ?? v.vessel_id]) ?? []);
  const ass = new Map<string, TargetAssessment>((frame?.assessments ?? []).map((a) => [a.target_id, a]));
  const rows = [...(frame?.cpa ?? [])].sort((a, b) => (ass.get(b.target_id)?.risk_score ?? 0) - (ass.get(a.target_id)?.risk_score ?? 0) ||
    (a.diverging ? 1 : 0) - (b.diverging ? 1 : 0) || a.tcpa_s - b.tcpa_s).slice(0, limit ?? 999);
  const counts = (frame?.risks ?? []).reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.level]: (acc[r.level] ?? 0) + 1 }), {});
  return (
    <section className="card grow">
      <h3>CPA / TCPA <span className="dim small">3 nm içindeki hedefler · riske göre sıralı</span></h3>
      {!frame ? <div className="empty">Senaryo yüklenmedi.</div> : rows.length === 0 ? <div className="empty">Hedef yok.</div> : (
        <table className="cpa">
          <thead><tr><th>Hedef</th><th>Mesafe nm</th><th>Kerteriz °</th><th>CPA nm</th><th>TCPA</th>
            <th title="Rota boyunca en yakın geçiş (m): kendi tanker geçiş planını kıvrımlarıyla izlerken öngörülen en küçük mesafe. Risk skoru bunu kullanır.">Rota-CPA m</th>
            <th title="COLREG karşılaşma sınıfı ve kendi geminin rolü">Durum</th><th title="Sezgisel risk skoru 0–1 (olasılık değil)">Risk</th></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.target_id} className={`${c.diverging ? "div" : ""} ${selected === c.target_id ? "sel" : ""}`} onClick={() => onSelect(c.target_id)}>
              <td>{names.get(c.target_id)}</td>
              <td className="mono">{fmt(nm(c.range_m), 2)}</td>
              <td className="mono">{fmt(c.bearing_deg, 0)}</td>
              <td className="mono">{fmt(nm(c.cpa_m), 2)}</td>
              <td className="mono">{c.diverging ? "açılıyor" : mmss(c.tcpa_s)}</td>
              <td className="mono">{fmt(ass.get(c.target_id)?.predicted_min_dist_m, 0)}</td>
              <td className="small" title={[ass.get(c.target_id)?.rules.join(", "), ass.get(c.target_id)?.note].filter(Boolean).join(" · ")}>
                {ENC_TR[ass.get(c.target_id)?.encounter ?? ""] ?? ass.get(c.target_id)?.encounter ?? ""}</td>
              <td><span className={`lvl lvl-${ass.get(c.target_id)?.risk_level ?? "none"}`} title={LEVEL_TR[ass.get(c.target_id)?.risk_level ?? "none"]}>{fmt(ass.get(c.target_id)?.risk_score, 2)}</span></td>
            </tr>))}
          </tbody>
        </table>
      )}
      <h3>Risk olayları</h3>
      {frame && (
        <div className="riskcounts">
          {(["critical", "high", "medium", "unknown"] as const).map((l) => (
            <span key={l} className={`lvl lvl-${l}`}>{l.toUpperCase()} {counts[l] ?? 0}</span>))}
        </div>
      )}
      <p className="hint">CPA/TCPA: anlık rota ve hız korunursa (doğrusal). Rota-CPA: kendi tanker geçiş planını izlerse (kıvrımlar dâhil).
        Risk skoru 0–1 sezgisel göstergedir (olasılık değil). Satıra tıklayınca hedef seçilir ve haritada vurgulanır.</p>
    </section>
  );
}
