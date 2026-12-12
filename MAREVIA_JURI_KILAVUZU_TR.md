# MAREVIA — Jüri Kılavuzu (EGETHON 2026)

Bu kılavuz, MAREVIA'yı sunan ekip üyesinin çözümü baştan sona tek başına anlatıp savunabilmesi için yazıldı. Her sayı bir dosyadan gelir; dosyanın yolu yanında yazılıdır. Jüri puanı tahmin edilmez.

---

## 1. Tek cümlede MAREVIA

İstanbul Boğazı'nı geçen gerçek tankerlerin AIS kayıtlarından öğrenen bir yapay kaptan (ExtraTrees). Her 30 saniyede rota ve hız önerir. Bir güvenlik kalkanı bu öneriyi yalnızca karaya oturma ya da çarpışma öngörüldüğünde, gerekçesini kaydederek değiştirir. Çalışma sırasında internet ya da dil modeli kullanılmaz.

## 2. Başlatma (adım adım)

1. Proje klasöründe **`MAREVIA_BASLAT.bat`** dosyasına çift tıklayın (ya da masaüstündeki MAREVIA kısayoluna).
2. Başlatıcı şunları yapar:
   - arayüz değiştiyse yeniden derler;
   - MAREVIA zaten çalışıyorsa onu kullanır;
   - port doluysa boş bir port seçer;
   - tarayıcıyı ancak sağlık kontrolü geçtikten sonra açar.

   Adres `data/run/adres.txt` dosyasına yazılır (genellikle `http://127.0.0.1:8000`).
3. Durdurmak için **`MAREVIA_DURDUR.bat`**. Bir sorun olursa **`MAREVIA_YENIDEN_BASLAT.bat`** (yalnız doğrulanmış MAREVIA süreçlerini kapatır, başka uygulamalara dokunmaz).
4. Yönetici hakkı ve internet gerekmez. Günlükler: `data/logs/baslatici.log`, `data/logs/sunucu_<port>.log`.
5. Sağ üstteki sürüm etiketi çalışan arayüzü gösterir. Eski bir arayüz yüklüyse kırmızı "eski arayüz" uyarısı çıkar; o durumda `MAREVIA_YENIDEN_BASLAT.bat` çalıştırın.

## 3. Ekran turu (Jüri modu)

**Sol panel › Resmî Senaryolar**
- 7 final (`final_01 … final_12`) ve 3 açık senaryo (`acik_01–03`) listelenir. Her satırda gemi boyu × genişlik, su çekimi (T) ve "gerçek iz var/YOK" bilgisi vardır.
  - **gerçek iz var:** açık senaryolarda gerçek geminin izi dosyada bulunur; rota, zaman ve hız benzerliği yerelde hesaplanabilir.
  - **gerçek iz YOK:** finallerde gerçek iz gizlidir; benzerlik puanını (1–3. maddeler) yalnız jüri hesaplar. Biz bu puanı tahmin etmeyiz.
- Politika seçimi:
  - **Eğitilmiş AI + güvenlik kalkanı** (teslim edilen);
  - Yardımsız temel çizgi (resmî tanım);
  - Kayıtlı iz;
  - Eğitilmiş AI (kalkansız, karşılaştırma için).
- **▶ Simülasyonu Başlat:** tek tık yeter.
  1. Önce hesaplama yapılır. "HESAPLANIYOR" kutusunda ilerleme ve **✕ İptal** düğmesi görünür; hesaplama sürerken senaryo listesi kilitlidir.
  2. Hesaplama bitince sonuç kendiliğinden oynar. Aynı senaryo daha önce hesaplandıysa önbellekten anında açılır.
- **Sonuçlar (bu senaryo):** bu senaryonun önceki çalıştırmaları. Satıra tıklayınca oynatıcıda açılır.

**Orta › 2D harita (resmî ENC, 1:22.000)**
- Gösterilen katmanlar:
  - kara ve adalar (LNDARE, yeşil-gri);
  - derinlik bantları (DEPARE: 0–10 / 10–20 / 20–50 / 50–100 / 100–200 m; DRVAL1–DRVAL2);
  - **kırmızı = 0–10 m tehlikeli sığlık;**
  - trafik ayırım şeritleri (TSSLPT, mor) ve ORIENT okları;
  - referans eksen (beyaz kesikli);
  - köprüler (turuncu) ve kapsam sınırı.
- Köprü etiketleri:
  - **15 Temmuz Şehitler Köprüsü · VERCLR 58 m**
  - **Fatih Sultan Mehmet Köprüsü · VERCLR 64 m**
  - **Yavuz Sultan Selim Köprüsü · VERCLR 66 m**
  - Haliç'teki Galata Köprüsü · 6 m

  VERCLR = **düşey açıklık** (köprü altı ile su arasındaki yükseklik), köprünün toplam yüksekliği değildir. ENC'de ad alanı yoktur; adlar, VERCLR taşıyan köprü poligonunun konumuna göre (≤ 1.5 km) eşlendi ve haritada doğrulandı:
  - 58 m: Ortaköy–Beylerbeyi;
  - 64 m: Rumelihisarı–Kavacık;
  - 66 m: Garipçe–Poyrazköy.
- **Yer adları:** OpenStreetMap'ten (ODbL, çevrimdışı dosya) ilçe ve mahalle adları; yakınlaştıkça daha fazlası görünür. Yalnız yönlendirme amaçlıdır: model girdisine ve güvenlik hesabına girmez. OSM kıyı çizgisi resmî modda çizilmez.
- **Gemiler:**
  - Uzakta ikon olarak çizilir.
  - Yakınlaşınca (zoom ≥ 12–13) **gerçek boy × genişlikte, pruva yönüne döndürülmüş gövde** olarak çizilir. Hedeflerde AIS heading varsa o, yoksa COG kullanılır.
  - Kendi tanker turkuaz renktedir. Hedefin rengi risk seviyesini gösterir.
