# MAREVIA — Kullanım Kılavuzu (P2)

> Yarışma prototipidir. **Sertifikalı bir seyir sistemi değildir.** Tarihsel AIS kayıtları **canlı trafik değildir.**

## 1. Kurulum ve başlatma (Windows)

Tüm komutlar **PowerShell** penceresinde, proje kök klasöründe çalıştırılır:

```powershell
cd C:\Users\GULSUM\Desktop\MAREVIA
```

| Amaç | Komut | Not |
|---|---|---|
| İlk kurulum (bir kez) | `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` | `.venv`, Python paketleri, `npm ci`, frontend derlemesi. 5173/8000 portlarındaki MAREVIA sunucularını kendisi durdurur. |
| Demo (önerilen) | `powershell -ExecutionPolicy Bypass -File scripts\start.ps1` | Tek süreç. Tarayıcıda **http://127.0.0.1:8000** açın. Pencereyi kapatmayın; durdurmak için `Ctrl+C`. |
| Geliştirme | `powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Mode dev` | API :8000 + Vite :5173 → **http://127.0.0.1:5173** |
| Testler | `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` | pytest + TypeScript kontrolü + üretim derlemesi |

Arka ucu elle başlatmak gerekirse: `cd backend` sonra `..\.venv\Scripts\python -m uvicorn marevia.api.app:app --host 127.0.0.1 --port 8000`.

## 2. Resmî veriyi yerleştirme ve içe aktarma

