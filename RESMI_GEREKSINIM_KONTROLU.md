# Resmî gereksinim kontrolü (EGETHON 2026 — paket_v1_kalan)

**Önemli:** README şöyle diyor: "Görev, senaryo dosyasının alanları, CPA/TCPA tanımı, teslim biçimi ve puanlama
kurallar belgesindedir". **Bu kurallar belgesi bize verilmedi** (Desktop/Downloads ve paket içinde arandı, bulunamadı).
Bu yüzden:
- Resmî puan **hesaplanmaz** (`official_score = None`, gerekçe notuyla).
- Teslim biçimi **GEÇİCİDİR** (`export` → CSV + meta.json). Kurallar belgesi gelince bu biçim uyarlanmalıdır.
- CPA/TCPA'nın resmî tanımı bilinmiyor. Klasik doğrusal CPA kullanılıyor ve "resmî değil" diye etiketleniyor.
  Eşikler (2 nm, 180 s) senaryo dosyasındaki `cpa_kontrol` alanından okunur.

Durum: ✅ karşılandı · ⚠️ kısmen / varsayımlı · ❌ karşılanmadı / belge yok

| # | Kaynak (paket) | Gereksinim | Durum | Uygulama (dosya · fonksiyon) | Doğrulama |
|---|---|---|---|---|---|
| R1 | README | Senaryo alanları dosyadan okunur; `adim_sn`, `fizik`, `bitis`, `cpa_kontrol` sabit kodlanmaz | ✅ | `official/scenario.py · parse_scenario, Scenario` | `test_official_steps_limits_and_scenario_values` (adim_sn=20 ile) |
| R2 | README | Final senaryolarda zaman başlangıca görelidir | ✅ | `Scenario.t0_ts`, `runner.run_scenario` (sim t = s) | `test_timeout_and_completion` |
| R3 | README | Aynı (gemi, ts) yinelenmesinde dosyadaki son kayıt geçerlidir | ✅ | `scenario.CausalTraffic` (sıra + son kayıt) | `test_duplicate_timestamp_last_record_wins` |
| R4 | README | `gercek_iz` ~10 s ham kayıttır; teslim 30 s adımlarla yapılır | ✅ | `Scenario.recorded` (yalnız değerlendirme), adım = `adim_sn` | `test_missing_gercek_iz_runs_and_recorded_refused` |
| R5 | README / bogaz.py | Hareket resmî `ilerlet` ile hesaplanır | ✅ | `package.OfficialPackage.ilerlet` (değiştirilmeden import) | `test_geodesic_movement_uses_official_ilerlet` |
| R6 | bogaz.py | `s_e` birkaç bin satırlık parçalarla çağrılır; e sancak tarafına (kuzeye seyirde) pozitiftir | ✅ | `geo.Axis.s_e` (2000'lik parçalar) | dataset üretimi |
| R7 | harita_kontrol.py | Karaya oturma = resmî `HaritaKontrol` (sig_su_m=10, DRVAL2 ≤ 10). Nokta değil, segment kontrolü yapılır | ✅ | `package.hk`, `runner.evaluate` → `karaya_oturma_adimi` | `test_grounding_counts_segments_not_only_endpoints` |
| R8 | harita_kontrol.py | Kapsam dışı = bilinmiyor (güvenli değil) | ✅ | `safety.Shield.ground_first` (kapsam_disi = ihlal), `geo.ForbiddenRaster` | `test_map_coverage_flag`, `test_raster_unknown_outside_coverage_is_not_safe` |
| R9 | senaryo `fizik` | Rota değişimi/adım, hız değişimi/adım, min/maks hız sınırları | ✅ | `safety.clip_action` (en kısa açı) | `test_angular_wraparound_and_course_limit`, `test_speed_limits` |
| R10 | senaryo `bitis` | Çıkış enlemi ya da maks süre ile bitiş | ✅ | `runner.run_scenario` | `test_timeout_and_completion` |
| R11 | senaryo `cpa_kontrol` | CPA eşiği ve kayıt yaşı sınırı | ⚠️ | `runner.cpa_linear`, `CausalTraffic(max_age_s)` — resmî tanım bilinmiyor | `test_cpa_tcpa_head_on` |
| R12 | (genel) | Gelecek trafik ve `gercek_iz` karar girdisi olmaz | ✅ | `CausalTraffic.snapshot` (ts ≤ t) | `test_future_data_leakage_regression`, `test_snapshot_never_returns_future_or_stale_records` |
| R13 | (genel) | Açık senaryo geçişleri ve çakışan zaman pencereleri eğitimden dışlanır | ✅ | `dataset.make_split, open_scenario_windows` | `split_d2.csv` (3 açık + 7 çakışma dışlandı) |
| R14 | (genel) | Kararları eğitilmiş model verir; kalkan yalnızca sınırlar ve gerekçeyi kaydeder | ✅ | `model.Policy`, `safety.Shield.decide` (override + reason) | `test_model_artifact_loads_and_infers` |
| R15 | (genel) | Çalışma anında ağ kullanılmaz | ✅ | yerel model + yerel harita | `test_trained_ai_runs_offline_with_network_blocked`, `tools/e2e_ui.py` |
| R16 | kurallar belgesi | Puanlama formülü | ❌ | **belge yok**, hesaplanmaz | — |
| R17 | kurallar belgesi | Teslim dosya biçimi | ❌ / ⚠️ | `runner.export_trajectory` → GEÇİCİ CSV + meta | `cli export` |
| R18 | kurallar belgesi | Resmî CPA/TCPA tanımı | ❌ / ⚠️ | doğrulamalı CPA, "resmî değil" etiketli | — |
| R19 | veri | `veri_hatasi` işaretli geçişler | ✅ | `dataset.make_split` (3 geçiş dışlandı) | `split_d2.csv` |
| R20 | harita | Köprü açıklığı / hava yüksekliği | ❌ | Haritada BRIDGE poligonu var, açıklık verisi yok. İddia edilmez | — |

Yarışma günü (v1.1/final) yapılacaklar:
1. `python -m marevia.official.cli info` → paket parmak izi ve istatistikler.
2. Yeni senaryo dosyası arayüzde "Senaryo yükle" ile ya da `cli run` ile koşulur. Bilinmeyen `format_surumu` uyarı üretir.
3. Kurallar belgesi gelirse R16–R18 güncellenir: puan hesabı yalnızca belgedeki formülle eklenir.