- **Kesikli dikdörtgen = mühendislik güvenlik alanı** (Katmanlar › "Dikdörtgen güvenlik alanı" ile açılıp kapanır).
  - Ölçüler, gövde merkezinden: ileri L/2 + max(L/2, 1 dk'lık yol); geri 0.75 L; yanlar B/2 + max(B, L/4).
  - Resmî 50 m çarpışma kuralı **değildir**; yasal bir mesafe iddiası yoktur.
  - AIS anten ofseti veride yok; referans nokta gövde merkezi kabul edilir.
- Diğer katmanlar: CPA hatları (riskli hedefler), 1 dk hız vektörleri, simüle edilen iz. Hepsi ☰ Katmanlar menüsünden kapatılabilir.

**Sağ › 3D köprüüstü**
- Kendi tankerin köprüsünden görünüm; pruva, iskele, sancak ve kıç kameraları. 2D harita ile aynı adımı gösterir.
- Kara, sığlıklar (kırmızı), engeller ve köprüler resmî ENC'den üretilir.
- Köprü kulesi ve yüksekliği gibi şekiller **açıklayıcı nominal geometridir**; gerçek kamera görüntüsü değildir.

**Karar paneli (oynatma sırasında)**
- **Eylem etiketi:** Rotayı koru, Sancağa dön, İskeleye dön, Hızlan, Yavaşla. Bir önceki adıma göre uygulanan değişiklikten türetilir (eşikler ±1° ve ±0.1 kn).
- Bir karar zinciri gösterilir: *Model önerisi → Fizik limitli → Uygulanan*.
  - Fizik limitleri: adım başına rota ≤ 14.9°, hız ≤ 0.8 kn, SOG 0.5–13.3 kn (senaryo dosyasından okunur).
- **Kalkan kutusu:** "MODEL ÖNERİSİ UYGULANDI" ya da "GÜVENLİK KALKANI MÜDAHALE ETTİ" ve müdahalenin gerekçesi:
  - **grounding** = yasak alana giriyordu;
  - **collision** = 50 m + 30 m tampon ya da gövde aralığı 25 m altı.
- **Statik danışman:** kara, sığlık ve engel mesafesi; 3 km ileri ışın; derinlik bandı ile su çekimi uyumu; köprü geçişi. Resmî puana girmez.
- Konum (s, e), gözlenen trafik, min CPA ve en yakın 3 hedefin tablosu (mesafe, CPA, TCPA, kaydın yaşı).

**Alt › CPA/TCPA zaman serisi ve risk olayları:** grafiğe tıklamak oynatıcıyı o adıma götürür (ve duraklatır).

**Oynatıcı düğmeleri:** ▶ Devam, ❚❚ Duraklat, ■ Durdur (başa alır), ↺ Sıfırla, ◀ / ▶| (bir adım), kaydırıcı, hız 1× / 5× / 10× / 30× / 60×. Hız çarpanı ekranda yazar.

**🏁 Yarışma Merkezi** (üst çubuk) sekmeleri:
- Final Sonuçları
- Jüri İçgörüleri (6 soru)
- Veri Analizi
- Anomaliler
- 20 Kriter
- Model
- Teslim
- Tekrarlanabilirlik

**Gelişmiş mod** (üst çubukta Jüri/Gelişmiş): gerçek AIS tarihsel yeniden oynatma, sentetik senaryolar, kalite panosu. Bunlar resmî yürütme değildir ve ekranda öyle etiketlenir ("TARİHSEL", "SENTETİK").

## 4. Denizcilik terimleri ve fiziksel sınırlar

| Terim | Anlamı |
|---|---|
| COG | Yere göre rota: geminin gerçekte gittiği yön. Model bunu kullanır. |
| Heading | Pruvanın baktığı yön. Akıntı ve rüzgârda COG'dan farklıdır. Yalnızca gövde yönünü çizmek için kullanılır. |
| SOG | Yere göre hız (knot; 1 kn = 1852 m/saat). |
| ROT | Dönüş hızı (°/dk). AIS'te ±127 "geçersiz/doygun" kodudur. Yalnızca analizde kullanılır. |
| s, e | s = referans eksen boyunca ilerleme (km). e = eksene yanal uzaklık; **+ sancak (doğu tarafı, kuzeye giderken sağ), − iskele**. |
| TSS ve eksen | TSS = resmî trafik ayırım şeritleri (ENC). Eksen = organizatörün `eksen.csv` dosyasındaki referans çizgi; benzerlik ölçümü buna göredir. İkisi aynı şey değildir. |
| Su çekimi ve derinlik | Su çekimi geminin suya batan kısmıdır (ör. 17 m). Derinlik bandı ise bir aralık verir (ör. 10–20 m). Bant geniş olduğu için gerçek omurga altı açıklık (UKC) hesaplanamaz; danışman yalnızca uyarı verir. |
| Köprü açıklığı | VERCLR = düşey açıklık. Yatay ayak açıklığı için köprü ayağı (PYLONS/PILPNT) geometrisi haritada **yok**; uydurulmadı ve çizilmedi. Tanker hava çekimi verilmediği için düşey uygunluk da bilinmiyor. |
| Sınırlar | Giriş 41.02°N, çıkış 41.22°N. Karar aralığı 30 sn. Rota ≤ 14.9°/adım, hız ≤ 0.8 kn/adım, SOG 0.5–13.3 kn. En fazla 12 000 sn. Adım 0 = `baslangic`. İlk çıkış adımında durulur. |

## 5. Resmî kurallar ve bizim ölçümlerimiz

- **Çarpışma (resmî):** her adımda trafik konumuna mesafe < 50 m. Trafik konumu = son 180 sn içindeki son kayıt, kendi SOG/COG'si ile `ilerlet` kullanılarak adım zamanına taşınır. Ölçüm, **konum noktaları** arasındaki mesafedir.
- **Karaya oturma (resmî):** adım segmenti LNDARE'ye ya da DRVAL2 ≤ 10 m olan DEPARE'ye değerse (`harita_kontrol.py`).
- **CPA/TCPA (resmî §8.4):**
  - geçersiz konumlar atılır;
  - [T−180, T] aralığındaki son kayıt alınır;
  - SOG ≥ 102.2 kn, COG ≥ 360 ya da eksik değer o adım için o gemiyi dışarıda bırakır;
  - teğet düzlemde R = 6371008.8 m ile hesaplanır;
  - |r| ≤ 2 nm olan gemiler dahil edilir;
  - **TCPA negatif olabilir** (gemiler uzaklaşıyor).
- **Bizim ek tanılarımız** (resmî değil; `backend/tools/govde_tani.py`): yöne göre dikdörtgen **gövde aralığı**, adımlar arası **süpürülen yol** (5 sn alt adım) ve güvenlik alanı ihlali. Ayrıntı: §7.

## 6. Final sonuçları

Teslim edilen model: **`policy_et_delta` + güvenlik kalkanı v4**. Teslim klasörü: `data/derived/teslim/MAREVIA/`.

Kaynaklar: orijinal `kontrol.py` raporu (`cikti/kontrol_raporu.txt`), bağımsız CPA doğrulayıcı (`data/derived/teslim/cpa_dogrulama.json`) ve özet (`data/derived/final_sonuclari.md`).

| Final | Gemi (boy/su çekimi) | Çalışma | Bitiş | Çıkış | Fizik | Karaya | <50 m | Min ayrım | CPA kapsama/doğruluk | Statik min kara/sığlık | kontrol.py 1–3 | Örnek kaptan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| final_01 | 276 m / 15.4 m | 45 sn | 4710 sn | var | 0 | 0 | 0 | 103 m | 1.0 / 1.0 | 70 / 42 m | puanlanır | 71 m, <50 m: 0 |
| final_03 | 250 m / 8.4 m | 53 sn | 5040 sn | var | 0 | 0 | 0 | 99 m | 1.0 / 1.0 | 196 / 165 m | puanlanır | 96 m, <50 m: 0 |
| final_06 | 274 m / 16.4 m | 49 sn | 4740 sn | var | 0 | 0 | 0 | 100 m | 1.0 / 1.0 | 217 / 165 m | puanlanır | 31 m, <50 m: 2 |
| final_07 | 269 m / 17.0 m | 48 sn | 4980 sn | var | 0 | 0 | 0 | 122 m | 1.0 / 1.0 | 185 / 154 m | puanlanır | 102 m, <50 m: 0 |
| final_10 | 251 m / 8.5 m | 48 sn | 5100 sn | var | 0 | 0 | 0 | 87 m | 1.0 / 1.0 | 227 / 178 m | puanlanır | 25 m, <50 m: 3 |
| final_11 | 254 m / 8.2 m | 45 sn | 5040 sn | var | 0 | 0 | 0 | 85 m | 1.0 / 1.0 | 108 / 67 m | puanlanır | 30 m, <50 m: 2 |
| final_12 | 270 m / 9.5 m | 45 sn | 5010 sn | var | 0 | 0 | 0 | 117 m | 1.0 / 1.0 | 186 / 149 m | puanlanır | 7 m, <50 m: 1 |

- 7/7 finalde çıkış var; fizik ihlali, karaya oturma ve 50 m altı yok. `kontrol.py` her finalde "1-3. maddeler: puanlanır" diyor.
- CPA: 7 finalde kapsama ve doğruluk 1.0; en büyük |ΔCPA| ≈ 2e-6 nm, |ΔTCPA| ≤ 0.13 sn.
- Determinizm: iki bağımsız çalıştırma aynı. Çıktılar sabah üretilen checkpoint 1 ile bayt bayt aynı (14/14 CSV).
- Süre: final başına 45–53 sn (kural sınırı 600 sn).
- 1–3. madde puanları finallerde gerçek iz gizli olduğu için bilinmiyor; tahmin edilmez.
- Yedek: checkpoint 1 (`data/derived/teslim_cp1/MAREVIA_checkpoint1_et_delta.zip`) aynı çıktıları içerir.


## 7. Gerçek çarpışma tanısı (jürinin "ekranda gemiler çarpışıyor" gözlemi)

**Bulgu:** resmî çarpışma kuralı yalnızca iki **konum noktası** arasındaki mesafeye bakar (< 50 m). 270 m'lik bir tanker için 85 m'lik nokta mesafesi, gövdeler aynı hatta ise fiziksel temas anlamına gelebilir. Ekrandaki "çarpışma" görüntülerinin iki kaynağı vardı:

1. **Görselleştirme:** gemiler zoom 15'e kadar sabit piksel boyutlu ikonla çiziliyordu; orta zoom'da ikonlar gerçek gemilerden çok büyük görünüp üst üste biniyordu. Düzeltildi: zoom ≥ 12'de gerçek ölçekli gövde, zoom ≥ 13'te ikon yok. Hedef gövdeleri artık gerçek genişlik ve AIS heading ile çiziliyor.
2. **Gerçek geometri:** yöne göre dikdörtgen gövdelerle ölçtük (`backend/tools/govde_tani.py`, resmî değil). Hedef seçimi kontrol.py ile aynı.

Teslim edilen çıktı için:

| Final | Merkez min (resmî ölçü) | Gövde aralığı min | Gövde çakışma adımı | Adım arası merkez min | Alan ihlali adımı |
|---|---|---|---|---|---|
| final_01 | 103 m | 0 m | 1 | 23 m | 4 |
| final_03 | 99 m | 45 m | 0 | 90 m | 5 |
| final_06 | 100 m | 13 m | 0 | 72 m | 4 |
| final_07 | 122 m | 73 m | 0 | 105 m | 1 |
| final_10 | 87 m | 0 m | 1 | 63 m | 4 |
| final_11 | 85 m | 0 m | 5 | 78 m | 42 |
| final_12 | 117 m | 66 m | 0 | 88 m | 3 |

- **final_11:** kendi tanker (11.2 kn), tam önündeki 130 m'lik tankere (track 2681, 9.8 kn) arkadan yaklaşıp sollama yapıyor. Gövde dikdörtgenleri 5 adımda çakışıyor; resmî nokta mesafesi en az 85 m.
- **final_01 ve final_10:** küçük yolcu gemileriyle (42 m ve 36 m, type 60) karşı karşıya yakın geçiş.
  - Bu hedeflerin son kaydı 22–71 sn eskidir. kontrol.py ile aynı biçimde, son kayıttan düz çizgide ilerletilir.
  - final_01'de adımlar arası (5 sn alt adım) merkez mesafesi 23 m'ye iniyor. Resmî kural yalnızca adım anlarına bakar.
- **Belirsizlik:**
  - AIS anten ofseti veride yok; referans nokta gövde merkezi kabul edildi.
  - Boyu bilinmeyen hedefler gövde hesabında nokta sayılır.
  - Gerçek ofsetler sonucu iki yönde de değiştirebilir.

**Düzeltme denemesi (genellenebilir, finallere bakılmadan doğrulandı):** kalkana gövde aralığı kısıtı ekledik. Gövde aralığının alt sınırı, iki dikdörtgenin görüş hattı üzerindeki izdüşümüyle (ayırıcı eksen) hesaplanır ve ≥ 25 m tutulmaya çalışılır; birim testi `tests/test_final.py::test_hull_gap_lower_bound_geometry`.

| Kalkan | Ayrım | Resmî 50 m altı (adım/geçiş) | Gövde temas göstergesi (adım/geçiş) | Rota hatası |
|---|---|---|---|---|
| v4 (teslim) | doğrulama 59 | 7 / 5 | 248 / 36 | 96.9 m |
| v5 (gövde kısıtı) | doğrulama 59 | 7 / 5 | 123 / 32 | 100.3 m |
| v5.1 (gövde ikincil) | doğrulama 59 | 6 / 6 | 197 / 34 | 101.6 m |
| v4 (teslim) | test 56 | **3 / 3** | 147 / 35 | 90.4 m |
| v5 | test 56 | 7 / 6 | 94 / 30 | 99.3 m |
| v5.1 | test 56 | 9 / 8 | 109 / 31 | 97.1 m |

- Gövde kısıtı gövde temaslarını azalttı, ama görülmemiş test geçişlerinde **resmî** çarpışmaları artırdı. v5 ile final_07'de resmî kontrol 18 m buldu (`data/derived/teslim_cp2/`, reddedildi).
- Sebep: kısıt yörüngeyi değiştirip başka karşılaşmalar doğuruyor ve "uygun seçenek yok" durumlarını artırıyor (v5'te 60 → 164 adım).
- Önceden konan "resmî güvenlikte en az eşit" kuralı sağlanmadığı için **reddedildi**. Teslim v4 ile yapıldı; kod duyarlılık analizi için duruyor (`MAREVIA_HULL_MARGIN`).
- Gövde çakışmaları **bilinen kısıt** olarak raporlanır; güvenlik garantisi iddia etmiyoruz.
- Kayıtlar: `data/derived/{val,test}_govde25*.log`, `data/derived/govde_tani_*.json`.


## 8. Veri ve anomaliler (doğrulanmış sayılar)

**Organizatör istatistikleri** (organizatör sunumu; bizim hesaplarımızdan ayrı tutulur):
- 53 gün AIS, 461 katalog geçişi, 377 kalite filtresinden geçen geçiş, 3 açık ve 7 final senaryo.
- Boy grubuna göre yanal sapma std: 155 / 136 / 103 / 94 / 92 m.

**MAREVIA'nın kendi ölçümleri** (`data/derived/official.v1.0/ais_v1/reports/quality.json`, `data/derived/official_ml/veri_analizi/veri_analizi.json`):
- **Kayıt sayıları:**
  - 14 999 522 ham konum kaydı;
  - 14 981 205 kullanılabilir;
  - **18 317 kullanılamaz** (geçersiz koordinat ya da AIS "yok" kodları: lat 91, lon 181).
- **Gemi ve iz-günü sayıları:**
  - 3 038 farklı gemi;
  - 35 061 iz-günü, bunların 2 036'sı tanker (ship_type 80–89);
  - 32 180 iz-günü tanker değil.
- **Geçişler:**
  - 461 kuzey yönlü tanker geçişi, 377'si kalite filtresinden geçer;
  - tam geçiş = giriş ve çıkış enlemini kesen; kısmi = kayıt boşluğu ya da kapsam dışı.
  - **Sızıntısız bölme** (aynı gemi iki kümede yok; son 8 gün test, önceki 8 gün doğrulama; açık senaryo geçişleri ve zaman pencereleri eğitim dışı; finaller hiç kullanılmadı): eğitim 180, doğrulama 59, test 56 geçiş; 169 783 karar örneği.
- **Boy grubuna göre yanal sapma std** (bizim ölçüm / organizatör): 155.7/155, 137.0/136, 104.8/103, 95.9/94, 92.8/92 m. Organizatör değerleriyle aynı.
  - 92 m ölçülmüş bir **standart sapmadır**: büyük tankerlerin eksene göre yanal dağılımı. Yasal bir güvenlik sınırı değildir.
- **Hız davranışı:**
  - hız medyanı 8.4–10.6 kn;
  - en güçlü hızlanma s ≈ 17–18 km, yavaşlama s ≈ 19–20 km;
  - 250 m+ tankerlerde ortalama e = −40.5 m (eksenin solu); < 120 m'de +21.1 m.
- **Trafik ↔ hız:** ρ = −0.08. Bu bir korelasyondur, nedensellik değildir.

**Anomaliler** (dedektörler kural tabanlıdır; her olası anomaliyi yakaladığımızı iddia etmiyoruz):

| Tür | Sayı | Ne yapıldı |
|---|---|---|
| SOG ≥ 102.2 kn (geçersiz) | 5 kayıt (örn. track 368, 102.2 kn) | Yalnızca o KAYDIN hızı yok sayılır; gemi silinmez |
| SOG 30–102 kn (fiziksel olarak imkânsız) | 5 kayıt (örn. track 17263, 85.8 kn) | Hız istatistiklerinden çıkarılır; geçiş veri_hatası işaretlenir |
| ROT ±127 (geçersiz/doygun) | 13 098 kayıt (ROT analizinde); ham veride `rot_saturated` 597 994 | ROT analizinde geçersiz sayılır |
| Tekrar kayıt | 8 548 | Tekilleştirilir |
| Aynı ts'de çelişkili kayıt | 7 578 | Dosyada sonraki kayıt kullanılır (kural) |
| Konum sıçraması | 2 191 | İşaretlenir; geçiş kalite filtresine girer |
| Veri boşluğu (önceki kayıttan uzun ara) | 311 506 | İşaretlenir |
| Eksik heading / COG / SOG | 8 668 032 / 271 961 / 5 800 | Heading modelde yok; eksik COG/SOG örneği atılır |
| Boyu eksik iz-günü | 4 254 (draft eksik 29 105) | Gövde hesabında "boyu bilinmeyen" olarak ayrıca sayılır |

- **"108 knot" sorusu:** veride 108 kn bulunmadı, uydurmadık. Kurala göre geçersiz hız bir **kayıt** özelliğidir: o kaydın hızı yok sayılır, gemi ve izi silinmez. Gerçek örnekler: track 368, 102.2 kn (7 kayıt); track 17263, 85.8 kn (3 kayıt).
- **Final trafiği:** 308 256 satır, 124 eksik SOG, 4 908 eksik COG; SOG ≥ 102.2 kn olan kayıt yok. CPA referansına eğitim temizliği uygulanmaz, yalnızca §8.4 uygulanır.
- Arayüz: Yarışma Merkezi › Veri Analizi (grafikler) ve › Anomaliler (tür filtresi, track_id, zaman, değer, işlem).

## 9. Model: nasıl eğitildi, neden seçildi

1. **Ön işleme:** AIS günlük dosyaları sınırlı ve kaldığı yerden devam eden bir ingest ile okunur (`data/official_ais.py`). Sentinel kodlar, tekrar ve çelişkili kayıtlar işlenir. Tankerler (80–89) seçilir ve geçişler kesilir.
2. **Davranış klonlama (imitation learning):** her 30 sn'lik karar anında girdi → gerçek geminin bir sonraki rota ve hızı.
3. **Özellikler:**
   - kendi gemi: s, e, eksen yönü, eksenin 250 m ve 500 m ilerideki eğriliği, önceki rota/hız değişimi, boy/genişlik/su çekimi, pruva önü ve ±15°/±30° yönlerinde açıklık (harita rasterı);
   - trafik: yalnızca ts ≤ T olan kayıtlarla, 1 ve 2 nm içindeki gemi sayısı, en yakın gemi, CPA/TCPA özeti.
4. **Hedefler:** "delta" = rota/hız değişimi; "eksen" = mutlak hız ve eksene göre rota.
5. **Modeller:** ExtraTrees, HistGradientBoosting (HGB) ve MLP, her biri iki hedef türüyle, toplam 6 yapılandırma. Ek olarak hibrit aday (rota delta modelinden, hız eksen modelinden).
6. **Hiperparametreler:** doğrulama ayrımında seçildi (`data/derived/official_ml/models/*.json` içinde kayıtlı). Tohum 20260; sonuç deterministik.
7. **Seçim, kapalı döngüde:** model kendi kararlarıyla geçişi baştan sona sürer. Sıralama ölçütleri: karaya oturan geçiş → kapsam dışı → tamamlanmayan → temaslı geçiş → |e| ortalaması → gecikme.
   - Açık döngü hatası (tek adım MAE) yalnızca bilgi içindir. HGB ve MLP açık döngüde iyi görünüp kapalı döngüde daha çok temas üretti.
   - **ExtraTrees-delta seçildi.**
8. **Hibrit reddedildi:**
   - Kalkan açıkken doğrulamada çarpışma eşitti; zaman hatası 215 → 151 sn, hız hatası 0.85 → 0.63 kn iyileşti.
   - Görülmemiş test geçişlerinde ise 50 m altı 3 → 16 adım (3 → 4 geçiş) oldu.
   - Önceden konan "güvenlikte en az eşit" kuralı sağlanmadı.
9. **Kalkan ve model:**
   - Rota ve hızı model önerir. Kalkan aynı modeli 10 adım (300 sn) ileri yuvarlayarak önerinin ve küçük sapmaların (±5…±35°, ±0.8 kn) güvenli olup olmadığına bakar.
   - Yalnızca öneri yasaksa, ona en yakın uygun seçeneği uygular ve gerekçeyi kaydeder.
   - Gelecek trafik ve gerçek iz kullanılmaz.
10. **Model kimliği:** `policy_et_delta`, SHA-256 `d430272aeda5…` (tam değer `kod/PARMAK_IZI.json` içinde).
11. **Donanım ve süre** (`data/derived/performans.json`):
    - karar başına 15.9 ms (p95 28.9 ms); kalkanlı adım 312 ms;
    - final başına 49 sn (sınır 600 sn); tepe bellek 464 MB;
    - i7-13620H CPU. RTX 4060 GPU var ama **kullanılmıyor**; NPU yok. ExtraTrees CPU'da çalışır; hızlandırıcı iddiamız yoktur.

## 10. Örnek kaptan neden 4 finalde 50 m altına iniyor?

- Resmî örnek kaptan (`ornek/calistir.py`) trafiğe hiç bakmaz: 9.1 kn sabit hız ve eksene dönme kuralı (atan(e/300)) uygular.
- Bu yüzden finallerdeki karşı ve yan trafikle aynı noktaya gelebilir:
  - final_06: 31 m
  - final_10: 25 m
  - final_11: 30 m
  - final_12: 7 m
- Buna rağmen `kontrol.py` "biçim hatası yok" der, çünkü biçimi kontrol eder; güvenlik raporu satırlarını ayrıca okumak gerekir. Bizim temel çizgimiz örnek kaptanla adım adım aynıdır (en büyük fark 0.7 mm).

## 11. Risk skoru (danışman modu)

- Risk skoru 0–1 arası **sezgisel** bir skordur; kalibre edilmiş bir çarpışma olasılığı değildir. Gemi-gemi riski, statik tehlike (statik danışman) ve gövde/alan tanısı ayrı gösterilir.
- **"Risk sürekli 1" gözlemi:** tarihsel ve sentetik danışman kaptanda, hedef kritik menzil içindeyse (d_kritik = 0.5 × güvenlik alanı; 270 m tanker için pruva yönünde ≈ 340 m) skor 1'e doyar. Dar boğazda bu menzil sık dolar.
  - Bu bir normalizasyon hatası değil, alan büyüklüğünün sonucudur. Uzaklaşan hedefler de bu menzilde 1 alır; bunu bilinen bir kısıt olarak yazıyoruz.
  - Değiştirmek, danışman kaptanın regresyonunu yeniden koşmayı gerektirir; final gününde yapılmadı.
  - Resmî finallerde bu skor karar vermez.

## 12. Kalan kısıtlar (dürüst liste)

- **Final benzerliği:** finallerde gerçek iz gizli; 1–3. madde puanlarını bilmiyoruz.
- **Hız:** büyük tankerlerde AI gerçek gemiden hızlı (test: +0.83 kn). Hibrit düzeltme güvenlik kaybı nedeniyle alınmadı.
- **Hedefler reaktif değil:** trafik dosyadaki kayıtlardır; bizim manevramıza tepki vermez.
- **Gövde:** anten ofseti veride yok; gövde referansı merkez kabul edildi. Boyu bilinmeyen hedefler gövde hesabında nokta sayılır.
- **Derinlik ve köprü:** UKC ve köprü hava açıklığı uygunluğu hesaplanamaz; köprü ayağı geometrisi haritada yok.
- **Video:** jürinin video senaryosu duyurulmadan çekilmez.

## 13. 7–10 dakikalık sunum metni

| Süre | Ekran | Söylenecek |
|---|---|---|
| 0:00–0:45 | Slayt 1 | "MAREVIA, Boğaz'ı geçen 377 gerçek tanker geçişinden öğrenen yapay bir kaptan. 7 finalin tamamında resmî kontrol aracına göre çarpışma, karaya oturma ve fizik ihlali yok. CPA tablomuz bağımsız doğrulayıcıyla %100 doğru." |
| 0:45–1:45 | Slayt 2–3 | Veri hattı (14,99 M → 377 → 295 geçiş), sızıntısız bölme, boy grubuna göre std değerlerimizin organizatörle aynı çıkması, büyük tankerin eksenin 41 m solunda gitmesi. |
| 1:45–2:30 | Slayt 4 / Anomaliler sekmesi | "Geçersiz KAYDI atarız, gemiyi değil." 108 kn sorusu; gerçek örnekler 102.2 ve 85.8 kn. |
| 2:30–3:30 | Slayt 5 | Neden ExtraTrees: kapalı döngü tablosu; önem ≠ nedensellik; CPU'da 16 ms. Hibrit neden reddedildi. |
| 3:30–6:30 | **Canlı demo** | 1) `final_12` seç → "Eğitilmiş AI + güvenlik kalkanı" → **▶ Simülasyonu Başlat** (tek tık). 2) Oynarken 30× hız. Karar paneli: eylem etiketi, model önerisi → uygulanan, kalkan gerekçesi. 3) 3D köprüüstü: aynı adım, köprüler. 4) Haritada yakınlaş: gerçek ölçekli gövde ve kesikli güvenlik alanı; köprü adları ve VERCLR. 5) CPA/TCPA grafiğine tıkla → o adıma gider. |
| 6:30–7:30 | Slayt 6 / Yarışma Merkezi › Final Sonuçları | 7 final tablosu; örnek kaptanın 4 finalde 50 m altına inmesi; "biçim hatası yok ≠ güvenli". |
| 7:30–8:30 | Slayt 7 / §7 | Gövde tanısı: resmî kural noktaya bakar, biz gövdeye de baktık; bulduğumuz kusur ve düzeltmesi. |
| 8:30–9:30 | Slayt 8 | Gün planı, tekrarlanabilirlik (`python kod/calistir.py finaller/<id>.json cikti`, 1e-6°), dürüst kısıtlar. |

