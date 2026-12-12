# MAREVIA — Kullanım Kılavuzu (P3, v0.3.0)

> **Hızlı başlangıç (güncel):**
> - Masaüstündeki **MAREVIA** kısayoluna ya da proje klasöründeki `MAREVIA_BASLAT.bat` dosyasına çift tıklayın.
>   Tarayıcı, sistem hazır olunca kendisi açılır.
> - Diğer komutlar: durdurma `MAREVIA_DURDUR.bat`, yeniden başlatma `MAREVIA_YENIDEN_BASLAT.bat`, testler `MAREVIA_TEST.bat`,
>   final paketi `MAREVIA_FINAL_TESLIM.bat`.
> - Resmî Senaryolar ekranında akış şöyledir: senaryo → politika → **▶ Simülasyonu Başlat**. Hesaplama bitince sonuç
>   kendisi oynar.
> - Oynatıcı düğmeleri: Başlat, Oynat/Devam, Duraklat, Durdur, Sıfırla, ◀ / ▶|, kaydırıcı ve hız (1–60×).
> - Sağdaki **CPA / TCPA zaman serisi** grafiğine ya da bir risk olayına tıklarsanız oynatıcı o adıma gider.
> - Üst çubuktaki **🏁 Yarışma Merkezi** şunları gösterir: 20 kriter, yerel puan tahminleri, s/e grafikleri, model
>   karşılaştırması, teslim durumu ve tekrarlanabilirlik.
> - Yarın yapılacaklar: SON_CIKTI_TR.md §8–§9.

> Yarışma prototipidir. **Sertifikalı bir seyir sistemi değildir.** Tarihsel AIS kayıtları **canlı trafik değildir.**

## 0. Resmî Senaryolar (yarışma) — önce burası
1. Varsayılan sekme **Resmî Senaryolar**'dır. Paketteki senaryolar listelenir. Yeni bir senaryo için **+ Senaryo JSON yükle**
   kullanılır; mevcut dosyaların üzerine yazılmaz.
2. Bir politika seçin:
   - **Eğitilmiş AI + güvenlik kalkanı**
   - **Eğitilmiş AI (kalkansız)**
   - **Yardımsız temel çizgi** (eksen takibi)
   - **Kayıtlı iz** (yalnızca karşılaştırma içindir)

   Ardından **Senaryoyu çalıştır**'a basın. AI koşusu ~45–60 s sürer.
3. Sonuç tablosundaki bir satıra tıklayın. Oynatıcı açılır: ⏮ ◀ ▶ ▶| ile adım adım ilerlenir, 1/5/10/30× hız seçilir.
   Duraklama nedeni her zaman yazılır.
4. Sağ panel her adım için şunları gösterir:
   - **Model önerisi → fiziksel limit → uygulanan eylem**
   - Kalkan durumu ve gerekçesi
   - "TRAFİK UYARISI (danışma)": trafik için yalnızca uyarıdır; eylemi değiştirmez
   - Gözlenen trafik
5. Resmî olan tek metrik **karaya oturma**dır (resmî yardımcı). Resmî puan hesaplanmaz: kurallar belgesi verilmedi.
   Ayrıntı: JURI_REHBERI_TR.md, DENEY_SONUCLARI.md.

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
| Arayüz testi (isteğe bağlı) | `.venv\Scripts\pip install -r backend\requirements-dev.txt` sonra sunucu açıkken `cd backend; ..\.venv\Scripts\python tools\e2e_ui.py ..\data\derived\e2e` | Chrome ile 22 tıklama/görünüm kontrolü; dış ağ engellenir (çevrimdışı kanıtı) |

**İnternet gerekmez.** Boğaz kıyı çizgisi, yer adları ve köprüler yazılımla birlikte gelir (OpenStreetMap, © OSM katkıcıları, ODbL). İnternet varsa “Çevrimiçi OSM karoları” katmanı ek görsel sağlar.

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

