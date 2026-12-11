# MAREVIA — P3 Faz Raporu (2026-12-11)

Sürüm `0.3.0-p3`, yapılandırma `p3.0`. Bu rapordaki tüm sayılar gerçek komut çıktılarından alınmıştır (bkz. TEST_RESULTS.md).
Yarışma prototipidir; sertifikalı seyir sistemi değildir. Tarihsel AIS kayıtları canlı trafik değildir.

## 1. P2 denetimi — bulunan ve düzeltilen hatalar

Denetim aracı: `backend/tools/audit_real.py` (gerçek veride; 3 tarih). Bu araç replay doğruluğunu, karşı-olgusal başlangıç durumunu ve bağımsız bir CPA hesabıyla tutarlılığı ölçer. Ayrıca durağan hedeflerde üretilen riski ve veri boşluklarını denetler.

| Bulgu | Etki | Düzeltme | Önce → sonra |
|---|---|---|---|
| Kendi gemi hız vektörü **HDG** ile hesaplanıyordu; AIS'te COG ile HDG arasındaki fark tankerlerde medyan 4.2°, p90 13.4° | CPA hatası | Hız vektörü artık **COG** ile hesaplanıyor (`OwnKin.cog`) | Bağımsız CPA ile fark: medyan 37–52 m (p95 222–383 m) → medyan 0.3 m (p95 ~2 m) |
| Risk skoru doğrusal CPA'ya dayanıyordu; virajlı boğazda rota dönüşünü görmüyordu | Durağan/kıyıdaki hedeflerde yapay yüksek risk | **Rota-farkında CPA**: kendi gemi rota boyunca (sabit çapraz-iz ofsetiyle), hedefler CTRV ile 0–900 s (10 s adım) öngörülür | Durağan hedeflerde yüksek/kritik risk değerlendirmesi (3 gün): 113 / 228 / 312 → 0 / 0 / 7 |
| Uzun veri boşluklarında hedef son konumunda "tutuluyordu" | Hayalet çatışma (T82: 354 s eski, 8.6 kn) | 180–600 s boşluklar ara değerle doldurulur ve kalite "stale" olur. Hareketli hedef 120 s, yavaş hedef 600 s sonra düşürülür. Stale hedefler çatışma sayımına girmez, `uncertain_contacts` olarak ayrı sayılır | Hayalet çatışma kaldırıldı |
| COLREG: aynı rotada önümüzde giden ve bizden yavaş olmayan hedef "overtaking" sayılıyordu | Gereksiz manevra | Hedefin kıç sektöründeyiz, rotalar benzer ve biz daha hızlı değilsek sınıf "none" olur | Parametrik test |
| Kaptan "güvenli seçenek yok" durumunu açıkça bildirmiyordu | Açıklanabilirlik eksiği | `safety_status`: clear / marginal / no_safe_option / no_risk / unknown; `best_clearance_index` | Test: kutulanmış durum → `no_safe_option` |
| Replay ve karşı-olgusal başlangıç durumu | — | Denetlendi; hata bulunmadı | Konum hatası 0 m, başlangıç durumu farkı 0 |

## 2. Gerçek coğrafi harita

- **Kaynak:** OpenStreetMap (ODbL). Kıyı çizgileri Overpass üzerinden alındı (`tools/fetch_basemap.py`, 4 yansı sunucu, geri çekilmeli yeniden deneme) ve bbox çerçevesiyle poligonlaştırıldı. Kara/su ayrımı, OSM kuralına göre (kara solda) sol taraf oylamasıyla yapıldı. Geometri ~2 m'ye sadeleştirildi.
- **Paket:** `backend/marevia/geo/assets/bosphorus_basemap.geojson` (211 KB, depoda). İçerik: 154 kıyı yolu, 20 yüzey (18 kara), 443 yer adı, 15 köprü, 60 deniz işareti. **Çevrimdışı çalışır.** Çevrimiçi OSM karoları isteğe bağlıdır ve varsayılan olarak kapalıdır.
- **Hizalama doğrulaması** (`/api/basemap/validation`):
  - 103,502 tanker geçiş konumunun **0'ı karada**.
  - Hareketli tüm konumların %0.22'si karada görünüyor. Bunlar Göksu deresi ve marinalardaki küçük teknelerdir (karaya medyan uzaklık 238 m). Kıyı çizgisi bu ince su yollarını içermiyor.