## 14. Acil durum

| Belirti | Çözüm |
|---|---|
| Sayfa açılmıyor | `MAREVIA_YENIDEN_BASLAT.bat`; adres `data/run/adres.txt` |
| "Eski arayüz" uyarısı | `MAREVIA_YENIDEN_BASLAT.bat` (arayüzü derler) |
| Harita boş | Resmî Senaryolar sekmesine geçin; ENC haritası birkaç saniyede yüklenir. ☰ Katmanlar'dan katmanların açık olduğunu kontrol edin |
| Hesaplama uzun sürüyor | Final başına ≈ 1 dk. ✕ İptal ile durdurulabilir. Önceden hesaplanmış sonuç "Sonuçlar" tablosundan anında açılır |
| Gerçek AIS listesi boş | Gelişmiş › Gerçek AIS › veri seti `official.v1.0` seçili olmalı |
| Demo bilgisayarında hiçbir şey çalışmıyor | Teslim ZIP'indeki `kod/` bağımsız çalışır: `python kod/calistir.py finaller/final_12.json cikti` |
| Port dolu | Başlatıcı boş port seçer; adres `data/run/adres.txt` |

## 16. 20 kriter: kanıt durumu (puan değil)

| # | Kriter | Durum | Kanıt |
|---|---|---|---|
| 1–3 | Rota / zaman / hız taklidi | kısmi | Resmî formül uygulandı. Açık senaryolarda yerel ölçüm var; finallerde gerçek iz gizli, puanı jüri hesaplar. Hız sapması (+0.83 kn) bilinen zayıf nokta |
| 4 | Doğal hareket | kanıt | Resmî `ilerlet` ve senaryodaki fizik limitleri; 7 finalde 0 ihlal |
| 5 | CPA/TCPA doğruluğu | kanıt | Bağımsız doğrulayıcıyla 7 finalde %100 |
| 6 | Risk skorlama | kanıt (kısıtlı) | Alan + CPA/TCPA tabanlı sezgisel skor; olasılık değil. Doyma kısıtı §11'de |
| 7 | Veri hazırlığı | kanıt | Sızıntısız 180/59/56 geçiş bölmesi |
| 8 | İstatistik | kanıt | Veri Analizi sekmesi; organizatör std değerleri yeniden üretildi |
| 9 | ML ve hiperparametre | kanıt | 6 yapılandırma + hibrit; kapalı döngü seçim |
| 10–11 | 3D köprüüstü ve perspektifler | kanıt | Baş / iskele / sancak / kıç kameraları |
| 12 | 3D çevre ve yapılar | kısmi | ENC kara, sığlık, engel; ana köprüler VERCLR yüksekliğinde. Köprü ayağı haritada yok |
| 13 | Konum, yön, boyut | kanıt | Gerçek ölçekli gövde, heading; gövde tanısı |
| 14 | Dinamik CPA/TCPA ve alarm | kanıt | Adım adım tablo, risk olayları |
| 15 | 2D harita | kanıt | ENC katmanları, köprü adları, güvenlik alanı, yer adları |
| 16 | Video | **bekliyor** | Jüri video senaryosunu duyurmadı; tahmin edilmez (`tools/video_kayit.py --senaryo <id>`) |
| 17 | CPA/TCPA zaman serisi | kanıt | Tıklanabilir grafik |
| 18 | Gün planı | kanıt | Sunum slayt 8, SON_CIKTI_TR.md |
| 19 | Çoklu model | kanıt | 6 model + hibrit, aynı koşullar |
| 20 | Anomali tespiti | kanıt | Anomaliler sekmesi; §8 |

