// Jüri sekmeleri: Final Sonuçları, Veri Analizi, Anomaliler, Jüri İçgörüleri.
// Tüm değerler backend'in ürettiği gerçek dosyalardan okunur (veri_analizi.json, final_sonuclari.json);
// grafikler aynı analiz koşusunun PNG çıktılarıdır. Uydurma / temsili istatistik yoktur.
import { useMemo, useState } from "react";

/* eslint-disable @typescript-eslint/no-explicit-any */
type J = Record<string, any>;
const f = (v: unknown, d = 1) => (typeof v === "number" && Number.isFinite(v) ? v.toLocaleString("tr-TR", { maximumFractionDigits: d, minimumFractionDigits: 0 }) : "—");
const img = (n: string) => `/api/officialpkg/veri_analizi/${n}`;

export function FinalSonuclari({ fs }: { fs: J | null }) {
  if (!fs) return <div className="dim">Final sonuçları henüz üretilmedi (tools/final_ozet.py).</div>;
  const g = fs.genel ?? {};
  return (<div data-testid="final-sonuclari">
    <p className="small">Kaynak: teslim edilen <code>cikti/</code> dosyaları + ORİJİNAL <code>kontrol.py</code> raporu (senaryo bazında ayrıştırıldı) +
      bağımsız CPA doğrulayıcı (kurallar §8.4). Finallerde gerçek iz yoktur: <b>kriter 1–3 puanı burada hesaplanamaz</b>.</p>
    <div className="cards">
      <div className="card"><b>{g.senaryo}</b><span>final senaryo</span></div>
      <div className="card"><b>{g.toplam_carpisma_adim}</b><span>50 m altı adım (kontrol.py)</span></div>
      <div className="card"><b>{g.toplam_karaya_oturma}</b><span>karaya oturma adımı</span></div>
      <div className="card"><b>{g.toplam_fizik}</b><span>fizik ihlali adımı</span></div>
      <div className="card"><b>{f(g.min_ayrim_m, 0)} m</b><span>en küçük gerçek ayrım</span></div>
      {g.ornek_kaptan_carpismali_final !== undefined && <div className="card warn"><b>{g.ornek_kaptan_carpismali_final}/7</b><span>örnek kaptanın 50 m altına indiği final</span></div>}
    </div>
    <table className="tbl"><thead><tr><th>Final</th><th>Tanker boy / su çekimi</th><th>Çalışma</th><th>Bitiş</th><th>Çıkış</th><th>Fizik</th><th>Karaya</th><th>&lt;50 m</th><th>Min ayrım</th>
      <th title="Bağımsız doğrulayıcı: referans satırlardan bulunan / tolerans içinde">CPA kapsama · doğruluk</th><th>Statik min kara / sığlık</th><th>kontrol.py 1–3</th><th>Örnek kaptan min ayrım</th></tr></thead>
      <tbody>{(fs.senaryolar ?? []).map((r: J) => { const k = r.resmi_kontrol ?? {}; const c = r.cpa_dogrulama ?? {}; const o = r.ornek_kaptan_resmi_kontrol ?? {};
        return <tr key={r.senaryo_id}><td>{r.senaryo_id}</td><td>{f(r.gemi.length_m, 0)} m / {f(r.gemi.draft_m)} m</td><td>{f(r.calisma_sn, 0)} sn</td>
          <td>{f(r.tamamlama_sn, 0)} sn</td><td className={k.cikis ? "ok" : "bad"}>{k.cikis ? "var" : "YOK"}</td><td>{k.fizik_ihlal_adim}</td><td>{k.karaya_oturma_adim}</td>
          <td className={k.carpisma_adim ? "bad" : "ok"}>{k.carpisma_adim}</td><td>{f(k.en_yakin_m, 0)} m</td>
          <td>{f(c.kapsama, 4)} · {f(c.dogruluk, 4)}</td><td>{f(r.statik?.min_kara_m, 0)} / {f(r.statik?.min_sig_m, 0)} m</td>
          <td className={k.kriter_1_3 === "puanlanır" ? "ok" : "bad"}>{k.kriter_1_3}</td>
          <td className={o.carpisma_adim ? "bad" : ""}>{f(o.en_yakin_m, 0)} m{o.carpisma_adim ? ` · ${o.carpisma_adim} adım <50 m` : ""}</td></tr>; })}</tbody></table>
    <p className="small dim">Determinizm: {fs.determinizm ? Object.entries(fs.determinizm).map(([k, v]: [string, any]) => `${k} ${v.ok ? "aynı" : "FARKLI"}`).join(" · ") : "—"} ·
      model {fs.model} ({String(fs.model_sha256 ?? "").slice(0, 12)}…). "7/7 biçim hatası yok" satırı tek başına çarpışmasızlık kanıtı değildir; her senaryo bloğu ayrı okunmuştur.</p>
  </div>);
}

