import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { OfficialRun, Statik } from "../api/types";
import { PHASE_TR, type OfficialSession } from "../officialSession";
import { actionLabel, fmt, POLICY_TR, REASON_TR } from "../official";

const d180 = (a: number) => ((a + 540) % 360) - 180;

// Deterministic explanation built only from logged backend values of the current step (no LLM, no invented reasoning).
const UYUM_TR: Record<string, string> = { "uyumlu": "uyumlu", "sınırda": "SINIRDA (belirsiz)", "olası uyumsuz": "OLASI UYUMSUZ (bant geniş, belirsiz)",
  "bilinmiyor": "bilinmiyor (bant yok)", "su çekimi yok": "su çekimi bilinmiyor" };

// EK statik güvenlik danışmanı: kara/sığlık/engel mesafesi, ileriye tehlike süresi, derinlik bandı uyumu, köprü VERCLR.
// Resmî CPA/TCPA ve puanlama ile karıştırılmaz.
export function StatikDanisman({ run, step, scenarioKey }: { run: OfficialRun; step: number; scenarioKey?: string }) {
  const [st, setSt] = useState<Statik | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    setSt(null); setErr("");
    if (!scenarioKey) return;
    let ok = true;
    api.offStatik(scenarioKey, run.policy).then((x) => ok && setSt(x)).catch((e) => ok && setErr(String(e instanceof Error ? e.message : e)));
    return () => { ok = false; };
  }, [scenarioKey, run]);
  if (err) return <div className="small dim">Statik danışman: {err}</div>;
  if (!st) return <div className="small dim">Statik danışman hesaplanıyor…</div>;
  const a = st.adimlar[Math.min(step, st.adimlar.length - 1)];
  const cls = a.seviye >= 2 ? "safety-no_safe_option" : a.seviye === 1 ? "safety-marginal" : "safety-clear";
  return (
    <div className={`safety statik ${cls}`} data-testid="statik-danisman" title={st.not}>
      <b>Statik güvenlik (ek danışman): {a.seviye >= 2 ? "UYARI" : a.seviye === 1 ? "DİKKAT" : "UYGUN"}</b>
      <div className="small">Kara {fmt(a.kara_m)} m · 0–10 m sığlık {fmt(a.sig_m)} m{a.engel_m !== null && ` · sabit engel ${fmt(a.engel_m)} m`}</div>
      <div className="small">İleride (mevcut COG/SOG, 3 km) {a.ileri_tehlike_m === null ? "statik tehlike yok" : `tehlike ${fmt(a.ileri_tehlike_m)} m · ≈${fmt(a.ileri_tehlike_sn)} sn`}</div>
      <div className="small">Derinlik bandı {a.derinlik_bandi ? `${a.derinlik_bandi[0]}–${a.derinlik_bandi[1] ?? "?"} m` : "—"} · su çekimi {fmt(run.scenario.gemi.draft_m, 1)} m → {UYUM_TR[a.derinlik_uyum] ?? a.derinlik_uyum}
        {a.kopru_verclr_m !== null && <> · köprü altında, VERCLR {a.kopru_verclr_m} m (hava çekimi verisi yok)</>}</div>
      <div className="small dim">Senaryo: min kara {fmt(st.ozet.min_kara_m)} m · min sığlık {fmt(st.ozet.min_sig_m)} m · uyarı {st.ozet.adim_seviye2} / dikkat {st.ozet.adim_seviye1} adım. Resmî karaya oturma ölçütü ayrıdır (HaritaKontrol).</div>
    </div>);
}

