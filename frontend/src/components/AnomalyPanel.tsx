import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Anomalies, AnomalyEvent, OfficialDataset, OfficialDay, SessionInfo } from "../api/types";

const TYPE_TR: Record<string, string> = {
  position_jump: "Konum sıçraması", ais_gap: "AIS sessizliği", speed_limit: "Hız sınırı (>10 kn)", sog_inconsistent: "SOG tutarsızlığı",
  heading_cog_mismatch: "Pruva/COG farkı", unexpected_stop: "Kanalda duruş", static_inconsistent: "Statik veri tutarsız",
  transit_speed_outlier: "Aykırı geçiş hızı",
};
const utc = (t: number | null) => (t == null ? "—" : new Date(t * 1000).toISOString().slice(11, 16));

// BONUS: explainable rule-based AIS anomaly detection on official data.
export function AnomalyPanel({ info, onShow, onError }: {
  info: SessionInfo | null; onShow: (ev: AnomalyEvent[] | null) => void; onError: (e: unknown) => void;
}) {
  const [sets, setSets] = useState<OfficialDataset[] | null>(null);
  const [days, setDays] = useState<OfficialDay[] | null>(null);
  const [ds, setDs] = useState("");
  const [date, setDate] = useState(String(info?.meta?.date ?? ""));
  const [res, setRes] = useState<Anomalies | null>(null);
  const [busy, setBusy] = useState(false);
  const [only, setOnly] = useState<string | null>(null);
  const [windowOnly, setWindowOnly] = useState(true);

  useEffect(() => { api.official().then((l) => { setSets(l); const d = l.find((x) => x.ingested_days > 0); if (d) setDs(d.dataset_id); }).catch(onError); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (ds) api.days(ds).then((d) => { setDays(d); setDate((x) => x || d[0]?.date || ""); }).catch(onError); }, [ds]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (info?.meta?.date) setDate(String(info.meta.date)); }, [info?.session_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const t0 = Number(info?.meta?.t0_unix ?? NaN), t1 = Number(info?.meta?.t1_unix ?? NaN);
  const sessionDay = info?.meta?.date === date && !Number.isNaN(t0);
  const filtered = (res?.events ?? []).filter((e) => (!only || e.type === only) &&
    (!windowOnly || !sessionDay || (e.t_end ?? 0) >= t0 - 600 && (e.t_start ?? 0) <= t1 + 600));
  useEffect(() => { onShow(res ? filtered : null); }, [res, only, windowOnly, info?.session_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async () => {
    setBusy(true);
    try { setRes(await api.anomalies(ds, date)); } catch (e) { onError(e); } finally { setBusy(false); }
  };

  return (
    <div className="panel-body">
      <h3>Anomali tespiti <span className="badge neutral">BONUS</span></h3>
      <p className="hint">Kural tabanlı ve açıklanabilir (eğitilmiş model yok). Her olay; kural, ölçülen değer, konum ve zamanla verilir. Eşikler varsayımdır.</p>
      {sets?.length === 0 && <div className="empty">Resmî veri yok.</div>}
      {days && (
        <>
          <label className="lbl">Tarih (UTC)</label>
          <select value={date} onChange={(e) => { setDate(e.target.value); setRes(null); }}>
            {days.map((d) => <option key={d.date} value={d.date}>{d.date}{info?.meta?.date === d.date ? " · yüklü oturum" : ""}</option>)}
          </select>
          <button className="primary" disabled={busy || !date} onClick={run}>{busy ? "Hesaplanıyor…" : "Anomalileri tespit et"}</button>
        </>
      )}
      {res && (
        <>
          <div className="anom-counts">
            <button className={!only ? "on" : ""} onClick={() => setOnly(null)}>Tümü {res.events.length}</button>
            {Object.entries(res.counts).map(([k, n]) => (
              <button key={k} className={only === k ? "on" : ""} title={res.rules[k]} onClick={() => setOnly(k)}>{TYPE_TR[k] ?? k} {n}</button>))}
          </div>
          {sessionDay && <label className="chk small"><input type="checkbox" checked={windowOnly} onChange={(e) => setWindowOnly(e.target.checked)} />
            Yalnızca yüklü oturumun zaman penceresi (±10 dk)</label>}
          <div className="tlist">
            {filtered.slice(0, 200).map((e, i) => (
              <div key={i} className={`trow sev-${e.severity}`} title={e.rule}>
                <div className="row-between"><b>{TYPE_TR[e.type] ?? e.type}</b><span className="mono small">#{e.track_id} · {utc(e.t_start)}–{utc(e.t_end)}</span></div>
                <div className="small">{e.detail}</div>
                <div className="dim small">{e.type_class ?? "—"}{e.length_m ? ` · ${Math.round(e.length_m)} m` : ""} · önem: {e.severity}</div>
              </div>))}
          </div>
          {filtered.length > 200 && <p className="hint">İlk 200 olay listelendi; haritada tümü ({filtered.length}) gösterilir.</p>}
          <p className="hint">{res.notice}</p>
        </>
      )}
    </div>
  );
}