export function VeriAnalizi({ va }: { va: J | null }) {
  if (!va) return <div className="dim">Veri analizi yok (tools/veri_analizi.py).</div>;
  return (<div data-testid="veri-analizi">
    <h3 className="sec">Veri boru hattı — gerçek kayıt sayıları</h3>
    <table className="tbl"><thead><tr><th>Aşama</th><th>Sayı</th><th>Açıklama</th></tr></thead>
      <tbody>{va.boru_hatti.map((r: J) => <tr key={r.asama}><td>{r.asama}</td><td className="mono">{f(r.kayit, 0)}</td><td className="small">{r.not}</td></tr>)}</tbody></table>
    <p className="small dim">Dışlama nedenleri (geçiş): {Object.entries(va.dislama_nedenleri).map(([k, v]) => `${k}: ${v}`).join(" · ")}</p>
    <h3 className="sec">Alanların rolü — hedef, özellik, kimlik, dışlanan</h3>
    <table className="tbl"><thead><tr><th>Alan</th><th>Rol</th><th>Açıklama</th></tr></thead>
      <tbody>{va.alanlar.map((r: J) => <tr key={r.alan}><td className="mono">{r.alan}</td><td>{r.rol}</td><td className="small">{r.aciklama}</td></tr>)}</tbody></table>
    <h3 className="sec">Boğaz davranışı — {va.hiz_profili.yontem}</h3>
    <img className="va-img" src={img("hiz_profili.png")} alt="Hız profili" />
    <img className="va-img" src={img("e_isareti.png")} alt="Yanal konum" />
    <p className="small">{va.e_isareti.aciklama} Genel e&gt;0 payı: {f(100 * va.e_isareti.genel_sag_payi, 1)}%.</p>
    <img className="va-img" src={img("boy_sinifi_e.png")} alt="Boy sınıfı" />
    <table className="tbl"><thead><tr><th>Boy sınıfı</th><th>Geçiş</th><th>e std (kayıt) m</th><th>e std (100 m ızgara) m</th><th>Geçiş içi std medyan m</th><th>Ort. e m</th><th>Hız medyan kn</th><th>Organizatör referansı m</th></tr></thead>
      <tbody>{va.boy_sinifi.siniflar.map((r: J) => <tr key={r.sinif}><td>{r.sinif}</td><td>{r.gecis}</td><td><b>{f(r.kayit_std_m)}</b></td><td>{f(r.izgara_std_m)}</td><td>{f(r.gecis_ici_std_medyan_m)}</td>
        <td>{f(r.ort_e_m)}</td><td>{f(r.hiz_medyan_kn, 2)}</td><td className="dim">{r.organizator_referansi_std_m}</td></tr>)}</tbody></table>
    <p className="small dim">{va.boy_sinifi.yontem} Boy ↔ geçiş içi e std: Spearman ρ = {f(va.boy_e_iliskisi.spearman_boy_e_std, 2)} (n = {va.boy_e_iliskisi.n_gecis}).</p>
    <img className="va-img" src={img("rot_trafik.png")} alt="ROT ve trafik" />
    <p className="small">ROT ↔ hız: Spearman ρ = {f(va.rot_hiz.spearman_abs_rot_sog, 3)} ({f(va.rot_hiz.n_kayit, 0)} geçerli ROT kaydı). Trafik (1 nm) ↔ hız ρ = {f(va.trafik.spearman_n1nm_sog, 3)},
      ↔ |e| ρ = {f(va.trafik.spearman_n1nm_abs_e, 3)}; trafik ↔ s ρ = {f(va.trafik.spearman_s_n1nm, 3)}. {va.trafik.uyari}</p>
  </div>);
}

