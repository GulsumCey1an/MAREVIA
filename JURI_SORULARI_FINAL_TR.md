# MAREVIA — Jüri Soruları ve Kısa Cevaplar (Final, 12 Aralık 2026)

Tüm sayılar depodaki gerçek çıktılardan alınmıştır. Her cevabın sonunda sayının kaynağı verilmiştir.

Kaynak dosyalar:
- `data/derived/final_sonuclari.json`: 7 final; orijinal `kontrol.py` raporu ve bağımsız CPA doğrulaması.
- `data/derived/official_ml/veri_analizi/veri_analizi.json`: veri analizi ve grafikler.
- `data/derived/official_ml/eval/*.json`: kapalı döngü değerlendirmeleri.
- `data/derived/performans.json`: hesaplama ölçümleri.

Organizatörün sunumundaki değerler ayrıca “organizatör referansı” diye etiketlenmiştir; bunlar bizim ölçümümüz değildir.

---

## 1. Final sonuçları

Model: `policy_et_delta` + güvenlik kalkanı v4. Kaynak: orijinal `kontrol.py` raporu ve bağımsız CPA doğrulayıcı (`data/derived/final_sonuclari.json`).

| Final | Gemi (boy/su çekimi) | Çalışma | Bitiş | Çıkış | Fizik | Karaya | <50 m | Min ayrım | CPA kapsama/doğruluk | Statik min kara/sığlık | kontrol.py 1–3 | Örnek kaptan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| final_01 | 276 m / 15.4 m | 66 sn | 4710 sn | var | 0 | 0 | 0 | 103 m | 1.0 / 1.0 | 70 / 42 m | puanlanır | 71 m, <50 m: 0 |
| final_03 | 250 m / 8.4 m | 82 sn | 5040 sn | var | 0 | 0 | 0 | 99 m | 1.0 / 1.0 | 196 / 165 m | puanlanır | 96 m, <50 m: 0 |
| final_06 | 274 m / 16.4 m | 85 sn | 4740 sn | var | 0 | 0 | 0 | 100 m | 1.0 / 1.0 | 217 / 165 m | puanlanır | 31 m, <50 m: 2 |
| final_07 | 269 m / 17.0 m | 88 sn | 4980 sn | var | 0 | 0 | 0 | 122 m | 1.0 / 1.0 | 185 / 154 m | puanlanır | 102 m, <50 m: 0 |
| final_10 | 251 m / 8.5 m | 100 sn | 5100 sn | var | 0 | 0 | 0 | 87 m | 1.0 / 1.0 | 227 / 178 m | puanlanır | 25 m, <50 m: 3 |
| final_11 | 254 m / 8.2 m | 92 sn | 5040 sn | var | 0 | 0 | 0 | 85 m | 1.0 / 1.0 | 108 / 67 m | puanlanır | 30 m, <50 m: 2 |
| final_12 | 270 m / 9.5 m | 93 sn | 5010 sn | var | 0 | 0 | 0 | 117 m | 1.0 / 1.0 | 186 / 149 m | puanlanır | 7 m, <50 m: 1 |

1–3. maddelerin puanı jüri tarafından hesaplanır; finallerde gerçek iz bulunmadığından bu puanları biz hesaplayamayız.

**S: `kontrol.py` "7/7 biçim hatası yok" dedi. Bu, çarpışma olmadığını kanıtlar mı?**
Hayır. Bu satır yalnızca biçimi söyler. Her senaryonun bloğunu ayrı ayrı ayrıştırdık: çıkış, fizik, karaya oturma, 50 m altı ve "1–3. maddeler" satırları. Örnek: resmî örnek kaptan (`ornek/calistir.py`) aynı finallerde de "7/7 biçim hatası yok" alıyor, ama 4 finalde 50 m altına iniyor ve bu finallerde 1–3 puanı 0 oluyor. (`final_ozet.py`)

**S: CPA dosyanız doğru mu? `kontrol.py` bunu kontrol etmiyor.**
Doğru, etmiyor. Bunun için kurallar §8.4'ü adım adım uygulayan bağımsız bir doğrulayıcı yazdık: `tools/cpa_dogrula.py`. Bu kod ana CPA kodunu kullanmıyor.
- Doğrulayıcının kendisi, kurallardaki acik_01 örneğini birebir veriyor: 401 → 0,308 nm / 194,3 sn; 400 → 0,519 / 10,3; 5983 → 0,417 / 254,5. Bu bir birim testidir.
- 7 finalde kapsama ve doğruluk tabloda verilmiştir.
- Tolerans kurallardaki gibidir: ±0,02 nm ve ±max(10 sn, %5).

