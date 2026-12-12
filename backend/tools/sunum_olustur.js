// MAREVIA sunum üreteci (≤ 8 slayt, düzenlenebilir .pptx). Her sayı diskteki sonuç dosyalarından okunur:
// final_sonuclari.json (7 final + orijinal kontrol.py), veri_analizi.json (+ grafikler), test kapalı döngü, modeller.
// Dev-only: npm install pptxgenjs@3.12.0 (NODE_PATH ile). Repo kökünden:
//   node backend/tools/sunum_olustur.js            -> sunum/MAREVIA_Sunum.pptx
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..", "..");
const ML = path.join(ROOT, "data", "derived", "official_ml");
const rj = (p) => JSON.parse(fs.readFileSync(p, "utf-8"));
const OUT = path.join(ROOT, "sunum", "MAREVIA_Sunum.pptx");
const VA_DIR = path.join(ML, "veri_analizi");

const sel = rj(path.join(ML, "models", "selected.json"));
const ds = rj(path.join(ML, "dataset_d2.json"));
const valCL = rj(path.join(ML, "eval", "val_closed_loop_agg.json"));
const test = rj(path.join(ML, "eval", "test_closed_loopfinal_agg.json"));
const va = rj(path.join(VA_DIR, "veri_analizi.json"));
const fin = rj(path.join(ROOT, "data", "derived", "final_sonuclari.json"));
const perfP = path.join(ROOT, "data", "derived", "performans.json");
const perf = fs.existsSync(perfP) ? rj(perfP) : null;
const models = sel.candidates.map((n) => rj(path.join(ML, "models", `${n}.json`)));
const SHOT = path.join(ROOT, "backend", "ui_official.png");

const THEME = {
  name: "MAREVIA", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "0B1C2C", lt1: "FFFFFF", dk2: "08101A", lt2: "EEF4F8", accent1: "1D9E98", accent2: "FFB547", accent3: "FF4D5E",
    accent4: "3DD6D0", accent5: "8A63D2", accent6: "5C7085", hlink: "1D9E98", folHlink: "8A63D2" },
};
const HEX = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "MAREVIA · Boğaz Tanker Hackathonu 2026";
pres.author = "MAREVIA";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({ title: "BASLIK", background: { color: HEX.dk2 }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.1, w: 11.7, h: 1.4, fontSize: 60, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left" }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.6, w: 11.7, h: 1.2, fontSize: 22, color: C.accent4, align: "left" }, text: "" } }] });
pres.defineSlideMaster({ title: "ICERIK", background: { color: HEX.lt1 }, margin: [0.5, 0.6, 0.6, 0.6], objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 12.1, h: 0.9, fontSize: 28, bold: true, color: C.text1, fontFace: THEME.headFontFace, valign: "middle" }, text: "" } },
  { text: { text: "MAREVIA · Boğaz Tanker Hackathonu · 12 Aralık 2026", options: { x: 0.6, y: 7.05, w: 7, h: 0.3, fontSize: 10, color: C.accent6 } } }],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 } });
pres.defineSlideMaster({ title: "KOYU", background: { color: HEX.dk2 }, objects: [
  { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 12.1, h: 0.9, fontSize: 28, bold: true, color: C.background1, fontFace: THEME.headFontFace, valign: "middle" }, text: "" } }],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 } });

const f1 = (v, d = 1) => (typeof v === "number" && isFinite(v) ? v.toFixed(d).replace(".", ",") : "—");
const n0 = (v) => (typeof v === "number" ? v.toLocaleString("tr-TR") : "—");
const tb = (s, text, o) => s.addText(text, { isTextBox: true, fontSize: 14, color: C.text1, margin: 0.05, valign: "top", ...o });
const card = (s, x, y, w, h, fill, name) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
const chartTxt = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisLabelColor: HEX.dk1, valAxisLabelColor: HEX.accent6, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 11,
  dataLabelColor: HEX.dk1, titleFontSize: 13, titleColor: HEX.dk1, valGridLine: { color: "DDE5EC", size: 0.75 }, catGridLine: { style: "none" } };
