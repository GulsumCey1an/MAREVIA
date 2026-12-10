import type { TargetAssessment, VizFrame } from "../api/types";

const ENC_TR: Record<string, string> = {
  head_on: "Baş başa", crossing_give_way: "Kesişme · yol ver", crossing_stand_on: "Kesişme · yol hakkı", overtaking: "Yetişen",
  overtaken: "Yetişilen", stationary: "Durağan", unknown: "Bilinmiyor", none: "—",
};
import { fmt, mmss, nm } from "../geo";

export function RiskPanel({ frame, onSelect }: { frame: VizFrame | null; onSelect: (id: string) => void }) {
  const names = new Map(frame?.vessels.map((v) => [v.vessel_id, v.name ?? v.vessel_id]) ?? []);
  const rows = [...(frame?.cpa ?? [])].sort((a, b) =>
    (a.diverging ? 1 : 0) - (b.diverging ? 1 : 0) || a.tcpa_s - b.tcpa_s);
  const ass = new Map<string, TargetAssessment>((frame?.assessments ?? []).map((a) => [a.target_id, a]));
  const counts = (frame?.risks ?? []).reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.level]: (acc[r.level] ?? 0) + 1 }), {});
  return (
    <section className="card grow">
      <h3>CPA / TCPA <span className="dim small">3 nm içindeki hedefler</span></h3>
      {!frame ? <div className="empty">Senaryo yüklenmedi.</div> : rows.length === 0 ? <div className="empty">Hedef yok.</div> : (
        <table className="cpa">
          <thead><tr><th>Hedef</th><th>Mesafe nm</th><th>Kerteriz °</th><th>CPA nm</th><th>TCPA</th>
            <th title="COLREG karşılaşma sınıfı ve kendi geminin rolü">Durum</th><th title="Sezgisel risk skoru 0–1 (olasılık değil)">Risk</th></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.target_id} className={c.diverging ? "div" : ""} onClick={() => onSelect(c.target_id)}>
              <td>{names.get(c.target_id)}</td>
              <td className="mono">{fmt(nm(c.range_m), 2)}</td>
              <td className="mono">{fmt(c.bearing_deg, 0)}</td>
              <td className="mono">{fmt(nm(c.cpa_m), 2)}</td>
              <td className="mono">{c.diverging ? "açılıyor" : mmss(c.tcpa_s)}</td>
              <td className="small" title={[ass.get(c.target_id)?.rules.join(", "), ass.get(c.target_id)?.note].filter(Boolean).join(" · ")}>
                {ENC_TR[ass.get(c.target_id)?.encounter ?? ""] ?? ass.get(c.target_id)?.encounter ?? ""}</td>
              <td><span className={`lvl lvl-${ass.get(c.target_id)?.risk_level ?? "none"}`}>{fmt(ass.get(c.target_id)?.risk_score, 2)}</span></td>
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
      <p className="hint">CPA/TCPA anlık sabit hız varsayımıyla; risk skoru CPA, TCPA ve emniyet domeninden türetilen sezgisel göstergedir (olasılık değil).
        Satıra tıklayınca hedef seçilir.</p>
    </section>
  );
}
