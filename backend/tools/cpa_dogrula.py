"""Bağımsız CPA/TCPA doğrulayıcı (kriter 5) — kurallar §8.4 metninden sıfırdan yazıldı, marevia.official.rules
kodunu KULLANMAZ. Teslim edilen iz_<id>.csv'den referans tabloyu hesaplar, cpa_<id>.csv ile karşılaştırır.

    python tools/cpa_dogrula.py <senaryo_klasoru> <cikti_klasoru> [--json rapor.json]

Kapsama = referans (ts, track_id) satırlarından dosyada bulunanların oranı; doğruluk = bulunanlardan
|ΔCPA| ≤ 0,02 nm ve |ΔTCPA| ≤ max(10 sn, %5·|TCPA_ref|) olanların oranı; yerel kriter-5 tahmini = 5·kapsama·doğruluk.
Bu bir YEREL tahmindir; resmî puanlayıcı değildir.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

R = 6371008.8
NM = 1852.0
KN = 1852.0 / 3600.0


def _ilerlet_fn(pkg: Path):
    sys.path.insert(0, str(pkg / "kod"))
    sys.dont_write_bytecode = True
    from bogaz import ilerlet  # resmî, değiştirilmemiş
    return ilerlet


def referans(s: dict, iz: pd.DataFrame, ilerlet) -> pd.DataFrame:
    tr = pd.DataFrame(s["trafik"])
    tr = tr[["track_id", "ts", "lat", "lon", "sog", "cog"]].copy()
    tr = tr[pd.to_numeric(tr.lat, errors="coerce").abs().le(90) & pd.to_numeric(tr.lon, errors="coerce").abs().le(180)]
    tr["_sira"] = np.arange(len(tr))                      # dosya sırası: aynı ts'de sonraki kayıt kazanır
    tr = tr.sort_values(["ts", "_sira"], kind="mergesort")
    yas = float(s["cpa_kontrol"]["kayit_yasi_max_sn"])
    yaricap = float(s["cpa_kontrol"]["yaricap_nm"]) * NM
    out = []
    ts_arr = tr.ts.to_numpy(float)
    for T, lat0, lon0, cog0, sog0 in iz[["ts", "lat", "lon", "cog", "sog"]].itertuples(index=False):
        lo, hi = np.searchsorted(ts_arr, T - yas, "left"), np.searchsorted(ts_arr, T, "right")
        w = tr.iloc[lo:hi].groupby("track_id", sort=False).tail(1)
        w = w[w.sog.notna() & w.cog.notna()]
        w = w[(w.sog.astype(float) < 102.2) & (w.cog.astype(float) < 360.0)]
        if w.empty:
            continue
        la, lo_ = ilerlet(w.lat.to_numpy(float), w.lon.to_numpy(float), w.cog.to_numpy(float), w.sog.to_numpy(float),
                          T - w.ts.to_numpy(float))
        la, lo_ = np.asarray(la, float), np.asarray(lo_, float)
        rx = np.radians(lo_ - lon0) * R * math.cos(math.radians(lat0))
        ry = np.radians(la - lat0) * R
        c = np.radians(w.cog.to_numpy(float)); v = w.sog.to_numpy(float) * KN
        oc = math.radians(cog0); ov = sog0 * KN
        vx = v * np.sin(c) - ov * math.sin(oc)
        vy = v * np.cos(c) - ov * math.cos(oc)
        rng = np.hypot(rx, ry)
        v2 = vx * vx + vy * vy
        tcpa = np.where(v2 == 0, 0.0, -(rx * vx + ry * vy) / np.where(v2 == 0, 1, v2))
        tp = np.maximum(0.0, tcpa)
        cpa = np.where(v2 == 0, rng, np.hypot(rx + vx * tp, ry + vy * tp)) / NM
        m = rng <= yaricap
        for tid, cc, tt, rr in zip(w.track_id.to_numpy()[m], cpa[m], tcpa[m], rng[m]):
            out.append((int(round(T)), int(tid), float(cc), float(tt), float(rr)))
    return pd.DataFrame(out, columns=["ts", "track_id", "cpa_ref", "tcpa_ref", "mesafe_m"])


def karsilastir(ref: pd.DataFrame, cpa: pd.DataFrame) -> dict:
    c = cpa.copy()
    c["ts"] = c.ts.round().astype("int64"); c["track_id"] = c.track_id.round().astype("int64")
    c = c.drop_duplicates(["ts", "track_id"], keep="first")
    m = ref.merge(c, on=["ts", "track_id"], how="left")
    bulundu = m.cpa_nm.notna()
    dc = (m.cpa_nm - m.cpa_ref).abs()
    dt = (m.tcpa_sn - m.tcpa_ref).abs()
    tol_t = np.maximum(10.0, 0.05 * m.tcpa_ref.abs())
    dogru = bulundu & (dc <= 0.02) & (dt <= tol_t)
    n = len(ref)
    kap = float(bulundu.mean()) if n else 1.0
    dog = float(dogru.sum() / max(1, bulundu.sum())) if n else 1.0
    fazla = len(c.merge(ref[["ts", "track_id"]], on=["ts", "track_id"], how="left", indicator=True).query("_merge=='left_only'"))
    return {"referans_satir": n, "dosya_satir": int(len(cpa)), "bulunan": int(bulundu.sum()), "dogru": int(dogru.sum()),
            "fazla_satir": int(fazla), "kapsama": round(kap, 6), "dogruluk": round(dog, 6),
            "max_hata_cpa_nm": float(dc[bulundu].max()) if bulundu.any() else 0.0,
            "max_hata_tcpa_sn": float(dt[bulundu].max()) if bulundu.any() else 0.0,
            "yerel_kriter5_tahmini": round(5 * kap * dog, 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("senaryolar"); ap.add_argument("cikti")
    ap.add_argument("--paket", help="bogaz.py için resmî paket kökü (varsayılan: senaryo klasörünün üstü)")
    ap.add_argument("--json")
    a = ap.parse_args()
    sdir, cdir = Path(a.senaryolar), Path(a.cikti)
    pkg = Path(a.paket) if a.paket else sdir.resolve().parent
    ilerlet = _ilerlet_fn(pkg)
    rapor = {}
    for f in sorted(sdir.glob("*.json")) if sdir.is_dir() else [sdir]:
        s = json.loads(f.read_text(encoding="utf-8"))
        sid = s["senaryo_id"]
        izp, cpp = cdir / f"iz_{sid}.csv", cdir / f"cpa_{sid}.csv"
        if not izp.exists() or not cpp.exists():
            rapor[sid] = {"hata": "iz ya da cpa dosyası yok"}; continue
        iz = pd.read_csv(izp)
        cut = np.flatnonzero(iz.lat.to_numpy() >= s["bitis"]["cikis_enlemi"])
        if len(cut):
            iz = iz.iloc[: cut[0] + 1]
        ref = referans(s, iz, ilerlet)
        r = karsilastir(ref, pd.read_csv(cpp))
        r["adim"] = int(len(iz)); r["adim_kapsanan"] = int(ref.ts.nunique())
        r["min_mesafe_m"] = float(ref.mesafe_m.min()) if len(ref) else None
        rapor[sid] = r
        print(f"{sid}: ref {r['referans_satir']} satır · kapsama {r['kapsama']:.4f} · doğruluk {r['dogruluk']:.4f} · "
              f"maks |ΔCPA| {r['max_hata_cpa_nm']:.2e} nm · maks |ΔTCPA| {r['max_hata_tcpa_sn']:.2e} sn · "
              f"yerel K5 tahmini {r['yerel_kriter5_tahmini']}")
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps({"not": "YEREL bağımsız doğrulama (kurallar §8.4); resmî puan değildir",
                                            "senaryolar": rapor}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
