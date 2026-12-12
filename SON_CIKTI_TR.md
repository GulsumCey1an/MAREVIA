# MAREVIA — Son Çıktı Raporu (EGETHON 2026, 2026-12-12 akşamı)

Bu rapordaki tüm sayılar gerçek çalıştırma çıktılarından alınmıştır. Açık senaryo puanları **yerel tahmindir**; resmî
`kontrol.py` ve jüri puanı yerine geçmez. Final senaryo sonuçları yarın yalnızca resmî çıktılardan eklenecektir.

## 1. Düzeltilen sorunlar ve kök nedenleri

| Belirti | Kök neden | Düzeltme |
|---|---|---|
| Errno 10048 (port 8000 dolu) | Eski/ikinci sunucular aynı portu tutuyordu; Vite vekili 8000'e sabitti | `scripts/marevia_launcher.py`: yalnız doğrulanmış MAREVIA süreçlerini (komut satırı + çalışma klasörü) yönetir; sağlıklı örneği yeniden kullanır, değilse 8001–8099'dan boş port seçer; kilit dosyası çift başlatmayı engeller |
| Eski arayüz görünüyor | Tarayıcı `index.html`'i önbellekte tutuyordu; derleme kaynaklardan eski kalabiliyordu | Kaynak parmak izi (sha256) → gerekirse yeniden derleme; `build.json` + `__MAREVIA_BUILD__`; `/assets/` dışı `no-store`; uyumsuzlukta ekranda uyarı şeridi |
| "Tamamlandı" ama harita boş / Başlat "Çalışıyor"da takılı | Sonuç sorgulama döngüsü panelin içindeydi; sekme değişince kayboluyordu; iş iptali ve zaman aşımı yoktu | `officialSession.ts` durum makinesi (idle, loading, calculating, ready, playing, paused, completed, cancelled, error); istek kimliğiyle eski yanıtlar reddedilir; iş iptali (`POST /api/jobs/{id}/cancel`); 10 dk zaman aşımı; biten sonuç otomatik yüklenip oynar |
| Senaryo değişince eski tanker/iz kalıyor | Seçili senaryo ile etkin çalıştırma ayrılmamıştı | Seçim değişince etkin çalıştırma sıfırlanır, hesaplama iptal edilir; E2E'de 45 s bekleyip eski sonucun gelmediği doğrulanır |
| 2D/3D/karar paneli farklı adım gösteriyor | Görünümler farklı kare kaynaklarından besleniyordu | Resmî modda tek `viewFrame`; E2E: 3D PRUVA = uygulanan rota (aynı adım) |
| Resmî modda OSM kıyısı ve atıf | Altlık her modda yükleniyordu | Resmî modda yalnız resmî ENC; 3D kara/köprü `LNDARE`/`BRIDGE`'den (`/api/officialpkg/local`); OSM atfı gizlenir |
| AI açık senaryolarda resmî trafiğe 28 m / 38 m yaklaştı | Kalkan trafiği yalnız "danışma" olarak değerlendiriyordu; 50 m kuralı kısıt değildi | Kalkana resmî çarpışma kısıtı: 50 m + 30 m mühendislik payı (VARSAYIM), 4 adım ufuk; ham ve uygulanan karar ayrı loglanır |
| Temel çizgi tanımı yanlıştı | Eksen başlangıç hızıyla izleniyordu | Resmî tanım: 9.1 kn, rota = eksen yönü − atan(e / 300 m), fizik limitleri, trafik farkındalığı yok |

## 2. Seçilen model ve gerekçe

- **Model:** `policy_et_delta`: ExtraTrees, hedef = bir önceki karara göre rota/hız değişimi.
  - SHA-256: `d430272aeda593986f410d5a067dc69a2c9b6d481cfda24507a113eca9fe57ae`; tohum 20260.
  - Çıkarım tek iş parçacığında çalışır, deterministiktir.
- **Veri:** `d2`, 169.783 karar satırı.
  - Geçiş sayıları: eğitim 180, doğrulama 59, test 56.
  - Ayrım: son 8 gün test, önceki 8 gün doğrulama; gemiler kümeler arasında ayrıktır.
  - Açık senaryo geçişleri ve çakışan zaman pencereleri eğitimden çıkarıldı.