export function OfficialDecision({ run, step, scenarioKey }: { run: OfficialRun; step: number; scenarioKey?: string }) {
  const r = run.trajectory[Math.min(step, run.trajectory.length - 1)];
  const prev = step > 0 ? run.trajectory[step - 1] : null;
  const sc = run.scenario;
  const sh = r.shield;
  const m = run.metrics;
  const fr = run.frames?.[Math.min(step, (run.frames?.length ?? 1) - 1)];
  const close = [...(fr?.targets ?? [])].filter((t) => t.tcpa_s >= 0).sort((a, b) => a.cpa_m - b.cpa_m).slice(0, 3);
  const prog = r.s_m !== undefined ? Math.min(100, (100 * r.s_m) / run.axis_length_m) : null;
  return (
    <div className="panel captain official-dec">
      <h3>Karar · {POLICY_TR[run.policy][0]} <span className="small dim">adım {step} · t={r.t} s</span></h3>
      {r.final ? <div className="safety">Senaryo bitti: {run.status === "completed" ? `çıkış enlemine (${sc.bitis.cikis_enlemi}°) ulaşıldı` : `zaman aşımı (${sc.bitis.max_sure_sn} s)`}</div> : (<>
        {run.model && r.model_cog !== undefined && (
          <dl className="kv2">
            <dt title="Eğitilmiş modelin ham çıktısı (limit ve kalkandan önce)">Model önerisi</dt>
            <dd className="mono">{fmt(r.model_cog, 1)}° · {fmt(r.model_sog, 2)} kn</dd>
            <dt title={`Adım başına rota ≤ ${sc.fizik.rota_degisim_max_derece}°, hız ≤ ${sc.fizik.hiz_degisim_max_kn} kn, SOG ${sc.fizik.sog_min_kn}–${sc.fizik.sog_max_kn} kn`}>Fizik limitli</dt>
            <dd className="mono">{fmt(r.limited_cog, 1)}° · {fmt(r.limited_sog, 2)} kn {r.phys_limited ? <span className="tag tag-partial">LİMİT</span> : null}</dd>
          </dl>)}
        <div className="action-label" data-testid="eylem">{actionLabel(prev ? d180(r.cog - prev.cog) : null, prev ? r.sog - prev.sog : null)}</div>
        <div className="action-big">Uygulanan: <b>{fmt(r.cog, 1)}°</b> · <b>{fmt(r.sog, 2)} kn</b>
          {prev && <span className="small dim"> (Δ {fmt(d180(r.cog - prev.cog), 1)}°, {fmt(r.sog - prev.sog, 2)} kn)</span>}</div>
        {sh && (<div className={`safety ${sh.override ? "safety-marginal" : sh.no_admissible ? "safety-no_safe_option" : sh.traffic_warning ? "safety-marginal" : "safety-clear"}`}>
          <b>{sh.override ? "GÜVENLİK KALKANI MÜDAHALE ETTİ" : sh.no_admissible ? "UYGUN SEÇENEK YOK" : sh.reason === "traffic_advisory" ? "MODEL ÖNERİSİ UYGULANDI · TRAFİK UYARISI (danışma)" : "MODEL ÖNERİSİ UYGULANDI"}</b>
          {sh.reason && <div className="small">{REASON_TR[sh.reason] ?? sh.reason}</div>}
          <div className="small dim">{sh.n_admissible}/{sh.n_candidates} seçenek uygun · ufuk {sh.horizon_s} s · önerinin en kötü ayrım payı {fmt(sh.proposal_margin_m)} m ·
            seçilenin {fmt(sh.selected_margin_m)} m · en iyi {fmt(sh.best_margin_m)} m
            {sh.proposal_ground_step !== null && ` · öneri ${sh.proposal_ground_step + 1}. adımda yasak alana giriyordu`}</div>
          <div className="small dim">Pay = öngörülen en küçük mesafe − kritik mesafe ({sh.d_crit_m !== undefined ? `${fmt(sh.d_crit_m)} m, ${sh.d_crit_source === "measured_ais" ? "eğitim AIS verisinden ölçüldü: gerçek gemilerin karar adımlarının %2'sinde daha yakın" : sh.d_crit_source === "assumed" ? "VARSAYIM" : sh.d_crit_source}` : "eski çalıştırma: max(150 m, boy) + hedef boyunun yarısı, varsayım"}). Şeritte seyreden hedefler boğaz ekseni boyunca, diğerleri düz çizgide tahmin edilir. Negatif = kritik yaklaşma öngörüsü; resmî tanım değildir.</div>
        </div>)}
        {!run.model && <div className="small dim">{POLICY_TR[run.policy][1]}</div>}
      </>)}
      <StatikDanisman run={run} step={step} scenarioKey={scenarioKey} />
      <dl className="kv2 small">
        <dt title="Referans eksen boyunca ilerleme (s) ve eksene yanal uzaklık (e, sancak +)">Konum</dt>
        <dd>s {fmt((r.s_m ?? 0) / 1000, 2)} km {prog !== null && `(${fmt(prog)}%)`} · e {fmt(r.e_m)} m</dd>
        <dt title="Senaryonun CPA yarıçapı içinde, yaşı sınırı aşmayan gözlemler">Gözlenen trafik</dt><dd>{fmt(r.n_obs_2nm)} gemi · en yakın {fmt(r.min_range_m)} m</dd>
        <dt title="Uygulanan eylemle doğrusal CPA (TCPA ≥ 0). Rota boyunca CPA ve kalkan payından farklıdır.">min CPA</dt><dd>{fmt(r.min_cpa_m)} m @ {fmt(r.tcpa_at_min_cpa_s)} s</dd>
      </dl>
      {close.length > 0 && <table className="tbl small"><thead><tr><th>Hedef</th><th>Mesafe</th><th>CPA</th><th>TCPA</th><th title="Son kaydın yaşı">Yaş</th></tr></thead>
        <tbody>{close.map((t) => <tr key={t.id}><td>İz {t.id}</td><td>{fmt(t.range_m)}</td><td>{fmt(t.cpa_m)}</td><td>{fmt(t.tcpa_s)}</td><td>{fmt(t.age_s)} s</td></tr>)}</tbody></table>}
      <details><summary className="small">Senaryo özeti (tüm adımlar)</summary>
        <dl className="kv2 small">
          <dt title="Resmî yardımcı HaritaKontrol.karaya_oturma_adimi">Karaya oturma (resmî)</dt><dd>{m.official.karaya_oturma_adimi}</dd>
          <dt>Fiziksel ihlal</dt><dd>{Object.values(m.unofficial.physical_violations).reduce((a, b) => a + b, 0)}</dd>
          <dt>Kapsam dışı adım</dt><dd>{m.unofficial.kapsam_disi_adim}</dd>
          <dt>CPA &lt; 0.1 nm adım</dt><dd>{m.unofficial.steps_cpa_lt_0_1nm}</dd>
          {m.unofficial.shield_overrides !== undefined && <><dt>Kalkan müdahalesi</dt><dd>{m.unofficial.shield_overrides} ({fmt(100 * (m.unofficial.shield_override_rate ?? 0), 1)}%)</dd>
            <dt>Uygun seçenek yok</dt><dd>{m.unofficial.no_admissible_steps} adım</dd>
            <dt title="Seçilen eylem için öngörülen payın negatif olduğu ardışık adım grupları">Kritik risk olayı</dt><dd>{m.unofficial.critical_risk_events} olay · {m.unofficial.critical_risk_steps} adım</dd></>}
          <dt>Çıkarım süresi</dt><dd>ort. {fmt(run.latency_ms.mean, 1)} ms · p95 {fmt(run.latency_ms.p95, 1)} ms</dd>
          <dt>Resmî puan</dt><dd className="dim">{m.unofficial.official_score_note}</dd>
        </dl></details>
      {run.model && <div className="small dim">Model {run.model.name} ({run.model.algo}, {run.model.variant}) · yerel, çevrimdışı · harici yapay zekâ servisi kullanılmaz.</div>}
    </div>
  );
}

