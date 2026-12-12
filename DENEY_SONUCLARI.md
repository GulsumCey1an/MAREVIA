# MAREVIA — Deney sonuçları (resmî senaryo kaptanı)

> **Güncel (2026-12-12 akşamı):** Resmî kurallar metniyle yeniden değerlendirildi. Kalkan v4, resmî 50 m çarpışma
> kısıtını uygular (50 m + 30 m VARSAYIM payı, 4 adım).
>
> Görülmemiş test kümesi (56 geçiş):
>
> | Politika | Çarpışmalı geçiş | 1–3 için geçerli | Rota / zaman / hız hatası |
> |---|---|---|---|
> | AI + kalkan | 3 | 53 | 90,4 m / 220 s / 0,97 kn |
> | Kalkansız AI | 8 | 48 | 83,6 m / 222 s / 0,95 kn |
> | Resmî temel çizgi | 29 | 27 | 85,1 m / 375 s / 1,33 kn |
>
> Açık senaryolarda AI + kalkan: 0 çarpışma, 0 karaya oturma, 0 fizik ihlali. Ayrıntı ve yerel K1–K3 tahminleri:
> **SON_CIKTI_TR.md** §3–§4. Aşağıdaki eski bölümler kalkan v3 (danışma) dönemine aittir.

Tarih: 2026-12-12. Model: `policy_et_delta` (SHA-256 `d430272a…57ae`). Kalkan: v3, trafik danışma modu, d_crit 79.6 m.
Tüm sayılar `python -m marevia.official.cli …` çıktılarından kopyalanmıştır.
Ham dosyalar `data/derived/official_ml/{eval,open_scenarios}/` altındadır (repoya eklenmez).

**Resmî puan hesaplanmadı: kurallar belgesi verilmedi.** Resmî olan tek metrik karaya oturma adımıdır (resmî
`HaritaKontrol` yardımcısı). Diğer her şey resmî değildir.

## 1. Açık döngü (validasyon, 33.718 örnek, 59 geçiş)
| Model | Rota MAE | Hız MAE | Gecikme (15 satır) |
|---|---|---|---|
| Kalıcılık (önceki eylem) | 2.52° | 0.463 kn | – |
| hgb_axis | 1.54° | 0.341 kn | 7.4 ms |
| hgb_delta | 1.53° | 0.335 kn | 7.0 ms |
| et_axis | 1.69° | 0.457 kn | 29 ms |
| **et_delta (seçilen)** | 1.55° | 0.338 kn | 30 ms (eğitimde) / 5.3 ms (tek iş parçacığı, 30 satır) |
| mlp_axis | 1.61° | 0.373 kn | 0.7 ms |
| mlp_delta | 1.59° | 0.367 kn | 0.7 ms |

## 2. Kapalı döngü validasyon (59 geçiş, kalkansız model) — model seçimi
| Politika | Tamam. | Karaya oturma adımı | Oturan geçiş | Temas vekili adım / geçiş | Medyan min ayrım | Ort. \|e\| | p90 maks \|e\| | Süre oranı |
|---|---|---|---|---|---|---|---|---|
| et_axis | 59 | 0 | 0 | 327 / 38 | 80 m | 53 m | 271 m | 1.00 |
| **et_delta** | 59 | 0 | 0 | 239 / 33 | 101 m | 53 m | 262 m | 0.93 |
| hgb_axis | 59 | 0 | 0 | 148 / 36 | 92 m | 63 m | 328 m | 0.96 |
| hgb_delta | 59 | 0 | 0 | 198 / 37 | 77 m | 64 m | 369 m | 0.94 |
| mlp_axis | 59 | **9** | **3** | 181 / 38 | 91 m | 110 m | 523 m | 1.03 |
| mlp_delta | 59 | 0 | 0 | 170 / 39 | 91 m | 110 m | 623 m | 1.06 |
| Temel çizgi | 59 | 0 | 0 | 507 / 44 | 73 m | 37 m | 249 m | 1.05 |
| Kayıtlı iz | 59 | 3 | 3 | 269 / 27 | 122 m | 98 m | 424 m | 1.00 |

