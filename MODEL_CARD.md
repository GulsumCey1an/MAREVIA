# Model kartı — MAREVIA resmî senaryo kaptanı (`policy_et_delta`)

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

| Alan | Değer |
|---|---|
| Görev | Boğaz geçişinde 30 s'lik her karar adımı için **rota (COG) ve hız (SOG)** önerisi |
| Yöntem | Denetimli taklit öğrenme (behaviour cloning), resmî AIS geçişlerinden |
| Algoritma | ExtraTrees regresörü (scikit-learn 1.6.1), hedef "delta" = Δrota (sarılmış, ±180°) + Δhız |
| Seçim | 6 aday (HGB / ExtraTrees / MLP × axis / delta) arasından **kapalı döngü validasyonla** seçildi |
| Tohum | 20260 (deterministik) |
| Artefakt | `data/derived/official_ml/models/policy_et_delta.joblib` · SHA-256 `d430272aeda59398…57ae` (yükleme sırasında doğrulanır) |
| Çalışma anı | Yerel CPU, çevrimdışı. Ortalama karar süresi kapalı döngüde 54 ms/adım (kalkansız) |
| Kod | `backend/marevia/official/{features,dataset,model,safety,runner}.py` |

## Veri
- Kaynak: resmî AIS v1.0 (günlük JSON), `paket_v1_kalan` katalogu (461 geçiş, 377 eğitime uygun).
- Etiket: t → t+30 s arasındaki jeodezik rota ve ortalama hız. Konumlar ≤ 90 s boşluklu kayıtlardan
  enterpolasyonla bulunur. 30 kn üstü sıçramalar atılır. Faz kaydırma 0/10/20 s uygulanır.
- Ayrım (zaman + gemi ayrık): son 8 gün test, önceki 8 gün validasyon, kalanı eğitim.
  Bir gemi yalnızca tek bir kümede bulunur.
  - **Dışlananlar (166):** 84 kesilmiş verisi olmayan geçiş, 69 gemi sızıntısı, 3 `veri_hatasi`,
    7 açık senaryolarla zaman çakışması ve 3 açık senaryo geçişinin kendisi.
- Boyut (d2): eğitim 104.960 satır / 180 geçiş · validasyon 33.718 / 59 · test 31.105 / 56.

## Öznitelikler (40) — yalnız nedensel
- Kendi gemi:
  - Eksen koordinatları `s_km`, `e_m` (resmî `Eksen.s_e`) ve eksene göre rota.
  - Önceki eylem ile Δrota/Δhız; boyutlar ve draft; giriş hızı ve geçmiş hız ortalaması.
  - Eksen eğriliği (250–2000 m ileri) ve yasak alana uzaklık.
  - 7 ışın (−60…+60°) ve eksene dik ışınlar. Yasak alan rasterı = kara ∪ DRVAL2 ≤ 10 m ∪ kapsam dışı.
- Trafik (15): t anına kadar gözlenen son kayıtlar (≤ 180 s yaş). Sayılar, en yakın hedefler, CPA/TCPA ve göreli yön.
  **`gercek_iz` ve gelecek trafik asla girdi değildir** (`test_future_data_leakage_regression`).

## Sonuçlar (validasyon, 59 geçiş)
Açık döngü (MAE):

| Model | Rota MAE | Hız MAE |
|---|---|---|
| Kalıcılık (önceki eylemi tekrarla) | 2.52° | 0.463 kn |
| **policy_et_delta** | **1.55°** (p90 3.60°) | **0.338 kn** (p90 0.68 kn) |

Kapalı döngü (kalkansız model, resmî `ilerlet`, resmî `HaritaKontrol`):

| Metrik | policy_et_delta | Temel çizgi (eksen izleme) | Kayıtlı iz |
|---|---|---|---|
| Tamamlanan geçiş | 59/59 | 59/59 | 59/59 |
| Karaya oturma adımı (resmî yardımcı) | 0 | 0 | 3 (AIS ham izi) |
| Temas vekili olan geçiş (resmî değil) | 33 | 44 | 27 |
| Ortalama \|e\| (eksenden sapma) | 53 m | 37 m | 98 m |
| Medyan süre oranı (kayda göre) | 0.93 | 1.05 | 1.00 |