1. Günlük JSON dosyalarını `data\official\v1.0\` klasörüne kopyalayın (zaten yerindeyse bir şey yapmayın). Ham dosyalar **hiç değiştirilmez**.
2. Panelde sol üstte **Gerçek AIS** sekmesi → veri setini seçin → **İçe aktar ve doğrula**.
   - 53 dosya (~1.9 GB) birkaç dakika sürer; ilerleme düğmenin üzerinde görünür. Yarıda kalırsa tekrar basın: kaldığı yerden devam eder.
   - Doğrulanmış özetler `data\derived\official.v1.0\ais_v1\` altına yazılır (git'e girmez).
   - Disk boş alanı 2 GB'ın altına düşerse işlem güvenle durur.
   - Komut satırı alternatifi: `cd backend` → `..\.venv\Scripts\python -m marevia.data.official_ais v1.0`

## 3. Gerçek veride tarih ve tanker seçme

**Gerçek AIS** sekmesi:

1. **Tarih (UTC)**: Her gün için “tam / kısmi geçiş” sayısı gösterilir.
2. **Mod**:
   - **Tarihsel replay**: kayıt olduğu gibi oynatılır. AI kaptan yalnızca **DANIŞMAN**dır; gerçek gemi bu önerileri izlemedi.
   - **Karşı-olgusal**: seçilen tanker aynı başlangıç durumundan **simüle** edilir. Diğer gemiler kayıttaki gibi hareket eder ve **tepki vermez**. “AI kaptan kontrolde” kutusu ile AI açık/kapalı yüklenir.
3. **Tankerler (tip 80–89)** listesi:
   - **TAM GEÇİŞ**: güney kapısı (41.015°K) ve kuzey kapısı (41.200°K) kuzeye doğru geçildi, veri boşluğu ≤10 dk, süre ve ilerleme makul.
   - **KISMİ**: kanıt eksik (nedeni satırda yazar, ör. “10 dk'dan uzun veri boşluğu”). Kısmi geçiş tam geçiş olarak gösterilmez.
   - “geçişsizleri de göster” ile kapı kanıtı olmayan tankerler de listelenir (yüklenemez).
4. **Yükle** → harita tankere odaklanır; mavi/mor bant “canlı trafik değildir” uyarısını gösterir.

## 4. Ekran öğeleri

### Üst çubuk
- **RESMİ VERİ / SENTETİK VERİ** rozeti: veri kökeni. **TARİHSEL REPLAY / KARŞI-OLGUSAL / SENTETİK SİMÜLASYON**: oturum modu.
- **KAYIT UTC / SİM UTC**: gösterilen anın UTC saati. **BACKEND**: sunucu bağlantısı.

### Sol panel sekmeleri
- **Sentetik**: kontrollü senaryolar (gerçek coğrafya değil). “AI kaptan açık yükle” kutusu.
- **Gerçek AIS**: yukarıdaki akış.
- **Kalite**: veri kalitesi panosu — kayıt sayıları, kullanılabilir oran, günlük çubuklar, kalite bayrakları (kopya, çelişen konum, fiziksel olmayan sıçrama, zaman penceresi dışı…), sentinel değerler (91/181, 102.3, 360, 511, −128 → “mevcut değil”), gemi tipi sınıfları, ölçülen tanker davranışı.
- **Veri**: dosya yükleme, şema, normalize (P1). “İzler” düğmesi normalize edildikten sonra açılır. Resmî günlük dosyalar burada değil, “Gerçek AIS”te işlenir.

### Harita
- Turkuaz ok = kendi tanker, beyaz = hedefler, turuncu = seçili. Yakınlaşınca gerçek ölçekli gövde.
- Çizgiler: 6 dk hız vektörü, turuncu kesikli = CPA hattı, mor kesikli = **rota** (gerçek veride “kayıtlı iz, geçiş planı olarak”).
- **Çevrimiçi altlık**: OpenStreetMap görseli (internet gerekir). **Yalnızca görsel bağlam**; karaya oturma kontrollerinde kullanılmaz.
- “Resmî harita yok · karaya oturma riski BİLİNMİYOR”: resmî harita/batimetri verilmediği için sığlık/kara riski **bilinmiyor** sayılır, asla “güvenli” sayılmaz.

### Kontrol çubuğu
- ▶ / ❚❚ oynat/duraklat, **+1s +10s +60s** adım, ⟲ sıfırla, hız çarpanı (1×–60×).
- **AI AÇIK/KAPALI**: karşı-olgusal ve sentetik modda AI kaptanı açar/kapatır (kapalı = yardımsız temel çizgi; rota manevrasız izlenir). Tarihsel replay'de “AI DANIŞMAN” etiketi görünür.
- **Risk alanı**: önümüzdeki 5 dk için hedeflerin öngörülen konumlarından türetilen risk ısı haritası (olasılık değildir).

### Sağ panel
- **3B köprü görünümü**: kendi gemiden göreli görünüm.
- **AI Kaptan Kararı**:
  - Büyük satır: **ne yapılmalı** (ör. “Sancağa dön +20° → 045° · 9.5 kn”).
  - **Durum**: en riskli hedefler (karşılaşma tipi, kerteriz, mesafe, CPA, TCPA).
  - **Neden önemli**: plan korunursa öngörülen en yakın geçiş ve emniyet domeni indeksi (<1 = domen ihlali).
  - **Seçim gerekçesi** ve **Kurallar** (K8, K14…; üzerine gelince açıklama).
  - **Reddedilen seçenekler**: neden seçilmedikleri (ör. “COLREG ile uyumsuz”, “bilinmeyen su”).
  - **Güven**: veri kalitesi, harita, model ve çevre faktörlerinin çarpımı. Doğruluk iddiası değildir.
  - **Öngörülen risk** grafiği (8 dk), **belirsizlikler**, kırmızı **ACİL DURUM UYARISI** (en iyi seçenekle bile yakın temas öngörülürse).
  - “Veri yetersiz”: kendi geminin rota/hız verisi yoksa karar desteği devre dışı kalır.
- **Gemi**: seçili geminin SOG/COG/HDG, boyutlar, **VERİ** (Ölçülen / Ara değer / ESKİ / Simülasyon) ve **veri yaşı**.
- **CPA/TCPA tablosu**: 3 nm içindeki hedefler; **Durum** = COLREG karşılaşma sınıfı (Baş başa, Kesişme · yol ver, Yetişen…), **Risk** = 0–1 sezgisel skor.

### Alt “Analiz” çekmecesi (▾/▴ ile aç/kapat)
- **Risk zaman çizelgesi**: maks. risk skoru (turkuaz) ve en yakın hedef mesafesi (kesikli); turuncu dikey çizgi = şimdi.
- **AI vs yardımsız**: “Karşılaştırmayı çalıştır” aynı başlangıç koşullarıyla varyantları baştan sona koşar (gerçek veride: tarihsel kayıt, yardımsız simülasyon, AI destekli simülasyon). Bir transit ~1–3 dk sürer. Sonuç `data\derived\reports\` altına kaydedilir.
  - Metrikler: min. mesafe, min. domen indeksi, kritik (≥0.8) ve yüksek (≥0.5) risk süreleri, çatışma (gövde teması), yakın geçiş, maks. rota sapması, geçiş süresi, karar değişikliği, acil manevra.
  - Sonuçlar ne çıkarsa o gösterilir; AI'ın daha kötü olduğu durumlar da dahil.
- **What-if**: rota ofseti (°) ve hız (kn) girin → **Tahmin et**. Mevcut plan ile alternatif 8 dk ileri tahmin edilir; haritada kesikli tahmini izler çizilir (gerçekleşmemiştir).
- **Denetim izi**: her karar değişikliği ve risk seviyesi değişikliği (zaman, eylem, gerekçe).
- **Parametreler / Rapor**: tanker model parametreleri ve kaynakları (**measured_ais** ölçülen, **ais_static** gemi verisi, **assumed** varsayım); **Rapor (MD)** / **Rapor (JSON)** indirme.

## 5. Jüri demo akışı (≈7 dk)

1. `scripts\start.ps1` → http://127.0.0.1:8000. Üst çubukta **● ÇEVRİMİÇİ** görünmeli.
2. **Kalite** sekmesi: 53 gün, kayıt sayısı, kullanılabilir oran, bayraklar. “MMSI yok, izler takma kimlikli” notu.
3. **Sentetik** → “syn_p2_multi_threat” → Yükle → ▶ 10×. Kaptan birden çok hedefe karşı sancağa manevra yapar; karar paneli kural, gerekçe ve reddedilen seçenekleri gösterir.
   Ardından “syn_p2_head_on_collision_course”: sancak tarafında (sentetik) sığlık öngörüldüğü için kaptan iskeleye döner ve kırmızı “COLREG 14/15'ten sapma … Kural 2(b) … operatör onayı gerekir” uyarısını gösterir; “Reddedilen seçenekler”de sancak seçeneğinin nedeni “karaya/sığlığa giriş öngörülüyor” olarak yazar.
4. Analiz → **AI vs yardımsız** → çalıştır: bu iki sentetik senaryoda yardımsız temel çizgide gövde teması var, AI'da yok (sentetik, kontrollü; regresyon testiyle korunur).
5. **Gerçek AIS** → bir tarih → **TAM GEÇİŞ** tanker → **Tarihsel replay** → Yükle → ▶ 30×. Mavi bant: “canlı trafik değildir”. Kaptan önerileri “DANIŞMAN”.
6. Aynı tankeri **Karşı-olgusal** + AI ile yükleyin → **Risk alanı** açın → **What-if** ile +20° deneyin.
7. **AI vs yardımsız** karşılaştırması: sonuçları dürüstçe yorumlayın: 12 gerçek geçişte AI toplamda yardımsızdan daha iyi DEĞİLDİR (tepkisiz tarihsel trafik; bkz. P2_REPORT.md §4). Sakin bir geçiş (ör. 2026-10-22 #958) ile yoğun bir geçişi karşılaştırarak nedenini gösterin.
8. **Rapor (MD)** indirin; denetim izini gösterin.

## 6. Sık karşılaşılan hatalar

| Belirti | Neden / Çözüm |
|---|---|
| Üst çubukta **● BAĞLANTI YOK** | Arka uç çalışmıyor. `scripts\start.ps1` penceresinin açık olduğunu kontrol edin; port 8000 başka program tarafından kullanılıyorsa onu kapatın. |
| “409 · Bu resmî veri seti henüz içe aktarılmadı” | **Gerçek AIS** → **İçe aktar ve doğrula**. |
| “409 · Tarihsel replay'de kaptan yalnızca danışmandır” | AI kontrolü için **Karşı-olgusal** modda yükleyin. |
| “422 · … official nested …” (Veri sekmesinde normalize) | Resmî günlük dosyalar normalize edilmez; **Gerçek AIS** sekmesini kullanın. |
| “409 … normalize” (İzler/özet) | Önce **Normalize et**. |
| Tanker listesi boş | O gün kuzeye geçiş kanıtı olan tanker yok; başka tarih seçin veya “geçişsizleri de göster”. |
| Karşılaştırma uzun sürüyor | Normaldir (3 tam simülasyon). Düğme üzerindeki ilerlemeyi izleyin. |
| Çevrimiçi altlık boş | İnternet yok; sistem altlık olmadan çalışır. |
| `npm ci` hatası | `scripts\setup.ps1` yeniden çalıştırın (sunucuları durdurur, bir kez yeniden dener). |
| Disk dolu uyarısı | `data\derived\` yeniden üretilebilir; gereksiz rapor/log dosyalarını silebilirsiniz (ham veriye dokunmayın). |