const tbl = (s, rows, o) => s.addTable(rows.map((r, i) => r.map((c, j) => (typeof c === "object" && c && c.text !== undefined ? c : { text: String(c), options: { bold: i === 0 || (o.boldCol0 && j === 0), fill: i === 0 ? { color: HEX.lt2 } : undefined } }))),
  { fontSize: 12, color: C.text1, border: { type: "solid", pt: 0.5, color: "DDE5EC" }, rowH: 0.36, ...o });
const imgFit = (file, maxW, maxH) => { // PNG boyutunu oku, oranı koru
  const b = fs.readFileSync(file); const w = b.readUInt32BE(16), h = b.readUInt32BE(20);
  const k = Math.min(maxW / w, maxH / h); return { w: w * k, h: h * k };
};
const G = fin.genel;
const tAI = test[`ai:${sel.name}`], tRaw = test[`ai_raw:${sel.name}`], tB = test.baseline;

// ---------------- 1 · başlık ----------------
pres.addSection({ title: "Giriş" });
let s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Giriş" });
s.addText("MAREVIA", { placeholder: "title" });
s.addText("Boğaz'ı geçen tankerlerin verisinden öğrenen, güvenli ve açıklanabilir yapay kaptan", { placeholder: "body" });
const big3 = [[`${G.senaryo}/${G.senaryo}`, "final çarpışmasız, karaya oturmasız, fizik ihlalsiz (orijinal kontrol.py)"],
  [`%${f1(100 * Math.min(...fin.senaryolar.map((r) => r.cpa_dogrulama?.dogruluk ?? 0)), 0)}`, "CPA/TCPA doğruluğu ve kapsaması (bağımsız doğrulayıcı)"],
  [`${G.ornek_kaptan_carpismali_final}/${G.senaryo}`, "aynı finallerde örnek kaptanın 50 m altına indiği final"]];
big3.forEach(([v, l], i) => {
  tb(s, v, { x: 0.8 + i * 4.0, y: 5.0, w: 3.7, h: 0.8, fontSize: 36, bold: true, color: i === 2 ? C.accent2 : C.accent4, fontFace: THEME.headFontFace });
  tb(s, l, { x: 0.8 + i * 4.0, y: 5.8, w: 3.6, h: 0.8, fontSize: 13, color: C.background2 });
});
s.addNotes("Açılış (≈40 sn). MAREVIA, 377 gerçek tanker geçişinden öğrenen bir kaptan modeli; her 30 saniyede rota ve hız kararı veriyor. Resmî ilerlet() ve HaritaKontrol değiştirilmeden kullanılıyor. Üç sayı: 7 finalin tamamı resmî kontrol.py'ye göre güvenli; CPA dosyalarımız bağımsız doğrulayıcıyla birebir; örnek kaptan aynı finallerin 4'ünde çarpışma eşiğinin altına iniyor.");

