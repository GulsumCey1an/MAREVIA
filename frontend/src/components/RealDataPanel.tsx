import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Job, OfficialDataset, OfficialDay, SessionInfo, TankerRow, VizFrame } from "../api/types";
import { fmt, mmss } from "../geo";

const REASON_TR: Record<string, string> = {
  no_northbound_south_gate_crossing_in_data: "güney kapı geçişi veride yok",
  no_northbound_north_gate_crossing_in_data: "kuzey kapı geçişi veride yok",
  north_gate_before_south_gate: "kapı sırası tutarsız",
  data_gap_over_600s: "10 dk'dan uzun veri boşluğu",
  implausible_duration: "geçiş süresi makul değil",
  non_monotonic_progress: "kuzeye ilerleme tutarsız",
};

export async function waitJob<T>(job: Job<T>, onProgress?: (p: string) => void): Promise<T> {
  let j = job;
  while (j.status === "running") {
    onProgress?.(j.progress);
    await new Promise((r) => setTimeout(r, 700));
    j = await api.job<T>(j.id);
  }
  if (j.status === "error") throw new Error(j.error ?? "İş başarısız");
  return j.result as T;
}

const utc = (t: number | null | undefined) => (t == null ? "—" : new Date(t * 1000).toISOString().slice(11, 16));

