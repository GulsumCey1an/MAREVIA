"""MAREVIA — bağımsız yarışma çalıştırıcısı (çevrimdışı, deterministik).

Kullanım:
    python kod/calistir.py finaller/<senaryo_id>.json cikti
    python kod/calistir.py finaller/ cikti            (klasördeki tüm .json senaryolar)

Üretilen dosyalar (UTF-8, virgül ayraçlı, ondalık nokta):
    cikti/iz_<senaryo_id>.csv   sütunlar: t,ts,lat,lon,cog,sog   (0. adım = baslangic; ilk çıkış adımında biter)
    cikti/cpa_<senaryo_id>.csv  sütunlar: ts,track_id,cpa_nm,tcpa_sn
    cikti/rapor/marevia_<senaryo_id>.json   yerel güvenlik/kural raporu (resmî kontrol değildir)

Rota ve hız kararlarını eğitilmiş model (kod/veri_kok/derived/official_ml/models) verir; güvenlik kalkanı yalnızca
fizik / çarpışma (<50 m) / karaya oturma önlemek için kısıtlar. Harici servis, internet veya LLM kullanılmaz.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

KOD = Path(__file__).resolve().parent
os.environ.setdefault("MAREVIA_DATA_DIR", str(KOD / "veri_kok"))
_pkg = sorted((KOD / "veri_kok" / "official").glob("*/kod/bogaz.py"))
if _pkg:
    os.environ.setdefault("MAREVIA_OFFICIAL_PKG", str(_pkg[-1].parent.parent))
sys.path.insert(0, str(KOD))
sys.dont_write_bytecode = True


def _num(v, nd):
    v = float(v)
    if nd == 0 and v.is_integer():
        return str(int(v))
    return f"{v:.{nd}f}"


def calistir(senaryo: Path, cikti: Path, policy: str = "ai") -> dict:
    from marevia.official.runner import run_file
    t0 = time.time()
    r = run_file(senaryo, policy, record_frames=False)
    sid = r["scenario"]["senaryo_id"]
    cikti.mkdir(parents=True, exist_ok=True)
    with open(cikti / f"iz_{sid}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "ts", "lat", "lon", "cog", "sog"])
        for i, row in enumerate(r["iz"]):  # t = adım numarası (0, 1, 2, …); ts = t0_ts + 30·t
            w.writerow([i, _num(row["ts"], 0), _num(row["lat"], 8), _num(row["lon"], 8),
                        _num(row["cog"], 6), _num(row["sog"], 6)])
    with open(cikti / f"cpa_{sid}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "track_id", "cpa_nm", "tcpa_sn"])
        for row in r["cpa"]:
            w.writerow([_num(row["ts"], 0), int(row["track_id"]), _num(row["cpa_nm"], 6), _num(row["tcpa_sn"], 3)])
    o = r["metrics"]["official_rules"]
    rep = {"senaryo_id": sid, "politika": policy, "durum": r["status"], "model": r["model"], "sure_sn": round(time.time() - t0, 1),
           "adim_sayisi": len(r["iz"]) - 1, "kurallar_yerel": o,
           "not": "Yerel kural denetimi (resmî kontrol.py değildir). Karaya oturma resmî HaritaKontrol ile hesaplanır."}
    (cikti / "rapor").mkdir(exist_ok=True)
    (cikti / "rapor" / f"marevia_{sid}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return rep


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    policy = "ai"
    if "--politika" in a:
        i = a.index("--politika"); policy = a[i + 1]; del a[i:i + 2]
    if len(a) != 2:
        print(__doc__)
        return 2
    src, out = Path(a[0]), Path(a[1])
    files = sorted(src.glob("*.json")) if src.is_dir() else [src]
    if not files:
        print(f"HATA: senaryo bulunamadı: {src}")
        return 1
    rc = 0
    for f in files:
        try:
            rep = calistir(f, out, policy)
            o = rep["kurallar_yerel"]
            print(f"{rep['senaryo_id']}: {rep['durum']} · {rep['adim_sayisi']} adım · {rep['sure_sn']} s · çarpışma adımı "
                  f"{o['collision_steps']} · karaya oturma {o['grounding_steps']} · fizik ihlali {sum(o['physical_violations'].values())}")
        except Exception as e:  # her senaryo bağımsız: biri başarısızsa diğerleri yine çalışır
            rc = 1
            print(f"HATA {f.name}: {type(e).__name__}: {e}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