## 17. Teknik sorular ve cevaplar

Ayrıntılı soru-cevaplar (`JURI_SORULARI_FINAL_TR.md` ile aynı içerik):

### 2. Veri ve temizleme

**S: Hangi veriyi aldınız?**
- 53 günlük ham AIS: 14 999 522 konum kaydı, 3 038 iz.
- Organizatörün 461 geçişlik kataloğu, kalite filtresinden geçen 377 geçişin kayıtları, statik ENC haritası, eksen, `bogaz.py` ve `harita_kontrol.py`.
- 3 açık senaryo ve 7 final senaryo.

**S: Modele ne verdiniz?**
Kalite filtresinden geçen kuzey yönlü tanker geçişlerini 30 sn'lik karar örneklerine çevirdik: 169 783 örnek. Bölme şöyle: eğitim 180, doğrulama 59, test 56 geçiş. Son 8 gün test, önceki 8 gün doğrulama oldu; aynı gemi iki kümede yer almadı. Açık senaryo geçişleri ve zaman pencereleri eğitim dışında tutuldu. Final senaryoları eğitimde hiç kullanılmadı.

**S: `track_id` ile `ship_type` farkı nedir?**
`track_id` bir AIS izini tanımlar; MMSI ya da gemi adı değildir. `ship_type` gemi kategorisidir ve 80–89 tanker demektir. `track_id` modele girdi olarak verilmez; yalnızca geçişleri ayırmak ve aynı geminin iki kümeye düşmesini önlemek için kullanılır.