### Jüri modu ve Gelişmiş mod
Üst çubuktaki **Jüri / Gelişmiş** düğmesi ekranı değiştirir. Seçim tarayıcıda hatırlanır.
- **Jüri**: Sade ekran. Sekmeler: **Jüri demosu**, **Gerçek AIS**, **Anomali**. Kaptan paneli kısa, CPA tablosu en riskli 6 hedefle sınırlıdır.
- **Gelişmiş**: Bütün sekmeler, alt **Analiz** çekmecesi ve tam tablolar.

### Üst çubuk (her zaman görünür)
- **Mod rozeti** (büyük): oturumun ne olduğunu gösterir. **TARİHSEL REPLAY** (kayıt oynatılıyor), **KARŞI-OLGUSAL** (kendi tanker simüle ediliyor) veya **SENTETİK SİMÜLASYON**. Oturum yoksa **OTURUM YOK** yazar.
- **Köken rozeti**: **RESMİ VERİ** ya da **SENTETİK VERİ**.
- **Oturum etiketi**: yüklü oturumun adı ve tarihi (ör. “2026-09-28 · tanker #8995”).
- **AI rozeti**: **AI KONTROLDE** (kaptan tankeri yönetiyor), **AI KAPALI** (yardımsız temel çizgi), **AI DANIŞMAN** (yalnızca öneri; tarihsel replay).
- **Sertifikalı seyir sistemi değildir**: hatırlatma.
- **? Yardım**: bütün kısaltmaların (CPA, TCPA, COG, SOG, HDG, ROT, domen, COLREG…) Türkçe sözlüğü.
- **KAYIT UTC / SİM UTC**: ekrandaki anın saati. Resmî veride “KAYIT” yazar, yani bu saat kaydın zamanıdır, şimdiki zaman değildir.
- **BACKEND**: ● ÇEVRİMİÇİ veya ● BAĞLANTI YOK.

### Sol panel sekmeleri
- **Jüri demosu / Demo**: 4 hazır adım içerir: sentetik baş-başa, sentetik çoklu tehdit, gerçek tarihsel replay ve gerçek karşı-olgusal. **Başlat** düğmesi senaryoyu yükler ve oynatır. Hız 5×/10×/30× seçilebilir. Her adımda “ne söylenecek” notu vardır. Adımlar her seferinde aynı veriyi seçer, bu yüzden tekrarlanabilir.
- **Sentetik**: kontrollü senaryolar (gerçek coğrafya değildir; gerçek kıyı çizgisi gizlenir). “AI kaptan açık yükle” kutusu bulunur.
- **Gerçek AIS**: 3. bölümdeki akış. Üstteki **yüklü oturum kutusu** şu an çalışan oturumu gösterir. Karşı-olgusal modda ek seçenekler vardır:
  - **Reaktif hedefler (VARSAYIM)**: Diğer gemiler kayıtlı izlerinde kalır, ama 1 deniz mili içinde ve 3 dakikadan kısa sürede yakın geçiş öngörülürse hızlarını %40'a düşürür. Bu, gerçek davranış değildir; yalnızca duyarlılık analizi içindir.
  - **Akıntı (set °, hız kn)**: İsteğe bağlı operatör girdisi. Tek ve düzgün bir akıntı olarak uygulanır. Boş bırakılırsa akıntı BİLİNMİYOR sayılır ve modellenmez.
- **Anomali** (bonus): Bir tarih seçip **Anomalileri tespit et** düğmesine basın. Olaylar tipe göre süzülebilir (Tümü, Konum sıçraması…). Bir olaya tıklayınca harita oraya gider. Kurallar:
  - **Konum sıçraması**: iki kayıt arasında fiziksel olarak imkânsız yer değiştirme.
  - **AIS boşluğu**: 50 m ve üzerindeki gemide uzun süre kayıt gelmemesi.
  - **Hız sınırı**: tanker/yük gemisinin (tip 70–89) Boğaz içinde 2 dakikadan uzun süre 10 kn'ı aşması (10 kn referansı doğrulanmalıdır).
  - **SOG tutarsızlığı**: bildirilen hız ile konumlardan hesaplanan hızın uyuşmaması.
  - **HDG–COG uyumsuzluğu**: pruva yönü ile hareket yönü arasında büyük fark.
  - **Beklenmeyen duruş**: kıyıdan 250 m'den uzakta durma.
  - **Statik veri tutarsızlığı**: aynı gemi için değişen boyut veya tip.
  - **Geçiş hızı aykırı değeri**: diğer tanker geçişlerinden çok farklı hız (MAD z>3).
- **Kalite** (Gelişmiş): veri kalitesi panosu ve **harita hizalama doğrulaması**. Örnek: 103,502 tanker konumunun 0'ı karada. Yüzdenin anlamı panelde açıklanır.
- **Veri** (Gelişmiş): **Resmî veri sürümleri** → **Tara**. Her `data\official\<sürüm>` klasörü için şema ve uyumluluk durumu gösterilir:
  - **uyumlu**: v1.0 şemasıyla aynı.
  - **ek alanlı uyumlu**: v1.0 şemasında olmayan ek alanlar var; bu alanlar yok sayılır.
  - **adaptör gerekli**: içe aktarma reddedilir. Yeni bir biçim tahmin edilmez.
  - **JSON yok**.
  Aynı sekmede dosya yükleme, şema ve normalize (P1) araçları da vardır.

### Harita
- **Kendi tanker**: turkuaz renkli, halesi ve “KENDİ TANKER” etiketi var. Yakınlaştırınca gerçek ölçekli gövde görünür.
- **Hedefler** risk seviyesine göre renklenir:
  - kırmızı = KRİTİK
  - turuncu = YÜKSEK
  - sarı = ORTA
  - yeşil = DÜŞÜK
  - gri = YOK
  - mor = BİLİNMİYOR

  Risk taşımayan hedefler **soluk** gösterilir (katmandan kapatılabilir). Bir gemiye tıklayınca açıklamalı bilgi kutusu açılır: ad/iz, tip, hız, rota, CPA/TCPA, risk, veri kalitesi ve veri yaşı.
- **Sağ üst düğmeler:**
  - **◎ Takip**: kendi tanker hep ortada kalır.
  - **⌖ Gemiye git**: kendi tankere yakınlaşır.
  - **⤢ Rotayı sığdır**: tüm geçiş planını ekrana sığdırır.
  - **☰ Katmanlar**: katman panelini açar.
- **Katmanlar:**
  - **Kıyı çizgisi / kara**: OSM kara alanları. Yalnızca kara teması için kullanılır; **derinlik yoktur**.
  - **Yer adları**: semt adları.
  - **Köprü ve deniz işaretleri**: OSM köprüleri, şamandıralar ve fenerler. Şamandıralar 25 m tamponla sabit engel sayılır; bu bir varsayımdır.
  - **Çevrimiçi OSM karoları**: internet gerekir; yalnızca görsel amaçlıdır.
  - **Rota / geçiş planı**: mor kesikli çizgi. Gerçek veride kayıtlı izdir ve geçiş planı olarak kullanılır.
  - **Emniyet koridoru**: turkuaz bant. Gerçek veride kayıtlı izin ±200 m'si “bilinen su” kabul edilir; dışı bilinmeyen sudur ve cezalandırılır.
  - **Tahmini iz + belirsizlik**: riskli hedeflerin önümüzdeki dakikalardaki öngörülen izi. Halkalar konum belirsizliğini gösterir ve zamanla ve veri yaşıyla büyür.
  - **CPA hatları (riskli)**: yalnızca ORTA ve üstü riskteki en fazla 6 hedef için çizilir. **Tüm CPA hatları** seçeneği hepsini gösterir.
  - **İlgisiz hedefleri soluklaştır**.
  - **Anomaliler**: Anomali sekmesinde bulunan olayların işaretleri.
  - **Yüklenen izler**: Veri sekmesinden yüklenen izler.
- **Alt bant**: harita kaynağını ve uyarıyı gösterir (“Görsel kıyı altlığı (OSM) · resmî seyir haritası değil · derinlik BİLİNMİYOR”). Sentetik senaryoda “SENTETİK HARİTA · gerçek coğrafya değildir” yazar.
- **Risk alanı**: önümüzdeki 5 dakika için risk ısı haritasıdır. Olasılık değildir.

### Kontrol çubuğu
- ▶ / ❚❚ oynat/duraklat, **+1s +10s +60s** adım, ⟲ sıfırla, hız çarpanı (1×–60×).
- **AI AÇIK/KAPALI**: karşı-olgusal ve sentetik modda AI kaptanı açar/kapatır (kapalı = yardımsız temel çizgi; rota manevrasız izlenir). Tarihsel replay'de “AI DANIŞMAN” etiketi görünür.
- **Risk alanı**: önümüzdeki 5 dk için hedeflerin öngörülen konumlarından türetilen risk ısı haritası (olasılık değildir).

### Sağ panel
- **3B köprü görünümü** (SİMÜLE): kendi gemiden göreli görünüm.
  - OSM karası nominal 25 m yükseklikle çizilir. Bu yükseklik ölçülmüş değildir.
  - Hedefler risk renklidir ve üzerlerinde AR etiketi (ad, mesafe, CPA) vardır. Halkalar 0.5 nm aralıklıdır.
  - Kamera düğmeleri: **İsk / Baş / Snc / Kıç** (iskele, baş, sancak, kıç yönüne bakış).
  - Sentetik senaryoda kara çizilmez.
- **AI Kaptan Kararı**:
  - **Güvenlik kutusu**:
    - **GÜVENLİ SEÇENEK VAR**: seçilen planda domen ihlali ve temas öngörülmüyor. Bu bir garanti değildir.
    - **SINIRDA**: ihlal öngörülüyor ya da plan bilinmeyen suya çıkıyor.
    - **GÜVENLİ SEÇENEK YOK**: değerlendirilen hiçbir manevra kritik sınırın dışında kalmıyor; operatör kararı gerekir.
    - **RİSK YOK** veya **BİLİNMİYOR**.

    Kutuda değerlendirilen seçenek sayısı ve en iyi açıklık indeksi de yazar (1'in altı domen ihlali, 0.5'in altı kritik).
  - Büyük satır: **ne yapılmalı** (ör. “Sancağa dön +20° → 045° · 9.5 kn”).
  - **Durum**: en riskli hedefler (karşılaşma tipi, kerteriz, mesafe, CPA, TCPA).
  - **Neden önemli**: plan korunursa öngörülen en yakın geçiş ve emniyet domeni indeksi (<1 = domen ihlali).
  - **Seçim gerekçesi** ve **Kurallar** (K8, K14…; üzerine gelince açıklama).
  - **Reddedilen seçenekler**: neden seçilmedikleri (ör. “COLREG ile uyumsuz”, “bilinmeyen su”).
  - **Güven**: veri kalitesi, harita, model ve çevre faktörlerinin çarpımı. Doğruluk iddiası değildir.
  - **Öngörülen risk** grafiği (8 dk), **belirsizlikler**, kırmızı **ACİL DURUM UYARISI** (en iyi seçenekle bile yakın temas öngörülürse).
  - “Veri yetersiz”: kendi geminin rota/hız verisi yoksa karar desteği devre dışı kalır.
- **Gemi**: seçili geminin SOG/COG/HDG, boyutlar, **VERİ** (Ölçülen / Ara değer / ESKİ / Simülasyon) ve **veri yaşı**. **ESKİ** hedefin konumu tahmindir (kayıtta 3–10 dk boşluk var). Böyle hedeflerle temas, çatışma olarak değil “belirsiz temas” olarak sayılır.
- **CPA/TCPA tablosu**: 3 nm içindeki hedefler, riske göre sıralı. Seçili gemi vurgulanır. Sütunlar:
  - **CPA/TCPA**: doğrusal hesap; şimdiki rota ve hız korunursa en yakın geçiş.
  - **Rota-CPA**: kendi tanker geçiş planını kıvrımlarıyla izlerse öngörülen en yakın geçiş. Risk skoru bu değeri kullanır. Boğaz virajlı olduğu için doğrusal CPA yanıltıcı olabilir.

  Diğer sütunlar: **Durum** = COLREG karşılaşma sınıfı (Baş başa, Kesişme · yol ver, Yetişen…), **Risk** = 0–1 sezgisel skor.

### Alt “Analiz” çekmecesi (▾/▴ ile aç/kapat)
- **Risk zaman çizelgesi**: maks. risk skoru (turkuaz) ve en yakın hedef mesafesi (kesikli); turuncu dikey çizgi = şimdi.
- **AI vs yardımsız**: “Karşılaştırmayı çalıştır” aynı başlangıç koşullarıyla varyantları baştan sona koşar (gerçek veride: tarihsel kayıt, yardımsız simülasyon, AI destekli simülasyon). Bir transit ~1–3 dk sürer. Sonuç `data\derived\reports\` altına kaydedilir.
  - Metrikler: min. mesafe, **belirsiz temas** (veri boşluğundaki hedefle), min. domen indeksi, kritik (≥0.8) ve yüksek (≥0.5) risk süreleri, çatışma (gövde teması), yakın geçiş, maks. rota sapması, geçiş süresi, karar değişikliği, acil manevra.
  - Sonuçlar ne çıkarsa o gösterilir; AI'ın daha kötü olduğu durumlar da dahil.
- **What-if**: rota ofseti (°) ve hız (kn) girin → **Tahmin et**. Mevcut plan ile alternatif 8 dk ileri tahmin edilir; haritada kesikli tahmini izler çizilir (gerçekleşmemiştir).
- **Denetim izi**: her karar değişikliği ve risk seviyesi değişikliği (zaman, eylem, gerekçe).
- **Parametreler / Rapor**: tanker model parametreleri ve kaynakları (**measured_ais** ölçülen, **ais_static** gemi verisi, **assumed** varsayım); **Rapor (MD)** / **Rapor (JSON)** indirme.

## 5. Jüri demo akışı

Ayrıntılı ve zamanlı akış: **[JURY_DEMO_TR.md](JURY_DEMO_TR.md)**. Kısaca: **Jüri** modu → **Jüri demosu** sekmesi → 4 adımı sırayla **Başlat**.
Gerçek veride AI ve yardımsız karşılaştırmasının dürüst sonucu (AI toplamda daha iyi değil): [P3_REPORT.md](P3_REPORT.md) §5.
Formüller ve olası jüri soruları: [TECHNICAL_DEFENSE_TR.md](TECHNICAL_DEFENSE_TR.md). Sınırlar: [LIMITATIONS.md](LIMITATIONS.md).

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
| Çevrimiçi altlık boş | İnternet yok. Paketli OSM kıyı çizgisi yine görünür; çevrimiçi katman isteğe bağlıdır. |
| Veri sürümü “adaptör gerekli” | Yeni veri biçimi v1.0'dan farklı. İçe aktarma güvenlik için durdurulur; geliştirici `data/adapters.py` eşlemesini ekler. |
| Jüri demosunda gerçek adım hata veriyor | Resmî veri içe aktarılmamış: Gelişmiş → Gerçek AIS → İçe aktar ve doğrula. |
| `npm ci` hatası | `scripts\setup.ps1` yeniden çalıştırın (sunucuları durdurur, bir kez yeniden dener). |
| Disk dolu uyarısı | `data\derived\` yeniden üretilebilir; gereksiz rapor/log dosyalarını silebilirsiniz (ham veriye dokunmayın). |
