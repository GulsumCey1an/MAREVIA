# MAREVIA — Son Çıktı Raporu (EGETHON 2026, final günü 12 Aralık, son sürüm)

Bu rapordaki her sayı bir dosyadan gelir; kaynağı yanında yazılıdır. Jüri puanı tahmin edilmez.


> **Son sürüm notu (öğleden sonra):**
> - **Teslim:** `data/derived/teslim/MAREVIA.zip`. Model `policy_et_delta` + kalkan v4. 14 CSV checkpoint 1 ile bayt bayt aynı; kontrol.py 7/7 "puanlanır"; CPA 7/7 %100.
> - **Gövde tanısı:** resmî kural nokta mesafesine bakar. Yöne göre dikdörtgen gövdelerle ölçtüğümüzde teslim çıktısında 3 finalde (final_01, final_10, final_11) toplam 7 adımda gövde çakışması var (anten ofseti yok; merkez varsayımı).
> - **Gövde kısıtlı kalkan (v5, v5.1):** denendi. Gövde temaslarını azalttı, ama test ayrımında resmî 50 m altını 3 → 7 / 9 adıma çıkardı; v5'te final_07 resmî kontrolde 18 m. **Reddedildi.**
> - **Ayrıntı ve tablolar:** `MAREVIA_JURI_KILAVUZU_TR.md` §6–§7 ve §16.
> - **Arayüz:**
>   - gerçek ölçekli gövde ve isteğe bağlı dikdörtgen güvenlik alanı;
>   - Türkçe eylem etiketi;
>   - 3 Boğaz köprüsünün adı ve VERCLR değeri;
>   - OSM yer adları (atıflı, yalnız görsel);
>   - 3D'de ana köprüler ölçülmüş VERCLR yüksekliğinde;
>   - eski (v4 öncesi) önbellek sonuçları arşivlendi, finaller önceden hesaplandı (`tools/onhesap.py`).
> - **Testler:** pytest 136 geçti, E2E 69/69.

## 1. Final sonuçları (teslim edilen model: `policy_et_delta` + güvenlik kalkanı v4)

Kaynak: orijinal `kontrol.py` raporu (`data/derived/teslim_cp1/MAREVIA/cikti/kontrol_raporu.txt`) ve `data/derived/final_sonuclari.md`.

| Final | Gemi (boy / su çekimi) | Adım | Çıkış | Fizik | Karaya | Min ayrım | <50 m | kontrol.py 1–3 | Örnek kaptan min ayrım |
|---|---|---|---|---|---|---|---|---|---|
| final_01 | 276 m / 15.4 m | 158 | var | 0 | 0 | 103 m | 0 | puanlanır | 71 m |
| final_03 | 250 m / 8.4 m | 169 | var | 0 | 0 | 99 m | 0 | puanlanır | 96 m |
| final_06 | 274 m / 16.4 m | 159 | var | 0 | 0 | 100 m | 0 | puanlanır | **31 m** (2 adım <50 m) |
| final_07 | 269 m / 17.0 m | 167 | var | 0 | 0 | 122 m | 0 | puanlanır | 102 m |
| final_10 | 251 m / 8.5 m | 171 | var | 0 | 0 | 87 m | 0 | puanlanır | **25 m** (3 adım) |
| final_11 | 254 m / 8.2 m | 168 | var | 0 | 0 | 85 m | 0 | puanlanır | **30 m** (2 adım) |
| final_12 | 270 m / 9.5 m | 167 | var | 0 | 0 | 117 m | 0 | puanlanır | **7 m** (1 adım) |

- Finallerde gerçek iz yok. Rota, zaman ve hız benzerliği (1–3. maddeler) jüri tarafından hesaplanır, biz hesaplayamayız.
- Determinizm: iki bağımsız çalıştırma 7 finalde birebir aynı (lat/lon farkı 0).

## 2. Kontrol aracı bulguları

- `kontrol.py` yalnızca biçimi, fiziği, karaya oturmayı ve en yakın geçişi raporlar. "7/7 biçim hatası yok" çıktısı tek başına güvenlik kanıtı değildir.
  - Örnek kaptan (`ornek/calistir.py`) da 7/7 biçim geçer, ama 4 finalde 50 m altına iner.
  - Bu yüzden rapordaki her senaryo bloğunu ayrıştırıyoruz (`tools/final_ozet.py`).
- `kontrol.py` CPA değerlerinin doğruluğunu kontrol etmez ("değerlerin doğruluğu burada kontrol edilmez"). Örnek kaptanın CPA tablosu tasarım gereği boştur.
- Bizim temel çizgi uygulamamız örnek kaptanla adım adım aynıdır: en büyük konum farkı 0.7 mm (`data/derived/baseline_vs_ornek.json`).

## 3. CPA kapsama ve doğruluk (kurallar §8.4, bağımsız doğrulayıcı)

`backend/tools/cpa_dogrula.py` kuralları ayrı bir uygulamayla yeniden hesaplar. Kurallardaki acik_01 örneğini birebir verir. Sonuç dosyası: `data/derived/teslim_cp1/cpa_dogrulama.json`.

