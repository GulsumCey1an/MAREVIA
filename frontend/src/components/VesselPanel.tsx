import type { VesselState, VizFrame } from "../api/types";
import { fmt } from "../geo";

export function VesselPanel({ vessel, frame }: { vessel: VesselState | null; frame: VizFrame | null }) {
  if (!frame) return <section className="card"><h3>Gemi</h3><div className="empty">Senaryo yüklenmedi.</div></section>;
  if (!vessel) return <section className="card"><h3>Gemi</h3><div className="empty">Gemi seçin.</div></section>;
  const risks = frame.risks.filter((r) => r.vessel_id === vessel.vessel_id);
  return (
    <section className="card">
      <h3>{vessel.is_own_ship ? "Kendi Gemi" : "Hedef"} · <span className="accent">{vessel.name ?? vessel.vessel_id}</span></h3>
      <div className="grid4">
        <div className="kv"><label>MMSI/ID</label><b className="mono">{vessel.vessel_id}</b></div>
        <div className="kv"><label>SOG kn</label><b className="mono">{fmt(vessel.sog_kn)}</b></div>
        <div className="kv"><label>COG °</label><b className="mono">{fmt(vessel.cog_deg)}</b></div>
        <div className="kv"><label>HDG °</label><b className="mono">{fmt(vessel.heading_deg)}</b></div>
        <div className="kv"><label>ENLEM</label><b className="mono">{vessel.lat.toFixed(5)}</b></div>
        <div className="kv"><label>BOYLAM</label><b className="mono">{vessel.lon.toFixed(5)}</b></div>
        <div className="kv"><label>LOA × B m</label><b className="mono">{fmt(vessel.dims?.length_m, 0)} × {fmt(vessel.dims?.beam_m, 0)}</b></div>
        <div className="kv"><label>DRAFT m</label><b className="mono">{fmt(vessel.dims?.draught_m)}</b></div>
      </div>
      <div className="maprisk">
        {risks.length === 0
          ? <span className="ok">Harita kontrolü: kara/derinlik/engel ihlali yok</span>
          : risks.map((r, i) => <div key={i} className={`lvl lvl-${r.level}`}>{r.level.toUpperCase()} · {r.message}</div>)}
      </div>
    </section>
  );
}
