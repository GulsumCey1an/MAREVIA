# MAREVIA — Çevrimdışı (air-gapped) çalıştırma

Çalışma anında MAREVIA **hiçbir ağ servisine ihtiyaç duymaz**. Uzak harita karosu, yazı tipi, CDN, telemetri
ve LLM/yapay zekâ API'si kullanılmaz. Rota ve hız kararlarını yerel diskteki eğitilmiş model üretir
(`data/derived/official_ml/models/`). Claude yalnızca geliştirme sırasında kullanılan bir yardımcıdır.
Çalışma anında karar vermez.

## 1. Ön koşullar (internet varken bir kez)
```powershell
scripts\setup.ps1            # .venv bağımlılıkları (backend/requirements.txt) + frontend npm ci + build
```
Gerekli yerel veriler:
- `data/official/v1_kalan/` — resmî paket (senaryolar, harita, `kod/bogaz.py`, `kod/harita_kontrol.py`), değiştirilmeden.
- `data/derived/official_ml/` — veri kümesi, yasak alan rasterı, eğitilmiş model (`models/selected.json` + `.joblib`).
- (isteğe bağlı) `data/derived/official.v1.0/ais_v1/` — tarihsel AIS replay ve anomali için.
- `backend/marevia/geo/assets/` — OSM kıyı altlığı. Repoda bulunur. Yalnızca görsel amaçlıdır.

Model yoksa şu komutlarla eğitilir (yaklaşık 20–25 dk):
```powershell
cd backend
..\.venv\Scripts\python -m marevia.official.cli dataset
..\.venv\Scripts\python -m marevia.official.cli train
```

## 2. Ağsız çalıştırma
```powershell
# Wi-Fi/Ethernet kapalı
scripts\start.ps1                     # http://127.0.0.1:8000  (arayüz + API aynı yerel sunucu)
cd backend
..\.venv\Scripts\python -m marevia.official.cli open          # 3 açık senaryo × 4 politika
..\.venv\Scripts\python -m marevia.official.cli run <senaryo.json> --policy ai
..\.venv\Scripts\python -m marevia.official.cli export <senaryo.json> <cikti.csv> --policy ai   # GEÇİCİ biçim
```

## 3. Kanıt
| Kontrol | Nasıl | Dosya |
|---|---|---|
| AI koşusu ağ olmadan | `socket.connect` engellenir, `ai` politikası tam koşulur | `backend/tests/test_official.py::test_trained_ai_runs_offline_with_network_blocked` |
| Arayüz harici istek yapmıyor | Playwright tüm harici istekleri keser ve sayar; beklenen değer 0 | `backend/tools/e2e_ui.py` ("no external network requests attempted") |
| Arayüz derlemesinde uzak adres yok | `frontend/dist` içinde `http(s)://` taraması. Yalnızca xmlns ve hata mesajı metinleri bulundu | TEST_RESULTS.md |
| Uzak karo kaynağı kaldırıldı | `MapView.tsx` içinde OSM raster kaynağı ve "çevrimiçi" düğmesi yok | `frontend/src/components/MapView.tsx` |
| Çalışma anı denetimi | `/api/officialpkg/offline`. Yalnızca yerel kontroller yapar, ağ yoklaması yoktur | `backend/marevia/api/official_routes.py` |

## 4. İnternet kullanan (yalnızca geliştirme) araçlar
- `backend/tools/fetch_basemap.py` — OSM kıyı çizgisini bir kez indirir. Çalışma anında kullanılmaz.
- `scripts/setup.ps1` — pip/npm paket kurulumu.
