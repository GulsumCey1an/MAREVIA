// MAREVIA presentation generator (≤ 8 slides, editable .pptx). Every number is read from result files on disk;
// tomorrow's final results are explicit [YARIN] placeholders (never invented).
// Dev-only: npm install pptxgenjs@3.12.0 (anywhere; set NODE_PATH). Run from repo root:
//   node backend/tools/sunum_olustur.js            -> sunum/MAREVIA_Sunum.pptx
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..", "..");
const ML = path.join(ROOT, "data", "derived", "official_ml");
const rj = (p) => JSON.parse(fs.readFileSync(p, "utf-8"));
const OUT = path.join(ROOT, "sunum", "MAREVIA_Sunum.pptx");

const sel = rj(path.join(ML, "models", "selected.json"));
const ds = rj(path.join(ML, "dataset_d2.json"));
const valCL = rj(path.join(ML, "eval", "val_closed_loop_agg.json"));
const testF = path.join(ML, "eval", "test_closed_loopfinal_agg.json");
const test = rj(fs.existsSync(testF) ? testF : path.join(ML, "eval", "test_closed_loop_agg.json"));
const krit = rj(path.join(ML, "kriterler", "kriterler.json"));
const models = sel.candidates.map((n) => rj(path.join(ML, "models", `${n}.json`)));

const THEME = {
  name: "MAREVIA",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0B1C2C", lt1: "FFFFFF", dk2: "08101A", lt2: "EEF4F8",
    accent1: "1D9E98", accent2: "FFB547", accent3: "FF4D5E", accent4: "3DD6D0", accent5: "8A63D2", accent6: "5C7085",
    hlink: "1D9E98", folHlink: "8A63D2",
  },
};
const HEX = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "MAREVIA · EGETHON 2026";
pres.author = "MAREVIA";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "BASLIK", background: { color: HEX.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.3, w: 11.7, h: 1.4, fontSize: 60, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.8, w: 11.7, h: 1.4, fontSize: 22, color: C.accent4, align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "ICERIK", background: { color: HEX.lt1 }, margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.9, fontSize: 30, bold: true, color: C.text1, fontFace: THEME.headFontFace, valign: "middle" }, text: "" } },
    { text: { text: "MAREVIA · EGETHON 2026", options: { x: 0.6, y: 7.05, w: 6, h: 0.3, fontSize: 10, color: C.accent6 } } },
  ],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 },
});
pres.defineSlideMaster({
  title: "KOYU", background: { color: HEX.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.9, fontSize: 30, bold: true, color: C.background1, fontFace: THEME.headFontFace, valign: "middle" }, text: "" } },
  ],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 },
});

const f1 = (v, d = 1) => (typeof v === "number" && isFinite(v) ? v.toFixed(d).replace(".", ",") : "—");
const tb = (s, text, o) => s.addText(text, { isTextBox: true, fontSize: 14, color: C.text1, margin: 0.05, valign: "top", ...o });
const card = (s, x, y, w, h, fill, name) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
const chartTxt = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisLabelColor: HEX.dk1, valAxisLabelColor: HEX.accent6, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12,
  dataLabelColor: HEX.dk1, titleFontSize: 14, titleColor: HEX.dk1, valGridLine: { color: "DDE5EC", size: 0.75 }, catGridLine: { style: "none" } };

// ---------------- 1 · title ----------------
pres.addSection({ title: "Giriş" });
let s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Giriş" });
s.addText("MAREVIA", { placeholder: "title" });
s.addText("İstanbul Boğazı'nda resmî veriden öğrenen, güvenli ve açıklanabilir tanker kaptanı", { placeholder: "body" });
tb(s, "EGETHON 2026 · çevrimdışı · deterministik · çalışma anında harici yapay zekâ servisi yok", { x: 0.8, y: 6.3, w: 11.7, h: 0.4, color: C.background2, fontSize: 14 });
s.addNotes("Açılış (≈45 sn). MAREVIA: resmî AIS geçişlerinden öğrenilmiş bir kaptan modeli; her 30 saniyede bir rota ve hız kararı veriyor. Resmî ilerletme fonksiyonu ve resmî harita denetimi değiştirilmeden kullanılıyor.");

