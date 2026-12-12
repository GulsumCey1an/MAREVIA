// Competition centre (modal): Yarışma Kriterleri (20-criterion evidence matrix + local estimates + s/e plots),
// Model Karşılaştırma, Final Teslim Merkezi, Tekrarlanabilirlik. Shows only files that exist; never a jury score.
import { useEffect, useState } from "react";
import { Anomaliler, FinalSonuclari, JuriIcgoruleri, VeriAnalizi } from "./JuriPanels";
import { api } from "../api/client";
import type { Health, Merkez } from "../api/types";
type Tab = "final" | "icgoru" | "veri" | "anomali" | "kriter" | "model" | "teslim" | "tekrar";
type St = "kanıt" | "kısmi" | "bekliyor" | "eksik";

// Evidence matrix: status is an engineering self-assessment of EVIDENCE, not a score.
const CRITERIA: [string, St, string, string][] = [
  ["1 · Rota taklidi", "kısmi", "Resmî formül (100 m ızgara, ilk varış, temel çizgi 9.1 kn + atan(e/300)) uygulandı; açık senaryo yerel tahminleri aşağıda. Model rota hatası bazı senaryolarda temel çizgiden kötü.", "Bu ekran · tools/kriterler.py · rules.py"],
  ["2 · Zaman taklidi", "kısmi", "Varış zamanı – s eğrisi; yerel tahmin aşağıda. Model bazı geçişlerde gerçek gemiden hızlı.", "Bu ekran · grafikler"],
  ["3 · Hız taklidi", "kısmi", "SOG – s eğrisi; yerel tahmin aşağıda.", "Bu ekran · grafikler"],
  ["4 · Doğal gemi hareketi", "kanıt", "Resmî ilerlet (bogaz.py) + dosyadaki fizik limitleri; açık senaryolarda ve test geçişlerinde 0 fiziksel ihlal.", "Sonuçlar tablosu · Fizik sütunu"],
  ["5 · CPA/TCPA doğruluğu", "kanıt", "Kurallar §8.4 tanımı. kontrol.py yalnızca biçimi denetler; sayısal doğruluk bağımsız yazılmış doğrulayıcıyla (tools/cpa_dogrula.py) 7 finalde ölçüldü: kapsama ve doğruluk Final Sonuçları sekmesinde. Doğrulayıcı kurallardaki acik_01 örneğini birebir verir.", "Final Sonuçları · cpa_<id>.csv"],
  ["6 · Risk skorlama algoritması", "kanıt", "Emniyet domeni + CPA/TCPA tabanlı açıklanabilir risk; renk seviyeleri ve risk olayları.", "Sağ panel · CPA tablosu · risk olayları"],
  ["7 · Eğitim/test veri hazırlığı", "kanıt", "Resmî AIS'ten kesilmiş geçişler, geçiş bazlı eğitim/val/test ayrımı; açık senaryo pencereleri eğitimden dışlandı (sızıntı koruması).", "Model Karşılaştırma · veri seti"],
  ["8 · Matematiksel/istatistiksel analiz", "kanıt", "377 geçişte geçiş-farkında (100 m ızgara) hız profili, boy sınıfına göre e std (organizatör referansıyla karşılaştırmalı), e işareti, ROT–hız, trafik–hız korelasyonları.", "Veri Analizi · Jüri İçgörüleri"],
  ["9 · ML yöntemleri ve hiperparametre", "kanıt", "HGB / ExtraTrees / MLP × eksen/delta hedefleri; açık döngü MAE + kapalı döngü validasyonla seçim.", "Model Karşılaştırma"],
  ["10 · 3D köprü üstü görünümü", "kanıt", "Three.js simüle köprü üstü görünümü (kamera görüntüsü değildir).", "Sağ üst · 3D Köprü Üstü"],
  ["11 · Köprü perspektifi", "kanıt", "Baş / iskele / sancak / kıç kamera seçenekleri.", "3D · İsk/Baş/Snc/Kıç"],
  ["12 · 3D kıyı, köprü ve yapılar", "kısmi", "Resmî ENC: LNDARE kara, BRIDGE köprü tabliyeleri, 0–10 m sığlık yamaları, nokta engeller. Kara/köprü yüksekliği nominal; köprü ayağı geometrisi haritada YOK (çizilmez).", "3D görünüm (resmî mod)"],
  ["13 · Konum, pruva ve boyut", "kanıt", "Gövdeler gerçek boy × genişlikte, kendi gemi COG, hedefler AIS heading (yoksa COG) yönünde çizilir; isteğe bağlı dikdörtgen güvenlik alanı (mühendislik, resmî değil). Gövde tanısı: tools/govde_tani.py (anten ofseti veride yok, merkez varsayımı).", "3D + 2D"],
  ["14 · Dinamik CPA/TCPA ve alarmlar", "kanıt", "Her adımda CPA/TCPA tablosu, risk renkleri, kritik alarm vurgusu.", "Sağ alt · CPA/TCPA tablosu"],
  ["15 · Dinamik 2D trafik haritası", "kanıt", "Resmî ENC: kara, derinlik bantları (0–10 m tehlike vurgulu), köprü adları + VERCLR (15 Temmuz 58 m, FSM 64 m, YSS 66 m), OSM yer adları (yalnız görsel), TSS şerit + ORIENT okları, ayırım bölgesi, eksen, kapsam; adım adım trafik ve statik danışman.", "Orta · harita · lejant"],
  ["16 · Simülasyon videosu", "kısmi", "Playwright → MP4 (≥ 24 FPS, ≤ 3 dk, hız çarpanı ekranda). Jürinin açıklayacağı video senaryosuyla yeniden kaydedilecek; kimliği tahmin edilmez.", "tools/video_kayit.py · video/"],
  ["17 · CPA/TCPA zaman serisi", "kanıt", "Oynatıcıyla eşzamanlı CPA, gerçek ayrım ve TCPA grafikleri; tıklanabilir risk olayları.", "Sağ panel · CPA/TCPA zaman serisi"],
  ["18 · Yarışma günü faaliyet planı", "kanıt", "12 Aralık gerçekleşen saat saat faaliyetler (paket birleştirme → 7 final checkpoint → kontrol.py → doğrulama → analiz → teslim) SON_CIKTI_TR.md ve sunumda.", "SON_CIKTI_TR.md · sunum"],
  ["19 · Çoklu model ve karşılaştırma", "kanıt", "6 eğitilmiş model aynı koşullarda karşılaştırıldı; AI / kalkansız AI / temel çizgi kapalı döngü.", "Model Karşılaştırma"],
  ["20 · Genel veri setinde anomali tespiti", "kanıt", "Gerçek vakalar: SOG 102,2 kn, imkânsız hız, ROT ±127, heading–COG tutarsızlığı, konum sıçraması, veri boşluğu, tekrar/çelişkili kayıt; kayıt düzeyinde işlem.", "Anomaliler sekmesi"],
];
const ST_CLS: Record<St, string> = { "kanıt": "ok", "kısmi": "warn", "bekliyor": "dim", "eksik": "bad" };
const fx = (v: unknown, d = 1) => (typeof v === "number" && isFinite(v) ? v.toFixed(d) : "—");