**S: Hangi alanlar hedef, hangileri özellik?**

| Rol | Alanlar |
|---|---|
| Hedef | Bir sonraki adımın rotası (COG) ve hızı (SOG) |
| Özellik | s ve e; önceki rota ve hız değişimi; boy, genişlik, su çekimi; giriş hızı; eksen eğriliği; kara ve sığlık ışın mesafeleri; trafik özetleri (yalnız ts ≤ T) |
| Kimlik | `track_id`, `passage_id`, gün |
| Dışlanan | `heading`; ROT (yalnız analizde kullanıldı) |

**S: COG ile heading farkı nedir?**
COG, yere göre hareket yönüdür. Heading, pruvanın baktığı yöndür ve akıntı ya da rüzgârda COG'dan ayrılabilir. Resmî `ilerlet()` gemiyi COG ve SOG ile ilerletir. Bu yüzden karar COG'dur ve heading modele girmez; ayrıca ham veride %58 oranında eksiktir.

**S: SOG, ROT ve anten ofseti nedir?**
- SOG: yere göre hız (kn).
- ROT: dönüş hızı. AIS ham değeri ±127 "dönüş göstergesi yok" anlamına gelir ve geçersiz sayılır.
- Anten ofsetleri (A/B/C/D) pakette yoktur. Boy ve genişlik bunlardan türetilmiş kabul edilir. Konum, AIS antenidir; gövde merkezi değildir.

