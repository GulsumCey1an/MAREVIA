import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { OfficialModelInfo, OfficialPolicy, OfficialRun, OfficialRunSummary, OfficialScenarioSummary, OfflineReport } from "../api/types";
import { fmt, POLICY_TR } from "../official";

const POLICIES: OfficialPolicy[] = ["ai", "baseline", "recorded", "ai_raw"];

export function OfficialPanel({ onRun, onError, notify, active }: {
  onRun: (r: OfficialRun) => void; onError: (e: unknown) => void; notify: (k: "info" | "error", t: string) => void; active: OfficialRun | null;
}) {
  const [list, setList] = useState<OfficialScenarioSummary[] | null>(null);
  const [key, setKey] = useState<string | null>(null);
  const [policy, setPolicy] = useState<OfficialPolicy>("ai");
  const [busy, setBusy] = useState<string | null>(null);
  const [runs, setRuns] = useState<OfficialRunSummary[]>([]);
  const [model, setModel] = useState<OfficialModelInfo | null>(null);
  const [off, setOff] = useState<OfflineReport | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => {
    api.offScenarios().then((l) => { setList(l); setKey((k) => k ?? l.find((x) => x.ok)?.key ?? null); }).catch(onError);
    api.offRuns().then(setRuns).catch(onError);
    api.offModel().then(setModel).catch(onError);
    api.offOffline().then(setOff).catch(onError);
  }, [onError]);
  useEffect(refresh, [refresh]);

  const sc = list?.find((x) => x.key === key) ?? null;
  const mine = runs.filter((r) => sc && r.scenario === sc.senaryo_id);

  const open = async (p: OfficialPolicy) => {
    if (!key) return;
    try { onRun(await api.offGetRun(key, p)); } catch (e) { onError(e); }
  };
  const run = async () => {
    if (!key) return;
    setBusy("başlatılıyor");
    try {
      let j = await api.offRun(key, policy);
      while (j.status === "running") {
        setBusy(j.progress || "çalışıyor");
        await new Promise((r) => setTimeout(r, 800));
        j = await api.job(j.id);
      }
      if (j.status === "error") throw new Error(j.error ?? "hata");
      notify("info", `${sc?.senaryo_id} · ${POLICY_TR[policy][0]} tamamlandı (${j.seconds ?? "?"} s)`);
      await open(policy);
      api.offRuns().then(setRuns).catch(onError);
    } catch (e) { onError(e); } finally { setBusy(null); }
  };
  const upload = async (f: File) => {
    try { const s = await api.offUpload(f); notify("info", `Senaryo yüklendi: ${s.senaryo_id}`); refresh(); setKey(s.key); } catch (e) { onError(e); }
  };

  return (
    <div className="panel official">
      <div className="row-between"><h3>Resmî Senaryolar</h3>
        <span className={`tag ${off?.ready ? "tag-complete" : "tag-partial"}`} title={off?.checks.map((c) => `${c.ok ? "✓" : "✗"} ${c.check}: ${typeof c.detail === "string" ? c.detail : JSON.stringify(c.detail)}`).join("\n")}>
          {off ? (off.ready ? "ÇEVRİMDIŞI HAZIR" : "EKSİK VAR") : "…"}</span></div>
      <p className="small dim">Resmî paket (paket_v1_kalan) senaryoları ve yüklenen yeni senaryolar. Karar adımı, fizik limitleri, bitiş ve CPA
        ayarları dosyadan okunur. Resmî puanlama belgesi verilmediği için <b>resmî puan hesaplanmaz</b>; karaya oturma sayısı resmî yardımcıyla hesaplanır.</p>
      <div className="sc-list">
        {list?.map((s) => (
          <button key={s.key} className={`sc-item ${key === s.key ? "on" : ""}`} onClick={() => setKey(s.key)} disabled={!s.ok} title={s.error ?? s.path}>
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
          <button key={p} className={policy === p ? "on" : ""} title={POLICY_TR[p][1]} onClick={() => setPolicy(p)}
            disabled={(p === "recorded" && !sc.gercek_iz_var) || ((p === "ai" || p === "ai_raw") && !model?.trained)}>{POLICY_TR[p][0]}</button>))}</div>
        <button className="primary" disabled={!!busy} onClick={run}>{busy ? `Çalışıyor… ${busy}` : "Senaryoyu çalıştır"}</button>

        <h4>Sonuçlar (bu senaryo)</h4>
        {mine.length === 0 && <div className="small dim">Henüz çalıştırma yok.</div>}
        {mine.length > 0 && (
          <table className="tbl small"><thead><tr>
            <th>Politika</th><th title="Resmî yardımcı (HaritaKontrol): yasak alana değen adım sayısı">Karaya otur.</th><th>Durum</th><th>Süre</th>
            <th title="Karar anı doğrusal CPA'nın en küçüğü (gözlenen trafik, 2 nm, kayıt ≤ 180 s). Resmî değil.">min CPA</th>
            <th title="Değerlendirme amaçlı gerçek ayrım (tam trafik kaydı; karar için kullanılmaz). Resmî değil.">min ayrım</th>
            <th title="Güvenlik kalkanı müdahale oranı">Müdahale</th></tr></thead>
            <tbody>{mine.map((r) => { const u = r.metrics.unofficial; return (
              <tr key={r.file} className={active && active.policy === r.policy && active.scenario.senaryo_id === r.scenario ? "sel" : ""} onClick={() => open(r.policy)} style={{ cursor: "pointer" }}>
                <td>{POLICY_TR[r.policy][0]}</td><td className={r.metrics.official.karaya_oturma_adimi ? "bad" : "good"}>{r.metrics.official.karaya_oturma_adimi}</td>
                <td>{r.status === "completed" ? "tamamlandı" : r.status === "timeout" ? "zaman aşımı" : r.status}</td>
                <td>{fmt(u.duration_s / 60, 0)} dk</td><td>{fmt(u.min_cpa_m_decision_time)} m</td><td>{fmt(u.min_actual_separation_m)} m</td>
                <td>{u.shield_override_rate === undefined ? "—" : `${fmt(100 * (u.shield_override_rate ?? 0), 0)}%`}</td></tr>); })}</tbody></table>)}
        {mine.length > 0 && <div className="small dim">Satıra tıklayın: oynatıcıda açılır. Tüm metrikler (karaya oturma hariç) resmî değildir.</div>}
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