export function OfficialPlayer({ sess }: { sess: OfficialSession }) {
  const run = sess.run;
  const n = run?.trajectory.length ?? 0;
  const step = sess.step;
  const busy = sess.phase === "calculating" || sess.phase === "loading";
  const playing = sess.phase === "playing";
  const canPlay = !!run && !playing;
  return (
    <div className="simctl official-player" data-phase={sess.phase}>
      <button className="primary" onClick={sess.start} disabled={!sess.selected || busy} title="Seçili senaryoyu hesapla (bitince otomatik oynatılır)">⚙ Başlat</button>
      <button onClick={sess.play} disabled={!canPlay} title={sess.phase === "paused" ? "Devam et" : "Oynat"}>{sess.phase === "paused" ? "▶ Devam" : "▶ Oynat"}</button>
      <button onClick={() => sess.pause()} disabled={!playing} title="Duraklat">❚❚ Duraklat</button>
      <button onClick={sess.stop} disabled={!run} title="Durdur ve başa al">■ Durdur</button>
      <button onClick={sess.reset} disabled={busy} title="Sonucu kapat, başlangıç konumuna dön">↺ Sıfırla</button>
      <button onClick={() => sess.stepTo(step - 1)} disabled={!run || step <= 0} title="Bir adım geri (30 s)">◀</button>
      <button onClick={() => sess.stepTo(step + 1)} disabled={!run || step >= n - 1} title="Bir adım ileri (30 s)">▶|</button>
      <input type="range" min={0} max={Math.max(0, n - 1)} value={step} disabled={!run} onChange={(e) => sess.stepTo(+e.target.value)} style={{ flex: 1, minWidth: 80 }} aria-label="Zaman çizelgesi" />
      <span className="mono small">{run ? `${step}/${n - 1} · t=${run.trajectory[step]?.t ?? 0} s` : "—"}</span>
      <div className="seg">{[1, 5, 10, 30, 60].map((x) => <button key={x} className={sess.speed === x ? "on" : ""} onClick={() => sess.setSpeed(x)} title="Oynatma hızı (simülasyon saniyesi / gerçek saniye)">{x}×</button>)}</div>
      <span className={`tag phase-tag phase-${sess.phase}`} title={sess.message}>{PHASE_TR[sess.phase]}{playing ? ` ${sess.speed}×` : ""}{busy && sess.progress ? ` · ${sess.progress}` : ""}</span>
    </div>
  );
}