**S: Kaç kayıt hangi aşamada elendi?**
`Yarışma Merkezi › Veri Analizi` sekmesinde aşama aşama gerçek sayılar var. Başlıcaları:
- Tekrar kayıt: 8 548. Aynı ts'de çelişkili kayıt: 7 578. Konum sıçraması: 2 191.
- 84 geçiş kalite filtresinden geçemedi; bunların medyan veri boşluğu %13,9.
- 3 geçişte `veri_hatasi` işareti vardı; eğitimde temkin için dışlandı.

**S: "108 knot" görürseniz ne yaparsınız?**
O KAYDIN hızını geçersiz sayarız; gemiyi ya da izini silmeyiz. Kurallardaki eşik SOG ≥ 102,2 kn'dir. Veride 108 kn yok. Bulduğumuz gerçek örnekler:
- track 368: SOG 102,2 kn (7 kayıt), komşu kayıtlarda 74–101 kn.
- track 17263: 85,8 kn ve ardından 48,8 / 30,8 kn; aynı anda konum geriye sıçrıyor.

Eğitimde bu geçişleri temkin için dışarıda bıraktık. Resmî CPA referansında ise yalnızca kurallardaki eşikler uygulanır; eğitim temizliği oraya taşınmaz.

**S: Final verisinde geçersiz değer var mı?**
7 finalde 308 256 trafik satırı var. 124 satırda SOG, 4 908 satırda COG eksik. SOG ≥ 102,2, COG ≥ 360 ya da geçersiz konum yok. Bunu kendi kodumuzla bağımsız olarak doğruladık.

### 3. İstatistik bulguları

**S: Boy sınıfına göre yanal sapma standart sapmasını doğrulayabildiniz mi?**
Evet. 377 geçişin "geçiş" fazındaki kayıtları, organizatörünkiyle aynı yöntemle kullanıldı:

| Boy sınıfı | Bizim ölçüm | Organizatör referansı |
|---|---|---|
| <120 m | 155,7 m | 155 m |
| 120–160 m | 137,0 m | 136 m |
| 160–200 m | 104,8 m | 103 m |
| 200–250 m | 95,9 m | 94 m |
| 250 m+ | 92,8 m | 92 m |

Kayıt sıklığının etkisini kaldıran geçiş-farkında yöntemle (100 m ızgara) değerler biraz düşük: 144,9 / 129,2 / 103,9 / 97,0 / 90,4 m.

**S: Organizatörün söylemediği yeni bir şey buldunuz mu?**
Evet: ortalama yanal konum boya bağlı. 250 m+ tankerler eksenin ortalama 40,5 m SOLUNDA gidiyor (kuzeye giderken e < 0). 120 m altı gemiler ise 21,1 m sağında. Eksen, bütün tankerlerin ortalama yolu olduğu için büyük tankere göre biraz sağda kalıyor. Eksene çeken bir baseline (e → 0) bu sistematik farkı kaçırır.

En belirgin sola kayma s ≈ 14–15 km'de görülüyor: medyan e −77 / −52 m, sağda olma payı %35–39. Bu bir ilişkidir; nedenini (dönemeç, akıntı, trafik) veri tek başına kanıtlamaz.

**S: e > 0 ne demek?**
Kuzeye giderken referans eksenin sağı. Tüm kanal boyunca e > 0 payı %46,3. Tankerler her zaman aynı tarafta kalmıyor; pay bölmeye göre %35 ile %53 arasında değişiyor.