- 7 finalde kapsama 1.0, doğruluk 1.0, fazla satır 0.
- En büyük |ΔCPA| ≈ 1e-6 nm (tolerans 0.02 nm); en büyük |ΔTCPA| 0.13 sn (tolerans max(10 sn, %5)).
- final_03: 169 adımın 168'inde CPA satırı var. Kalan adımda 2 nm içinde gemi yok; referans hesap da aynı sonucu veriyor.
- Bu bir YEREL tahmindir (kriter 5 = 5 × kapsama × doğruluk); resmî puan değildir.

## 4. Veri analizi (Arayüz › Yarışma Merkezi › Veri Analizi; `backend/tools/veri_analizi.py`)

- **Boru hattı:**
  - 14 999 522 ham AIS kaydı (53 gün) → 2 036 tanker iz-günü (ship_type 80–89).
  - → 461 kuzey yönlü geçiş → 377 kalite filtresinden geçen geçiş.
  - → 295 sızıntısız eğitim/doğrulama/test geçişi (180 / 59 / 56) → 169 783 karar örneği.
- **Alan rolleri:**
  - track_id = kimlik (modele girmez); ship_type = filtre.
  - SOG/COG = hedef ve özellik.
  - heading = kullanılmaz (COG ile aynı değil); ROT = yalnızca analiz (±127 geçersiz).
- **Boy sınıfına göre yanal sapma std** (ölçümümüz / organizatör): <120 m 155.7/155, 120–160 m 137.0/136, 160–200 m 104.8/103, 200–250 m 95.9/94, 250 m+ 92.8/92.
- 250 m+ tankerlerde ortalama e = −40.5 m (eksenin solu); <120 m'de +21.1 m.
- Hız medyanı 8.4–10.6 kn; en güçlü hızlanma s ≈ 17–18 km, yavaşlama s ≈ 19–20 km.
- Trafik yoğunluğu ↔ hız ilişkisi ρ = −0.08. Bu bir korelasyondur, nedensellik değildir.
- **Final trafiği:** 308 256 satır, 124 eksik SOG, 4 908 eksik COG; SOG ≥ 102.2 kn olan kayıt yok.

## 5. Anomaliler

- SOG ≥ 102.2 kn: 5 kayıt; en yüksek 102.2 kn (track 368).
- SOG 30–102 kn (fiziksel olarak imkânsız): 5 kayıt (örn. track 17263, 85.8 kn).
- ROT ±127 (geçersiz): 13 098 kayıt. Tekrar kayıt: 8 548. Aynı ts'de çelişkili kayıt: 7 578. Konum sıçraması: 2 191.
- "108 kn": veride 108 kn bulunmadı. Kurala göre geçersiz hız bir KAYIT özelliğidir: o kaydın hızı yok sayılır, gemi ve izi silinmez.
- CPA referansına eğitim temizliği uygulanmaz; yalnızca §8.4 kuralları uygulanır.

## 6. Model ve altyapı

- **Model:** ExtraTrees (delta hedefi). Kapalı döngü doğrulamada en az temas ve en az sapma bu modelde. Açık döngüde iyi olan HGB ve MLP kapalı döngüde daha çok temas üretti.
- **Önem:** Permütasyon önemi (nedensellik değil). En önemli girdiler: eğrilik 250 m (0.25), eğrilik 500 m (0.24), önceki rota değişimi (0.14), pruva önü açıklık (0.11).
- **Hız sapması denemesi** (gereksinim 3): yeniden eğitim yapmadan hibrit bir model kuruldu: rota delta modelinden, hız mutlak hız modelinden.

  | Kalkan açık | Ayrım | Çarpışma adım/geçiş | Min ayrım p05 | Zaman hatası | Hız hatası | Rota hatası |
  |---|---|---|---|---|---|---|
  | et_delta | doğrulama (59) | 7 / 5 | 44.8 m | 215 sn | 0.85 kn | 96.9 m |
  | et_hybrid | doğrulama (59) | 7 / 5 | 40.2 m | 151 sn | 0.63 kn | 100.5 m |
  | et_delta | test (56) | 3 / 3 | 54.3 m | 220 sn | 0.97 kn | 90.4 m |
  | et_hybrid | test (56) | 16 / 4 | 40.9 m | 137 sn | 0.70 kn | 94.3 m |

  Önceden konan kural "güvenlikte en az eşit" idi; test ayrımında hibrit bu kuralı sağlamadı, bu yüzden teslimde et_delta kaldı.
  - Kayıtlar: `data/derived/val_hiz_v1_kalkan.log`, `data/derived/test_hiz_v1_kalkan.log`.
  - Hibrit model dosyası saklanıyor (`policy_et_hybrid`) ama seçili değil.
- **Hesaplama** (`data/derived/performans.json`, final_01):
  - Karar başına 15.9 ms (p95 28.9 ms); kalkanlı adım 312 ms.
  - Final başına 49 sn (sınır 600 sn); tepe bellek 464 MB; model dosyası 49.7 MB.
  - Donanım: i7-13620H CPU. GPU/NPU kullanılmıyor.

## 7. Harita ve statik güvenlik

