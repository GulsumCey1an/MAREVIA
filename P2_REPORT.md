# MAREVIA — P2 Raporu (Gerçek AIS, tarihsel replay, açıklanabilir AI kaptan)

Tarih: 2026-12-11 · Sürüm: `0.2.0-p2` (config `p2.0`, ingest `ais_v1.3`, raporlar `r1.3`)
> Yarışma prototipidir; sertifikalı seyir sistemi değildir. Tarihsel AIS canlı trafik değildir.
> Tüm sayılar yerel betiklerle hesaplanmış gerçek çıktılardır.

## 1. Ne yapıldı
| Alan | Durum |
|---|---|
| Güvenlik/kaynak | `.gitignore` doğrulandı (`/data/*`, parquet, zip, sırlar). Ham dosyalar salt okunur; dosya başına artımlı işleme, kaldığı yerden devam, <2 GB boş diskte güvenli durma. LLM'e ham kayıt verilmedi; yalnızca özet istatistikler. |
| Resmî AIS alımı | İç içe günlük şema adaptörü (`data/official_ais.py`), kayıt başına kalite bayrağı (bitmask), sentinel → “mevcut değil”, geçersiz → bayrak+boş, kopya/çelişki/sıçrama/boşluk/pencere dışı tespiti, tanker = AIS tip 80–89, sha256 + manifest. Şema rolü `official_ais_nested` olarak tanınır; P1 normalize yolu bu dosyaları 422 ile yönlendirir. |
| Transit tespiti | Kapı kanıtı (güney 41.015°K, kuzey 41.200°K, kuzeye geçiş), boşluk ≤10 dk, süre 20 dk–4 sa, kuzeye ilerleme ≥%80 → `complete_by_gates`; aksi `partial` + neden. Gece yarısını aşan geçişler süreklilik kanıtıyla birleştirilir; ertesi gündeki devam parçası tekrar sayılmaz. |
| Replay | `historical_replay` (kayıt aynen; kaptan yalnızca danışman) ve `counterfactual` (kendi tanker kayıtlı başlangıç durumundan simüle; diğerleri kayıttan, tepkisiz). İnterpolasyon (dairesel COG/HDG), ≤180 sn köprüleme, 60 sn sonra “eski”, 600 sn sonra düşürme; dışdeğerleme yok. Sınırlı yanıtlar (görüş menzili, örnekleme). |
| Tanker modeli | İndirgenmiş dereceli: sınırlı ROT (ölçülen p99 ve u/(2.5L)), Nomoto gecikmesi, sınırlı hızlanma/yavaşlama (ölçülen), acil yavaşlama ×1.5. Her parametre `measured_ais` / `ais_static` / `assumed` etiketli. |
| AI kaptan | Deterministik aday değerlendirme: rota ofsetleri −30…+30° × hız adımları {0, 2} kn + acil manevra; 480 sn tahmin (hedefler CTRV), ufuk sonrası doğrusal CPA kuyruğu; COLREG 5/6/7/8/9/13–17 sınıflaması, dar kanal (9(b) <20 m tekne), TSS (harita varsa), emniyet domeni, harita tehlikesi, “bilinmeyen su”, histerezis, taraf değiştirme cezası, asgari müdahale eşiği. Açıklama: ne / neden / kural / gerekçe / reddedilen seçenekler / güven / belirsizlik / uyarı. Yetersiz veri durumu. |
| Harita/çevre | Resmî harita/batimetri/akıntı/hava adaptörleri (`geo/environment.py`), yoksa BİLİNMİYOR. Sentetik harita gerçek AIS ile asla birleştirilmez (reddedilir). |
| Açıklanabilirlik | Karar paneli, öngörülen risk eğrisi, risk zaman çizelgesi, risk ısı haritası, what-if (tahmini izler haritada), AI vs yardımsız karşılaştırma (aynı başlangıç), metrikler, veri kalitesi panosu, denetim izi (JSONL + API), MD/JSON rapor indirme, tarihsel/karşı-olgusal etiketleri. |
| Arayüz | Görsel kimlik korunarak: Sentetik / Gerçek AIS / Kalite / Veri sekmeleri, tarih+tanker seçimi (geçiş durumu ile), mod seçimi, AI anahtarı, mod rozetleri ve uyarı bandı, kaptan paneli, CPA tablosunda karşılaşma ve risk, analiz çekmecesi, rota çizgisi, isteğe bağlı çevrimiçi altlık (yalnızca görsel), Türkçe ipuçları. 404 karmaşası giderildi (normalize edilmemiş dosyada “İzler” kapalı; 409/404 Türkçe ve yönlendirici). |