**S: Tanker nerede hızlanıyor, nerede yavaşlıyor?**
377 geçişte, geçiş başına eşit ağırlıkla:
- Medyan hız s boyunca 8,4 ile 10,6 kn arasında değişiyor.
- En belirgin hızlanma s ≈ 17–18 km'de: geçişlerin %90'ında, medyan +0,72 kn/km.
- En belirgin yavaşlama s ≈ 19–20 km'de: geçişlerin %93'ünde, medyan −0,55 kn/km.
- En yavaş bölme s ≈ 25 km, en hızlı s ≈ 18 km.

Grafik: `hiz_profili.png`.

**S: Trafik yoğunluğu hızı etkiliyor mu?**
Gerçek kaptanlarda zayıf bir ilişki var: 1 nm içindeki gemi sayısı ile hız arasında Spearman ρ = −0,08. Yoğunluk boğaz içindeki konumla güçlü biçimde ilişkili (ρ = −0,82). Bu yüzden nedensel yorum yapmıyoruz.

**S: Dönüş hızı ile hız arasında ilişki var mı?**
Geçerli ROT kayıtlarında |ROT| ortalaması 9–11 kn'de en yüksek (3,3–3,9 °/dk). Ancak ρ = 0,03 ile ilişki zayıf. Dönüşü belirleyen kanal geometrisi; modelin en önemli rota girdisi de eksen eğriliği.

### 4. Model

**S: Neden yapay zekâ? Ekseni izlemek yetmez mi?**
Kurallar gereği "yalnızca ekseni izleyen kaptan model sayılmaz". Ayrıca ekseni izlemek gerçek davranışı taklit etmez: büyük tankerin 40 m sola kayması, bölgesel hızlanma ve yavaşlama, boya bağlı saçılım bu yaklaşımda kaybolur.

Görülmemiş 56 test geçişinde zaman hatası baseline'da 375 s, kalkanlı AI'da 220 s. Hız hatası 1,33 kn'den 0,97 kn'ye iniyor.

**S: Neden ExtraTrees? HGB ve MLP'yi denediniz mi?**
6 aday eğittik: HGB, ExtraTrees ve MLP; her biri "eksene göre" ve "değişim (delta)" hedefleriyle.
- Açık döngüde (tek adımlık hata) farklar küçük. Rota MAE: HGB delta 1,53°, ET delta 1,55°, MLP delta 1,59°. Hep aynı kararı tekrarlayan "kalıcılık" yaklaşımı 2,52°.
- Kapalı döngüde, yani modelin kendi hatalarının biriktiği ve yarışmanın gerçekte çalıştığı durumda, ET daha az temas ve sapma üretti. MLP |e| = 110 m ile en kötü sonucu verdi.

Seçim kapalı döngüde, sabit bir öncelik sırasıyla yapıldı: karaya oturma → kapsam → tamamlama → temaslı geçiş → |e|.

**S: Kapalı döngü neden önemli?**
Açık döngüde her adım gerçek konumdan başlar ve model iyi görünür. Kapalı döngüde model kendi ürettiği konumdan devam eder ve küçük hatalar birikir. Yarışma da böyle çalışır. Açık döngüde en iyi görünen HGB, kapalı döngüde daha çok temas üretti.

**S: Model neye dayanıyor?**
Permütasyon önemine göre rota kararında sırasıyla şunlar etkili: eksen eğriliği (250 m, 500 m), önceki rota değişimi ve pruva önündeki açıklık. Hız kararında önceki hız ve hız değişimi baskın. Bu, modelin hangi girdiye dayandığını gösterir; nedensel açıklama değildir.

**S: Model trafiğe tepki veriyor mu?**
Trafik özellikleri modelin girdisi, ancak önem düzeyleri küçük. Gerçek kaptanlar da trafikte hızlarını belirgin değiştirmiyor. Çatışmaları ayrı ve denetlenebilir bir güvenlik kalkanı çözüyor.

**S: Kalkan modelin yerine mi karar veriyor?**
Hayır. Her adımda model bir öneri üretir, fizik sınırları uygulanır, sonra kalkan bu öneriyi denetler. Kalkan, öneri 4 adım (2 dk) içinde 50 m + 30 m pay sınırını ya da kara veya sığlık sınırını ihlal edecekse öneriye en yakın güvenli seçeneği seçer. Model önerisi, limitli değer ve uygulanan değer her adımda ayrı kaydedilir. Testte müdahale oranı %2,4.

**S: Kalkanın ölçülebilir faydası nedir?**
56 test geçişinde 50 m altına inilen geçiş sayısı:
- Kalkanlı AI: 3
- Kalkansız AI: 8
- Baseline: 29

Finallerde izimiz 7/7 çarpışmasız. Aynı finallerde örnek kaptan 4/7'de 50 m altına iniyor. Bedeli: kalkan rota taklidini biraz bozuyor; test rota hatası 90,4 m, kalkansız 83,6 m.

**S: Büyük tankerlerde modeliniz nasıl?**
Testteki 12 adet 250 m+ geçişte kalkanlı AI 0 çarpışma ve 12/12 geçerli sonuç verdi. Baseline'da 6 geçiş 50 m altına indi. Zayıf nokta: model gerçekten hızlı (ortalama 11,0 kn, gerçek 9,6 kn). Bunu "Model iyileştirme" bölümünde ele aldık.

### 5. Harita, derinlik ve altyapı

**S: Karaya oturmayı nasıl ölçüyorsunuz?**
Resmî `harita_kontrol.py` ile, değiştirmeden. Ardışık iki adımı birleştiren doğru parça kara alanına (LNDARE) ya da DRVAL2 ≤ 10 m olan bir derinlik alanına değerse karaya oturma sayılır.

**S: 17 m su çekimli tanker 10–20 m bandında güvende mi?**
Bunu bilemeyiz. Bantlar geniştir: "10–20 m" yalnızca 10 ile 20 m arasında bir derinlik demektir. Gerçek omurga altı açıklığı (UKC) hesaplanamaz. Statik danışman bunu "sınırda / olası uyumsuz" diye işaretler ve belirsizliği açıkça yazar. "Uyumlu" demek için en sığ derinliğin su çekimi + 5 m olmasını istiyoruz; 5 m bizim varsayımımızdır.

**S: Köprülerin altından güvenle geçiliyor mu?**
Haritada üç Boğaz köprüsünün dikey açıklığı (VERCLR) 58, 64 ve 66 m. Tankerin hava çekimi (air draught) pakette olmadığı için dikey uygunluğu değerlendiremiyoruz; köprü altı geçişler yalnızca bilgi olarak gösterilir.

**S: Köprü ayakları var mı?**
Haritada köprü ayağı ya da pilon nesnesi (PYLONS/PILPNT) YOK. Bu yüzden ayak çizmedik ve uydurmadık. BRIDGE nesneleri tabliye izdüşümüdür. Haritadaki 5 nokta tipi kara nesnesini (kaya/adacık) sabit engel olarak çiziyor ve mesafesini ölçüyoruz.

**S: Statik danışman neyi ölçüyor?**
Her adımda şunları hesaplar:
- Karaya, 0–10 m sığlığa ve sabit engele mesafe.
- Mevcut COG/SOG ile 3 km ileriye ışın gönderip ilk statik tehlikeye kalan mesafe ve süre.
- Bulunulan derinlik bandı ve su çekimi uyumu.
- Köprü altı geçiş ve VERCLR.

