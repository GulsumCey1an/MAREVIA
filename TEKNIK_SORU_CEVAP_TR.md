# MAREVIA — Teknik soru & cevap (jüri savunması)

Sayısal sonuçlar için **DENEY_SONUCLARI.md**, model ayrıntıları için **MODEL_CARD.md** dosyalarına bakın.
Kod yolları `backend/marevia/official/` altındadır (aksi belirtilmedikçe).

## A. Görev ve uyum
1. **Resmî puanı hesaplıyor musunuz?** Hayır. Puanlama formülü kurallar belgesindedir ve bu belge bize verilmedi.
   Uydurmamak için `official_score = None` döner (`runner.evaluate`). Gerekçe arayüzde de gösterilir.
2. **Resmî olan tek metrik hangisi?** Karaya oturma adımı. Resmî `HaritaKontrol.karaya_oturma_adimi`
   değiştirilmeden çağrılır (`package.OfficialPackage.hk`, `runner.evaluate`). Diğer metrikler "resmî değil" diye etiketlidir.
3. **Teslim dosyası hangi biçimde?** GEÇİCİ biçimde: `runner.export_trajectory` CSV + meta.json üretir
   (`cli export`). Kesin şema kurallar belgesinde olduğu için tahmin edilmedi.
4. **Senaryo alanlarını nereden okuyorsunuz?** `scenario.parse_scenario` adım süresini, fizik limitlerini, bitişi ve
   CPA eşiklerini dosyadan okur. Zorunlu alan eksikse hata verir, bilinmeyen `format_surumu` için uyarı verir.
   Test: `test_official_steps_limits_and_scenario_values` (adim_sn=20 ile).
5. **Resmî paket kodunu değiştirdiniz mi?** Hayır. `kod/bogaz.py` ve `kod/harita_kontrol.py`, `package._load_module`
   ile importlib üzerinden aynen yüklenir. SHA-256 parmak izi `cli info` ile gösterilir.

## B. Veri ve sızıntı
6. **Eğitim verisi nedir?** Resmî AIS v1.0 ve katalogdaki 377 eğitime uygun geçiş (`dataset.build_dataset`).
7. **Açık senaryolar eğitimde var mı?** Hayır. Açık senaryo geçişleri ve aynı zaman penceresine düşen 7 geçiş
   dışlandı (`dataset.open_scenario_windows`, `make_split`).
8. **Ayrım nasıl?** Zaman ve gemi ayrık: son 8 gün test, önceki 8 gün validasyon. Bir gemi tek kümede bulunur.
9. **`gercek_iz` karar girdisi mi?** Hayır. Yalnızca "kayıtlı iz" politikası ve değerlendirme kullanır
   (`Scenario.recorded`). Test: `test_future_data_leakage_regression` — `gercek_iz` silinip gelecek trafik
   kesildiğinde kararlar birebir aynı kalır.
10. **Trafik verisini nasıl kullanıyorsunuz?** `scenario.CausalTraffic.snapshot(t)` yalnızca ts ≤ t olan ve
    ≤ 180 s yaşındaki son kayıtları döndürür. Aynı (gemi, ts) yinelenirse dosyadaki son kayıt geçerlidir (README kuralı).
11. **Hatalı AIS değerleri?** `scenario.clean_ais`: 102.3 kn, 360°, 511 gibi gözcü değerler NaN yapılır.
    `veri_hatasi` işaretli 3 geçiş eğitimden çıkarıldı.
12. **Etiketler nasıl üretildi?** t → t+30 s jeodezik rota ve hız (`dataset.action`). 90 s üstü boşluklar enterpolasyon
    yapılmaz, 30 kn üstü sıçramalar atılır (`interp_pos`). Faz kaydırma 0/10/20 s.

## C. Model
13. **Gerçekten eğitilmiş bir model mi?** Evet. scikit-learn ExtraTrees, 104.960 eğitim örneği (`model.train_candidate`).
    Artefakt ve SHA-256 `data/derived/official_ml/models/` altındadır. Kural tabanlı bir planlayıcı değildir.
14. **Neden ExtraTrees?** 6 aday (HGB/ET/MLP × iki hedef) kapalı döngü validasyonda sözlük sıralı ölçütlerle
    karşılaştırıldı (`cli._score`): karaya oturma → kapsam dışı → tamamlama → temas vekili → |e| → gecikme.