## 2. Gerçek veri istatistikleri (resmî v1.0)
| | |
|---|---|
| Gün / dosya | 53 (2026-09-02 → 2026-10-24), 53 dosya OK, 0 hata, ham 2.02 GB |
| Konum kaydı | 14,999,522; kullanılabilir 14,981,205 (%99.88) |
| İz-gün / tekil iz | 35,061 / 3,038; tanker iz-gün 2,036, tekil tanker izi 498 |
| Gemi tipi sınıfı (iz-gün) | tanker 2,036 · tanker dışı 32,180 · bilinmiyor 845 |
| Bayraklar | kopya 8,548 · aynı anda çelişen konum 7,578 · fiziksel olmayan sıçrama 2,191 · ROT doymuş (±127) 597,994 · >10 dk boşluk sonrası 311,506 · pencere dışı / geçersiz konum / sentinel: 0 |
| Eksik alan | heading 8,668,032 · rot_deg_min 9,715,457 · cog 271,961 · sog 5,800 · boy eksik iz-gün 4,254 · draft eksik 29,105 |
| track_id | gün arası tutarlı takma kimlik (26,560/26,560 statik tutarlı; gece yarısı 11,169/11,172 mekânsal sürekli); yine de bağlama vaka bazında kanıtla yapılır |
| Kuzey yönlü tanker geçişi | **466 tam** (`complete_by_gates`), **38 kısmi** |
| Ölçülen tanker davranışı (466 geçiş, 250,168 konum) | SOG medyan 9.2 kn, p99 12.6 kn · \|ROT\| p95 16.1, p99 27.9 °/dk · dSOG/dt p05 −0.0129, p95 0.0064 m/s² · geçiş süresi medyan 87 dk (p05 70, p95 122) · boy medyan 149 m (p95 274) · draft medyan 7.8 m |
| Ampirik emniyet alanı (465 geçiş, 70,164 hedef-sektör) | hareketli hedeflerin geçiş mesafesi %5'liği: baş 1.52L (303 m), kıç 1.07L (212 m), sancak 0.87L (168 m), iskele 0.74L (153 m); <20 m tekneler metre cinsinden benzer mesafede (oran 1.03) |

## 3. Algoritmalar (özet)
- **CPA/TCPA**: yerel ENU düzleminde kesin göreli hareket; domen indeksi = elips normlu mesafe (<1 ihlal). Varsayılan domen (dar kanal, varsayım): baş 2.5L, kıç/yanlar 1.0L, en az 150 m + hedef yarı boyu; <20 m teknelerde ×0.5 (varsayım; ölçüm bunu desteklemiyor, bkz. §6). Ampirik domen `SafetyDomain.from_empirical` ile kullanılabilir.
- **Risk skoru**: CPA (domen yarıçapına göre) × TCPA ağırlığı ve anlık yakınlık; eşikler 0.8/0.5/0.25. Olasılık değildir.
- **Karşılaşma**: göreli kerterizlerle baş başa (her iki pruva sektörü ±10°, karşıt rota ±20°), yetişme (kıçtan 112.5°–247.5°), kesişme (yol ver/yol hakkı), durağan, bilinmiyor.
- **Kaptan maliyeti**: domen ihlali + temas (1000) + COLREG (iskele dönüşü 80) + yol hakkı koruma + rota sapması + bilinmeyen su (kayıtlı koridor ±200 m dışı, 400) + harita tehlikesi (800) + TSS + hız kaybı (15) + manevra + histerezis/taraf değiştirme. Acil manevra yalnızca en iyi olağan seçenek yakın temas öngörüyorsa uygundur (Kural 8(e)). Plan korunduğunda min domen indeksi ≥0.6 ve temas yoksa manevra yapılmaz (Kural 8: gereksiz manevradan kaçın).
- **Metrikler**: min mesafe, min domen indeksi, kritik/yüksek risk süresi, gövde poligonu teması (çatışma), yakın geçiş, rota sapması, geçiş süresi, karar değişikliği, acil manevra. Pilot (50), römorkör (52), liman teknesi (53) temasları **ayrı** sayılır (gerçekte tankere yanaşırlar).