- **Aday modeller:** HGB, ExtraTrees ve MLP; her biri eksen ve delta hedefiyle (6 aday).
  - Açık döngü rota MAE: 1,53–1,69° (kalıcılık 2,52°).
- **Seçim yöntemi:** 59 doğrulama geçişinde kapalı döngü değerlendirmesi, sözlük sırasıyla:
  1. Karaya oturma.
  2. Kapsam dışı.
  3. Tamamlama.
  4. Temaslı geçiş.
  5. |e|.
  6. Gecikme.
- **ET-delta'nın sonucu:** 0 karaya oturma; temaslı geçiş 33/59 (adaylar 36–39); |e| 53 m.
- **HGB:** Açık döngüde biraz daha iyiydi, ama kapalı döngüde daha çok temas üretti.
- **Model–kalkan ayrımı:** Kararı model verir. Kalkan yalnız resmî kısıtları korur: çarpışma < 50 m, kara/DRVAL2 ≤ 10, kapsam ve fizik limitleri.

## 3. Üç açık senaryonun gerçek sonuçları

Kaynak: `python tools/kriterler.py` (backend/) ve `tools/teslim.py`. Politika: AI + kalkan.

| Senaryo | Durum | Adım | Çarpışma adımı | Karaya otur. | Fizik ihlali | min resmî ayrım | Rota/Zaman/Hız hatası | K1 / K2 / K3 (yerel tahmin) |
|---|---|---|---|---|---|---|---|---|
| acik_01 | tamamlandı | 191 | 0 | 0 | 0 | 73 m | 130,8 m / 214 s / 0,38 kn | 0,34 / 0,00 / 1,11 |
| acik_02 | tamamlandı | 167 | 0 | 0 | 0 | 171 m | 41,0 m / 104 s / 0,85 kn | 1,36 / 3,13 / 0,81 |
| acik_03 | tamamlandı | 154 | 0 | 0 | 0 | 76 m | 60,8 m / 333 s / 1,89 kn | 0,00 / 0,00 / 0,00 |

Aynı koşullardaki diğer politikalar:

| Politika | acik_01 | acik_02 | acik_03 |
|---|---|---|---|
| AI kalkansız | çarpışma (1–3 geçersiz) | geçerli | çarpışma (1–3 geçersiz) |
| Resmî temel çizgi | geçerli; hatalar 140,2 m / 178 s / 0,49 kn | geçerli; 56,3 m / 277 s / 1,02 kn | **çarpışma** |

- **Zayıf nokta (dürüst):** acik_03'te model ≈11–12 kn gidiyor, gerçek gemi ≈9–10 kn.
  - Bu yüzden hız ve zaman taklidi bu senaryoda temel çizgiyi geçemedi.
  - acik_01'de zaman hatası da temel çizgiden kötü.
- Açık senaryolar üzerinde hiçbir ayar yapılmadı.
- Grafikler: arayüz › Yarışma Merkezi › Yarışma Kriterleri. Dosyalar: `data/derived/official_ml/kriterler/*.png`.

Görülmemiş **test** kümesi (56 geçiş, resmî kurallar; `cli test --tag final`):

| | AI + kalkan | AI kalkansız | Resmî temel çizgi |
|---|---|---|---|
| 1–3 için geçerli geçiş | **53/56** | 48/56 | 27/56 |
| Çarpışmalı geçiş (< 50 m) | **3** | 8 | 29 |
| Karaya oturma / fizik ihlali | 0 / 0 | 0 / 0 | 0 / 0 |
| Rota hatası | 90,4 m | **83,6 m** | 85,1 m |
| Zaman hatası | **220 s** | 222 s | 375 s |
| Hız hatası | 0,97 kn | **0,95 kn** | 1,33 kn |
| Kalkan müdahale oranı | %2,4 | — | — |

Kalkan, güvenliği belirgin biçimde artırıyor ama rota taklidinde küçük bir bedel ödetiyor. Ortalama rota hatası temel
çizgiden kötü. Bu açık bir zayıflıktır.

## 4. Önce / sonra karşılaştırması