15. **Rota açısı nasıl temsil ediliyor?** Hedef, sarılmış fark olarak (±180°) Δrota'dır. Tüm açı farkları
    `geo.wrap180` ile hesaplanır. 359°→1° geçişi 2° sayılır (`test_angular_wraparound_and_course_limit`).
16. **Hangi öznitelikler önemli?** Permütasyon önemi (`model.feature_importance`): rotada eksen eğriliği ve önceki
    dönüş, hızda önceki hız değişimi. Trafik öznitelikleri zayıf etkili; bunu açıkça raporluyoruz.
17. **Açık döngü başarısı?** Validasyonda rota MAE 1.55° ve hız MAE 0.338 kn. Kalıcılık tahmini 2.52° ve 0.463 kn.
18. **Kapalı döngü neden ayrıca ölçüldü?** Taklit öğrenmede hatalar birikir. İlk modelde (d1) hız 9 kn'den 7 kn'ye
    kaydı. Giriş hızı ve geçmiş hız öznitelikleri eklenerek (d2) düzeltildi.
19. **Tekrarlanabilir mi?** Tohum 20260. Çıkarım tek iş parçacığında yapılır (`model._single_thread`). Artefakt
    sağlama toplamı her yüklemede doğrulanır.
20. **Çalışma anında LLM ya da internet var mı?** Hayır. `test_trained_ai_runs_offline_with_network_blocked`
    soketi kapatıp tam bir AI koşusu yapar. Ayrıntı: OFFLINE_CALISTIRMA.md.

## D. Güvenlik kalkanı
21. **Kalkan modeli mi değiştiriyor?** Yalnızca karaya oturma/kapsam dışı öngörüldüğünde ve kayıtla
    (`safety.Shield.decide`). Öneri 300 s ufukta resmî yasak alana girmiyorsa aynen uygulanır. Trafik için öngörülen
    ayrım yalnızca UYARI üretir (danışma modu). Bu mod validasyonda seçildi: zorlayıcı trafik kısıtı fayda
    sağlamadı (MODEL_CARD.md tablosu). Her adımda ham öneri, son eylem, `override`, `reason` ve `traffic_warning` kaydedilir.
22. **Alternatifleri kim üretiyor?** Aynı eğitilmiş model. Aday ±5…35° / ±0.8 kn ile başlar, sonraki 9 adım modelle
    yuvarlanır (`Shield.rollout`). Kalkan kendi rotasını çizmez.
23. **Kritik mesafe nereden?** Eğitim kümesinden ölçüldü (`safety.calibrate_d_crit`). Gerçek gemilerin karar
    adımlarında en yakın hedefe uzaklığının %2'lik dilimi alındı (79.6 m, kaynak etiketi `measured_ais`).
    Resmî bir ayrım tanımı verilmedi. `ShieldConfig(traffic_mode="enforce")` ile zorlayıcı mod duyarlılık için korunur.
24. **Hedefler nasıl tahmin ediliyor?** Boğaz eksenine ±35° içinde seyredenler eksen boyunca, yanal ofsetleri korunarak
    ilerletilir (`geo.AxisXY`, `Targets.with_lanes`). Diğerleri düz çizgide ilerletilir. Hedefler reaktif değildir;
    bu bir varsayımdır.
25. **"Uygun seçenek yok" ne demek?** Hiçbir aday ufuk boyunca zorlayıcı koşulları sağlamıyor demektir (danışma modunda: karaya oturmayan aday yok). Bu durum gizlenmez:
    `no_admissible_action` kaydedilir ve en az kötü aday seçilir (karaya oturmayan, en büyük payı olan).
26. **COLREG?** Eşit sapmada sancak tercih edilir (`port_penalty`, Kural 14/15/17(c) yaklaşımı). Tam COLREG uyumu
    iddia edilmez.

## E. Harita ve metrikler
27. **Karaya oturma nasıl kontrol ediliyor?** Adım segmentleri resmî `adim_kontrol` ile denetlenir, yalnızca uç noktalar
    değil (`test_grounding_counts_segments_not_only_endpoints`). DRVAL2 ≤ 10 m sığ kabul edilir.