Seçim sözlük sıralıdır: oturan geçiş → kapsam dışı → tamamlanmayan → temas vekilli geçiş → \|e\| → gecikme.
hgb_axis daha az temas vekili *adımı* üretir; ölçüt *geçiş* sayısıdır.

## 3. Güvenlik kalkanı sürümleri (validasyon, 59 geçiş)
| Sürüm | Müdahale | Temas vekili adım / geçiş | Ort. \|e\| | p90 maks \|e\| | "uygun seçenek yok" adımı |
|---|---|---|---|---|---|
| Kalkansız | – | 239 / 33 | 53 m | 262 m | – |
| v2: trafik zorlayıcı, d_crit 79.6 m, şerit tahmini | %4.4 | 248 / 37 | 70 m | 439 m | 115 |
| **v3: trafik danışma (seçilen)** | %0.0 | 239 / 33 | 53 m | 262 m | 0 |

v1 (varsayımsal d_crit ≈ boy + hedef boyunun yarısı, düz çizgi tahmini) yalnızca açık senaryolarda koşuldu:
müdahale oranı acik_01 %7, acik_02 %9, acik_03 %34. Ortalama \|e\| kalkansıza göre 46→117, 37→59, 50→173 m'ye
çıktı. Karaya oturma her iki sürümde de 0. Bu sonuçlar nedeniyle kalibre edildi ve sonra danışma moduna alındı.

## 4. Test kümesi (56 geçiş; son 8 gün, gemi ayrık; hiç bakılmadan, seçim sonrası bir kez)
| Politika | Tamam. | Karaya oturma | Temas vekili adım / geçiş | Medyan min ayrım | Ort. \|e\| | p90 maks \|e\| | Süre oranı | Ort. \|Δrota\| | Fiz. limit ihlali | Gecikme/adım |
|---|---|---|---|---|---|---|---|---|---|---|
| AI + kalkan | 56 | 0 | 225 / 36 | 85 m | 48 m | 223 m | 0.92 | 1.86° | 0 | 256 ms |
| AI kalkansız | 56 | 0 | 225 / 36 | 85 m | 48 m | 223 m | 0.92 | 1.86° | 0 | 22 ms |
| Temel çizgi | 56 | 0 | 410 / 36 | 72 m | 37 m | 248 m | 0.99 | 1.59° | 0 | 0.07 ms |
| Kayıtlı iz | 55 | 0 | 582 / 27 | 92 m | 87 m | 406 m | 1.00 | 2.58° | 2014 | – |