| Ölçüt | Önce (commit 13c91bd, kalkan v3 "danışma") | Sonra (kalkan v4: resmî 50 m kısıtı) |
|---|---|---|
| Açık senaryolar, AI min resmî ayrım | 38 / 165 / 28 m → acik_01 ve acik_03 **çarpışma** | 73 / 171 / 76 m, **0 çarpışma** |
| Doğrulama (59), çarpışmalı geçiş | 15 (AI, kalkansız eşdeğeri) | 5 |
| Test (56), çarpışmalı geçiş | 8 | 3 |
| Temel çizgi tanımı | eksen + başlangıç hızı | resmî: 9.1 kn + atan(e/300 m) |
| Trafik konumu | kayıt yaşı ≤ 180 s, doğrusal | resmî: [T−180, T] son kayıt, geçersizse gemi dışlanır, `ilerlet` ile T'ye |
| CPA çıktısı | yok | `cpa_<id>.csv` (resmî teğet düzlem tanımı) |
| Teslim | geçici CSV | `MAREVIA.zip` (cikti/ kod/ video/ sunum/), bağımsız `calistir.py`, determinizm denetimi |
| Başlatma | elle (`start.ps1`) | `MAREVIA_BASLAT.bat` + masaüstü kısayolu |
| Arayüz E2E | 30 kontrol | 56 kontrol |

## 5. 20 kriter ve kanıtları

Durum puan değildir, kanıtın olgunluğudur. Arayüzdeki karşılığı: **🏁 Yarışma Merkezi › Yarışma Kriterleri**.

| # | Kriter | Durum | Kanıt | Yer |
|---|---|---|---|---|
| 1 | Rota taklidi | kısmi | Resmî formül; test 90,4 m (temel çizgi 85,1); açık senaryo K1 0,34 / 1,36 / 0,00 | Yarışma Merkezi; `official/rules.py` |
| 2 | Zaman taklidi | kısmi | Test 220 s (temel çizgi 375 s); K2 0,00 / 3,13 / 0,00 | Yarışma Merkezi, varış zamanı–s grafiği |
| 3 | Hız taklidi | kısmi | Test 0,97 kn (temel çizgi 1,33); K3 1,11 / 0,81 / 0,00 | Hız–s grafiği |
| 4 | Doğal gemi hareketi | kanıt | Resmî `ilerlet`, dosyadaki fizik limitleri; açık ve test geçişlerinde 0 ihlal | Sonuçlar tablosu › Fizik |
| 5 | CPA/TCPA doğruluğu | yarın | Resmî tanım uygulandı ve birim testli (kenar durumları); resmî doğruluk `kontrol.py` ile ölçülecek | `cikti/cpa_<id>.csv`, `tests/test_official.py` |
| 6 | Risk skorlama | kanıt | Emniyet domeni + CPA/TCPA tabanlı açıklanabilir risk; renk seviyeleri | Sağ panel CPA tablosu, risk olayları |
| 7 | Eğitim/test hazırlığı | kanıt | Gün ve gemi ayrık bölme, sızıntı koruması | `dataset.py`, `split_d2.csv`, Model Karşılaştırma |
| 8 | Matematiksel/istatistiksel analiz | kanıt | Veri kalitesi, geçiş istatistikleri, özellik önemi, kapalı döngü dağılımları | Gelişmiş › Kalite/Veri, Model Karşılaştırma |
| 9 | ML ve hiperparametre | kanıt | 6 aday, açık + kapalı döngü | Yarışma Merkezi › Model Karşılaştırma |
| 10 | 3D köprü üstü | kanıt | Three.js simüle görünüm | Sağ üst panel |
| 11 | Köprü perspektifi | kanıt | Baş / iskele / sancak / kıç | 3D panel düğmeleri |
| 12 | 3D kıyı/köprü/yapı | kısmi | Resmî ENC LNDARE + BRIDGE; yükseklikler nominal (veride yok) | 3D, resmî mod |
| 13 | Konum, pruva, boyut | kanıt | Senaryo boy/en ölçüleri; E2E'de pruva = uygulanan rota | 3D + 2D |
| 14 | Dinamik CPA/TCPA, alarm | kanıt | Adım adım CPA tablosu, risk renkleri | Sağ alt |
| 15 | Dinamik 2D trafik haritası | kanıt | Resmî ENC üzerinde trafik, iz, eksen | Orta panel |
| 16 | Simülasyon videosu | yarın | İş akışı test edildi: acik_01, 99 s, 25 FPS, H.264, 1920×1080, 60× görünür; resmî video senaryosu yarın | `backend/tools/video_kayit.py`, `teslim_icerik/video/` |
| 17 | CPA/TCPA zaman serisi | kanıt | Oynatıcıyla eşzamanlı grafik + tıklanabilir risk olayları (E2E testli) | Sağ panel |
| 18 | Yarışma günü planı | kısmi | Plan aşağıda (§8); gerçekleşen yarın işlenecek | Bu belge, sunum slayt 8 |
| 19 | Çoklu model karşılaştırma | kanıt | 6 model aynı koşullarda; AI / kalkansız / temel çizgi kapalı döngü | Model Karşılaştırma |
| 20 | Genel veri setinde anomali | kanıt | Geçersiz kayıt, anormal hız, konum sıçraması, veri boşluğu, olağandışı manevra (kural tabanlı; kaza değildir) | Anomali sekmesi |