- **Kullanım sınırı:** Harita yalnızca görüntü ve **kara teması** kontrolü için kullanılır. **Derinlik bilinmiyor**: sığlık riski BİLİNMİYOR olarak gösterilir, asla "güvenli" sayılmaz.
  - OSM şamandıra ve fenerleri 25 m tamponla "sabit engel" olarak işaretlenir. Bu bir varsayım ve kaynak etiketlidir.
  - Sentetik haritanın altına gerçek kıyı çizgisi çizilmez.

## 3. Arayüz

- **Jüri / Gelişmiş modu:** üst çubuktan seçilir ve tarayıcıda hatırlanır.
  - Jüri modu: Jüri demosu, Gerçek AIS ve Anomali sekmeleri; sade kaptan paneli; kısaltılmış CPA tablosu.
  - Gelişmiş modu: bütün sekmeler, analiz çekmecesi ve katman paneli.
- **Mod göstergeleri:** veri kökeni rozeti, oturum modu (TARİHSEL REPLAY / KARŞI-OLGUSAL / SENTETİK), AI rozeti (KONTROLDE / DANIŞMAN / KAPALI) ve KAYIT ya da SİM UTC saati her zaman görünür. Ayrıca yüklü oturum kutusu (tarih, tanker numarası, mod) bulunur.
- **Harita:**
  - Kendi tanker turkuaz renkli, haleli ve "KENDİ TANKER" etiketlidir.
  - Hedefler risk seviyesine göre renklendirilir; ilgisiz hedefler soluk gösterilir.
  - CPA hatları yalnızca ORTA ve üstü risk için, en fazla 6 tane çizilir.
  - Tahmini izler belirsizlik halkalarıyla gösterilir; emniyet koridoru ve anomali işaretleri de haritadadır.
  - Düğmeler: ◎ Takip, ⌖ Gemiye git, ⤢ Rotayı sığdır, ☰ Katmanlar (12 katman).
  - Bir gemiye tıklayınca açıklamalı bir ipucu kutusu açılır.
- **3B köprü görünümü:**
  - OSM karası nominal 25 m yükseklikle çizilir (ölçüsüz olduğu belirtilir).
  - Hedefler risk renkli, AR etiketleri ve CPA halkaları vardır.
  - Kamera seçenekleri: İsk / Baş / Snc / Kıç. Görünüm "SİMÜLE" olarak etiketlidir.
- **Yardım (?):** her terim ve metrik için Türkçe sözlük. Tüm düğme ve alanlarda üzerine gelince açıklama (tooltip) görünür.

## 4. Kaptan ve risk

- Kaptan her adımda 7 rota ofseti × 2 hız seçeneğini 480 s boyunca simüle eder ve maliyeti en düşük seçeneği seçer. Değerlendirilen ve reddedilen seçeneklerin hepsi gerekçeleriyle gösterilir.
- **Güvenli seçenek kontrolü:**
  - `best_clearance_index`: temas ve harita tehlikesi olmayan seçenekler içinde, en düşük domen indeksinin en büyük değeri.
  - Bu değer 0.5'in altındaysa durum **GÜVENLİ SEÇENEK YOK** olur ve operatör kararı istenir.
- **Belirsizlik modeli (varsayım):** r = 10 m + (v·sin5° + 0.5 kn)·(τ+yaş) + v·(yaş−60 s), son terim yalnızca yaş > 60 s ise eklenir. Haritada halka olarak çizilir.
- **Akıntı:** isteğe bağlı operatör girdisidir (tek düzeyli; set ve hız). Girilmezse "BİLİNMİYOR" kabul edilir ve modellenmez. Hiçbir ölçüm uydurulmaz.
- **Karaya oturma:**
  - OSM kara poligonuyla kara teması kontrol edilir.
  - Derinlik verisi yok. Kaydedilmiş geçiş izinin ±200 m dışındaki su "bilinmeyen su" sayılır ve cezalandırılır.
- **CaptainConfig P2 değerleriyle aynı kaldı:** P3'te kaptan ağırlıkları değiştirilmedi.

## 5. Değerlendirme — AI ve yardımsız karşılaştırması (gerçek veri, 12 geçiş)

Komut: `python tools/eval_counterfactual.py 2026-09-02,2026-09-12,2026-09-22,2026-10-02,2026-10-12,2026-10-22 2 out.json 4 def [reactive]`.
İki varyant aynı başlangıç koşulundan başlar ve aynı metrik koduyla ölçülür. Hizmet tekneleri (tip 50/52/53) ayrı sayılır.

**Tepkisiz tarihsel trafik (P3 düzeltmeleriyle):**