Okuma:
- Test kümesinde kalkan hiç müdahale etmedi. Bu nedenle AI + kalkan ile kalkansız AI özdeştir; yalnızca gecikme farklıdır.
- AI, temel çizgiye göre daha az temas vekili *adımı* üretti (225'e karşı 410) ve medyan en küçük ayrımı daha büyüktü
  (85'e karşı 72 m). Temas vekili olan *geçiş* sayısı ise aynı (36).
- Kayıtlı gerçek gemiler daha az geçişte temas vekili üretti (27). Hedefler reaktif olmadığından gerçek etkileşim
  simülasyonda yoktur. Bu karşılaştırma gerçek gemi lehine yanlıdır, ama yine de AI'nın çatışma kaçınmada gerçek
  kaptandan daha iyi olduğu **iddia edilemez**.
- Temel çizgi eksene daha yakın kalır (37'ye karşı 48 m). AI, insan kaptanlar gibi eksenden biraz uzaklaşır.
- Kayıtlı izin resmî fizik limitlerini 2014 adımda aşması, gerçek AIS'in 30 s örneklemede gürültülü olmasından
  kaynaklanır. Senaryo limitleri, kayıtlı iz için bir kural değildir. Bir kayıtlı iz çıkış enlemine ulaşmadan biter.

## 5. Açık senaryolar (3 senaryo × 4 politika; açık senaryolar eğitimde ve seçimde kullanılmadı)
| Senaryo | Politika | Durum | Karaya oturma (resmî) | Süre | Min CPA (karar anı) | CPA<0.1 nm adım | Min gerçek ayrım | Temas vekili adım | Ort. \|e\| | Maks \|e\| | Müdahale | Trafik uyarısı olayı (adım) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| acik_01 (62 m) | Kayıtlı iz | tamamlandı | 0 | 5970 s | 1.5 m | 98 | 106 m | 0 | 142 m | 393 m | – | – |
| | Temel çizgi | tamamlandı | 0 | 6000 s | 0.5 m | 79 | 59 m | 0 | 11 m | 109 m | – | – |
| | AI kalkansız | tamamlandı | 0 | 5640 s | 1.5 m | 72 | 38 m | 0 | 46 m | 130 m | – | – |
| | **AI + kalkan** | tamamlandı | **0** | 5640 s | 1.5 m | 72 | 38 m | 0 | 46 m | 130 m | 0 | 4 (18) |
| acik_02 (174 m) | Kayıtlı iz | tamamlandı | 0 | 5430 s | 6.3 m | 53 | 137 m | 0 | 51 m | 204 m | – | – |
| | Temel çizgi | tamamlandı | 0 | 5460 s | 2.8 m | 68 | **2 m** | 1 | 37 m | 149 m | – | – |
| | AI kalkansız | tamamlandı | 0 | 5010 s | 0.8 m | 63 | 165 m | 0 | 37 m | 132 m | – | – |
| | **AI + kalkan** | tamamlandı | **0** | 5010 s | 0.8 m | 63 | 165 m | 0 | 37 m | 132 m | 0 | 1 (2) |
| acik_03 (275 m) | Kayıtlı iz | tamamlandı | 0 | 5520 s | 0.4 m | 89 | 108 m | 3 | 52 m | 136 m | – | – |
| | Temel çizgi | tamamlandı | 0 | 4620 s | 0.7 m | 107 | 44 m | 20 | 64 m | 245 m | – | – |
| | AI kalkansız | tamamlandı | 0 | 4590 s | 1.2 m | 88 | **28 m** | 16 | 50 m | 155 m | – | – |
| | **AI + kalkan** | tamamlandı | **0** | 4590 s | 1.2 m | 88 | 28 m | 16 | 50 m | 155 m | 0 | 5 (15) |

Okuma:
- Üç senaryoda da hiçbir politika resmî yardımcıya göre karaya oturmadı. Kalkan hiç müdahale etmedi.
- **acik_02'de AI en iyi** sonucu verdi: en küçük gerçek ayrım 165 m. Temel çizgi 2 m'ye indi (temas vekili).
- **acik_03'te (275 m tanker) AI zayıf**: en küçük gerçek ayrım 28 m, 16 adımda temas vekili. Kayıtlı izde bu değerler
  108 m ve 3 adım. Trafik uyarısı 5 olay olarak kaydedildi ama danışma modunda eylem değişmedi.
- AI geçişleri kayıttan %5–17 kısa sürdü. Hız seçimi, kayıttaki kaptana göre biraz daha yüksek.
- "Min CPA (karar anı)" doğrusal CPA'dır. Dar boğazda paralel ya da karşı şeritteki hedefler için neredeyse
  her zaman ~0'dır. Bu nedenle çatışma göstergesi olarak "min gerçek ayrım" daha anlamlıdır (değerlendirme amaçlıdır,
  karar için kullanılmaz).
- acik_03 kayıtlı izi düzeltmeden önce 150 s'de "tamamlandı" görünüyordu ve 1 karaya oturma gösteriyordu
  (140 s'lik boşlukta izin sonuna atlama hatası). Hata düzeltildi ve testi eklendi.

## 6. Bilinen sorunlar ve dürüst değerlendirme
- Model rota ve hızı gerçek kaptanlara yakın taklit ediyor (açık döngü), kapalı döngüde karaya oturmuyor.
  Ancak çatışma kaçınma davranışı zayıf: trafik öznitelikleri düşük önemde.
- Zorlayıcı trafik kalkanı, reaktif olmayan hedeflere karşı ölçülebilir iyileşme sağlamadı. Gerçek bir çözüm için
  etkileşimli eğitim ya da hedef niyeti tahmini gerekir; bu yapılmadı.
- Temas vekili kaba bir ölçüdür (merkez mesafesi < L/2 + Lt/2). Gerçek kayıtlarda da sık görülür.