Farklılaştırıcılar ve arayüzdeki yerleri:

| Farklılaştırıcı | Yer |
|---|---|
| Açıklanabilir Kaptan | Karar paneli |
| Risk Zaman Çizelgesi | CPA/TCPA grafiği + olay listesi |
| Kalkan Denetimi | Model önerisi → fizik limiti → uygulanan; müdahale gerekçesi |
| Karşı-olgusal Karşılaştırma | Aynı başlangıç, aynı tepkisiz trafik; sonuçlar tablosu |
| AIS Anomali Merkezi | Anomali sekmesi |
| Tekrarlanabilirlik Paneli | Yarışma Merkezi › Tekrarlanabilirlik |

## 6. Geçen ve kalan testler (gerçek çıktı)

| Test | Sonuç |
|---|---|
| `scripts\test.ps1` | **128 passed**, tsc OK, derleme OK, `ALL CHECKS PASSED` |
| `tools/e2e_ui.py` (gerçek Chrome, dış istek engelli) | **56/56** |
| Başlatıcı | Yeniden kullanım; durdurma; port 8000 başka uygulamadaydı → 8001'e geçti; yeniden başlatma; iki eşzamanlı başlatıcıdan biri reddedildi; bat çıkış kodu 0 |
| Çevrimdışı | E2E'de 0 dış istek; `test_trained_ai_runs_offline_with_network_blocked` |
| Teslim hattı | 3 senaryo (≈20–27 s/senaryo, sınır 600 s); 2. çalıştırma aynı satır sayısı, koordinat farkı 0,0°; ZIP bütünlüğü OK; kökte cikti/ kod/ video/ sunum/ |
| Video | 99 s ≤ 180, 25 FPS ≥ 24, H.264, 0 dış istek |
| Sunum | 8 slayt; `validate.py` geçti; PowerPoint ile görüntülenip kontrol edildi |

E2E kapsamı:
- Durum makinesi.
- Tüm oynatıcı düğmeleri: Başlat, Duraklat, Devam, ◀ / ▶|, kaydırıcı, Durdur, Sıfırla, hız.
- Hesaplama sırasında senaryo değiştirme (eski yanıt reddi).
- Sekme değişimi ve sayfa yenileme.
- 2D/3D eşzamanlılığı.
- CPA zaman serisi tıklaması ve risk olayı.
- Yarışma Merkezi (20 satır, sahte 100/100 yok, SHA-256).
- 1366×768 yerleşimi.
- Replay/anomali ekranları.

| Test | Sonuç |
|---|---|
| Resmî kural testleri | Pencere sınırları, yinelenen kayıt, geçersiz seçilmiş kayıt, CPA kenar durumları (v = 0, negatif TCPA), step 0 = `baslangic`, ilk çıkış adımında bitiş, göreli zaman (`t0_ts = 0`), temel çizgi tanımı, puan formülü: geçti |
| **Başarısız / eksik** | Resmî `kontrol.py` yok (yarın); final senaryolar yok (yarın); test kümesinde AI + kalkan 3 geçişte hâlâ < 50 m (tepkisiz trafik, kaçınılmaz durumlar dahil). |