## 4. AI vs yardımsız — gerçek veri (karşı-olgusal)
Aynı başlangıç durumu, aynı tarihsel trafik, aynı dt ve metrik kodu. “Yardımsız” = simüle tanker kayıtlı izi ve hız profilini manevrasız izler.

**Ayar geçmişi (dürüst kayıt):** ilk kaptan ayarıyla (hız adımları {0,2,4} kn, hız cezası 3, eşik yok) 2026-09-02'deki iki geçişte AI yardımsızdan kötüydü: #15316 kritik risk 236→602 sn; #14673 0→2 gövde teması, geçiş tamamlanamadı. Teşhis: ucuz yavaşlamalar ve koridor dışı sapmalar, gerçek tankerin konumuna göre zamanlanmış (tepkisiz) feribot/teknelerle yeni karşılaşmalar üretiyordu. Değişiklikler: hız cezası 15, hız adımları {0,2}, kayıtlı koridor dışı “bilinmeyen su” cezası (harita yok = güvenli değil), asgari müdahale eşiği 0.6. Sentetik regresyon testleri bu ayarlarla da geçiyor.

**Son ayarla 12 geçiş (6 tarih × ilk 2 tam geçiş):**

| Tarih | Tanker (L m) | Kritik risk sn (yardımsız → AI) | Yüksek risk sn | Min. mesafe m (hizmet hariç) | Çatışma | Hizmet teknesi teması | Maks. sapma AI m | Geçiş süresi sn | AI karar değişikliği |
|---|---|---|---|---|---|---|---|---|---|
| 2026-09-02 | #15316 (143) | 236 → 251 | 1007 → 975 | 120 → 120 | 0 → 0 | 0 → 0 | 185 | 5492 → 5623 | 8 |
| 2026-09-02 | #14673 (274) | 1080 → 1389 | 2194 → 2380 | 140 → 75 | 0 → 0 | 0 → 1 | 312 | 5665 → 6306 | 95 |
| 2026-09-12 | #2468 (95) | 124 → 106 | 764 → 749 | 200 → 199 | 0 → 0 | 0 → 0 | 178 | 6105 → 6258 | 14 |
| 2026-09-12 | #2115 (100) | 20 → 57 | 553 → 587 | 158 → 176 | 0 → 0 | 0 → 0 | 151 | 6713 → 6855 | 17 |
| 2026-09-22 | #15607 (250) | 1637 → 1633 | 2814 → 3007 | 119 → 46 | 0 → 2 | 3 → 0 | 354 | 5266 → 5881 | 149 |
| 2026-09-22 | #2547 (124) | 1028 → 1226 | 2298 → 2419 | 3 → 3 | 2 → 3 | 0 → 0 | 196 | 6869 → 7650 | 125 |
| 2026-10-02 | #928 (100) | 37 → 53 | 456 → 506 | 246 → 246 | 0 → 0 | 0 → 0 | 180 | 6568 → 6700 | 8 |
| 2026-10-02 | #6571 (243) | 1791 → 3517 | 2984 → 4613 | 4 → 14 | 1 → 3 | 2 → 1 | 355 | 6742 → — | 266 |
| 2026-10-12 | #17709 (161) | 1417 → 1404 | 1929 → 2028 | 28 → 4 | 1 → 4 | 0 → 0 | 332 | 5394 → 6017 | 145 |
| 2026-10-12 | #14572 (102) | 1539 → 1610 | 2495 → 2769 | 1 → 12 | 4 → 1 | 0 → 0 | 197 | 6651 → 7446 | 155 |
| 2026-10-22 | #1713 (112) | 101 → 172 | 463 → 559 | 82 → 84 | 0 → 0 | 0 → 0 | 170 | 6007 → 6182 | 25 |
| 2026-10-22 | #958 (119) | 53 → 53 | 465 → 465 | 173 → 173 | 0 → 0 | 0 → 0 | 155 | 6792 → 6936 | 7 |

**Toplam (12 geçiş):** kritik risk süresi 9,063 → 11,471 sn (+%27), yüksek risk 18,422 → 21,057 sn; çatışma (hizmet tekneleri hariç)
8 → 13; hizmet teknesi teması 5 → 2; kritik risk süresinde AI 3 geçişte daha iyi, 8'inde daha kötü, 1'inde aynı; geçişi tamamlama
12/12 → 11/12; AI geçişleri her durumda daha uzun (+130…+800 sn).