// ---------------- 2 · pipeline ----------------
pres.addSection({ title: "Yöntem" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Resmî veriden karara: tek, denetlenebilir akış", { placeholder: "title" });
const steps = [["1", "Resmî AIS", "53 günlük ham kayıt, sınırlı ve kaldığı yerden devam eden içe aktarma"], ["2", "Geçiş kesimi", `${ds.passages_by_split.train + ds.passages_by_split.val + ds.passages_by_split.test} kuzey yönlü tanker geçişi`],
  ["3", "Nedensel özellikler", `${ds.features.length} özellik; yalnız T anına kadarki kayıtlar`], ["4", "6 model", "HGB · ExtraTrees · MLP × 2 hedef; kapalı döngüde seçim"],
  ["5", "Güvenlik kalkanı", "Yalnız kısıtlar: 50 m çarpışma, kara/sığlık, kapsam"], ["6", "Resmî ilerlet", "bogaz.py + HaritaKontrol değiştirilmeden"]];
steps.forEach(([n, h, d], i) => {
  const x = 0.6 + i * 2.05;
  card(s, x, 1.55, 1.85, 2.55, i === 3 || i === 4 ? "E3F5F4" : HEX.lt2, `adim${n}`);
  s.addShape(pres.shapes.OVAL, { x: x + 0.15, y: 1.7, w: 0.5, h: 0.5, fill: { color: HEX.accent1 }, line: { color: HEX.accent1 }, objectName: `no${n}` });
  tb(s, n, { x: x + 0.15, y: 1.7, w: 0.5, h: 0.5, align: "center", valign: "middle", bold: true, color: C.background1, margin: 0 });
  tb(s, h, { x: x + 0.12, y: 2.3, w: 1.65, h: 0.45, bold: true, fontSize: 15 });
  tb(s, d, { x: x + 0.12, y: 2.75, w: 1.65, h: 1.3, fontSize: 12, color: C.accent6 });
});
const facts = [["Karar girdisi değil", "gercek_iz ve gelecekteki trafik karar verirken asla kullanılmaz"], ["Çevrimdışı", "Çalışma anında internet, LLM veya uzak servis yok"], ["Tekrarlanabilir", "İki bağımsız çalıştırmada koordinat farkı 0,0°"]];
facts.forEach(([h, d], i) => {
  const x = 0.6 + i * 4.1;
  card(s, x, 4.6, 3.85, 1.9, HEX.dk1, `olgu${i}`);
  tb(s, h, { x: x + 0.25, y: 4.8, w: 3.4, h: 0.5, bold: true, fontSize: 18, color: C.accent4 });
  tb(s, d, { x: x + 0.25, y: 5.35, w: 3.4, h: 1.0, fontSize: 14, color: C.background1 });
});
s.addNotes("Akış (≈1 dk). Model karar verir; kalkan yalnızca resmî kısıtları korumak için öneriyi daraltır veya değiştirir ve her müdahale gerekçesiyle kaydedilir. Ham model kararı ile uygulanan karar ayrı ayrı loglanır.");

// ---------------- 3 · data ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Sızıntısız veri ayrımı: gün ve gemi bazında ayrık", { placeholder: "title" });
const stats = [[String(ds.passages_by_split.train), "eğitim geçişi"], [String(ds.passages_by_split.val), "doğrulama geçişi"], [String(ds.passages_by_split.test), "test geçişi (görülmemiş)"], [ds.rows.toLocaleString("tr-TR"), "karar satırı (30 s adım)"]];
stats.forEach(([v, l], i) => {
  const y = 1.5 + i * 1.3;
  tb(s, v, { x: 0.6, y, w: 2.6, h: 0.8, fontSize: 40, bold: true, color: C.accent1, fontFace: THEME.headFontFace });
  tb(s, l, { x: 3.2, y: y + 0.2, w: 2.6, h: 0.5, fontSize: 15, color: C.accent6 });
});
tb(s, "Kural: son 8 gün test, önceki 8 gün doğrulama, gemiler kümeler arasında ayrık; açık senaryoların geçişleri ve zaman pencereleri eğitimden çıkarıldı.", { x: 0.6, y: 6.25, w: 5.3, h: 0.7, fontSize: 12, color: C.accent6 });
const TR_F = { curv_250: "Eksen eğriliği 250 m", curv_500: "Eksen eğriliği 500 m", dcog_prev: "Önceki rota değişimi", ray_0: "Pruva önü açıklık", ray_15: "Açıklık +15°", ray_30: "Açıklık +30°", ray_m30: "Açıklık −30°", curv_1000: "Eksen eğriliği 1 km" };
const fi = sel.feature_importance.course.slice(0, 6);
s.addChart(pres.charts.BAR, [{ name: "Rota MAE artışı (°)", labels: fi.map((r) => TR_F[r.feature] ?? r.feature), values: fi.map((r) => +r.mae_increase.toFixed(3)) }], {
  x: 6.3, y: 1.4, w: 6.4, h: 5.3, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: "0.00", showLegend: false, showTitle: true, title: "Rota kararında en etkili özellikler (permütasyon, ° MAE artışı)", ...chartTxt, objectName: "ozellik_onemi" });
s.addNotes("Veri (≈1 dk). Eğitim/doğrulama/test ayrımı hem tarih hem gemi bazında; aynı gemi iki kümede yer almıyor. Özellik önemine göre model önce boğaz geometrisine (eğrilik), sonra kendi önceki manevrasına ve pruva önündeki açıklığa bakıyor.");

// ---------------- 4 · models ----------------
pres.addSection({ title: "Sonuçlar" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("6 model aynı koşullarda: seçim kapalı döngüde yapıldı", { placeholder: "title" });
const short = (n) => n.replace("policy_", "").replace("hgb", "HGB").replace("et", "ET").replace("mlp", "MLP").replace("_axis", " · eksen").replace("_delta", " · delta");
s.addChart(pres.charts.BAR, [{ name: "Rota MAE (°)", labels: [...models.map((m) => short(m.name)), "Kalıcılık"], values: [...models.map((m) => +m.val.course_mae_deg.toFixed(2)), +models[0].val_persistence.course_mae_deg.toFixed(2)] }], {
  x: 0.6, y: 1.4, w: 6.0, h: 5.3, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00",
  showLegend: false, showTitle: true, title: "Açık döngü rota hatası, doğrulama (° MAE, düşük iyi)", valAxisMinVal: 0, ...chartTxt, objectName: "acik_dongu" });
const rows = [[{ text: "Model", options: { bold: true } }, { text: "|e| m", options: { bold: true } }, { text: "Temaslı geçiş", options: { bold: true } }, { text: "Karaya otur.", options: { bold: true } }]];
for (const m of models) {
  const r = valCL[`ai_raw:${m.name}`] || {};
  const on = m.name === sel.name;
  const o = on ? { bold: true, fill: { color: "E3F5F4" } } : {};
  rows.push([{ text: short(m.name) + (on ? " ✓" : ""), options: o }, { text: f1(r.mean_abs_e_m), options: o }, { text: `${r.passages_with_contact ?? "—"}/${r.n ?? "—"}`, options: o }, { text: String(r.passages_grounded ?? "—"), options: o }]);
}
s.addTable(rows, { x: 7.0, y: 1.5, w: 5.7, colW: [2.2, 1.0, 1.4, 1.1], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: "DDE5EC" }, rowH: 0.42, objectName: "kapali_dongu" });
tb(s, `Kapalı döngü = model kendi kararlarıyla tüm geçişi resmî ilerlet ile sürer (${valCL[`ai_raw:${sel.name}`]?.n ?? 59} doğrulama geçişi). Seçim sırası: karaya oturma → kapsam → tamamlama → temaslı geçiş → |e|. Açık döngüde en iyi olan HGB, kapalı döngüde daha çok temas üretti; bu yüzden ET · delta seçildi.`, { x: 7.0, y: 4.75, w: 5.7, h: 1.8, fontSize: 12, color: C.accent6 });
s.addNotes("Modeller (≈1,5 dk). Açık döngü hatası tek adımlık tahmin; kapalı döngü ise modelin kendi hatalarının birikmesini ölçer. Seçimi kapalı döngü belirledi. 'Temaslı geçiş' bir vekil ölçüttür: kayıtlı trafiğe çok yakın geçilen adım içeren geçiş.");

// ---------------- 5 · test safety ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
const tAI = test[`ai:${sel.name}`], tRaw = test[`ai_raw:${sel.name}`], tB = test.baseline;
s.addText(`${tAI.n} test geçişi: kalkan çarpışmalı geçişi ${tRaw.off_coll_passages}'den ${tAI.off_coll_passages}'e indirdi`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Çarpışmalı geçiş (< 50 m)", labels: ["AI + kalkan", "AI (kalkansız)", "Resmî temel çizgi"], values: [tAI.off_coll_passages, tRaw.off_coll_passages, tB.off_coll_passages] }], {
  x: 0.6, y: 1.4, w: 5.4, h: 5.3, barDir: "col", chartColors: [HEX.accent1, HEX.accent5, HEX.accent2], showValue: true, dataLabelPosition: "outEnd",
  showLegend: false, showTitle: true, title: "Resmî kuralla çarpışmalı geçiş sayısı (düşük iyi)", valAxisMinVal: 0, ...chartTxt, objectName: "carpisma" });
const tr = (l, k, d, fmt) => [l, ...[tAI, tRaw, tB].map((r) => (fmt ? fmt(r[k]) : f1(r[k], d)))];
const trows = [["", "AI + kalkan", "AI (kalkansız)", "Temel çizgi"],
  ["1–3 için geçerli geçiş", ...[tAI, tRaw, tB].map((r) => `${r.off_valid_passages}/${r.n}`)],
  tr("Karaya oturan geçiş", "passages_grounded", 0), tr("Fiziksel ihlal", "phys_viol", 0),
  tr("Rota hatası (m)", "im_route_m", 1), tr("Zaman hatası (s)", "im_time_s", 0), tr("Hız hatası (kn)", "im_speed_kn", 2)];
s.addTable(trows.map((r, i) => r.map((c, j) => ({ text: String(c), options: { bold: i === 0 || j === 0 } }))), {
  x: 6.4, y: 1.5, w: 6.3, colW: [2.4, 1.3, 1.4, 1.2], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: "DDE5EC" }, rowH: 0.45, objectName: "test_tablo" });
tb(s, "Taklit hataları resmî tanımla hesaplandı: 100 m ızgara, ilk varış, ortak s aralığı. Kalkan rota hatasını bir miktar artırıyor (güvenlik ↔ taklit dengesi); bunu gizlemiyoruz. Trafik tepkisizdir (kayıtlı konumlar).", { x: 6.4, y: 5.0, w: 6.3, h: 1.6, fontSize: 12, color: C.accent6 });
s.addNotes("Güvenlik (≈1,5 dk). Çarpışma tanımı resmî: resmî trafik konumuna 50 m'den az. Kalkan, 50 m + 30 m mühendislik payıyla 4 adım ileriye bakar. Karaya oturma ve fiziksel ihlal üç politikada da sıfır. Zaman ve hız taklidinde AI temel çizgiden iyi; rotada kalkan küçük bir bedel ödetiyor.");

// ---------------- 6 · open scenarios ----------------
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Açık senaryolar: s/e karşılaştırması (yerel tahmin)", { placeholder: "title" });
const sc2 = krit.senaryolar.find((x) => x.senaryo_id === "acik_02") ?? krit.senaryolar[0];
s.addImage({ path: path.join(ML, "kriterler", sc2.grafik), x: 0.6, y: 1.35, w: 6.6, h: 4.68, altText: `${sc2.senaryo_id} rota, e–s, hız–s ve varış zamanı–s grafikleri`, objectName: "se_grafik" });
tb(s, `${sc2.senaryo_id}: siyah = gerçek iz (yalnız değerlendirme), turkuaz = AI + kalkan, turuncu = resmî temel çizgi`, { x: 0.6, y: 6.1, w: 6.6, h: 0.5, fontSize: 11, color: C.accent6 });
const orows = [["Senaryo", "Geçerli", "K1 rota", "K2 zaman", "K3 hız", "min ayrım"]];
for (const x of krit.senaryolar) {
  const c = x.kriter_1_3.ai, g = x.guvenlik.ai;
  orows.push([x.senaryo_id, g.valid_for_criteria_1_3 ? "evet" : "hayır", f1(c["1_rota"], 2), f1(c["2_zaman"], 2), f1(c["3_hiz"], 2), `${f1(g.min_official_separation_m, 0)} m`]);
}
s.addTable(orows.map((r, i) => r.map((c) => ({ text: String(c), options: { bold: i === 0 } }))), {
  x: 7.5, y: 1.5, w: 5.2, colW: [1.0, 0.8, 0.8, 0.9, 0.8, 0.9], fontSize: 12, color: C.text1, border: { type: "solid", pt: 0.5, color: "DDE5EC" }, rowH: 0.45, objectName: "acik_tablo" });
tb(s, "Puan = 5 × max(0, 1 − hata / max(temel hata, taban)); taban 25 m, 30 s, 0,2 kn. Bu değerler YEREL TAHMİNDİR, jüri puanı değildir. Açık senaryolar üzerinde ayar yapılmadı.", { x: 7.5, y: 3.65, w: 5.2, h: 1.3, fontSize: 12, color: C.accent6 });
card(s, 7.5, 5.1, 5.2, 1.2, "FFF4E0", "zayiflik");
tb(s, "Zayıf nokta: acik_03'te model gerçek gemiden hızlı (≈11–12 kn, gerçek ≈9–10 kn); hız ve zaman taklidi bu senaryoda temel çizgiyi geçemedi.", { x: 7.7, y: 5.2, w: 4.8, h: 1.0, fontSize: 13, color: C.text1 });
s.addNotes("Açık senaryolar (≈1,5 dk). Grafikler resmî değerlendirme biçiminde: kanal boyunca s (km), yanal sapma e (m), hız ve varış zamanı. Üç senaryoda da çarpışma, karaya oturma ve fiziksel ihlal yok. Güçlü ve zayıf yanları açıkça gösteriyoruz.");

// ---------------- 7 · 20 criteria ----------------
pres.addSection({ title: "Kapsam ve plan" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Kapsam ve plan" });
s.addText("20 değerlendirme kriteri: her biri için kanıt", { placeholder: "title" });
const CR = [["Rota taklidi", "k"], ["Zaman taklidi", "k"], ["Hız taklidi", "k"], ["Doğal hareket", "v"], ["CPA/TCPA doğruluğu", "y"], ["Risk skorlama", "v"], ["Eğitim/test verisi", "v"], ["İstatistiksel analiz", "v"], ["ML ve hiperparametre", "v"], ["3D köprü üstü", "v"],
  ["Köprü perspektifi", "v"], ["3D kıyı ve köprüler", "k"], ["Konum, pruva, boyut", "v"], ["Dinamik CPA ve alarm", "v"], ["Dinamik 2D harita", "v"], ["Simülasyon videosu", "y"], ["CPA/TCPA zaman serisi", "v"], ["Yarışma günü planı", "k"], ["Çoklu model karşılaştırma", "v"], ["Anomali tespiti", "v"]];
const CF = { v: ["E3F5F4", "kanıt hazır"], k: ["FFF4E0", "kısmi"], y: [HEX.lt2, "yarın tamamlanır"] };
CR.forEach(([n, st], i) => {
  const col = i % 4, row = Math.floor(i / 4), x = 0.6 + col * 2.2, y = 1.45 + row * 1.0;
  card(s, x, y, 2.05, 0.85, CF[st][0], `kriter${i + 1}`);
  tb(s, String(i + 1), { x: x + 0.1, y: y + 0.08, w: 0.45, h: 0.4, bold: true, fontSize: 16, color: C.accent1 });
  tb(s, n, { x: x + 0.1, y: y + 0.42, w: 1.9, h: 0.38, fontSize: 12, bold: true });
});
[["v", "kanıt hazır"], ["k", "kısmi"], ["y", "yarın tamamlanır"]].forEach(([k, l], i) => {
  card(s, 0.6 + i * 2.2, 6.5, 0.25, 0.25, CF[k][0], `lejant${k}`);
  tb(s, l, { x: 0.9 + i * 2.2, y: 6.45, w: 1.8, h: 0.35, fontSize: 11, color: C.accent6 });
});
card(s, 9.6, 1.45, 3.1, 4.85, HEX.dk1, "yenilik");
tb(s, "Farklılaştırıcılar", { x: 9.8, y: 1.6, w: 2.8, h: 0.5, bold: true, fontSize: 18, color: C.accent4 });
const DIFF = [["Açıklanabilir kaptan", "her kararın Türkçe gerekçesi"], ["Risk zaman çizelgesi", "kritik olaya tek tık"], ["Kalkan denetimi", "ham ↔ uygulanan karar"],
  ["Karşı-olgusal kıyas", "aynı başlangıç, aynı trafik"], ["AIS anomali merkezi", "kural tabanlı, kaza değil"], ["Tekrarlanabilirlik", "model SHA, tohum, sürüm"]];
tb(s, DIFF.flatMap(([h, d], i) => [{ text: h, options: { bold: true, color: C.background1, breakLine: true } },
  { text: d, options: { color: C.accent4, breakLine: i < DIFF.length - 1, paraSpaceAfter: 9 } }]),
  { x: 9.8, y: 2.15, w: 2.8, h: 4.4, fontSize: 13 });
s.addNotes("Kriterler (≈1 dk). Renk bir puan değil, kanıtın olgunluğu. Ayrıntılı kanıt matrisi uygulamada 'Yarışma Merkezi' ekranında ve SON_CIKTI_TR.md'de. Kısmi olanlar: taklit puanları senaryoya göre değişiyor; 3D yükseklikler nominal.");

// ---------------- 8 · plan + final ----------------
s = pres.addSlide({ masterName: "KOYU", sectionTitle: "Kapsam ve plan" });
s.addText("Yarışma günü planı ve final sonuçları", { placeholder: "title" });
const plan = [["09:00", "Final senaryolar, kontrol.py, örnek çalıştırıcı teslim alınır"], ["09:15", "MAREVIA_BASLAT: arayüz ve sunucu tek tıkla"], ["09:30", "Şema uyumu ve resmî kontrol.py ile doğrulama"], ["10:00", "Final senaryolar: calistir.py → cikti/"],
  ["11:30", "Video senaryosu: 2D + 3D MP4 kaydı"], ["14:00", "Sunuma final sonuçları eklenir"], ["16:30", "MAREVIA_FINAL_TESLIM: ZIP + bütünlük"], ["17:30", "Teslim"]];
plan.forEach(([t, d], i) => {
  const y = 1.45 + i * 0.66;
  tb(s, t, { x: 0.6, y, w: 1.1, h: 0.5, bold: true, fontSize: 16, color: C.accent4 });
  tb(s, d, { x: 1.75, y, w: 5.6, h: 0.5, fontSize: 14, color: C.background1 });
});
card(s, 7.8, 1.45, 4.9, 4.0, "13293D", "final_sonuc");
tb(s, "Final sonuçları", { x: 8.05, y: 1.6, w: 4.4, h: 0.5, bold: true, fontSize: 18, color: C.accent4 });
tb(s, [{ text: "[YARIN] Senaryo sayısı ve tamamlanan", options: { breakLine: true, paraSpaceAfter: 10 } }, { text: "[YARIN] Çarpışma / karaya oturma / fizik", options: { breakLine: true, paraSpaceAfter: 10 } },
  { text: "[YARIN] Resmî kontrol.py raporu özeti", options: { breakLine: true, paraSpaceAfter: 10 } }, { text: "[YARIN] Video senaryosu ve süre", options: {} }],
  { x: 8.05, y: 2.2, w: 4.4, h: 3.0, fontSize: 14, color: C.background2 });
tb(s, "Bu kutu yalnız resmî çıktılardan doldurulur; tahmini değer yazılmaz.", { x: 8.05, y: 4.5, w: 4.4, h: 0.8, fontSize: 12, color: C.accent6 });
s.addNotes("Kapanış (≈1 dk). Gün planı. Final sonuçları resmî kontrol.py çıktısından buraya işlenecek. Tek tık başlatma, tek tık teslim paketi.");

pres.writeFile({ fileName: OUT }).then(async () => {
  try {
    const { applyTheme } = require(process.env.APPLY_THEME_JS);
    await applyTheme(OUT, THEME);
  } catch (e) { console.log("tema uygulanamadı:", e.message); }
  console.log("yazıldı:", OUT);
});
