import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ScenarioEntry, VizFrame } from "../api/types";

export function ScenarioPanel({ onLoaded, onError }: {
  onLoaded: (f: VizFrame, mapDs: string | null) => void; onError: (e: unknown) => void;
}) {
  const [list, setList] = useState<ScenarioEntry[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = () => { setList(null); api.scenarios().then(setList).catch((e) => { setList([]); onError(e); }); };
  useEffect(refresh, []); // eslint-disable-line react-hooks/exhaustive-deps

  const load = async (id: string) => {
    setBusy(id);
    try { const r = await api.load(id); onLoaded(r.frame, r.map_dataset_id); } catch (e) { onError(e); } finally { setBusy(null); }
  };

  return (
    <div className="panel-body">
      <div className="row-between"><h3>Senaryolar</h3><button onClick={refresh}>Yenile</button></div>
      {list === null && <div className="loading">Senaryolar taranıyor…</div>}
      {list?.length === 0 && <div className="empty">Senaryo yok. Resmi senaryolar <code>data/official/&lt;sürüm&gt;/</code> altına eklenince listelenir.</div>}
      {list?.map((s) => (
        <div key={s.scenario_id} className={`scn st-${s.status}`}>
          <div className="scn-head">
            <span className={`badge origin-${s.origin}`}>{s.origin.toUpperCase()}</span>
            <b>{s.title}</b>
          </div>
          <div className="dim mono small">{s.scenario_id}</div>
          {s.status === "ok"
            ? <button className="primary" disabled={!!busy} onClick={() => load(s.scenario_id)}>{busy === s.scenario_id ? "Yükleniyor…" : "Yükle"}</button>
            : <p className="warn">Adaptör gerekli: {s.error}</p>}
        </div>
      ))}
      <p className="hint">P1: tüm gemiler sabit hız/rota ile ilerler. AI kaptan ve gemi dinamiği P2'de eklenecek.</p>
    </div>
  );
}