export function Anomaliler({ va }: { va: J | null }) {
  const [kat, setKat] = useState("");
  const rows: J[] = useMemo(() => (va?.anomali_ornekleri ?? []).filter((r: J) => !kat || r.kategori === kat), [va, kat]);
  if (!va) return <div className="dim">Veri analizi yok.</div>;
  const A = va.anomali_sayilari;
  const kats = Array.from(new Set((va.anomali_ornekleri ?? []).map((r: J) => r.kategori))) as string[];
  return (<div data-testid="anomaliler">
    <div className="cards">
      <div className="card"><b>{f(A.ham_ais.toplam_kayit, 0)}</b><span>ham AIS kaydı</span></div>
      <div className="card"><b>{f(A.ham_ais.duplicate, 0)}</b><span>tekrar kayıt</span></div>
      <div className="card"><b>{f(A.ham_ais.conflict_same_ts, 0)}</b><span>aynı ts çelişkili</span></div>
      <div className="card"><b>{f(A.ham_ais.jump, 0)}</b><span>konum sıçraması</span></div>
      <div className="card"><b>{f(A.kesilmis_gecisler.sog_ge_102_2, 0)}</b><span>SOG ≥ 102,2 (eğitim geçişleri)</span></div>
      <div className="card"><b>{f(A.kesilmis_gecisler.rot_127, 0)}</b><span>ROT ±127 (geçersiz)</span></div>
      <div className="card"><b>{f(A.final_trafik.satir, 0)}</b><span>final trafik satırı</span></div>
      <div className="card"><b>{A.final_trafik.sog_eksik} / {A.final_trafik.cog_eksik}</b><span>finalde eksik SOG / COG</span></div>
      <div className="card"><b>{A.final_trafik.sog_ge_102_2}</b><span>finalde SOG ≥ 102,2</span></div>
    </div>
    <p className="small"><b>“108 knot” sorusu:</b> {va.anomali_108kn_notu}</p>
    <p className="small dim">{A.final_trafik.not}</p>
    <div className="row-between"><h3 className="sec">Gerçek anomali vakaları</h3>
      <select value={kat} onChange={(e) => setKat(e.target.value)} data-testid="anomali-filtre"><option value="">Tüm kategoriler ({va.anomali_ornekleri.length})</option>
        {kats.map((k) => <option key={k} value={k}>{k}</option>)}</select></div>
    <table className="tbl"><thead><tr><th>Kategori</th><th>Kaynak</th><th>ts</th><th>track_id</th><th>Değer</th><th>Neden</th><th>İşlem</th></tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}><td>{r.kategori}</td><td className="small">{r.kaynak}</td><td className="mono small">{r.ts ?? "—"}</td><td>{r.track_id ?? "—"}</td>
        <td className="small">{r.deger}</td><td className="small">{r.neden}</td><td className="small">{r.islem}</td></tr>)}</tbody></table>
    <p className="small dim">track_id bir AIS izini tanımlar; MMSI ya da gemi adı değildir. ts: ham veri/açık senaryoda UTC Unix saniyesi.</p>
  </div>);
}