- **ENC katmanları:** kara (LNDARE), derinlik bantları 0–10 / 10–20 / 20–50 / 50–100 / 100–200 m, köprüler (VERCLR 58, 64, 66 m; Haliç 6 m), TSS şeridi ve ORIENT okları, eksen. 2D ve 3D görünümde gösteriliyor.
- **İskele ve köprü ayağı:** haritada iskele/köprü ayağı geometrisi (PYLONS/PILPNT) yok, bu yüzden çizilmedi.
- **Statik danışman:** kara, sığlık ve engel mesafesi; 3 km ileri ışın; derinlik bandı ile su çekimi uyumu; köprü geçişi.
  - Resmî CPA'dan ayrıdır ve resmî puan değildir.
  - Finallerde en küçük kara mesafesi 70 m, 0–10 m sığlığa en küçük mesafe 42 m (final_01).
- **Yapılmayan iddialar:** omurga altı açıklık (UKC) hesaplanmaz, çünkü derinlik bantları geniş. Köprü hava açıklığı uygunluğu bilinmiyor, çünkü tanker hava çekimi verilmemiş.

## 8. Testler (gerçek çıktı)

| Test | Sonuç |
|---|---|
| pytest (`backend/`) | **136 passed** (test_final 8 test dahil) |
| tsc + vite build | geçti |
| UI E2E (`tools/e2e_ui.py`, gerçek Chrome) | **69/69 passed** |
| Sunum `validate.py` | All validations PASSED (8 slayt) |

E2E sırasında düzeltilen iki hata:
- Yeni final paketleri veri kümesi listesinin başına geçince "Gerçek AIS" paneli AIS günü olmayan kümeyi seçiyordu. Artık içe aktarılmış günü en çok olan küme seçiliyor.
- Senaryo listesi hesaplama sırasında bilerek kilitli. Test bu akışa göre güncellendi: kilit doğrulanıyor, "✕ İptal" ile iptal ediliyor, ardından bayat sonuç kontrolü yapılıyor.

## 9. Kalan konular

- **Video:** jürinin video senaryosu henüz duyurulmadı. Tahmin edilmedi; duyurulunca çekilecek:
  `cd backend` → `..\.venv\Scripts\python tools\video_kayit.py --senaryo <id>`.
  Eski `teslim_icerik/video/marevia_acik_01.*` dosyaları silinecek.
- **Final ZIP:** videodan sonra `python tools\teslim.py --cikis ..\data\derived\teslim`. Checkpoint 1 hazır ve geçerli (`data/derived/teslim_cp1/MAREVIA_checkpoint1_et_delta.zip`); içinde eski açık senaryo videosu var.
- **Hız sapması:** büyük tankerlerde AI gerçekten hızlı (test: +0.83 kn). Hibrit düzeltme güvenlik kaybı nedeniyle alınmadı.
- **Kalkan:** rota taklidinde küçük bir bedel ödetiyor.
- **Push:** yerel commit'ler kullanıcı onayı olmadan push edilmez.

## 10. Dosya konumları

- Final çıktılar: `data/derived/teslim_cp1/MAREVIA/cikti/` (7 iz_, 7 cpa_, kontrol_raporu.txt).
- Bağımsız çalıştırıcı: `.../MAREVIA/kod/calistir.py` (`python kod/calistir.py finaller/<id>.json cikti`).
- Özet tablolar: `data/derived/final_sonuclari.{json,md}`, `data/derived/teslim_cp1/cpa_dogrulama.json`.
- Veri analizi: `data/derived/official_ml/veri_analizi/` (JSON + PNG).
- Performans: `data/derived/performans.json`.
- Sunum: `sunum/MAREVIA_Sunum.pptx` (8 slayt; `node backend/tools/sunum_olustur.js`).
- Jüri soru-cevap: `JURI_SORULARI_FINAL_TR.md`.
- Paket: `data/official/v2_final/` (v1 paketi + final paketi; orijinaller değiştirilmedi).

## 11. Demo sırası (≈7 dk)

1. `MAREVIA_BASLAT.bat` → jüri modu, resmî ENC haritası.
2. **Yarışma Merkezi › Final Sonuçları:** 7 final; örnek kaptan karşılaştırması ve kontrol.py bulgusu.
3. **Resmî Senaryolar:** final_12 + "Eğitilmiş AI + güvenlik kalkanı" ile ▶ başlat; 2D harita ve 3D köprüüstü, CPA/TCPA zaman serisi, statik danışman.
4. **Veri Analizi** ve **Anomaliler** sekmeleri (108 kn sorusu).
5. **Jüri İçgörüleri** (6 soru), ardından **Model** (ExtraTrees ve önem) ve **Tekrarlanabilirlik** (SHA-256).
6. Dürüst zayıf noktalar: hız sapması ve hibrit denemesi.

## 12. Tek tıkla başlatma

- `MAREVIA_BASLAT.bat`, `MAREVIA_DURDUR.bat`, `MAREVIA_YENIDEN_BASLAT.bat`, `MAREVIA_TEST.bat`.
- Günlükler: `data/logs/`. Adres: `data/run/adres.txt`.
- İnternet ve yönetici hakkı gerekmez.