**S: Örnek kaptanın CPA tablosu boş. Onunla mı kıyasladınız?**
Hayır. Örnek kaptanın `cpa_satirlari()` fonksiyonu bilerek boş döner. Referans tablo bizim izimizden, resmî tanımla hesaplanır.

**S: Baseline uygulamanız resmî örnek kaptanla aynı mı?**
Evet. 7 finalde adım sayıları aynı, en büyük konum farkı 0,7 mm (6 ondalık yuvarlama). 50 m altı adımlar da birebir aynı. (`data/derived/baseline_vs_ornek.json`)

**S: Jüri bir finali yeniden koşarsa aynı iz çıkar mı?**
Evet. Teslim hattı her finali iki kez bağımsız çalıştırıp karşılaştırıyor: lat/lon 1e-6° içinde aynı. Final başına süre 10 dakika sınırının çok altında (≈45–50 sn). Rastgelelik yok; tohum sabit.

## 2. Veri ve temizleme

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

## 3. İstatistik bulguları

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

## 4. Model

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

## 5. Harita, derinlik ve altyapı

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

## 6. CPA/TCPA ve risk

**S: CPA'yı nasıl hesaplıyorsunuz?**
Kurallar §8.4'e göre:
1. ts değeri [T−180, T] aralığındaki kayıtlardan her geminin son kaydı alınır (aynı ts'de dosyada sonraki kayıt).
2. SOG veya COG geçersizse gemi o adımda dışarıda kalır.
3. Kayıt, `ilerlet` ile T anına taşınır.
4. Tankerin konumunda yerel düzlem kurulur (R = 6 371 008,8 m) ve göreli hız hesaplanır.
5. TCPA = −r·v/|v|² ve CPA = |r + v·max(0, TCPA)|; |r| ≤ 2 nm olan gemiler dosyaya yazılır.

**S: Risk skoru nedir?**
Gemi domeni ile CPA ve TCPA'dan türetilen, açıklanabilir bir skor; renk seviyeleri ve risk olaylarıyla gösteriliyor. Ekrandaki "CPA/TCPA zaman serisi" grafiği oynatıcıyla eşzamanlı; grafiğe tıklanınca oynatıcı o adıma gider.

## 7. Hesaplama: CPU, GPU, NPU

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

## 8. Çevrimdışı ve kurallar

**S: Çalışma sırasında internet ya da dil modeli var mı?**
Yok. Karar, takımın paketteki veriyle eğittiği modelden gelir. Claude veya ChatGPT gibi dil modelleri yalnızca geliştirme sırasında yardımcı olarak kullanıldı; çalışma anında karar vermez. Testte ağ erişimi engellenmiş haldeyken de çalıştığı doğrulanıyor (`test_trained_ai_runs_offline_with_network_blocked`).

**S: Gelecekteki trafiği kullanıyor musunuz?**
Hayır. Adım k'da yalnızca ts ≤ T olan kayıtlar, `gecmis` alanı ve kendi izimiz kullanılıyor. Bunun için bir sızıntı regresyon testi var: gelecekteki trafik değiştirilince geçmiş kararlar değişmiyor.


## Ek: Hız sapması için denenen hibrit model neden seçilmedi?

**S: AI büyük tankerlerde gerçek gemiden hızlı. Bunu düzelttiniz mi?**

Mevcut modellerden yeniden eğitim yapmadan bir hibrit oluşturduk: rota delta modelinden, hız eksen (mutlak hız) modelinden geliyor (`policy_et_hybrid`). Kuralımız önceden belliydi: hibrit ancak güvenlikte en az eşitse seçilecekti.

| Kalkan açık | Ayrım | Çarpışma adım/geçiş | Min ayrım p05 | Zaman hatası | Hız hatası | Rota hatası |
|---|---|---|---|---|---|---|
| et_delta | doğrulama (59) | 7 / 5 | 44.8 m | 215 sn | 0.85 kn | 96.9 m |
| et_hybrid | doğrulama (59) | 7 / 5 | 40.2 m | 151 sn | 0.63 kn | 100.5 m |
| et_delta | test (56) | 3 / 3 | 54.3 m | 220 sn | 0.97 kn | 90.4 m |
| et_hybrid | test (56) | 16 / 4 | 40.9 m | 137 sn | 0.70 kn | 94.3 m |

Hibrit hız ve zaman taklidinde açıkça daha iyi. Ancak görülmemiş test geçişlerinde daha fazla yakın geçiş üretti. Bu yüzden teslimde `policy_et_delta` kaldı. Hız sapması bilinen ve açıkça belirtilen bir zayıf nokta. Kaynak: `data/derived/val_hiz_v1_kalkan.log`, `data/derived/test_hiz_v1_kalkan.log`.