| Metrik | Yardımsız | AI |
|---|---|---|
| Kritik risk süresi (s) | 11,449 | 11,195 |
| Yüksek risk süresi (s) | 16,753 | 17,495 |
| Gövde teması (hizmet tekneleri hariç) | 8 | 12 |
| Hizmet teknesi teması | 4 | 0 |
| Belirsiz (stale) temas | 4 | 3 |
| Yakın geçiş | 26 | 35 |
| Tamamlanan geçiş | 12 | 11 |
| Kritik risk süresinde AI daha iyi / kötü / eşit | — | 6 / 4 / 2 |

**Duyarlılık analizi — reaktif hedef VARSAYIMI.** Bu analizde 1 nm içindeki ve 0 < TCPA < 180 s olan yakın tehlikede hedefler kayıtlı izlerinde kalır ama hızlarını %40'a düşürür. Model iki varyanta da aynı şekilde uygulanır.

| Metrik | Yardımsız | AI |
|---|---|---|
| Kritik risk süresi (s) | 8,135 | 10,452 |
| Yüksek risk süresi (s) | 13,415 | 15,687 |
| Gövde teması | 0 | 8 |
| Yakın geçiş | 7 | 23 |
| Tamamlanan geçiş | 12 | 11 |
| AI daha iyi / kötü / eşit | — | 5 / 5 / 2 |

**Dürüst yorum:** Gerçek veride AI kaptan, toplamda yardımsız temel çizgiden **daha iyi değildir.**
- Tepkisiz modelde sonuç karışıktır: kritik süre %2 azaldı, ama temas 8'den 12'ye çıktı.
- Reaktif varsayımda AI açıkça daha kötüdür.
- Olası neden: yardımsız varyant, gerçek trafiğin zaten uyum sağladığı kayıtlı izi izler. AI'ın sapmaları, kayıtlı izlerinde devam eden hedeflerle yeni karşılaşmalar yaratır.
- 6571 numaralı geçişte AI 363 karar değişikliği yaptı ve geçişi tamamlayamadı. Bu bir kararlılık sorunudur (P4 adayı).
- Sentetik kontrollü senaryolarda (s02, s03) yardımsız varyantta gövde teması olur, AI'da olmaz. Bu bir regresyon testidir.
- P2 ve P3 sayıları doğrudan karşılaştırılamaz: metrik kodu değişti (stale hedefler ve veri boşluğu işleme).

## 6. Ayırt edici özellikler

- Tahmini izler ve belirsizlik halkaları; risk ısı haritası; emniyet koridoru.
- What-if analizi; adil AI ve yardımsız karşılaştırması; denetim izi; Markdown ve JSON rapor.
- **Tek tıkla jüri demosu** (`/api/demo/plan`): 2 sentetik ve 2 gerçek adım. Gerçek adım her seferinde aynı geçişi seçer: 2026-09-28'in ilk tam geçişi, iz #8995.
- **Anomali tespiti** (bonus; deterministik ve açıklanabilir kurallar):
  - Kurallar: konum sıçraması, AIS boşluğu, tanker hız sınırı (10 kn; referans doğrulanmalı), SOG tutarsızlığı, HDG–COG uyumsuzluğu, beklenmeyen duruş, statik veri tutarsızlığı, geçiş hızı aykırı değeri (MAD z>3).
  - Süre: günde ~0.9 s.

## 7. Gelecek veri hazırlığı (v1.1 ve final)

- Veri sürümü keşfi (`/api/official/versions`): şema incelemesi, V1 şemasına göre uyumluluk durumu (compatible / compatible_with_extras / needs_adapter / no_json), imzaya göre önbellek.
- `needs_adapter` durumundaki sürüm için içe aktarma **reddedilir** (HTTP 409). Ne yapılacağı açıklanır: `data/adapters.py` takma adları ve test.
- **v1.1 alınmadı.** Biçimi varsayılmadı; uyumluluk raporu gelen dosyaya göre üretilecek.

## 8. Testler

- pytest: **95 geçti** (P3: 24 yeni test).
- `scripts\test.ps1`: ALL CHECKS PASSED.
- Playwright UI E2E: **22/22**, harici istekler engellenerek yapıldı (çevrimdışı kanıtı).
- Performans: replay adımı ~12.7 ms/s (237 hedef, gerçek zamanın ~79 katı); kare 34 ms; sunucu RSS ~238 MB.
- Ayrıntı: TEST_RESULTS.md.

## 9. Kalan sorunlar

Ayrıntılı liste: LIMITATIONS.md ve PROJECT_STATUS.md. Özet:
- AI gerçek veride daha iyi değil.
- Derinlik, TSS ve resmî harita yok.
- Akıntı ölçümü yok.
- Bazı geçişlerde karar kararsızlığı var.
- JS paketi ~2 MB.
