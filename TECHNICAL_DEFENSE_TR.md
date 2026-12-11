# Teknik Savunma Rehberi (v0.3.0-p3)

Bu belge jüri sorularına hazırlık içindir. Burada yer alan her sayı, ölçülmüş ya da kodda tanımlanmış bir değerdir. Kaynaklar: P2_REPORT.md, P3_REPORT.md ve TEST_RESULTS.md.

## 1. Veri kaynakları

| Veri | Kaynak | Kullanım | Etiket |
|---|---|---|---|
| AIS | Resmî v1.0, 53 gün, ~1.9 GB, iç içe JSON. İçeri alındıktan sonra 14,999,522 konum, %99.88'i kullanılabilir | Replay, hedef trafik, tanker profili, anomali tespiti | resmî |
| Tanker davranışı | 466 tam kuzey geçişinde ölçülen ROT p99, ivme p95 ve SOG p99 | Gemi modeli | `measured_ais` |
| Gemi boyutu | AIS statik alanları | Domen ve gövde | `ais_static` |
| Kıyı çizgisi, yer adları, köprüler, işaretler | OpenStreetMap (ODbL). Projeyle birlikte paketlenir | Görüntü, kara teması kontrolü, sabit engeller | `osm_land_only` |
| Derinlik, TSS, akıntı, hava | **YOK** | Değeri BİLİNMİYOR kabul edilir. Akıntı isteğe bağlı operatör girdisidir | — |
| Sentetik senaryolar | `backend/fixtures/synthetic/` | Kontrollü testler | SENTETİK |

## 2. Formüller

**CPA/TCPA (doğrusal, düz yerel ENU):** Göreli konum r = p_hedef − p_kendi, göreli hız v = v_hedef − v_kendi.
- TCPA = −(r·v)/|v|²
- CPA = |r + v·TCPA|
- |v|≈0 ise TCPA = 0 ve CPA = |r| alınır.
- Hız vektörü **COG/SOG**'dan hesaplanır. Pruva (HDG) yalnızca gövdeyi çizmek için kullanılır.

**Rota-farkında CPA (risk için):**
- Kendi gemi, rota polyline'ı boyunca mevcut hız ve sabit çapraz-iz ofsetiyle ilerletilir.
- Hedef CTRV ile ilerletilir: sabit dönüş hızı 120 s boyunca uygulanır, en fazla 30°/dk.
- Ufuk 0–900 s, adım 10 s.
- min mesafe ve o andaki t, risk skorunda CPA ve TCPA yerine kullanılır.
- Neden: Boğaz virajlıdır. Doğrusal CPA, dönüşte yanlış alarm üretir (denetimde ölçüldü).

**Emniyet domeni (elips, gemi boyu L cinsinden):**
- Varsayılan yarı eksenler: baş 2.5L, kıç 1.0L, sancak 1.0L, iskele 1.0L. Alt sınır 150 m.
- 20 m'den küçük teknelerde domen 0.5 ile çarpılır.
- İndeks = √((x_sancak/a)² + (y_baş/b)²). İndeks < 1 domen ihlali demektir.
- Bu değerler dar kanal için **varsayımdır**. Ampirik domen (465 geçiş) ölçüldü ve raporlanıyor, ancak varsayılan olarak kullanılmıyor.

**Risk skoru (0–1, sezgisel, olasılık DEĞİL):**
- d_safe: domen yarıçapı. d_crit = 0.5·d_safe.
- Mesafe ≤ d_crit ise risk = 1.
- f_cpa = clip((d_safe − CPA)/(d_safe − d_crit)).
- f_t = 1, eğer 0 ≤ TCPA ≤ 180 s. TCPA 180 s ile 900 s arasında f_t doğrusal azalır; TCPA < 0 ise f_t = 0.
- Risk = max(f_cpa·f_t, 0.6·yakınlık).
- Seviyeler: ≥0.8 KRİTİK, ≥0.5 YÜKSEK, ≥0.25 ORTA, >0 DÜŞÜK.

**Konum belirsizliği (varsayım):**
- r(τ) = 10 m + (v·sin5° + 0.5 kn)·(τ + yaş) + v·max(0, yaş − 60 s).
- Halka olarak çizilir. Eski (stale) hedefler çatışma sayımına girmez, "belirsiz temas" olarak ayrı sayılır.

**Kaptan:**
- Her 5 s'de seçenek kümesi değerlendirilir: rota ofseti {−30, −20, −10, 0, +10, +20, +30}° × hız {mevcut, −2 kn}.
- Her seçenek 480 s boyunca gemi modeliyle simüle edilir. Maliyet:
  - domen ihlali² (100)
  - temas (1000)
  - COLREG 14/15/17(c) ihlali (80)
  - yan değiştirme (30)
  - yol hakkı sahibinin manevrası (6)
  - rota sapması (4)
  - harita tehlikesi (800)
  - bilinmeyen su (400)
  - TSS (20)
  - hız kaybı (15)
  - manevra büyüklüğü (1)
  - histerezis (4)