## 7. Tek tıkla başlatma

1. Masaüstündeki **MAREVIA** kısayoluna çift tıklayın (ya da proje klasöründe `MAREVIA_BASLAT.bat`).
2. Başlatıcı şunları yapar:
   - Arayüz değiştiyse yeniden derler.
   - Sağlıklı bir MAREVIA zaten çalışıyorsa onu kullanır; port doluysa boş port seçer.
   - Tarayıcıyı ancak sağlık kontrolü geçince açar.
3. Durdurmak için `MAREVIA_DURDUR.bat`; sorun olursa `MAREVIA_YENIDEN_BASLAT.bat`; tüm testler için `MAREVIA_TEST.bat`.
4. Günlükler: `data/logs/baslatici.log`, `data/logs/sunucu_<port>.log`. Adres: `data/run/adres.txt`.

Yönetici hakkı ve internet gerekmez.

## 8. Yarın: final verisinin kurulumu ve gün planı

1. **09:00** Final paketini (örn. `paket_final.zip`) `data/official/<sürüm>/` altına çıkarın. Dosyalara dokunmayın.
   - Başlatıcı ve teslim aracı `data/official` altındaki **en yeni** paketi (`kod/bogaz.py` içeren) kullanır.
   - İstenirse `MAREVIA_OFFICIAL_PKG` ile sabitlenebilir.
2. **09:10** `cd backend` ve `..\.venv\Scripts\python -m marevia.official.cli info`:
   - Paket parmak izi alınır.
   - Bilinmeyen `format_surumu` uyarı verir.
   - Şema farklıysa `official/scenario.py` uyarlanır ve test eklenir.
3. **09:15** `MAREVIA_BASLAT.bat`. Final senaryolar listede görünür (ya da "Senaryo JSON yükle").
4. **09:30** `kontrol.py` ve `ornek/calistir.py` incelenir; temel çizgi örnek uygulamayla karşılaştırılır (`runner.py` baseline dalı).
5. **10:00** Final senaryolar arayüzde "Eğitilmiş AI + güvenlik kalkanı" ile çalıştırılır; sonuçlar kontrol edilir.
6. **11:30** Video: `cd backend` ve `..\.venv\Scripts\python tools\video_kayit.py --senaryo <video_senaryo_id>`.
   - Eski `teslim_icerik/video/marevia_acik_01.*` dosyalarını silin.
7. **14:00** Sunum: `sunum/MAREVIA_Sunum.pptx` slayt 8'deki [YARIN] alanları resmî çıktılardan doldurulur. Diğer sayılar dosyalardan üretilir.
   - Yeniden üretim: `node backend/tools/sunum_olustur.js`; geliştirme bağımlılığı `pptxgenjs`.
8. **16:30** Final teslim (§9).
9. **17:30** Teslim.

## 9. Final teslim

```
MAREVIA_FINAL_TESLIM.bat  <final_senaryo_klasoru>     (klasörü .bat üzerine sürükleyip bırakabilirsiniz)
```

Kurallar:
- Klasör verilmezse paketteki `finaller/`, yoksa `senaryolar/` kullanılır.
- Resmî `kontrol.py` paketin içinde bulunursa çalıştırılır ve `cikti/kontrol_raporu.txt` saklanır.
- Çağrı biçimi farklıysa: `python tools\teslim.py --kontrol-args "{kontrol} {senaryolar} {cikti}"`.
- `kontrol.py` yoksa rapor ÜRETİLMEZ; yalnız RESMÎ OLMAYAN `cikti/rapor/yerel_bicim_denetimi.txt` yazılır.

Teslim aracının yaptıkları:
1. `kod/` klasörünü bağımsız kurar: kaynak, model, değiştirilmemiş resmî dosyalar, `requirements.txt`, `PARMAK_IZI.json`, `BENIOKU.md`.
2. `python kod/calistir.py <senaryolar> cikti` çalıştırır.
3. İkinci bir çalıştırmayla determinizmi doğrular.
4. `video/` ve `sunum/` klasörlerini kopyalar.
5. `data/derived/teslim/MAREVIA.zip` dosyasını yazar ve bütünlüğünü test eder.