export function CompetitionCenter({ onClose, health }: { onClose: () => void; health: Health | null }) {
  const [tab, setTab] = useState<Tab>("final");
  const [va, setVa] = useState<Record<string, any> | null>(null);  // eslint-disable-line @typescript-eslint/no-explicit-any
  const [fs, setFs] = useState<Record<string, any> | null>(null);  // eslint-disable-line @typescript-eslint/no-explicit-any
  useEffect(() => { api.veriAnalizi().then(setVa).catch(() => setVa(null)); api.finaller().then(setFs).catch(() => setFs(null)); }, []);
  const [d, setD] = useState<Merkez | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.merkez().then(setD).catch((e) => setErr(String(e))); }, []);
  const K = d?.kriterler;
  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-body center-modal" onClick={(e) => e.stopPropagation()} data-testid="competition-center">
        <div className="row-between"><h2>Yarışma Merkezi</h2><button onClick={onClose}>Kapat ✕</button></div>
        <div className="seg center-tabs">
          {([["final", "Final Sonuçları"], ["icgoru", "Jüri İçgörüleri"], ["veri", "Veri Analizi"], ["anomali", "Anomaliler"], ["kriter", "Yarışma Kriterleri"], ["model", "Model Karşılaştırma"], ["teslim", "Final Teslim Merkezi"], ["tekrar", "Tekrarlanabilirlik"]] as [Tab, string][])
            .map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>)}
        </div>
        {err && <div className="safety">Veri alınamadı: {err}</div>}
        {!d && !err && <div className="dim">Yükleniyor…</div>}
        {tab === "final" && <FinalSonuclari fs={fs} />}
        {tab === "icgoru" && <JuriIcgoruleri va={va} fs={fs} />}
        {tab === "veri" && <VeriAnalizi va={va} />}
        {tab === "anomali" && <Anomaliler va={va} />}
        {d && tab === "kriter" && (<>
          <p className="hint">Durum sütunu bir PUAN DEĞİLDİR; kanıtın olgunluğunu gösterir (kanıt / kısmi / bekliyor). Jüri puanı burada gösterilmez.</p>
          <table className="tbl crit-tbl"><thead><tr><th>Kriter (5 puan)</th><th>Durum</th><th>Kanıt</th><th>Nerede</th></tr></thead>
            <tbody>{CRITERIA.map(([n, st, ev, w]) => <tr key={n}><td>{n}</td><td className={ST_CLS[st]}>{st}</td><td className="small">{ev}</td><td className="small dim">{w}</td></tr>)}</tbody></table>
          <h3 className="sec">Kriter 1–3 · açık senaryolar · YEREL TAHMİN</h3>
          {!K ? <div className="dim small">Henüz hesaplanmadı: <span className="mono">python tools/kriterler.py</span> (backend/).</div> : (<>
            <p className="hint">{K.not} · {K.formul}. Çarpışma, karaya oturma, fiziksel ihlal veya çıkışa ulaşamama 1–3'ü geçersiz kılar.</p>
            <table className="tbl"><thead><tr><th>Senaryo</th><th>Politika</th><th>Geçerli</th><th>Rota hatası m</th><th>Zaman hatası s</th><th>Hız hatası kn</th><th>K1</th><th>K2</th><th>K3</th><th>min ayrım m</th></tr></thead>
              <tbody>{K.senaryolar.flatMap((s) => (["ai", "ai_raw", "baseline"] as const).map((p) => {
                const e = s.hatalar[p], g = s.guvenlik[p], c = p === "baseline" ? null : s.kriter_1_3[p];
                return <tr key={s.senaryo_id + p}><td>{s.senaryo_id}</td><td>{p === "ai" ? "AI + kalkan" : p === "ai_raw" ? "AI (kalkansız)" : "Resmî temel çizgi"}</td>
                  <td className={g?.valid_for_criteria_1_3 ? "ok" : "bad"}>{g?.valid_for_criteria_1_3 ? "evet" : (g?.invalid_reasons ?? []).join(", ")}</td>
                  <td>{fx(e?.route_m)}</td><td>{fx(e?.time_s, 0)}</td><td>{fx(e?.speed_kn, 2)}</td>
                  <td>{c ? fx(c["1_rota"], 2) : "ref."}</td><td>{c ? fx(c["2_zaman"], 2) : "ref."}</td><td>{c ? fx(c["3_hiz"], 2) : "ref."}</td>
                  <td>{fx(g?.min_official_separation_m, 0)}</td></tr>;
              }))}</tbody></table>
            <div className="crit-plots">{K.senaryolar.map((s) => <figure key={s.senaryo_id}><img src={`/api/officialpkg/kriterler/${s.grafik}`} alt={`${s.senaryo_id} s/e grafikleri`} loading="lazy" /><figcaption>{s.senaryo_id}: rota, e–s, hız–s, varış zamanı–s</figcaption></figure>)}</div>
          </>)}
        </>)}
        {d && tab === "model" && (<>
          <p className="hint">Seçili model: <b>{d.secili?.name ?? "—"}</b> · seçim ölçütü: {d.secili?.selected_by ?? "—"}</p>
          <table className="tbl"><thead><tr><th>Model</th><th>Algoritma</th><th>Hedef</th><th>Rota MAE °</th><th>Hız MAE kn</th><th>Kalıcılık rota MAE °</th><th>Kapalı döngü |e| m</th><th>Temas vekili geçiş</th><th>Çıkarım ms</th></tr></thead>
            <tbody>{d.modeller.map((m) => <tr key={m.name ?? ""} className={m.name === d.secili?.name ? "sel" : ""}><td>{m.name}</td><td>{m.algo}</td><td>{m.variant}</td>
              <td>{fx(m.val?.course_mae_deg, 2)}</td><td>{fx(m.val?.speed_mae_kn, 2)}</td><td>{fx(m.val_persistence?.course_mae_deg, 2)}</td>
              <td>{fx(m.closed_loop_val?.mean_abs_e_m, 1)}</td><td>{fx(m.closed_loop_val?.passages_with_contact, 0)}</td><td>{fx(m.infer_ms_batch15, 1)}</td></tr>)}</tbody></table>
          <h3 className="sec">Kapalı döngü değerlendirmeleri (aynı başlangıç, aynı metrik kodu)</h3>
          {Object.entries(d.degerlendirmeler).map(([name, agg]) => (
            <details key={name} open={name.startsWith("test_closed_loop")}><summary>{name}</summary>
              <table className="tbl"><thead><tr><th>Politika</th><th>n</th><th>Tamam</th><th>Karaya otur.</th><th>Fizik</th><th>|e| m</th><th>Resmî çarpışma geçişi</th><th>min ayrım p05 m</th><th>Rota hata m</th><th>Zaman hata s</th><th>Hız hata kn</th><th>Müdahale oranı</th></tr></thead>
                <tbody>{Object.entries(agg ?? {}).map(([p, r]) => <tr key={p}><td>{p}</td><td>{fx(r.n, 0)}</td><td>{fx(r.completed, 0)}</td><td>{fx(r.passages_grounded, 0)}</td><td>{fx(r.phys_viol, 0)}</td>
                  <td>{fx(r.mean_abs_e_m)}</td><td>{fx(r.off_coll_passages, 0)}</td><td>{fx(r.off_min_sep_p05_m, 0)}</td><td>{fx(r.im_route_m)}</td><td>{fx(r.im_time_s, 0)}</td><td>{fx(r.im_speed_kn, 2)}</td><td>{fx(r.override_rate, 3)}</td></tr>)}</tbody></table>
            </details>))}
        </>)}
        {d && tab === "teslim" && (<>
          <p className="hint">Çalıştırma: <span className="mono">MAREVIA_FINAL_TESLIM.bat</span> (finaller: data/official/v2_final/finaller). Yapı: MAREVIA.zip → cikti/ kod/ video/ sunum/.</p>
          {!d.teslim.ozet ? <div className="dim">Henüz teslim paketi üretilmedi.</div> : (
            <table className="tbl kv-tbl"><tbody>
              <tr><td>Senaryolar</td><td>{(d.teslim.ozet.senaryolar ?? []).join(", ")}</td></tr>
              <tr><td>İlk çalışma süresi</td><td>{fx(d.teslim.ozet.sure_sn_ilk_calisma, 1)} s (senaryo başına sınır 600 s)</td></tr>
              <tr><td>calistir.py çıkış kodu</td><td className={d.teslim.ozet.calistir_rc === 0 ? "ok" : "bad"}>{String(d.teslim.ozet.calistir_rc)}</td></tr>
              <tr><td>Determinizm (2. çalıştırma)</td><td className="small mono">{typeof d.teslim.ozet.determinizm === "string" ? d.teslim.ozet.determinizm : JSON.stringify(d.teslim.ozet.determinizm)}</td></tr>
              <tr><td>Resmî kontrol.py</td><td className={d.teslim.kontrol_raporu ? "ok" : "warn"}>{d.teslim.kontrol_raporu ? "çalıştırıldı (rapor aşağıda)" : "henüz çalıştırılmadı — MAREVIA_FINAL_TESLIM.bat"}</td></tr>
              <tr><td>ZIP</td><td>{d.teslim.zip_var ? `${d.teslim.zip_mb} MB · ${d.teslim.ozet.zip?.dosya ?? "?"} dosya · bütünlük ${d.teslim.ozet.zip?.butunluk ? "tamam" : "HATA"} · klasörler: ${(d.teslim.ozet.zip?.klasorler ?? []).join(", ")}` : "yok"}</td></tr>
            </tbody></table>)}
          {(d.teslim.kontrol_raporu || d.teslim.yerel_denetim) && <pre className="pre-box">{d.teslim.kontrol_raporu ?? d.teslim.yerel_denetim}</pre>}
        </>)}
        {d && tab === "tekrar" && (
          <table className="tbl kv-tbl"><tbody>
            <tr><td>Model</td><td className="mono">{d.secili?.name ?? "—"}</td></tr>
            <tr><td>Model SHA-256</td><td className="mono small">{d.modeller.find((m) => m.name === d.secili?.name)?.sha256 ?? "—"}</td></tr>
            <tr><td>Tohum (seed)</td><td className="mono">{d.modeller.find((m) => m.name === d.secili?.name)?.seed ?? "—"}</td></tr>
            <tr><td>Veri seti</td><td className="mono small">{d.veri_seti ? `${d.veri_seti.version} · ${d.veri_seti.rows} satır · ${(d.veri_seti.features ?? []).length} özellik` : "—"}</td></tr>
            <tr><td>Arayüz derlemesi</td><td className="mono small">{health?.frontend_build ?? "—"}</td></tr>
            <tr><td>Çalışma anı</td><td>Çevrimdışı · harici LLM/servis yok · çıkarım tek iş parçacığı, deterministik</td></tr>
            <tr><td>Test kanıtı</td><td>TEST_RESULTS.md · scripts\test.ps1 (pytest + tsc + derleme) · tools/e2e_ui.py (tarayıcı)</td></tr>
          </tbody></table>)}
      </div>
    </div>
  );
}