- En düşük maliyetli seçenek seçilir. Karar 90–150 s korunur, ancak acil bir durum bunu geçersiz kılar.
- **Güvenlik durumu:** temas ve harita tehlikesi olmayan seçenekler arasında en büyük "en kötü domen indeksi" < 0.5 ise durum → GÜVENLİ SEÇENEK YOK ve operatöre uyarı verilir.
- Kesin ve deterministiktir; öğrenme yoktur. **Model eğitimi yapılmadı.**

**Gemi modeli:**
- Birinci derece Nomoto gecikmesi.
- ROT ≤ ölçülen p99, ivme ve yavaşlama ≤ ölçülen p95/p05, hız ≤ ölçülen p99.
- Akıntı girilirse yer hızına vektörel olarak eklenir.

## 3. Doğrulama kanıtları

- 95 birim/API testi.
- UI E2E 22/22, harici ağ engelli.
- Bağımsız CPA ile fark: medyan 0.3 m.
- 103,502 tanker konumunun 0'ı OSM karasında.
- Determinizm testleri: aynı tohum aynı log'u üretir.
- Sentetik regresyon: yardımsız ≥1 temas, AI 0.

## 4. Sonuçlar ve dürüst yorum

12 gerçek geçişte AI kaptan ile yardımsız sürüş karşılaştırıldı:

| Trafik modeli | Kritik risk süresi (s): yardımsız → AI | Gövde teması: yardımsız → AI | Daha iyi / kötü / eşit |
|---|---|---|---|
| Tepkisiz trafik | 11,449 → 11,195 | 8 → 12 | 6 / 4 / 2 |
| Reaktif varsayım | 8,135 → 10,452 | 0 → 8 | 5 / 5 / 2 |

Gerçek veride AI kaptan **daha iyi değildir.** Sebepleri:
- Karşı-olgusal yöntemin yapısal yanlılığı: yardımsız varyant, gerçek trafiğin uyum sağladığı kayıtlı izi izler.
- Bazı geçişlerde karar kararsızlığı.
- Derinlik ve akıntı verisi olmaması.

## 5. Olası jüri soruları

**S: "Yapay zekâ" nerede? Model eğittiniz mi?**
C: Hayır. Kaptan açıklanabilir ve deterministik bir model-öngörülü optimizasyondur (rollout + maliyet). Parametreler gerçek AIS'ten ölçüldü. Eğitim iddiası yoktur. Güvenlik açısından kritik kararın denetlenebilir olması bilinçli bir tercihtir.

**S: AI gerçek veride neden daha kötü?**
C: Tarihsel hedefler tepki vermez ve gerçekte bizim tankerin izine göre hareket etmişlerdir. Kayıtlı izi izleyen yardımsız varyant bu yüzden avantajlıdır. Reaktif varsayımla da test ettik; AI yine daha iyi çıkmadı. Bunu saklamıyoruz. Sonraki adım: karar kararlılığı ve domen kalibrasyonu.

**S: Karaya oturmayı nasıl önlüyorsunuz?**
C: OSM kara poligonu ile kara teması kontrol edilir. Derinlik verisi yoktur, bu yüzden sığlık riski BİLİNMİYOR olarak gösterilir. Kayıtlı geçiş koridorunun dışı cezalandırılır. Resmî harita geldiğinde derinlik + UKC kontrolü hazırdır (`geo/nautical_map.py`).

**S: Harita doğru mu?**
C: Tanker AIS konumlarıyla doğrulandı: 103,502 konumun 0'ı karada. Hareketli tüm konumların %0.22'si karada görünür; bunlar dere ve marinalardaki küçük teknelerdir. OSM sertifikalı bir seyir haritası değildir.

**S: Akıntı?**
C: Ölçüm verisi yok. Operatör isteğe bağlı tek düzeyli akıntı girebilir. Girilmezse akıntı modellenmez ve BİLİNMİYOR olarak gösterilir.

**S: COLREG kuralları?**
C: Uygulanan kurallar: 8 (erken ve belirgin manevra), 13 (yetişme), 14 (baş başa), 15 (kesişme), 16/17 (yol verme / yol hakkı), 9(b) (20 m'den küçük tekneler dar kanalda engel olmamalı) ve 2(b) (acil sapma, uyarıyla birlikte).

**S: Tekrarlanabilirlik?**
C: Sabit dt, tohum ve yapılandırma sürümü her log satırına yazılır. Jüri demosu her seferinde aynı geçişi yükler. Testler determinizmi doğrular.

**S: v1.1 veri gelirse?**
C: Sürüm keşfi şemayı inceler ve uyumluluk raporu çıkarır. Uyumsuz sürümde içe aktarma durur (409). Biçim varsayılmaz.

**S: Performans?**
C: 237 hedefte simülasyon saniyesi başına 12.7 ms, yani gerçek zamandan yaklaşık 79 kat hızlı. Bir gerçek geçiş karşılaştırması 2–6 dk sürer. Sunucu belleği yaklaşık 240 MB.