Bu metrikler resmî gemi–gemi CPA/TCPA'dan ve puandan ayrıdır; resmî çıktıları değiştirmez.

**S: Trafik ayırım şeritleri?**
TSSLPT şeritleri ve ORIENT yön okları, sınırlar ve ayırım bölgesi haritada çiziliyor. Kurallara göre bilgi amaçlıdır; puan kesilmez.

### 6. CPA/TCPA ve risk

**S: CPA'yı nasıl hesaplıyorsunuz?**
Kurallar §8.4'e göre:
1. ts değeri [T−180, T] aralığındaki kayıtlardan her geminin son kaydı alınır (aynı ts'de dosyada sonraki kayıt).
2. SOG veya COG geçersizse gemi o adımda dışarıda kalır.
3. Kayıt, `ilerlet` ile T anına taşınır.
4. Tankerin konumunda yerel düzlem kurulur (R = 6 371 008,8 m) ve göreli hız hesaplanır.
5. TCPA = −r·v/|v|² ve CPA = |r + v·max(0, TCPA)|; |r| ≤ 2 nm olan gemiler dosyaya yazılır.

**S: Risk skoru nedir?**
Gemi domeni ile CPA ve TCPA'dan türetilen, açıklanabilir bir skor; renk seviyeleri ve risk olaylarıyla gösteriliyor. Ekrandaki "CPA/TCPA zaman serisi" grafiği oynatıcıyla eşzamanlı; grafiğe tıklanınca oynatıcı o adıma gider.

### 7. Hesaplama: CPU, GPU, NPU

**S: GPU ya da NPU kullanıyor musunuz?**
Hayır. ExtraTrees (scikit-learn) CPU'da ve tek iş parçacığında çalışıyor; hızlandırıcı kodu yok, öyle bir iddiamız da yok. Bilgisayarda bir RTX 4060 GPU var ama kullanılmıyor. Ağaç modelinin tek bir karar çıkarımı milisaniyeler sürüyor. Adım süresinin çoğunu güvenlik kalkanının ileriye bakış simülasyonu alıyor.

Ölçüm (`backend/tools/performans.py`, `data/derived/performans.json`, final_01):

| Ölçü | Değer |
|---|---|
| İşlemci | 13th Gen Intel(R) Core(TM) i7-13620H (16 mantıksal çekirdek), RAM 16.9 GB |
| Model kararı (ortalama / p95) | 15.9 ms / 28.9 ms |
| Kalkanlı adım (ortalama) | 312 ms (157 adım) |
| Final başına toplam süre | 49 sn (kural sınırı 600 sn) |
| Tepe bellek (tüm süreç ağacı) | 464 MB |
| Model dosyası | 49.7 MB |
| GPU / NPU | kullanılmıyor |

Toplam süreye süreç başlatma, model ve harita yükleme, simülasyon ve CPA tablosu dahildir. Paralel yük altında aynı finaller 66–100 sn sürdü.

**S: Bu ölçümleri nasıl yaptınız?**
`tools/performans.py` ile:
- Model, 500 doğrulama örneğinde tek tek çalıştırıldı ve medyan ile p95 süre alındı.
- `calistir.py` bir final üzerinde ayrı süreç olarak koşturuldu; süre ölçüldü ve `psutil` ile 0,2 sn aralıkla tepe bellek örneklendi.
- Model dosya boyutu diskten okundu.

### 8. Çevrimdışı ve kurallar

**S: Çalışma sırasında internet ya da dil modeli var mı?**
Yok. Karar, takımın paketteki veriyle eğittiği modelden gelir. Claude veya ChatGPT gibi dil modelleri yalnızca geliştirme sırasında yardımcı olarak kullanıldı; çalışma anında karar vermez. Testte ağ erişimi engellenmiş haldeyken de çalıştığı doğrulanıyor (`test_trained_ai_runs_offline_with_network_blocked`).

**S: Gelecekteki trafiği kullanıyor musunuz?**
Hayır. Adım k'da yalnızca ts ≤ T olan kayıtlar, `gecmis` alanı ve kendi izimiz kullanılıyor. Bunun için bir sızıntı regresyon testi var: gelecekteki trafik değiştirilince geçmiş kararlar değişmiyor.


### Ek: Hız sapması için denenen hibrit model neden seçilmedi?

**S: AI büyük tankerlerde gerçek gemiden hızlı. Bunu düzelttiniz mi?**

Mevcut modellerden yeniden eğitim yapmadan bir hibrit oluşturduk: rota delta modelinden, hız eksen (mutlak hız) modelinden geliyor (`policy_et_hybrid`). Kuralımız önceden belliydi: hibrit ancak güvenlikte en az eşitse seçilecekti.

| Kalkan açık | Ayrım | Çarpışma adım/geçiş | Min ayrım p05 | Zaman hatası | Hız hatası | Rota hatası |
|---|---|---|---|---|---|---|
| et_delta | doğrulama (59) | 7 / 5 | 44.8 m | 215 sn | 0.85 kn | 96.9 m |
| et_hybrid | doğrulama (59) | 7 / 5 | 40.2 m | 151 sn | 0.63 kn | 100.5 m |
| et_delta | test (56) | 3 / 3 | 54.3 m | 220 sn | 0.97 kn | 90.4 m |
| et_hybrid | test (56) | 16 / 4 | 40.9 m | 137 sn | 0.70 kn | 94.3 m |

Hibrit hız ve zaman taklidinde açıkça daha iyi. Ancak görülmemiş test geçişlerinde daha fazla yakın geçiş üretti. Bu yüzden teslimde `policy_et_delta` kaldı. Hız sapması bilinen ve açıkça belirtilen bir zayıf nokta. Kaynak: `data/derived/val_hiz_v1_kalkan.log`, `data/derived/test_hiz_v1_kalkan.log`.

### Ek: Gövde ve çarpışma soruları

**S: Ekranda gemiler üst üste biniyor. Çarpışma var mı?**
Resmî ölçüte göre yok: 7 finalde en yakın nokta mesafesi 85 m. Ancak yöne göre dikdörtgen gövdelerle ölçtüğümüzde 3 finalde (final_01, final_10, final_11) toplam 7 adımda gövdeler çakışıyor (anten ofseti verisi yok; merkez varsayımı). Ayrıntı §7'de. Gövde kısıtlı kalkanı denedik; görülmemiş testte resmî çarpışmaları artırdığı için almadık. Bunu açıkça bilinen kısıt olarak sunuyoruz.

**S: Güvenlik alanı dikdörtgeni neye göre?**
Mühendislik varsayımı: ileri L/2 + max(L/2, 1 dk'lık yol), geri 0.75 L, yanlar B/2 + max(B, L/4). Hız ve boyla büyür. Resmî 50 m kuralı ya da yasal bir mesafe değildir; görselleştirme ve tanı içindir.

**S: Neden yalnızca köprü adları? Ayakları nerede?**
ENC'de VERCLR taşıyan 3 Boğaz köprüsü poligonu var; adları konumlarına göre eşledik. Köprü ayağı (PYLONS/PILPNT) nesnesi haritada yok; uydurup çizmedik. 3D'de tabliye ölçülmüş VERCLR yüksekliğinde; kule ve kalınlık nominaldir.
