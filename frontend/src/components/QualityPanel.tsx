import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { BasemapValidation, OfficialDataset } from "../api/types";

type Q = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const FLAG_TR: Record<string, string> = {
  ts_outside_window: "Zaman penceresi dışı", position_invalid: "Geçersiz/yok konum", sog_invalid: "Geçersiz SOG", cog_invalid: "Geçersiz COG",
  heading_invalid: "Geçersiz pruva", rot_saturated: "ROT doymuş (±127)", duplicate: "Kopya kayıt", conflict_same_ts: "Aynı zamanda çelişen konum",
  jump: "Fiziksel olmayan sıçrama", gap_before: ">10 dk boşluk sonrası", rot_invalid: "Geçersiz ROT",
};
const n = (v: unknown) => (typeof v === "number" ? v.toLocaleString("tr-TR") : "—");
const pct = (a: number, b: number) => (b ? `${((100 * a) / b).toFixed(2)}%` : "—");

export function QualityPanel({ onError }: { onError: (e: unknown) => void }) {
  const [sets, setSets] = useState<OfficialDataset[] | null>(null);
  const [q, setQ] = useState<Q | null>(null);
  const [prof, setProf] = useState<Q | null>(null);
  const [bv, setBv] = useState<BasemapValidation | null>(null);
  const [bvBusy, setBvBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.official().then(setSets).catch((e) => { setSets([]); onError(e); }); }, [onError]);
  const ds = sets?.find((s) => s.ingested_days > 0)?.dataset_id;
  useEffect(() => {
    if (!ds) return;
    api.quality(ds).then(setQ).catch((e) => setErr(String(e?.message ?? e)));
    api.profile(ds).then(setProf).catch(() => { /* optional */ });
  }, [ds]);

  if (sets === null) return <div className="panel-body"><div className="loading">Yükleniyor…</div></div>;
  if (!ds) return <div className="panel-body"><div className="empty">İçe aktarılmış resmî veri yok. “Gerçek AIS” sekmesinden içe aktarın.</div></div>;
  if (err) return <div className="panel-body"><div className="warn">{err}</div></div>;
  if (!q) return <div className="panel-body"><div className="loading">Kalite raporu hesaplanıyor (ilk seferde ~1 dk)…</div></div>;
  const tot = q.positions_total as number;
  const daily = (q.daily ?? []) as Q[];
  const maxP = Math.max(...daily.map((d) => d.positions), 1);
  return (
    <div className="panel-body quality">
      <div className="ds">
        <div className="row-between"><b>Harita hizalama doğrulaması</b>
          <button disabled={bvBusy} onClick={() => { setBvBusy(true); api.basemapValidation(ds).then(setBv).catch(onError).finally(() => setBvBusy(false)); }}>
            {bvBusy ? "Ölçülüyor…" : "Ölç"}</button></div>
        <p className="hint">OSM kıyı çizgisinin konum doğruluğu gerçek AIS ile ölçülür: hareket eden gemilerin (SOG ≥3 kn) ve tam geçiş yapan
          tankerlerin karaya düşen konum oranı.</p>
        {bv && <div className="small">Tanker geçiş konumu: <b className="mono">{n(bv.tanker_transit_fixes)}</b> · karada: <b className="mono">{n(bv.tanker_transit_fixes_on_land)}</b><br />
          Tüm hareketli konum: <b className="mono">{n(bv.moving_fixes)}</b> · karada: <b className="mono">{n(bv.moving_fixes_on_land)}</b> ({bv.moving_on_land_pct}%) ·
          {" "}{bv.days_sampled}/{bv.days_total} gün örneklendi<br /><span className="dim">{bv.interpretation}</span></div>}
      </div>
      <h3>Veri kalitesi · {ds}</h3>
      <div className="grid2">
        <div className="kv"><label>GÜN</label><b className="mono">{q.days} ({q.date_first} → {q.date_last})</b></div>
        <div className="kv"><label>DOSYA HATASI</label><b className={`mono ${q.files_error?.length ? "bad" : "ok"}`}>{q.files_error?.length ?? 0}</b></div>
        <div className="kv"><label>KONUM KAYDI</label><b className="mono">{n(tot)}</b></div>
        <div className="kv"><label>KULLANILABİLİR</label><b className="mono">{n(q.positions_usable)} ({pct(q.positions_usable, tot)})</b></div>
        <div className="kv"><label>TEKİL İZ</label><b className="mono">{n(q.unique_tracks)}</b></div>
        <div className="kv"><label>TEKİL TANKER İZİ</label><b className="mono">{n(q.unique_tanker_tracks)}</b></div>
        <div className="kv"><label>TAM GEÇİŞ (K'YE)</label><b className="mono">{n(q.transits_northbound_tanker?.complete_by_gates)}</b></div>
        <div className="kv"><label>KISMİ GEÇİŞ</label><b className="mono">{n(q.transits_northbound_tanker?.partial)}</b></div>
      </div>
      <label className="lbl">Günlük kayıt (kullanılabilir oran)</label>
      <div className="daily" title="Her çubuk bir gün; koyu kısım kullanılabilir kayıtlar">
        {daily.map((d) => (
          <div key={d.date} className="dbar" title={`${d.date}: ${n(d.positions)} kayıt, ${n(d.usable)} kullanılabilir, ${d.transits_complete} tam geçiş`}>
            <div style={{ height: `${(100 * d.positions) / maxP}%` }}><div style={{ height: `${(100 * d.usable) / Math.max(d.positions, 1)}%` }} /></div>
          </div>))}
      </div>
      <label className="lbl">Kalite bayrakları</label>
      <table><tbody>{Object.entries(q.flags as Record<string, number>).map(([k, v]) => (
        <tr key={k}><td>{FLAG_TR[k] ?? k}</td><td className="mono">{n(v)}</td><td className="mono dim">{pct(v, tot)}</td></tr>))}
      </tbody></table>
      <label className="lbl">Sentinel → “mevcut değil” (geçersiz sayılmadı)</label>
      <table><tbody>{Object.entries(q.sentinels_as_unavailable as Record<string, number>).map(([k, v]) => (
        <tr key={k}><td className="mono small">{k}</td><td className="mono">{n(v)}</td></tr>))}</tbody></table>
      <label className="lbl">Gemi tipi sınıfı (iz-gün)</label>
      <table><tbody>{Object.entries(q.ship_type_class_track_days as Record<string, number>).map(([k, v]) => (
        <tr key={k}><td>{k}</td><td className="mono">{n(v)}</td></tr>))}</tbody></table>
      {prof && prof.n_transits ? (
        <>
          <label className="lbl">Ölçülen tanker davranışı ({prof.n_transits} tam geçiş)</label>
          <table><tbody>
            {prof.sog_kn && <tr><td>SOG medyan / p99</td><td className="mono">{prof.sog_kn["0.5"]?.toFixed(1)} / {prof.sog_kn["0.99"]?.toFixed(1)} kn</td></tr>}
            {prof.abs_rot_deg_min && <tr><td>|ROT| p99</td><td className="mono">{prof.abs_rot_deg_min["0.99"]?.toFixed(1)} °/dk</td></tr>}
            {prof.accel_mps2 && <tr><td>dSOG/dt p05 / p95</td><td className="mono">{prof.accel_mps2["0.05"]?.toFixed(4)} / {prof.accel_mps2["0.95"]?.toFixed(4)} m/s²</td></tr>}
          </tbody></table>
        </>
      ) : null}
      <p className="hint">MMSI ve gemi adı veride yok; izler takma kimliklidir (track_id). Ham dosyalar değiştirilmez; özetler <code>data/derived/</code> altındadır.</p>
    </div>
  );
}
