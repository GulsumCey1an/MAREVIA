import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { OfficialModelInfo, OfficialPolicy, OfficialRunSummary, OfficialScenarioSummary, OfflineReport } from "../api/types";
import { fmt, POLICY_TR } from "../official";
import { PHASE_TR, type OfficialSession } from "../officialSession";

const POLICIES: OfficialPolicy[] = ["ai", "baseline", "recorded", "ai_raw"];

export function OfficialPanel({ sess, onError, notify }: {
  sess: OfficialSession; onError: (e: unknown) => void; notify: (k: "info" | "error", t: string) => void;
}) {
  const [list, setList] = useState<OfficialScenarioSummary[] | null>(null);
  const [runs, setRuns] = useState<OfficialRunSummary[]>([]);
  const [model, setModel] = useState<OfficialModelInfo | null>(null);
  const [off, setOff] = useState<OfflineReport | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const { select, selected } = sess;

  const refresh = useCallback(() => {
    api.offScenarios().then((l) => { setList(l); if (!selected) { const f = l.find((x) => x.ok); if (f) select(f); } }).catch(onError);
    api.offRuns().then(setRuns).catch(onError);
    api.offModel().then(setModel).catch(onError);
    api.offOffline().then(setOff).catch(onError);
  }, [onError, select, selected]);
  useEffect(refresh, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.offRuns().then(setRuns).catch(onError); }, [sess.runsVersion, onError]);

  const sc = selected;
  const key = sc?.key ?? null;
  const policy = sess.policy;
  const mine = runs.filter((r) => sc && r.scenario === sc.senaryo_id);
  const busy = sess.phase === "calculating" || sess.phase === "loading";
  const upload = async (f: File) => {
    try { const s = await api.offUpload(f); notify("info", `Senaryo yüklendi: ${s.senaryo_id}`); const l = await api.offScenarios(); setList(l); select(l.find((x) => x.key === s.key) ?? null); }
    catch (e) { onError(e); }
  };

  return (
    <div className="panel official">
      <div className="row-between"><h3>Resmî Senaryolar</h3>
        <span className={`tag ${off?.ready ? "tag-complete" : "tag-partial"}`} title={off?.checks.map((c) => `${c.ok ? "✓" : "✗"} ${c.check}: ${typeof c.detail === "string" ? c.detail : JSON.stringify(c.detail)}`).join("\n")}>
          {off ? (off.ready ? "ÇEVRİMDIŞI HAZIR" : "EKSİK VAR") : "…"}</span></div>
      <p className="small dim">Resmî paket (v1 + final paketi): 7 final (göreli zaman, t0_ts = 0, gerçek iz yok) ve 3 açık senaryo. Karar adımı,
        fizik limitleri, bitiş ve CPA ayarları dosyadan okunur. Final güvenlik sonuçları orijinal kontrol.py ile: Yarışma Merkezi › Final Sonuçları.</p>
      <div className="sc-list">
        {list?.map((s) => (
          <button key={s.key} className={`sc-item ${key === s.key ? "on" : ""}`} onClick={() => { if (s.key !== key) select(s); }} disabled={!s.ok || busy} title={s.error ?? s.path}>
            <b>{s.senaryo_id ?? s.key}</b>
            {s.ok && <span className="small dim"> · {fmt(s.gemi.length_m)}×{fmt(s.gemi.beam_m)} m · T {fmt(s.gemi.draft_m, 1)} m · {s.gercek_iz_var ? "gerçek iz var" : "gerçek iz YOK"}</span>}
            {!s.ok && <span className="small bad"> · geçersiz: {s.error}</span>}
          </button>))}
        {list && list.length === 0 && <div className="small dim">Senaryo bulunamadı.</div>}
      </div>
      <input ref={fileRef} type="file" accept=".json" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      <button onClick={() => fileRef.current?.click()} title="Yeni (görülmemiş) senaryo JSON dosyası: kaynak kodu değiştirmeden çalıştırılır">＋ Senaryo JSON yükle</button>

      {sc?.ok && (<>
        <dl className="kv2 small">
          <dt title="Karar aralığı">adim_sn</dt><dd>{sc.adim_sn} s</dd>
          <dt title="Adım başına en büyük rota değişimi">Rota değ. maks.</dt><dd>{sc.fizik.rota_degisim_max_derece}°</dd>
          <dt title="Adım başına en büyük hız değişimi">Hız değ. maks.</dt><dd>{sc.fizik.hiz_degisim_max_kn} kn</dd>
          <dt>SOG aralığı</dt><dd>{sc.fizik.sog_min_kn}–{sc.fizik.sog_max_kn} kn</dd>
          <dt>Bitiş</dt><dd>{sc.bitis.cikis_enlemi}° K · ≤ {sc.bitis.max_sure_sn} s</dd>
          <dt title="Trafik gözleminin en fazla yaşı ve CPA yarıçapı">CPA kontrol</dt><dd>{sc.cpa_kontrol.yaricap_nm} nm · kayıt ≤ {sc.cpa_kontrol.kayit_yasi_max_sn} s</dd>
          <dt>Trafik</dt><dd>{sc.n_trafik.toLocaleString("tr-TR")} kayıt · {sc.n_gemi_trafik} gemi</dd>
        </dl>
        <label className="lbl">Politika</label>
        <div className="seg col">{POLICIES.map((p) => (
          <button key={p} className={policy === p ? "on" : ""} title={POLICY_TR[p][1]} onClick={() => sess.setPolicy(p)}
            disabled={(p === "recorded" && !sc.gercek_iz_var) || ((p === "ai" || p === "ai_raw") && !model?.trained)}>{POLICY_TR[p][0]}</button>))}</div>
        {!busy && <button className="primary big-start" onClick={sess.start} title="Seçili senaryoyu seçili politikayla hesaplar; bitince sonuç otomatik oynatılır">▶ Simülasyonu Başlat</button>}
        {busy && <div className="calc-box"><b>{PHASE_TR[sess.phase]}</b> <span className="small">{sess.progress}</span>
          <button onClick={sess.cancel} title="Hesaplamayı iptal et">✕ İptal</button></div>}
        <div className={`small phase phase-${sess.phase}`}>Durum: <b>{PHASE_TR[sess.phase]}</b> · {sess.message}</div>

        <h4>Sonuçlar (bu senaryo)</h4>
        {mine.length === 0 && <div className="small dim">Henüz çalıştırma yok.</div>}
        {mine.length > 0 && (
          <table className="tbl small"><thead><tr>
            <th>Politika</th>
            <th title="Resmî kural: herhangi bir adımda başka bir gemiye (resmî trafik konumu) 50 m'den yakın">Çarpışma</th>
            <th title="Resmî yardımcı (HaritaKontrol): LNDARE veya DRVAL2 ≤ 10 m DEPARE'ye değen adım">Karaya otur.</th>
            <th title="Senaryo dosyasındaki rota/hız değişim ve SOG sınırları">Fizik</th>
            <th>Durum</th><th>Süre</th>
            <th title="Resmî trafik konumuna göre en küçük mesafe">min mesafe</th>
            <th title="Güvenlik kalkanı müdahale oranı">Müdahale</th></tr></thead>
            <tbody>{mine.map((r) => { const u = r.metrics.unofficial; const o = r.metrics.official_rules; const sel = sess.run && sess.run.policy === r.policy && sess.run.scenario.senaryo_id === r.scenario; return (
              <tr key={r.file} className={sel ? "sel" : ""} onClick={() => key && !busy && sess.open(key, r.policy)} style={{ cursor: "pointer" }} title="Oynatıcıda aç">
                <td>{POLICY_TR[r.policy][0]}</td>
                <td className={o ? (o.collision_steps ? "bad" : "good") : "dim"}>{o ? o.collision_steps : "eski"}</td>
                <td className={r.metrics.official.karaya_oturma_adimi ? "bad" : "good"}>{r.metrics.official.karaya_oturma_adimi}</td>
                <td className={o ? (Object.values(o.physical_violations).reduce((a, b) => a + b, 0) ? "bad" : "good") : "dim"}>{o ? Object.values(o.physical_violations).reduce((a, b) => a + b, 0) : "—"}</td>
                <td>{r.status === "completed" ? "tamamlandı" : r.status === "timeout" ? "zaman aşımı" : r.status}</td>
                <td>{fmt(u.duration_s / 60, 0)} dk</td><td>{fmt(o?.min_official_separation_m)} m</td>
                <td>{u.shield_override_rate === undefined ? "—" : `${fmt(100 * (u.shield_override_rate ?? 0), 0)}%`}</td></tr>); })}</tbody></table>)}
        {mine.length > 0 && <div className="small dim">Satıra tıklayın: oynatıcıda açılır. Çarpışma/karaya oturma/fizik resmî kural tanımıyla yerel olarak hesaplanır; resmî kontrol.py sonucu değildir. "eski" = kurallar eklenmeden önceki çalıştırma, yeniden hesaplayın.</div>}
      </>)}

      <details className="evidence">
        <summary>Model kanıtı (eğitim, doğrulama, artefakt)</summary>
        {!model?.trained && <div className="small">{model?.note ?? "…"}</div>}
        {model?.trained && model.meta && model.dataset && (<div className="small">
          <p><b>{model.selected?.name}</b> · algoritma <b>{model.meta.algo.toUpperCase()}</b> · hedef temsili <b>{model.meta.variant}</b> · tohum {model.meta.seed}</p>
          <p>Veri: {model.dataset.rows.toLocaleString("tr-TR")} karar örneği · eğitim {model.meta.n_train.toLocaleString("tr-TR")} ({model.meta.n_train_passages} geçiş) ·
            doğrulama {model.meta.n_val.toLocaleString("tr-TR")} ({model.meta.n_val_passages} geçiş). Bölme: {model.dataset.split_rule}.</p>
          <p>Doğrulama (açık döngü, sonraki 30 s eylemi): rota MAE <b>{fmt(model.meta.val.course_mae_deg, 2)}°</b> (önceki eylemi koru: {fmt(model.meta.val_persistence.course_mae_deg, 2)}°),
            hız MAE <b>{fmt(model.meta.val.speed_mae_kn, 3)} kn</b> (koru: {fmt(model.meta.val_persistence.speed_mae_kn, 3)} kn). Çıkarım {fmt(model.meta.infer_ms_batch15, 1)} ms / 15 satır.</p>
          {model.selected && <p>Seçim: {model.selected.selected_by}. Kapalı döngü doğrulama ({model.selected.n_val_passages} geçiş): tamamlanan {fmt(model.selected.closed_loop_val.completed)}/{fmt(model.selected.closed_loop_val.n)},
            karaya oturan geçiş {fmt(model.selected.closed_loop_val.passages_grounded)}, ort. |e| {fmt(model.selected.closed_loop_val.mean_abs_e_m)} m.</p>}
          <p>Artefakt: <span className="mono">{model.meta.artifact}</span> · SHA-256 <span className="mono">{model.meta.artifact_sha256.slice(0, 16)}…</span></p>
          {model.selected?.feature_importance && <p>En etkili öznitelikler (permütasyon, rota): {model.selected.feature_importance.course?.slice(0, 5).map((f) => f.feature).join(", ")}</p>}
        </div>)}
      </details>
    </div>
  );
}