Çıktılar:
- `iz_<id>.csv` sütunları `t,ts,lat,lon,cog,sog`; koordinatlar 8 ondalık; satır 0 = `baslangic`.
- `cpa_<id>.csv` sütunları `ts,track_id,cpa_nm,tcpa_sn`.
- Ham AIS ve eğitim CSV'si (`kesilmis_gecisler.csv`) pakete girmez.

## 10. Jüri gösterimi (adım adım, ≈5 dk)

1. **Açılış:** Ekran jüri modunda açılır ve resmî ENC haritası görünür.
   - Söz: "Resmî paketin senaryosu, resmî ilerlet ve resmî harita denetimiyle çalışıyor; internet yok."
2. **Senaryo ve politika:** Soldan `acik_02` seçilir, politika "Eğitilmiş AI + güvenlik kalkanı" yapılır, **▶ Simülasyonu Başlat**'a basılır.
   - Hesaplama ilerlemesi görünür; biten sonuç kendiliğinden oynar.
3. **Oynatma:** Hız 30×/60× yapılır.
   - Karar paneli "Model önerisi → fizik limiti → uygulanan" zincirini ve Türkçe gerekçeyi gösterir.
   - 3D köprü üstü aynı adımdadır.
4. **Risk olayları:** CPA/TCPA zaman serisinde bir risk olayına tıklanır; oynatıcı o adıma gider.
   - Kalkan müdahalesi varsa gerekçesi okunur (ör. "collision").
5. **Karşılaştırma:** Sonuçlar tablosunda AI ile resmî temel çizgi aynı koşullarda karşılaştırılır.
   - acik_03'te temel çizgi çarpışır, AI çarpışmaz.
6. **🏁 Yarışma Merkezi:**
   - 20 kriterlik kanıt matrisi.
   - s/e grafikleri ve yerel tahmin (jüri puanı değil).
   - Model karşılaştırma (6 model).
   - Tekrarlanabilirlik (SHA-256, tohum).
7. **Dürüst zayıf nokta:** acik_03'te model gerçek gemiden hızlı; ortalama rota hatası temel çizgiden biraz kötü.
8. **Kapanış:** Anomali sekmesi (kural tabanlı; kaza değildir) ve teslim paketi.

## 11. Kalan kısıtlar ve yarına bağlı işler

Yarına bağlı (resmî dosyalar gelmeden yapılamaz):
- Final senaryolar.
- Resmî `kontrol.py` raporu.
- Resmî video senaryosu.
- `ornek/calistir.py` ile temel çizginin karşılaştırılması.
- Final sonuçlarının sunuma eklenmesi.

Model:
- Rota taklidi ortalamada temel çizgiden kötü (test 90,4 m'ye karşı 85,1 m).
- acik_03'te hız yüksek.
- Test kümesinde AI + kalkan 3 geçişte < 50 m'ye girdi. Trafik tepkisiz kayıt olduğundan bazı durumlarda uygun seçenek bulunamıyor ("güvenli seçenek yok", 60 adım).

Kalkan:
- 30 m pay ve 4 adımlık ufuk mühendislik **varsayımıdır**; resmî bir değer değildir.
- Uzun ufuklu trafik payı (79,6 m) yalnız uyarıdır.

3D:
- Kara ve köprü yükseklikleri nominaldir.
- Köprü açıklığı/hava yüksekliği verisi yok; iddia edilmez.

Değerlendirme:
- Açık senaryo puanları yereldir.
- `cikti/rapor/` alt klasörü `kontrol.py` tarafından istenmezse ZIP'ten çıkarılmalıdır (yarın kontrol edilecek).

Ayrıntılı liste: LIMITATIONS.md.

## 12. Son Git kontrol noktası

Yerel commit (push YOK; özel depoya gönderim kullanıcı onayı gerektirir). Commit kimliği: `git log -1` ile görülebilir.
`data/` klasörü, modeller, ZIP, video ve parquet dosyaları depoya alınmaz.
