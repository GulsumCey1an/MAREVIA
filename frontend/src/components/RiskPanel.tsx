import type { VizFrame } from "../api/types";
import { fmt, mmss, nm } from "../geo";

export function RiskPanel({ frame, onSelect }: { frame: VizFrame | null; onSelect: (id: string) => void }) {
  const names = new Map(frame?.vessels.map((v) => [v.vessel_id, v.name ?? v.vessel_id]) ?? []);
  const rows = [...(frame?.cpa ?? [])].sort((a, b) =>
    (a.diverging ? 1 : 0) - (b.diverging ? 1 : 0) || a.tcpa_s - b.tcpa_s);
  const counts = (frame?.risks ?? []).reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.level]: (acc[r.level] ?? 0) + 1 }), {});
  return (
    <section className="card grow">
      <h3>CPA / TCPA <span className="dim small">sabit hız varsayımı</span></h3>
      {!frame ? <div className="empty">Senaryo yüklenmedi.</div> : rows.length === 0 ? <div className="empty">Hedef yok.</div> : (
        <table className="cpa">
          <thead><tr><th>Hedef</th><th>Mesafe nm</th><th>Kerteriz °</th><th>CPA nm</th><th>TCPA</th></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.target_id} className={c.diverging ? "div" : ""} onClick={() => onSelect(c.target_id)}>
              <td>{names.get(c.target_id)}</td>
              <td className="mono">{fmt(nm(c.range_m), 2)}</td>
              <td className="mono">{fmt(c.bearing_deg, 0)}</td>
              <td className="mono">{fmt(nm(c.cpa_m), 2)}</td>
              <td className="mono">{c.diverging ? "açılıyor" : mmss(c.tcpa_s)}</td>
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
      <p className="hint">Çarpışma risk skoru (COLREG bağlamlı) P2'de hesaplanacak; şu an yalnızca kesin CPA/TCPA geometrisi ve harita kontrolleri gösterilir.</p>
    </section>
  );
}
