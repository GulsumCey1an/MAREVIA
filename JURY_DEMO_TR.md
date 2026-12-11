# Jüri Demo Senaryosu (7–10 dk)

> Yarışma prototipidir; sertifikalı seyir sistemi değildir. Tarihsel AIS kayıtları canlı trafik değildir.

## Hazırlık (demo başlamadan önce, 2 dk)

1. PowerShell'de proje kökünde: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`
2. Tarayıcıda **http://127.0.0.1:8000** adresini açın. Üst çubukta **● ÇEVRİMİÇİ** yazısını görmelisiniz (bu, arka ucun çalıştığını gösterir).
3. Üst çubuktan **Jüri** modunu seçin. Sol panelde **Jüri demosu** sekmesi açılır.
4. İnternet gerekmez. Harita altlığı yazılımla birlikte gelir.
5. Resmî veri içe aktarılmadıysa: önce **Gelişmiş** → **Gerçek AIS** → **İçe aktar ve doğrula** (yalnızca bir kez, birkaç dakika sürer).

## Akış

| Süre | Adım (Jüri demosu sekmesi) | Gösterilecek | Söylenecek |
|---|---|---|---|
| 0:00 | Giriş | Üst çubuk rozetleri: veri kökeni, mod, AI durumu, UTC | "Kuzeye geçen bir tankerin otonom kaptanı. Her karar açıklanabilir. Eksik veri BİLİNMİYOR olarak gösterilir, güvenli sayılmaz." |
| 0:45 | **1. Sentetik baş-başa** → **Başlat** (otomatik oynar; hız 5×/10×/30×) | Kendi tanker (turkuaz, hale), kırmızı hedef, CPA hattı, kaptan kararı, güvenlik kutusu | "Kontrollü senaryo. Yardımsız gemi temas eder, AI kaçınır. Sancak tarafında sığlık öngörüldüğü için Kural 2(b) uyarısı çıkar." |
| 2:00 | **2. Sentetik çoklu tehdit** | Reddedilen seçenekler ve gerekçeleri; belirsizlik notu | "7 rota × 2 hız seçeneği 8 dakika ileri simüle edilir. Neden seçilmedikleri yazılıdır." |
| 3:00 | **3. Gerçek AIS tarihsel replay** (2026-09-28, #8995) | Gerçek İstanbul Boğazı kıyı çizgisi, yer adları ve köprüler; mavi "canlı değildir" bandı; AI **DANIŞMAN** | "Resmî AIS kaydı oynatılıyor. Gerçek gemi bu önerileri izlemedi; kaptan yalnızca öneri verir." |
| 4:00 | 3B köprü görünümü (sağ üst) → **Baş** / **Snc** | AR etiketleri, risk renkleri, CPA halkaları | "Simüle edilmiş köprü görünümü. Kara yüksekliği nominaldir." |
| 4:45 | **4. Karşı-olgusal: AI ve yardımsız** | Tahmini izler, belirsizlik halkaları, emniyet koridoru | "Aynı başlangıç durumu. Diğer gemiler kayıtlı izlerini izler ve tepki vermez." |
| 5:45 | Sonuçlar (P3_REPORT §5 tablosu) | 12 geçişte gerçek sayılar | "Dürüst sonuç: gerçek veride AI toplamda daha iyi değil. Yardımsız varyant, gerçek trafiğin zaten uyum sağladığı izi izliyor. Bu ölçümü saklamıyoruz; bir sonraki iş bu." |
| 6:45 | **Anomali** sekmesi → tarih seç → **Anomalileri tespit et** | Anomali listesi ve harita işaretleri; kural açıklaması | "Bonus: 8 deterministik kural, her olayın nedeni yazılı." |
| 7:45 | (Gelişmiş) **Veri** → Resmî veri sürümleri → **Tara** | v1.0 uyumlu; yeni sürümler otomatik incelenir | "v1.1 geldiğinde biçimi varsayılmaz; uyumsuzsa içe aktarma durur." |
| 8:30 | Kapanış | Rapor (MD) indirme ve denetim izi | "Her oturum loglanır ve aynı tohumla tekrar üretilebilir." |

## Olası sorunlar

- **● BAĞLANTI YOK:** `start.ps1` penceresi kapanmış olabilir. Yeniden başlatın.
- **Gerçek adım 409 hatası veriyor:** resmî veri içe aktarılmamış. Yukarıdaki hazırlık 5. adımı uygulayın.
- **Harita boş:** bir senaryo yükleyin. Haritanın açılış görünümü Boğaz'dır.