**Yorum:** Bu değerlendirmede AI kaptan gerçek veride yardımsız simülasyondan **iyi değildir**; iyileşme iddia edilmez.
Yoğun geçişlerde (#6571, #17709, #15607, #14673) AI çok sayıda karar değişikliği yapar ve kayıtlı izden 300–355 m sapar;
tepkisiz tarihsel trafik (özellikle gerçek tankere göre zamanlanmış feribot ve küçük tekneler) bu sapmalarda yapay temaslar üretir.
Yardımsız varyantta da temas görülmesi (8) simüle tankerin kayıtlı izi zaman/konum olarak birebir izleyememesinden ve eşlik eden
teknelerden kaynaklanır. Sakin geçişlerde (#15316, #2468, #928, #958) AI büyük ölçüde yardımsızla aynı davranır.
Sentetik senaryolarda (s02, s03) yardımsızda gövde teması varken AI'da yoktur (regresyon testi), ancak bu kontrollü sentetik durumdur.
Adil bir gerçek-veri karşılaştırması için tepkili hedef modeli gerekir (P3).

## 5. Testler
`scripts\test.ps1`: **70 passed** (31 P1 + 39 P2), tsc + vite build OK, `ALL CHECKS PASSED`. Kapsam: iç içe şema, eksik/geçersiz alanlar, sentineller, zaman penceresi, kopya/çelişki/sıçrama/boşluk, tanker sınıfı, store devam/hata/disk, transit tam/kısmi/güney yönlü/kapı bandı/gece yarısı, interpolasyon/dairesel COG/eski/düşürme, `arrays_at`≡`state_of`, replay modları ve etiketleri, sentetik harita reddi, haritasız → BİLİNMİYOR, COLREG sınıfları, dinamik sınırları, rota geometrisi, risk monotonluğu, domen, CTRV, kaptan (hedef yok, baş başa sancak, kesişme, yol hakkı, çoklu tehdit + determinizm, yetersiz veri, histerezis, harita tehlikesi), hizmet teknesi metriği, API akışı (içe aktarma işi, günler, tankerler, replay, 409/422/404, what-if, karşılaştırma işi, rapor), sentetik s02/s03 regresyonu (yardımsızda temas ≥1, AI'da 0). Uçtan uca: `start.ps1` sunucusunda gerçek ve sentetik akış + başsız Chrome ekran görüntüsü.

## 6. Sınırlamalar
- Hedef gemiler **tepki vermez** (tarihsel kayıt). Karşı-olgusal sonuçlar, simüle tanker kayıtlı izden ayrıldıkça yapay çatışmalar üretebilir; yardımsız varyant kayıtla tutarlı olduğu için yapısal avantajlıdır.
- Resmî harita/batimetri yok → karaya oturma riski BİLİNMİYOR; rota = kayıtlı iz; koridor dışı “bilinmeyen su” sayılır.
- Akıntı (Boğaz'da güçlü), rüzgâr, sığ su/kanal etkisi, römorkör eşliği modellenmedi.
- Dinamik model indirgenmiş; dönüş yarıçapı, Nomoto sabiti, otopilot kazancı varsayımdır.
- Varsayılan domen ölçüme göre baş yönünde büyük (2.5L vs %5'lik 1.52L); küçük tekne katsayısı 0.5 ölçümle desteklenmiyor (oran 1.03). Değiştirilmedi; P3'te değerlendirilecek.
- Risk skoru ve güven değeri sezgiseldir; doğruluk/olasılık iddiası yoktur. Model eğitimi yapılmadı.
- Değerlendirme 12 geçişle sınırlı (geçiş başına ~2–3 dk).

## 7. Sonraki adımlar (P3 önerisi, onay bekliyor)
Resmî harita/batimetri ve senaryo dosyaları gelince adaptör + test; akıntı modeli; tepkili hedef modeli (ör. COLREG uyumlu basit ajanlar) ile adil karşı-olgusal; ampirik domenin kalibrasyonu; daha geniş değerlendirme (tüm 466 geçiş, toplu iş); 3B köprü görünümünde AR katmanları.