Diğer adayların sonuçları için: `data/derived/official_ml/eval/val_closed_loop_agg.csv` ve DENEY_SONUCLARI.md.
Test kümesi ve açık senaryo sonuçları da DENEY_SONUCLARI.md'dedir.

## Önem (permütasyon, validasyon)
- Rota: `curv_250`, `curv_500`, `dcog_prev`, `ray_0`, `ray_15`, `ray_30` …
- Hız: `dsog_prev`, `sog_prev`, `sog_entry`, `sog_hist` …
- **Trafik öznitelikleri kararlara zayıf etki eder.** Rota önemi listesinin ilk 12'sinde trafik özniteliği yoktur.
  Hız listesinde `cpa_cos` 8., `n_2nm` 10. sıradadır. Model, AIS'teki kaptanların tipik davranışını
  (eksen geometrisi + hız sürekliliği) öğrenmiştir. Çatışma kaçınma davranışı zayıftır. Bu nedenle deterministik
  güvenlik kalkanı vardır (`safety.Shield`).

## Güvenlik kalkanı (modelin parçası değil, ayrı katman)
- Model önerisi önce fiziksel limitlerle kırpılır (`clip_action`).
- Sonra öneri ve ± rota/hız alternatifleri **aynı modelle** 300 s ileri yuvarlanır.
- **Zorlayıcı kısıt:** ufukta resmî karaya oturma (HaritaKontrol) ya da kapsam dışı. Öneri bunu üretirse en yakın uygun
  seçenek uygulanır ve `override` + `reason` kaydedilir.
- **Trafik (danışma modu):** öngörülen ayrım ölçülmüş kritik mesafenin altına düşerse `traffic_warning` kaydedilir
  ve arayüzde uyarı gösterilir, eylem değiştirilmez.
  - Kritik mesafe 79.6 m: eğitim kümesinde gerçek gemilerin karar adımlarının %2'sinde en yakın hedef daha yakındı
    (`calibrate_d_crit`, kaynak `measured_ais`).
  - Hedefler şeritte eksen boyunca, diğer durumlarda düz çizgide tahmin edilir. Reaktif değildir (varsayım).
- **Neden danışma?** 59 validasyon geçişinde ölçüldü:

| Kalkan sürümü | Müdahale oranı | Temas vekili olan geçiş | Ortalama \|e\| | p90 maks \|e\| | "uygun seçenek yok" adımı |
|---|---|---|---|---|---|
| Kalkansız (ai_raw) | – | 33 | 53 m | 262 m | – |
| v2: trafik zorlayıcı (d_crit 79.6 m, şerit tahmini) | %4.4 | 37 | 70 m | 439 m | 115 |
| **v3: trafik danışma (seçilen)** | %0.0 | 33 | 53 m | 262 m | 0 |

  Zorlayıcı trafik kısıtı, reaktif olmayan hedeflere karşı ayrımı iyileştirmedi ve sapmayı artırdı. Bu nedenle seçilmedi.
  İlk sürüm (v1: varsayımsal kritik mesafe ≈ boy + hedef boyunun yarısı, düz çizgi tahmini) açık senaryolarda %7–34
  müdahale üretti ve sapmayı artırdı. Ayrıntı DENEY_SONUCLARI.md'dedir.

## Sınırlamalar
- Resmî puanlama belgesi yok. Model resmî puana göre optimize **edilmedi**.
- Taklit öğrenme AIS'teki insan davranışını kopyalar, AIS hataları dahil. COLREG uyumu garanti değildir.
- Temas vekili (d < L/2 + Lt/2) kaba bir ölçüdür. Kayıtlı izde de sık görülür (AIS konum hatası ve anten konumu).
- Rüzgâr, akıntı ve derinlik etkisi modelde yoktur. Dinamik model resmî `ilerlet`'tir (kinematik).
- Final senaryo şeması farklıysa `parse_scenario` hata/uyarı verir. Uyarlayıcı eklenmesi gerekir.