export function RealDataPanel({ onLoaded, onError, notify, info }: {
  onLoaded: (f: VizFrame, s: SessionInfo) => void; onError: (e: unknown) => void; notify: (k: "info" | "error", t: string) => void;
  info?: SessionInfo | null;
}) {
  const [sets, setSets] = useState<OfficialDataset[] | null>(null);
  const [ds, setDs] = useState<string>("");
  const [days, setDays] = useState<OfficialDay[] | null>(null);
  const [date, setDate] = useState<string>("");
  const [tankers, setTankers] = useState<TankerRow[] | null>(null);
  const [includeAll, setIncludeAll] = useState(false);
  const [mode, setMode] = useState<"historical_replay" | "counterfactual">("historical_replay");
  const [ai, setAi] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [ingest, setIngest] = useState<string | null>(null);
  const [reactive, setReactive] = useState(false);
  const [curKn, setCurKn] = useState("");
  const [curSet, setCurSet] = useState("");

  const refresh = useCallback(() => {
    setSets(null);
    api.official().then((l) => { setSets(l); if (l.length && !ds) setDs([...l].sort((a, b) => b.ingested_days - a.ingested_days)[0].dataset_id); /* final paketlerinde AIS günü yok: en çok içe aktarılmış günü olan küme */ }).catch((e) => { setSets([]); onError(e); });
  }, [ds, onError]);
  useEffect(refresh, []); // eslint-disable-line react-hooks/exhaustive-deps

  const cur = sets?.find((s) => s.dataset_id === ds);
  useEffect(() => {
    setDays(null); setTankers(null);
    if (!cur || cur.ingested_days === 0) return;
    api.days(ds).then((d) => { setDays(d); if (d.length) setDate((x) => (d.some((y) => y.date === x) ? x : d[0].date)); }).catch(onError);
  }, [ds, cur?.ingested_days]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setTankers(null);
    if (!date || !days) return;
    api.tankers(ds, date, includeAll).then((r) => setTankers(r.tankers)).catch(onError);
  }, [ds, date, includeAll, days]); // eslint-disable-line react-hooks/exhaustive-deps

  const runIngest = async () => {
    setIngest("başlatılıyor");
    try {
      await waitJob(await api.ingest(ds), (p) => setIngest(p || "çalışıyor"));
      notify("info", "İçe aktarma tamamlandı");
      refresh();
    } catch (e) { onError(e); } finally { setIngest(null); }
  };

  const load = async (r: TankerRow) => {
    setBusy(String(r.track_id));
    try {
      const kn = curKn.trim() ? Number(curKn) : null;
      const x = await api.replay({ dataset_id: ds, date, track_id: r.track_id, mode, ai_enabled: ai,
        ...(mode === "counterfactual" ? { reactive_targets: reactive, current_kn: kn, current_set_deg: kn ? Number(curSet || 0) : null } : {}) });
      onLoaded(x.frame, x.session);
    } catch (e) { onError(e); } finally { setBusy(null); }
  };

  return (
    <div className="panel-body">
      <div className="row-between"><h3>Resmî AIS verisi</h3><button onClick={refresh}>Yenile</button></div>
      {info && info.origin === "official" ? (
        <div className="loaded-box" title="Şu anda çalışan oturum (aşağıdaki seçimler yeni yükleme içindir)">
          <label className="lbl">YÜKLÜ OTURUM</label>
          <b>{String(info.meta?.date ?? "")} · tanker #{String(info.meta?.track_id ?? "")}</b>
          <span className={`badge mode-${info.mode}`}>{info.mode === "historical_replay" ? "TARİHSEL REPLAY" : "KARŞI-OLGUSAL"}</span>
          {info.mode === "counterfactual" && <span className="small">AI {info.ai_enabled ? "kontrolde" : "kapalı"}{info.environment?.current.status === "input" ? ` · akıntı ${info.environment.current.value?.speed_kn} kn → ${info.environment.current.value?.set_deg}°` : ""}</span>}
          {(String(info.meta?.date) !== date || info.mode !== mode) && <span className="warn small">Seçimleriniz yüklü oturumdan farklı: değişiklik için bir tankeri “Yükle”yin.</span>}
        </div>
      ) : info ? <div className="loaded-box"><label className="lbl">YÜKLÜ OTURUM</label><b>{info.title}</b><span className="small dim">(gerçek AIS değil)</span></div> : null}
      {sets === null && <div className="loading">Veri setleri taranıyor…</div>}
      {sets?.length === 0 && <div className="empty">Resmî veri seti yok. Günlük JSON dosyalarını <code>data/official/&lt;sürüm&gt;/</code> altına koyun.</div>}
      {sets && sets.length > 0 && (
        <>
          <select value={ds} onChange={(e) => setDs(e.target.value)}>
            {sets.map((s) => <option key={s.dataset_id} value={s.dataset_id}>{s.dataset_id} · {s.raw_files} dosya</option>)}
          </select>
          {cur && (
            <div className="ds">
              <div className="grid2">
                <div className="kv"><label>İÇE AKTARILAN GÜN</label><b className="mono">{cur.ingested_days}</b></div>
                <div className="kv"><label>BEKLEYEN DOSYA</label><b className={`mono ${cur.pending_files ? "warnc" : ""}`}>{cur.pending_files}</b></div>
              </div>
              {cur.pending_files > 0 && (
                <button className="primary" disabled={!!ingest} onClick={runIngest}
                  title="Ham dosyalar değiştirilmez; doğrulanmış özet data/derived altına yazılır. Kaldığı yerden devam eder.">
                  {ingest ? `İçe aktarılıyor… ${ingest}` : "İçe aktar ve doğrula"}</button>
              )}
            </div>
          )}
        </>
      )}
      {days && (
        <>
          <label className="lbl">Tarih (UTC)</label>
          <select value={date} onChange={(e) => setDate(e.target.value)}>
            {days.map((d) => <option key={d.date} value={d.date}>{d.date} · {d.transits_complete} tam / {d.transits_partial} kısmi geçiş</option>)}
          </select>
          <label className="lbl">Mod</label>
          <div className="seg">
            <button className={mode === "historical_replay" ? "on" : ""} onClick={() => setMode("historical_replay")}
              title="Kayıtlı AIS izleri olduğu gibi oynatılır. Kaptan yalnızca danışman: gerçek gemi bu önerileri izlemedi.">Tarihsel replay</button>
            <button className={mode === "counterfactual" ? "on" : ""} onClick={() => setMode("counterfactual")}
              title="Seçilen tanker aynı başlangıç durumundan simüle edilir; diğer gemiler kayıttaki gibi hareket eder ve tepki VERMEZ.">Karşı-olgusal</button>
          </div>
          {mode === "counterfactual" && (
            <>
              <label className="chk"><input type="checkbox" checked={ai} onChange={(e) => setAi(e.target.checked)} /> AI kaptan kontrolde</label>
              <label className="chk" title="VARSAYIM (duyarlılık analizi): diğer gemiler kayıtlı izlerinde kalır ama yakın tehlikede %40 hıza düşer. Gerçek davranış değildir; AI ve yardımsız varyantlara aynı uygulanır.">
                <input type="checkbox" checked={reactive} onChange={(e) => setReactive(e.target.checked)} /> Reaktif hedefler (varsayım)</label>
              <div className="grid2" title="İsteğe bağlı operatör girdisi: tek düzeyli akıntı. Boş = akıntı BİLİNMİYOR ve modellenmez (uydurma değer kullanılmaz).">
                <label className="lbl">AKINTI kn<input value={curKn} onChange={(e) => setCurKn(e.target.value)} placeholder="boş = yok" inputMode="decimal" /></label>
                <label className="lbl">YÖN ° (gidiş)<input value={curSet} onChange={(e) => setCurSet(e.target.value)} placeholder="0–360" inputMode="decimal" /></label>
              </div>
            </>
          )}
          <div className="row-between">
            <h3>Tankerler (tip 80–89)</h3>
            <label className="chk small"><input type="checkbox" checked={includeAll} onChange={(e) => setIncludeAll(e.target.checked)} /> geçişsizleri de göster</label>
          </div>
          {tankers === null && <div className="loading">Tankerler ve geçişler hesaplanıyor…</div>}
          {tankers?.length === 0 && <div className="empty">Bu tarihte kuzeye geçiş kanıtı olan tanker yok.</div>}
          <div className="tlist">
            {tankers?.map((r) => {
              const t = r.transit;
              const st = t?.status === "complete_by_gates" ? "complete" : t ? "partial" : "none";
              return (
                <div key={r.track_id} className={`trow st-${st}`}>
                  <div className="row-between">
                    <b className="mono">#{r.track_id}</b>
                    <span className={`tag tag-${st}`} title={t?.reasons.map((x) => REASON_TR[x] ?? x).join(", ") || "Güney ve kuzey kapı geçişi, boşluk ≤10 dk, süre makul"}>
                      {st === "complete" ? "TAM GEÇİŞ" : st === "partial" ? "KISMİ" : "GEÇİŞ YOK"}</span>
                  </div>
                  <div className="dim small mono">
                    {fmt(r.length_m, 0)}×{fmt(r.beam_m, 0)} m · T {fmt(r.draft_m)} m · tip {r.ship_type ?? "—"}
                    {t && <> · {utc(t.t_south)}→{utc(t.t_north)} UTC · {t.duration_s ? mmss(t.duration_s) : "—"} · {fmt(t.sog_median)} kn</>}
                  </div>
                  {t?.reasons.length ? <div className="warn">{t.reasons.map((x) => REASON_TR[x] ?? x).join(" · ")}</div> : null}
                  <button disabled={!!busy || !t} onClick={() => load(r)}>{busy === String(r.track_id) ? "Yükleniyor…" : "Yükle"}</button>
                </div>
              );
            })}
          </div>
          <p className="hint">Geçiş sınıfı iz kanıtına dayanır (güney 41.015°K ve kuzey 41.200°K kapılarından kuzeye geçiş, veri boşluğu ≤10 dk).
            Tarihsel kayıtlar <b>canlı trafik değildir</b>.</p>
        </>
      )}
      {cur && cur.ingested_days === 0 && cur.pending_files > 0 && !ingest && (
        <p className="hint">Önce “İçe aktar ve doğrula” ile günlük dosyaları işleyin (tam veri ~1.9 GB, birkaç dakika sürer).</p>
      )}
    </div>
  );
}