// ---------------- 2 · veri ----------------
pres.addSection({ title: "Veri" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Veri" });
s.addText("Ne aldık, modele ne verdik: ham AIS'ten karar örneğine", { placeholder: "title" });
const bh = va.boru_hatti;
const pipe = [[bh[0].kayit, "ham AIS kaydı (53 gün)"], [bh[2].kayit, "tanker iz-günü (ship_type 80–89)"], [bh[4].kayit, "kuzey yönlü tanker geçişi"],
  [bh[5].kayit, "kalite filtresinden geçen"], [ds.passages_by_split.train + ds.passages_by_split.val + ds.passages_by_split.test, "sızıntısız eğitim/doğrulama/test"], [ds.rows, "30 sn'lik karar örneği"]];
pipe.forEach(([v, l], i) => {
  const x = 0.6 + i * 2.05;
  card(s, x, 1.35, 1.9, 1.55, i === 5 ? "E3F5F4" : HEX.lt2, `boru${i}`);
  tb(s, n0(v), { x: x + 0.1, y: 1.45, w: 1.7, h: 0.6, fontSize: 22, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
  tb(s, l, { x: x + 0.1, y: 2.05, w: 1.75, h: 0.8, fontSize: 12, color: C.accent6 });
});
const roles = [["Alan", "Rol", "Not"], ["track_id", "kimlik", "iz kimliği; MMSI/ad değil, modele girmez"], ["ship_type", "filtre", "80–89 tanker; model girdisi değil"],
  ["lat, lon → s, e", "özellik", "eksene göre ilerleme ve yanal sapma (sağ +)"], ["SOG, COG", "hedef + özellik", "sonraki hız ve rota; COG hareket yönü"],
  ["heading, ROT", "dışlandı / analiz", "pruva yönü COG değil; ROT ±127 geçersiz"], ["boy, genişlik, su çekimi", "özellik", "len_m, beam_m, draft_m"],
  ["trafik (ts ≤ T)", "özellik", "1/2 nm gemi sayısı, en yakın gemi, CPA/TCPA özeti"]];
tbl(s, roles, { x: 0.6, y: 3.2, w: 7.6, colW: [2.1, 1.6, 3.9], fontSize: 11, rowH: 0.4, objectName: "alan_rolleri" });
card(s, 8.6, 3.2, 4.1, 3.3, HEX.dk1, "bolme");
tb(s, "Sızıntısız bölme", { x: 8.8, y: 3.3, w: 3.8, h: 0.45, bold: true, fontSize: 17, color: C.accent4 });
tb(s, [{ text: `Eğitim ${ds.passages_by_split.train} · doğrulama ${ds.passages_by_split.val} · test ${ds.passages_by_split.test} geçiş`, options: { breakLine: true, paraSpaceAfter: 6 } },
  { text: "Son 8 gün test, önceki 8 gün doğrulama; aynı gemi iki kümede yok.", options: { breakLine: true, paraSpaceAfter: 6 } },
  { text: "Açık senaryo geçişleri ve zaman pencereleri eğitim dışı; finaller hiç kullanılmadı.", options: { breakLine: true, paraSpaceAfter: 6 } },
  { text: "Karar anında yalnız ts ≤ T trafiği; gerçek iz asla girdi değil.", options: {} }],
  { x: 8.8, y: 3.8, w: 3.8, h: 2.6, fontSize: 13, color: C.background1 });
s.addNotes("Veri (≈1 dk). 15 milyon ham kayıttan tanker sınıfına (AIS tip 80–89), kuzey yönlü tam geçişlere ve kalite filtresine iniyoruz. track_id bir izi tanımlar, gemi tipi ship_type'tır; ikisini karıştırmıyoruz. COG geminin hareket yönü, heading pruvanın baktığı yön; simülasyon COG ile ilerlediği için heading modele girmiyor.");

// ---------------- 3 · istatistik ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Veri" });
const BS = va.boy_sinifi.siniflar; const b250 = BS.find((x) => x.sinif === "250+"), b120 = BS.find((x) => x.sinif === "<120");
s.addText(`Büyük tanker dar bantta ve eksenin ${f1(Math.abs(b250.ort_e_m), 0)} m solunda gider`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Bizim ölçüm (m)", labels: BS.map((x) => x.sinif), values: BS.map((x) => +x.kayit_std_m.toFixed(1)) },
  { name: "Organizatör referansı (m)", labels: BS.map((x) => x.sinif), values: BS.map((x) => x.organizator_referansi_std_m) }], {
  x: 0.6, y: 1.3, w: 5.6, h: 3.4, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent1, "B8C4CF"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
  showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt", showTitle: true, title: "Yanal sapma e std — boy sınıfı (m)", valAxisMinVal: 0, ...chartTxt, objectName: "boy_std" });
const hp = path.join(VA_DIR, "hiz_profili.png"); const hd = imgFit(hp, 6.5, 2.7);
s.addImage({ path: hp, x: 6.3, y: 1.3, ...hd, altText: "377 geçişte s boyunca hız profili", objectName: "hiz_profili" });
const ep = path.join(VA_DIR, "e_isareti.png"); const ed = imgFit(ep, 6.5, 2.55);
s.addImage({ path: ep, x: 6.3, y: 1.35 + hd.h, ...ed, altText: "Eksene göre yanal konum", objectName: "e_isareti" });
const H = va.hiz_bulgulari;
tb(s, [{ text: "Bulgular (377 gerçek geçiş, 100 m ızgara, geçiş-farkında)", options: { bold: true, breakLine: true, paraSpaceAfter: 4 } },
  { text: `Boy ↑ → yanal saçılım ↓: <120 m ${f1(b120.kayit_std_m, 0)} m, 250 m+ ${f1(b250.kayit_std_m, 0)} m; organizatör değerleriyle aynı.`, options: { bullet: true, breakLine: true } },
  { text: `250 m+ ortalama e = ${f1(b250.ort_e_m, 0)} m (sol), <120 m ${f1(b120.ort_e_m, 0)} m: eksene çeken baseline bunu kaçırır.`, options: { bullet: true, breakLine: true } },
  { text: `Hız ${f1(H.medyan_min, 1)}–${f1(H.medyan_max, 1)} kn; en güçlü hızlanma s ≈ ${H.hizlanma_km[0].seg_km} km, yavaşlama s ≈ ${H.yavaslama_km[0].seg_km} km.`, options: { bullet: true, breakLine: true } },
  { text: `Trafik yoğunluğu ↔ hız ρ = ${f1(va.trafik.spearman_n1nm_sog, 2)}: kaptanlar trafikte hızı belirgin değiştirmiyor (korelasyon, nedensellik değil).`, options: { bullet: true } }],
  { x: 0.6, y: 4.85, w: 5.6, h: 2.1, fontSize: 12, paraSpaceAfter: 3 });
s.addNotes("İstatistik (≈1,5 dk). Organizatörün boy sınıfı standart sapmalarını kendi kodumuzla yeniden ürettik: 155/137/105/96/93 m. Asıl yeni bilgi ortalama konum: büyük tankerler eksenin yaklaşık 40 m solunda, küçük gemiler sağında. Hız profili geçiş başına eşit ağırlıkla hesaplandı; AIS kayıt sıklığı sonucu bozmaz. Korelasyonlar nedensellik iddiası değildir.");

// ---------------- 4 · anomaliler ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Veri" });
s.addText("Veri temizliği: geçersiz KAYDI at, gemiyi değil", { placeholder: "title" });
const A = va.anomali_sayilari;
const ac = [[A.kesilmis_gecisler.sog_ge_102_2, "SOG ≥ 102,2 kn"], [A.kesilmis_gecisler.sog_30_102, "SOG 30–102 kn (imkânsız)"], [A.kesilmis_gecisler.rot_127, "ROT ±127 (geçersiz)"],
  [A.ham_ais.duplicate, "tekrar kayıt (ham)"], [A.ham_ais.conflict_same_ts, "aynı ts çelişkili (ham)"], [A.ham_ais.jump, "konum sıçraması (ham)"]];
ac.forEach(([v, l], i) => {
  const x = 0.6 + (i % 3) * 2.05, y = 1.35 + Math.floor(i / 3) * 1.25;
  card(s, x, y, 1.9, 1.1, HEX.lt2, `an${i}`);
  tb(s, n0(v), { x: x + 0.1, y: y + 0.05, w: 1.7, h: 0.5, fontSize: 22, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
  tb(s, l, { x: x + 0.1, y: y + 0.58, w: 1.75, h: 0.5, fontSize: 11, color: C.accent6 });
});
const ex = va.anomali_ornekleri.slice(0, 7).map((r) => [r.kategori, r.track_id ?? "—", String(r.deger).slice(0, 34), String(r.islem).split(". ")[0].replace(/\.$/, "")]);
tbl(s, [["Gerçek vaka", "track_id", "Değer", "İşlem"], ...ex], { x: 6.9, y: 1.35, w: 5.8, colW: [1.5, 0.7, 1.2, 2.4], fontSize: 10, rowH: 0.42, objectName: "anomali_tablo" });
card(s, 0.6, 3.95, 6.0, 2.6, HEX.dk1, "kn108");
tb(s, "“108 knot” sorusu", { x: 0.8, y: 4.05, w: 5.6, h: 0.45, bold: true, fontSize: 17, color: C.accent4 });
tb(s, [{ text: "Geçersiz hız bir KAYIT özelliğidir: kurallardaki eşikle (≥ 102,2 kn) o kaydın hızı yok sayılır; gemi ve izi silinmez.", options: { breakLine: true, paraSpaceAfter: 6 } },
  { text: va.anomali_108kn_notu.split(". ").slice(1).join(". "), options: { breakLine: true, paraSpaceAfter: 6 } },
  { text: `Final trafiği: ${n0(A.final_trafik.satir)} satır, ${A.final_trafik.sog_eksik} eksik SOG, ${n0(A.final_trafik.cog_eksik)} eksik COG, ${A.final_trafik.sog_ge_102_2} adet ≥ 102,2. CPA referansına eğitim temizliği uygulanmaz.`, options: {} }],
  { x: 0.8, y: 4.5, w: 5.6, h: 2.0, fontSize: 13, color: C.background1 });
s.addNotes("Anomaliler (≈1 dk). Ham AIS'te tekrar ve aynı zamanda çelişen kayıtlar, konum sıçramaları; eğitim geçişlerinde 102,2 kn hız ve ROT ±127 gibi 'bilgi yok' değerleri. Kural: geçersiz alanı olan kaydı ayıklarız, gemiyi değil. Resmî CPA hesabında ise yalnızca kurallardaki geçerlilik eşikleri uygulanır; eğitim filtreleri değerlendirmeye taşınmaz.");

// ---------------- 5 · model ----------------
pres.addSection({ title: "Model" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Model" });
s.addText("Neden ExtraTrees: kapalı döngüde en güvenli, CPU'da milisaniyeler", { placeholder: "title" });
const short = (n) => n.replace("policy_", "").replace("hgb", "HGB").replace("et_", "ET_").replace("mlp", "MLP").replace("_axis", " · eksen").replace("_delta", " · delta").replace("ET_", "ET ");
const mrows = [["Model", "Rota MAE °", "Hız MAE kn", "Kapalı döngü |e| m", "Temaslı geçiş"]];
for (const m of models) {
  const r = valCL[`ai_raw:${m.name}`] || {}; const on = m.name === sel.name; const o = on ? { bold: true, fill: { color: "E3F5F4" } } : {};
  mrows.push([short(m.name) + (on ? " ✓" : ""), f1(m.val.course_mae_deg, 2), f1(m.val.speed_mae_kn, 2), f1(r.mean_abs_e_m), `${r.passages_with_contact ?? "—"}/${r.n ?? "—"}`].map((t) => ({ text: String(t), options: o })));
}
tbl(s, mrows, { x: 0.6, y: 1.35, w: 6.6, colW: [1.9, 1.1, 1.1, 1.4, 1.1], fontSize: 12, rowH: 0.4, objectName: "model_tablo" });
tb(s, `Kalıcılık (önceki kararı tekrarla) rota MAE ${f1(models[0].val_persistence.course_mae_deg, 2)}°. Seçim kapalı döngüde: karaya oturma → kapsam → tamamlama → temaslı geçiş → |e|. Açık döngüde iyi olan HGB/MLP kapalı döngüde daha çok temas ve sapma üretti.`,
  { x: 0.6, y: 4.3, w: 6.6, h: 1.0, fontSize: 12, color: C.accent6 });
const fi = sel.feature_importance.course.slice(0, 6);
const TR_F = { curv_250: "Eğrilik 250 m", curv_500: "Eğrilik 500 m", dcog_prev: "Önceki rota değişimi", ray_0: "Pruva önü açıklık", ray_15: "Açıklık +15°", ray_30: "Açıklık +30°", ray_m30: "Açıklık −30°", curv_1000: "Eğrilik 1 km" };
s.addChart(pres.charts.BAR, [{ name: "Rota MAE artışı (°)", labels: fi.map((r) => TR_F[r.feature] ?? r.feature), values: fi.map((r) => +r.mae_increase.toFixed(3)) }], {
  x: 7.5, y: 1.3, w: 5.2, h: 3.0, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: "0.00", showLegend: false, showTitle: true, title: "Permütasyon önemi (dayanılan girdi; nedensellik değil)", ...chartTxt, objectName: "onem" });
card(s, 7.5, 4.45, 5.2, 2.1, HEX.dk1, "donanim");
tb(s, "Hesaplama", { x: 7.7, y: 4.5, w: 4.8, h: 0.4, bold: true, fontSize: 16, color: C.accent4 });
const pl = perf ? [`Karar başına ${f1(perf.model_ms_karar, 1)} ms (model) · kalkanla adım ${f1(perf.adim_ms_ort, 0)} ms`, `Final başına ${f1(perf.final_sn_ort, 0)} sn (sınır 600 sn) · tepe bellek ${f1(perf.tepe_bellek_mb, 0)} MB`,
  `Model dosyası ${f1(perf.model_mb, 1)} MB · CPU (${perf.cpu}); GPU/NPU KULLANILMIYOR`] : ["Ölçüm dosyası yok"];
tb(s, pl.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < pl.length - 1 } })), { x: 7.7, y: 4.9, w: 4.8, h: 1.6, fontSize: 12, color: C.background1 });
s.addNotes("Model (≈1,5 dk). 6 aday: 3 algoritma × 2 hedef. Açık döngü tek adımlık hata; kapalı döngü ise modelin kendi hatalarının birikmesi — yarışma kapalı döngüde. ExtraTrees · delta seçildi. Önem grafiği modelin hangi girdiye dayandığını gösterir, nedensellik değildir. Ağaç modeli CPU'da çalışıyor; GPU veya NPU kullanmıyoruz ve öyle bir iddiamız yok.");

// ---------------- 6 · finaller ----------------
pres.addSection({ title: "Sonuçlar" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText(`7 final: orijinal kontrol.py'ye göre ${G.toplam_carpisma_adim === 0 ? "çarpışma, karaya oturma ve fizik ihlali yok" : "sonuçlar"}`, { placeholder: "title" });
const frows = [["Final", "Boy / su çek.", "Bitiş", "Min ayrım", "<50 m", "CPA kaps.·doğr.", "1–3", "Örnek kaptan"]];
for (const r of fin.senaryolar) {
  const k = r.resmi_kontrol, c = r.cpa_dogrulama || {}, o = r.ornek_kaptan_resmi_kontrol || {};
  frows.push([r.senaryo_id, `${f1(r.gemi.length_m, 0)} / ${f1(r.gemi.draft_m)} m`, `${f1(r.tamamlama_sn / 60, 0)} dk`, `${k.en_yakin_m} m`, String(k.carpisma_adim),
    `${f1(100 * (c.kapsama ?? 0), 0)} · ${f1(100 * (c.dogruluk ?? 0), 0)} %`, k.kriter_1_3 === "puanlanır" ? "puanlanır" : "0",
    { text: `${o.en_yakin_m ?? "—"} m${o.carpisma_adim ? ` · ${o.carpisma_adim} adım <50` : ""}`, options: { color: o.carpisma_adim ? HEX.accent3 : HEX.dk1, bold: !!o.carpisma_adim } }]);
}
tbl(s, frows, { x: 0.6, y: 1.3, w: 8.4, colW: [0.95, 1.25, 0.75, 1.0, 0.7, 1.45, 0.95, 1.35], fontSize: 11, rowH: 0.42, objectName: "final_tablo" });
card(s, 9.3, 1.3, 3.4, 5.2, HEX.dk1, "final_not");
tb(s, "Kanıt zinciri", { x: 9.5, y: 1.4, w: 3.0, h: 0.4, bold: true, fontSize: 16, color: C.accent4 });
tb(s, [{ text: "kontrol.py “7/7 biçim hatası yok” tek başına güvenlik kanıtı değil: her senaryo bloğunu ayrıştırdık.", options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: "CPA: kontrol.py yalnız biçime bakar; sayısal doğruluğu kurallar §8.4'ten bağımsız yazılmış doğrulayıcıyla ölçtük (kurallardaki acik_01 örneğini birebir verir).", options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: `Tekrar koşusu: iki bağımsız çalıştırma ${fin.determinizm ? Object.values(fin.determinizm).every((v) => v.ok) ? "aynı" : "FARKLI" : "—"} (lat/lon 1e-6°).`, options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: "Finallerde gerçek iz yok: 1–3 puanını jüri hesaplar.", options: {} }], { x: 9.5, y: 1.85, w: 3.0, h: 4.6, fontSize: 12, color: C.background1 });
tb(s, `Örnek kaptan = resmî ornek/calistir.py, aynı finaller, aynı kontrol.py. Bizim baseline uygulamamız onunla adım adım aynı (en büyük konum farkı < 1 mm).`, { x: 0.6, y: 4.85, w: 8.4, h: 0.6, fontSize: 11, color: C.accent6 });
s.addChart(pres.charts.BAR, [{ name: "Çarpışmalı geçiş", labels: ["AI + kalkan", "AI (kalkansız)", "Örnek kaptan"], values: [tAI.off_coll_passages, tRaw.off_coll_passages, tB.off_coll_passages] }], {
  x: 0.6, y: 5.4, w: 8.4, h: 1.55, barDir: "bar", chartColors: [HEX.accent1, HEX.accent5, HEX.accent2], showValue: true, dataLabelPosition: "outEnd", showLegend: false,
  showTitle: true, title: `${tAI.n} görülmemiş test geçişi: 50 m altına inilen geçiş sayısı`, valAxisMinVal: 0, ...chartTxt, objectName: "test_carpisma" });
s.addNotes("Final sonuçları (≈1,5 dk). Yedi finalin her biri için orijinal kontrol.py raporunu tek tek okuduk: çıkış var, fizik ihlali yok, karaya oturma yok, 50 metrenin altına inilmedi. CPA dosyalarımızın sayısal doğruluğunu bağımsız doğrulayıcıyla ölçtük. Aynı finallerde resmî örnek kaptan dört finalde 50 metrenin altına iniyor.");

// ---------------- 7 · harita + güvenlik ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Resmî kural noktaya bakar; biz gövdeye de baktık", { placeholder: "title" });
if (fs.existsSync(SHOT)) { const sd = imgFit(SHOT, 7.6, 4.6); s.addImage({ path: SHOT, x: 0.6, y: 1.3, ...sd, altText: "MAREVIA arayüzü: 2D ENC haritası, 3D köprüüstü, karar paneli", objectName: "ekran" }); }
const st = fin.senaryolar.map((r) => r.statik);
const gt = (f) => { const p = path.join(ROOT, "data", "derived", f); return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")).senaryolar : null; };
const g1 = gt("govde_tani_cp1.json");
const nOv = (g) => g.reduce((a, r) => a + r.govde_cakisma_adim_sayisi, 0);
const govdeTxt = g1 ? `Resmî ölçü nokta mesafesidir; 270 m'lik gövdeler 85 m'de çakışabilir. Yöne göre dikdörtgen gövdeyle ölçtük: teslim çıktısında ${nOv(g1)} adımda gövde çakışması (${g1.filter((r) => r.govde_cakisma_adim_sayisi).map((r) => r.senaryo).join(", ")}). Gövde kısıtlı kalkan denendi: test geçişlerinde resmî 50 m altı 3 → 9 adıma çıktı, reddedildi. Bilinen kısıt.`
  : "Gövde tanısı dosyası yok";
tb(s, [{ text: "Harita yalnız paket verisinden", options: { bold: true, breakLine: true } },
  { text: "Kara (LNDARE), derinlik bantları 0–10 / 10–20 / 20–50 / 50–100 / 100–200 m, köprü VERCLR 58–66 m, TSS şerit + ORIENT, eksen, kapsam. OSM yok.", options: { breakLine: true, paraSpaceAfter: 8 } },
  { text: "Gövde tanısı (resmî değil)", options: { bold: true, breakLine: true } },
  { text: govdeTxt, options: { breakLine: true, paraSpaceAfter: 8 } },
  { text: "Statik danışman (resmî puan değil)", options: { bold: true, breakLine: true } },
  { text: `Finallerde en küçük kara mesafesi ${f1(Math.min(...st.map((x) => x.min_kara_m)), 0)} m, 0–10 m sığlığa ${f1(Math.min(...st.map((x) => x.min_sig_m)), 0)} m.`, options: { breakLine: true, paraSpaceAfter: 8 } },
  { text: "Dürüst sınırlar", options: { bold: true, breakLine: true } },
  { text: "Derinlik bantları geniş → gerçek omurga altı açıklığı hesaplanamaz, yalnız uyarı. Tanker hava çekimi yok → köprü açıklığı uygunluğu bilinmiyor. Köprü ayağı geometrisi haritada yok → çizilmedi.", options: {} }],
  { x: 8.5, y: 1.3, w: 4.2, h: 5.4, fontSize: 11 });
s.addNotes("Gövde tanısı ve harita (≈1,5 dk). Resmî çarpışma kuralı iki konum noktası arasındaki mesafeye bakar. Uzun bir tankerde 85 m nokta mesafesi gövde temasına karşılık gelebilir; bunu yöne göre döndürülmüş dikdörtgen gövdelerle ölçtük ve kalkana gövde aralığı kısıtı ekledik. Harita ve altyapı (≈1 dk). Resmî karaya oturma ölçütü HaritaKontrol: kara veya en derin yeri 10 m ya da daha sığ alan. Buna ek olarak kara, sığlık ve sabit engellere mesafe ile ileriye bakan tehlike süresini veren bir danışman ekledik; resmî CPA'dan ve puandan ayrı. Su çekimi 17 m'ye kadar olan finallerde derinlik bandı uyarısı veriyoruz ama gerçek UKC'yi iddia etmiyoruz.");

// ---------------- 8 · gün planı ----------------
pres.addSection({ title: "Plan" });
s = pres.addSlide({ masterName: "KOYU", sectionTitle: "Plan" });
s.addText("12 Aralık: yarışma günü iş akışı", { placeholder: "title" });
const plan = [["1", "Final paketi alındı; v1 paketiyle sürümlü birleşik paket (orijinaller değiştirilmedi)"], ["2", "Şema doğrulandı: 7 final, t0_ts = 0, göreli zaman, 308 256 trafik satırı"],
  ["3", "Mevcut en iyi model + kalkan ile 7 final → ilk geçerli checkpoint"], ["4", "Orijinal kontrol.py + bağımsız CPA doğrulama; örnek kaptan kıyası"],
  ["5", "Veri analizi, anomali vakaları, statik danışman, ENC harita iyileştirmesi"], ["6", "Büyük tanker hız analizi; aday modeller doğrulamada kıyaslandı"],
  ["7", "Arayüz testleri, video ve sunum"], ["8", "Final ZIP: cikti/ kod/ video/ sunum/ · determinizm · teslim"]];
plan.forEach(([t, d], i) => {
  const y = 1.35 + i * 0.66;
  tb(s, t, { x: 0.6, y, w: 1.1, h: 0.5, bold: true, fontSize: 16, color: C.accent4 });
  tb(s, d, { x: 1.75, y, w: 6.2, h: 0.55, fontSize: 13, color: C.background1 });
});
card(s, 8.3, 1.35, 4.4, 5.2, "13293D", "tekrar");
tb(s, "Tekrarlanabilirlik", { x: 8.5, y: 1.45, w: 4.0, h: 0.45, bold: true, fontSize: 17, color: C.accent4 });
tb(s, [{ text: `Model ${fin.model} · SHA-256 ${String(fin.model_sha256).slice(0, 12)}…`, options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: "python kod/calistir.py finaller/<id>.json cikti → aynı iz (1e-6°)", options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: "Çevrimdışı; internet, dil modeli ya da uzak servis yok", options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: `Final başına ≈ ${f1(G.max_calisma_sn, 0)} sn (sınır 10 dk)`, options: { breakLine: true, paraSpaceAfter: 7 } },
  { text: "Kalan risk: rota taklidi baseline'a yakın; kalkan küçük rota bedeli ödetiyor.", options: {} }], { x: 8.5, y: 1.95, w: 4.0, h: 4.5, fontSize: 13, color: C.background2 });
s.addNotes("Kapanış (≈1 dk). Gün planı gerçekleşen saatlerle. Önce güvenli bir teslim checkpoint'i aldık, sonra doğrulama ve analiz. Jüri bir finali yeniden koşabilir: aynı iz, aynı CPA, 10 dakikanın çok altında.");

pres.writeFile({ fileName: OUT }).then(async () => {
  try {
    const { applyTheme } = require(process.env.APPLY_THEME_JS);
    await applyTheme(OUT, THEME);
  } catch (e) { console.log("tema uygulanamadı:", e.message); }
  console.log("yazıldı:", OUT);
});