28. **Harita kapsamı dışı?** Bilinmiyor sayılır, asla güvenli sayılmaz (`test_raster_unknown_outside_coverage_is_not_safe`).
29. **Köprü açıklığı?** Haritada köprü poligonları var ama yükseklik verisi yok. Açıklık iddiası yapılmaz.
30. **CPA'ların farkı ne?**
    - Karar anı doğrusal CPA (`runner.cpa_linear`).
    - Kalkanın öngörülen ayrım payı (eksen boyunca tahmin − d_crit).
    - Değerlendirme amaçlı gerçek ayrım (tam trafik kaydıyla, karar için kullanılmaz).
    - Temas vekili (d < L/2 + Lt/2, kaba).

    Hepsi resmî değildir ve ayrı ayrı etiketlenir.
31. **Risk 1.00 olasılık mı?** Hayır. Eski kaptan panelindeki risk, alan tabanlı bir sezgisel puandır; olasılık değildir.
    Sabit %52 "güven" değeri sabitlerin çarpımıydı. Kaldırıldı ve "veri göstergeleri · kalibre değil" diye etiketlendi.
32. **Temel çizgi nedir?** Resmî eksenin başlangıç hızıyla saf takibi: trafik farkındalığı ve model yoktur
    (`runner`, baseline dalı). Aynı başlangıç koşulları ve aynı metrik kodu kullanılır.
33. **Kayıtlı iz neden karaya oturabiliyor?** Ham AIS anten konumu ve gürültüsü, resmî sığ alan sınırına değebilir.
    Bu bir ölçüm sonucudur ve gizlenmez.
34. **acik_03 kayıtlı izindeki 140 s boşluk?** Eski kod boşlukta izin sonuna atlıyordu (sahte "tamamlandı").
    Düzeltildi: doğrusal köprüleme yapılıyor ve işaretleniyor
    (`test_recorded_track_gap_is_bridged_not_teleported`).

## F. Yarışma günü
35. **Yeni senaryo gelince?** Arayüzde "Senaryo yükle" ya da `cli run <dosya> --policy ai` kullanılır. Doğrulama
    başarısızsa açık hata verilir. Var olan dosyanın üzerine yazılmaz.
36. **Final şeması farklıysa?** `parse_scenario` uyarı ya da hata verir. Uyarlayıcı `scenario.py` içine eklenir ve
    gerçek şekilden bir örnekle test edilir (AGENTS.md kuralı).

## Resmî kurallar (2026-12-12 akşamı) ile ilgili sorular

**S: Çarpışmayı nasıl tanımlıyorsunuz?**
C: Resmî tanım şöyle:
- T anında her trafik gemisinin [T−180 s, T] içindeki son kaydı (dosya sırasına göre) seçilir.
- Seçilen kayıtta SOG/COG eksik ya da geçersizse gemi dışlanır; daha eski kayda düşülmez.
- Seçilen kayıt resmî `ilerlet` ile T anına taşınır.
- Tankere 50 m'den yakınsa çarpışma sayılır.

Kod: `official/rules.py · OfficialTraffic, safety_report`. Testler: `test_official_traffic_*`.

**S: Kalkan kararı mı veriyor?**
C: Hayır.
- Rota ve hız önerisini model verir.
- Kalkan yalnız şu durumlarda öneriyi değiştirir:
  - 4 adım içinde 80 m'den (50 m + 30 m VARSAYIM payı) yakın geçiş öngörülürse,
  - kara veya DRVAL2 ≤ 10 alanına girilecekse,
  - kapsam dışına çıkılacaksa.
- Bu durumda öneriye en yakın uygun seçeneği uygular.
- Ham karar ve uygulanan karar ayrı ayrı kaydedilir.
- Test kümesinde müdahale oranı %2,4'tür.

**S: Kalkan taklidi bozmuyor mu?**
C: Biraz bozuyor: rota hatası 83,6 m'den 90,4 m'ye çıkıyor. Buna karşılık çarpışmalı geçiş 8'den 3'e iniyor (56 test
geçişi). Çarpışma 1–3 kriterlerini geçersiz kıldığı için bu dengeyi bilinçli seçtik.

**S: Açık senaryolardaki puanlarınız ne?**
C: Kendi hesapladığımız yerel tahminler var (SON_CIKTI_TR.md §3). Bunlar jüri puanı değildir. Açık senaryolar üzerinde
hiçbir ayar yapılmadı.

**S: CPA/TCPA nasıl hesaplanıyor?**
C: Kurallardaki teğet düzlem tanımıyla hesaplanıyor: R = 6371008.8 m; bağıl hız 0 ise TCPA = 0; negatif TCPA korunur.
Kenar durumları birim testlidir. Çıktı `cpa_<id>.csv` dosyasına yazılır.
