# Resmî gereksinim kontrolü (EGETHON 2026 — paket_v1_kalan)

**Güncelleme 2026-12-12 akşamı:** Kurallar metni (zamanlama, çarpışma/karaya oturma tanımları, CPA/TCPA tanımı,
teslim biçimi, kriter 1–3 formülü, temel çizgi) kullanıcı tarafından iletildi; kurallar PDF'i diskte yok. Aşağıdaki
R11 ve R16–R18 bu metne göre uygulandı; R21–R28 yeni satırlardır. Açık senaryo puanları YEREL TAHMİNDİR.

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
| R11 | kurallar + `cpa_kontrol` | Resmî CPA/TCPA: teğet düzlem R = 6371008.8 m, v = 0 → TCPA = 0, negatif TCPA korunur; 2 nm, kayıt ≤ 180 s | ✅ | `rules.cpa_tcpa`, `rules.cpa_table` | `test_official_cpa_tcpa_edge_cases` |
| R12 | (genel) | Gelecek trafik ve `gercek_iz` karar girdisi olmaz | ✅ | `CausalTraffic.snapshot` (ts ≤ t) | `test_future_data_leakage_regression`, `test_snapshot_never_returns_future_or_stale_records` |
| R13 | (genel) | Açık senaryo geçişleri ve çakışan zaman pencereleri eğitimden dışlanır | ✅ | `dataset.make_split, open_scenario_windows` | `split_d2.csv` (3 açık + 7 çakışma dışlandı) |
| R14 | (genel) | Kararları eğitilmiş model verir; kalkan yalnızca sınırlar ve gerekçeyi kaydeder | ✅ | `model.Policy`, `safety.Shield.decide` (override + reason) | `test_model_artifact_loads_and_infers` |
| R15 | (genel) | Çalışma anında ağ kullanılmaz | ✅ | yerel model + yerel harita | `test_trained_ai_runs_offline_with_network_blocked`, `tools/e2e_ui.py` |
| R16 | kurallar metni | Kriter 1–3: 5 × max(0, 1 − hata / max(temel_hata, taban)); taban 25 m, 30 s, 0.2 kn; 100 m ızgara, ilk varış | ✅ (yerel tahmin) | `rules.imitation_errors`, `rules.criteria_1_3`, `tools/kriterler.py` | `test_criteria_score_formula_and_invalidation`, `test_imitation_first_arrival_ignores_backward_motion` |
| R17 | kurallar metni | `python kod/calistir.py finaller/<id>.json cikti` → `iz_<id>.csv` (t,ts,lat,lon,cog,sog) + `cpa_<id>.csv` (ts,track_id,cpa_nm,tcpa_sn); ZIP: cikti/ kod/ video/ sunum/ | ✅ (resmî kontrol.py yarın) | `teslim_sablon/calistir.py`, `tools/teslim.py` | teslim hattı, yerel biçim denetimi, determinizm |
| R18 | kurallar metni | Trafik konumu: [T−180, T] içindeki son kayıt (dosya sırası); seçilen kayıt geçersizse gemi dışlanır; `ilerlet` ile T anına taşınır | ✅ | `rules.OfficialTraffic.at` | `test_official_traffic_*` |
| R19 | veri | `veri_hatasi` işaretli geçişler | ✅ | `dataset.make_split` (3 geçiş dışlandı) | `split_d2.csv` |
| R20 | harita | Köprü açıklığı / hava yüksekliği | ❌ | Haritada BRIDGE poligonu var, açıklık verisi yok. İddia edilmez | — |
| R21 | kurallar metni | Çarpışma = resmî trafik konumuna < 50 m | ✅ | `rules.safety_report`; kalkan kısıtı 50 m + 30 m pay (VARSAYIM) | açık senaryolar 0 çarpışma |
| R22 | kurallar metni | Karaya oturma = adım çizgisi LNDARE'ye ya da DRVAL2 ≤ 10 DEPARE'ye değer | ✅ | resmî `HaritaKontrol` | R7 testleri |
| R23 | kurallar metni | Çarpışma / karaya oturma / fizik ihlali / çıkışa ulaşamama → 1–3 geçersiz | ✅ | `rules.safety_report.valid_for_criteria_1_3` | `test_criteria_score_formula_and_invalidation` |
| R24 | kurallar metni | Adım 0 = `baslangic`; çıkışa ulaşılan ilk adımda bitiş; maks 12000 s; 30 s karar | ✅ | `rules.iz_from_trajectory`, `runner` | `test_submission_track_step0_termination_and_cpa_rows` |
| R25 | kurallar metni | Göreli (`t0_ts = 0`) ve Unix zaman damgaları | ✅ | `scenario.parse_scenario` | `test_relative_timestamps_final_format` |
| R26 | kurallar metni | Temel çizgi: 9.1 kn, atan(e / 300 m), fizik limitleri, trafik yok | ✅ (örnek uygulamayla yarın doğrulanacak) | `runner` baseline dalı | `test_official_baseline_definition` |
| R27 | kurallar metni | Resmî modda yalnız yarışma verisi (OSM / çevrim içi servis yok) | ✅ | MapView/BridgeView resmî mod; `/api/officialpkg/local` | E2E: OSM atfı yok, 0 dış istek |
| R28 | kurallar metni | Senaryo başına < 10 dk; tekrarlı çalıştırma farkı ≤ 0.000001° | ✅ | `tools/teslim.py compare_runs` | 20–27 s/senaryo, fark 0.0° |

Yarışma günü adımları: SON_CIKTI_TR.md §8–§9.
