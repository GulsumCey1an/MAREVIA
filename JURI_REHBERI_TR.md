# MAREVIA — Jüri rehberi (3–5 dakika)

> **Güncel adım adım gösterim:** SON_CIKTI_TR.md §10.
> - Başlatma: masaüstündeki **MAREVIA** kısayolu.
> - Yeni öğeler: "▶ Simülasyonu Başlat", CPA/TCPA zaman serisi ve tıklanabilir risk olayları, **🏁 Yarışma Merkezi** (20 kriter, s/e grafikleri, tekrarlanabilirlik).
> - Resmî mod yalnız yarışma haritasını kullanır (OSM yok).

MAREVIA, İstanbul Boğazı geçişi için **resmî AIS verisinden eğitilmiş** bir yapay zekâ kaptandır. Her 30 saniyede
rota ve hız önerir. Önerinin önünde deterministik bir güvenlik kalkanı vardır. Sistem tamamen yerel ve
çevrimdışı çalışır: harici yapay zekâ servisi, internet ya da uzak harita kullanılmaz.

## Hazırlık (demo öncesi, 1 dk)
```powershell
scripts\start.ps1          # http://127.0.0.1:8000
```
Önceden koşulmuş sonuçlar `data/derived/official_ml/runs/` altındadır. Arayüz bunları listeler.
İstenirse yeniden koşulur: AI koşusu bir senaryo için ~45–60 s sürer.

## Demo akışı
| Süre | Adım | Ne gösterilir / ne söylenir |
|---|---|---|
| 0:00 | Açılış: **Resmî Senaryolar** sekmesi (varsayılan) | Üst çubukta çevrimdışı rozeti ve model sürümü. "Kararları eğitilmiş model verir; Claude yalnızca geliştirme aracıydı." |
| 0:30 | `acik_03` (275 m tanker) seçilir, **Eğitilmiş AI + güvenlik kalkanı** çalıştırılır | RESMİ ENC HARİTASI bandı. Turuncu alanlar resmî karaya oturma alanıdır (kara / DRVAL2 ≤ 10 m). |
| 1:00 | Oynatıcı ▶ 10× | Sağ panel her adımda üç değeri gösterir: **model önerisi → fiziksel limit → uygulanan eylem**. Kalkan durumu "MODEL ÖNERİSİ UYGULANDI" ya da "MÜDAHALE ETTİ + gerekçe" olarak görünür. |
| 1:45 | Sarı "TRAFİK UYARISI (danışma)" görünen bir adımda durdurulur (◀ ▶ ile) | Öngörülen 300 s yol çizgisi ve ayrım payı gösterilir. Kritik mesafe eğitim verisinden ölçülmüştür (79.6 m). Açık senaryolarda kalkan karaya oturma nedeniyle hiç müdahale etmedi (%0). Trafik denetiminin zorlayıcı değil danışma modunda olmasının nedeni validasyon sonucudur (MODEL_CARD.md). |
| 2:30 | Sonuç tablosu: aynı senaryo için **Kayıtlı iz**, **Yardımsız temel çizgi**, **AI (kalkansız)**, **AI + kalkan** | Karaya oturma (resmî yardımcı), süre, min CPA, gerçek ayrım, müdahale oranı. "Resmî puan hesaplanmaz: kurallar belgesi verilmedi." |
| 3:15 | **Model kanıtı** kutusu açılır | Veri boyutu, ayrım kuralı, açık/kapalı döngü validasyon tablosu, öznitelik önemi, artefakt SHA-256. |
| 3:45 | (isteğe bağlı) **Senaryo yükle** | Yeni bir senaryo JSON'u yüklenir ve aynı akışla koşulur. `gercek_iz` olmasa da çalışır. |
| 4:15 | Kapanış: sınırlamalar | Hedefler reaktif değil. Trafik öznitelikleri modelde zayıf etkili, yani çatışma kaçınma zayıf. Kalkan trafikte yalnızca uyarır, yalnızca karaya oturmayı zorlayıcı olarak engeller. Kurallar belgesi yok. |

## Jürinin sorabileceği "zor" sorular
- **"AI gerçekten daha mı iyi?"** — DENEY_SONUCLARI.md tablolarını olduğu gibi gösterin. Bazı metriklerde temel
  çizgi daha iyidir (ör. eksenden sapma). Bunu saklamıyoruz.
- **"Risk 1.00 / %52 güven neydi?"** — Eski kaptan panelindeki sabit değerlerdi. Kaldırıldı ya da "kalibre değil"
  diye etiketlendi (TEKNIK_SORU_CEVAP_TR.md, soru 31).
- Diğer sorular için: TEKNIK_SORU_CEVAP_TR.md (36 soru, dosya ve fonksiyon referanslı).

## Diğer sekmeler (eski özellikler korunur)
Jüri demosu (sentetik), Gerçek AIS replay (tarihsel, canlı değil), Anomali, 3B köprü görünümü.
Bkz. JURY_DEMO_TR.md ve USER_GUIDE_TR.md.