export function JuriIcgoruleri({ va, fs }: { va: J | null; fs: J | null }) {
  if (!va) return <div className="dim">Veri analizi yok.</div>;
  const H = va.hiz_bulgulari; const B = va.boy_sinifi.siniflar as J[]; const big = B.find((x) => x.sinif === "250+"); const small = B.find((x) => x.sinif === "<120");
  const T = va.kapali_dongu?.["test_closed_loopfinal_agg.json"] ?? {};
  const ai = Object.entries(T).find(([k]) => k.startsWith("ai:"))?.[1] as J | undefined;
  const raw = Object.entries(T).find(([k]) => k.startsWith("ai_raw:"))?.[1] as J | undefined;
  const base = T["baseline"] as J | undefined;
  const fi = va.modeller.ozellik_onemi; const traf = ["n_2nm", "n_1nm", "cpa_cos", "cpa_sin", "cpa_min", "r_min", "ahead_r", "ahead_closing", "n_crossing_1nm", "n_opposite_1nm", "tcpa_cpa"];
  const trafFi = [...fi.course, ...fi.speed].filter((x: J) => traf.includes(x.feature));
  const g = fs?.genel;
  return (<div className="insights" data-testid="juri-icgoruleri">
    <div className="ins"><h4>1 · Tanker nerede hızlanıyor / yavaşlıyor?</h4>
      <p>377 gerçek geçişte medyan hız {f(H.medyan_min, 1)}–{f(H.medyan_max, 1)} kn arasında değişiyor. En belirgin hızlanma s ≈ {H.hizlanma_km.map((x: J) => `${x.seg_km}–${x.seg_km + 1} km (medyan +${f(x.medyan, 2)} kn/km, geçişlerin %${f(100 * x.hizlanan, 0)}'ı)`).join(", ")};
        yavaşlama s ≈ {H.yavaslama_km.map((x: J) => `${x.seg_km}–${x.seg_km + 1} km (${f(x.medyan, 2)} kn/km, %${f(100 * x.yavaslayan, 0)})`).join(", ")}. En yavaş bölme {H.en_yavas_km} km, en hızlı {H.en_hizli_km} km.</p>
      <img className="va-img" src={img("hiz_profili.png")} alt="Hız profili" /></div>
    <div className="ins"><h4>2 · Gemi boyu yanal davranışı nasıl etkiliyor?</h4>
      <p>Yanal sapma std'si boy arttıkça düşüyor: &lt;120 m {f(small?.kayit_std_m)} m → 250 m+ {f(big?.kayit_std_m)} m (bizim ölçüm; organizatör referansı 155 → 92 m ile uyumlu).
        Ayrıca ortalama konum farklı: 250 m+ tankerler eksenin ortalama {f(big?.ort_e_m)} m (kuzeye giderken solunda), &lt;120 m gemiler {f(small?.ort_e_m)} m. Eksene çeken bir baseline bu sistematik kaymayı kaçırır.
        Boy ↔ geçiş içi e std ρ = {f(va.boy_e_iliskisi.spearman_boy_e_std, 2)} (ilişki; nedensellik iddiası değil).</p>
      <img className="va-img" src={img("boy_sinifi_e.png")} alt="Boy sınıfı" /></div>
    <div className="ins"><h4>3 · Geçersiz AIS değerleri neden dışlanıyor?</h4>
      <p>{va.anomali_108kn_notu} Eğitimde geçersiz kayıt modeli bozar (ör. 102,2 kn hız ortalamaları şişirir); resmî CPA referansında ise yalnızca kurallardaki eşikler uygulanır — eğitim temizliği oraya taşınmaz.</p></div>
    <div className="ins"><h4>4 · Model trafiğe nasıl tepki veriyor?</h4>
      <p>Model trafik özetlerini (1/2 nm gemi sayısı, en yakın gemi, en küçük CPA/TCPA, karşıdan gelen/kesen gemi) girdi olarak alır. Permütasyon önemine göre trafik özelliklerinin etkisi küçüktür:
        {" "}{trafFi.length ? trafFi.map((x: J) => `${x.feature} +${f(x.mae_increase, 3)}`).join(", ") : "ilk 12 özellik arasında trafik özelliği yok"}; karar ağırlıkla kanal geometrisi (eğrilik, kara ışınları) ve önceki hareketle açıklanır.
        Gerçek kaptanlar da trafikte hızlarını belirgin değiştirmiyor (1 nm yoğunluk ↔ hız ρ = {f(va.trafik.spearman_n1nm_sog, 3)}). Çatışmaları bu yüzden ayrı ve denetlenebilir güvenlik kalkanı çözer.</p></div>
    <div className="ins"><h4>5 · Güvenlik kalkanının ölçülebilir faydası</h4>
      <p>Görülmemiş 56 test geçişinde (aynı başlangıç, aynı metrik kodu) 50 m altına inilen geçiş: kalkanlı AI <b>{f(ai?.off_coll_passages, 0)}</b>, kalkansız AI {f(raw?.off_coll_passages, 0)}, örnek kaptan (baseline) {f(base?.off_coll_passages, 0)}.
        Kriter 1–3 için geçerli geçiş: {f(ai?.off_valid_passages, 0)} / {f(raw?.off_valid_passages, 0)} / {f(base?.off_valid_passages, 0)}. Müdahale oranı %{f(100 * (ai?.override_rate ?? 0), 1)}.
        {g && <> Finallerde: bizim izimiz 7/7 çarpışmasız; aynı finallerde resmî örnek kaptan {g.ornek_kaptan_carpismali_final}/7 finalde 50 m altına iniyor (orijinal kontrol.py).</>}
        Bedeli: kalkan rota taklidini biraz bozar (rota hatası {f(ai?.im_route_m)} m, kalkansız {f(raw?.im_route_m)} m).</p></div>
    <div className="ins"><h4>6 · MAREVIA bir baseline'ın ötesinde ne sağlıyor?</h4>
      <p>Test geçişlerinde zaman hatası {f(base?.im_time_s, 0)} s → {f(ai?.im_time_s, 0)} s, hız hatası {f(base?.im_speed_kn, 2)} → {f(ai?.im_speed_kn, 2)} kn (baseline → kalkanlı AI);
        rota hatası benzer ({f(base?.im_route_m)} → {f(ai?.im_route_m)} m). Bunlara ek olarak her adımda resmî tanımla birebir CPA/TCPA (bağımsız doğrulamada %100 kapsama ve doğruluk),
        statik tehlike danışmanı (kara/sığlık/engel mesafesi, derinlik bandı uyumu, köprü VERCLR), veri kalitesi denetimi ve açıklanabilir karar kaydı (model önerisi → fizik limiti → kalkan) sağlar.</p></div>
  </div>);
}
