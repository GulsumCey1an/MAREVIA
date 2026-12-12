"""Gövde geometrisi tanısı (YEREL mühendislik ölçümü; resmî puan değildir).

Resmî çarpışma kuralı (kontrol.py `en_yakin_gemi`) yalnızca konum NOKTALARI arasındaki mesafeye bakar (< 50 m).
Bu araç aynı hedef seçimini (son 180 sn'deki son kayıt, geçerli SOG/COG, ilerlet ile adım zamanına taşıma)
kullanarak ek olarak şunları ölçer:
  * merkez mesafesi (resmî ölçüyle aynı; doğrulama için),
  * yönlendirilmiş dikdörtgen GÖVDE aralığı (boy × genişlik; yön: kendi gemi COG, hedef heading yoksa COG),
  * adımlar arası süpürülen yol (5 sn alt adım; kendi gemi iki adım arasında doğrusal, hedef ilerlet),
  * mühendislik güvenlik alanı ihlali (dikdörtgen; RESMÎ DEĞİL, yasal mesafe DEĞİL).
Varsayım: AIS anten ofseti (to_bow/to_stern…) veride YOK → referans nokta gövde merkezi kabul edilir; bu belirsizlik
raporda ayrıca yazılır. Boyu bilinmeyen hedefler gövde hesabından çıkarılır ve sayılır.

Kullanım: python tools/govde_tani.py --cikti <cikti_klasoru> [--senaryolar <finaller>] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from marevia.official.package import find_package_dir  # noqa: E402

R = 6371008.8
KN = 1852.0 / 3600.0


def alan_kenarlari(L: float, B: float, sog_kn: float) -> tuple[float, float, float]:
    """Mühendislik alanı (gövde merkezinden): ileri, geri, yan yarı-genişlik (m). Resmî değildir."""
    ileri = L / 2 + max(0.5 * L, 60.0 * sog_kn * KN)   # yarım boy ya da 1 dk'lık yol, hangisi büyükse
    geri = L / 2 + 0.25 * L
    yan = B / 2 + max(B, 0.25 * L)
    return ileri, geri, yan


def dikdortgen(x: float, y: float, yon_deg: float, ileri: float, geri: float, yan: float) -> Polygon:
    a = math.radians(yon_deg)
    ux, uy = math.sin(a), math.cos(a)          # pruva yönü (doğu, kuzey)
    vx, vy = math.cos(a), -math.sin(a)         # sancak yönü
    pts = [(x + ux * f + vx * s, y + uy * f + vy * s) for f, s in ((ileri, yan), (ileri, -yan), (-geri, -yan), (-geri, yan))]
    return Polygon(pts)


def tani(senaryo: Path, iz_csv: Path, ilerlet) -> dict:
    s = json.loads(senaryo.read_text(encoding="utf-8"))
    L0, B0 = float(s["gemi"]["length_m"]), float(s["gemi"]["beam_m"])
    tr = pd.DataFrame(s["trafik"])
    for c in ("ts", "track_id", "lat", "lon", "sog", "cog", "heading", "length_m", "beam_m"):
        tr[c] = pd.to_numeric(tr[c], errors="coerce")
    tr = tr.dropna(subset=["ts", "track_id", "lat", "lon"])
    tr = tr[(tr.lat.abs() <= 90) & (tr.lon.abs() <= 180)].sort_values("ts", kind="mergesort").reset_index(drop=True)
    yas = s["cpa_kontrol"]["kayit_yasi_max_sn"]
    iz = pd.read_csv(iz_csv)
    t = tr.ts.values
    out = {"senaryo": s["senaryo_id"], "adim": len(iz), "min_merkez_m": None, "min_govde_aralik_m": None, "govde_cakisma_adim": [],
           "min_supurulen_merkez_m": None, "min_supurulen_govde_m": None, "supurulen_cakisma_aralik": [],
           "alan_ihlal_adim": 0, "boyu_bilinmeyen_hedef": set(), "en_kotu": None}
    mins = {"m": 1e9, "g": 1e9, "sm": 1e9, "sg": 1e9}

    def hedefler(T):
        w = tr.iloc[np.searchsorted(t, T - yas, side="left"): np.searchsorted(t, T, side="right")].drop_duplicates("track_id", keep="last")
        return w[w.sog.notna() & w.cog.notna() & (w.sog < 102.2) & (w.cog < 360)]

    def olc(lat0, lon0, cog0, sog0, T, w, adim_etiket, supurulen=False):
        if w.empty:
            return
        hlat, hlon = ilerlet(w.lat.values, w.lon.values, w.cog.values, w.sog.values, T - w.ts.values)
        dx = np.radians(np.asarray(hlon, float) - lon0) * R * math.cos(math.radians(lat0))
        dy = np.radians(np.asarray(hlat, float) - lat0) * R
        d = np.hypot(dx, dy)
        own = dikdortgen(0, 0, cog0, L0 / 2, L0 / 2, B0 / 2)
        dom = dikdortgen(0, 0, cog0, *alan_kenarlari(L0, B0, sog0))
        alan_ihlal = False
        for j in np.where(d < 600)[0]:
            r = w.iloc[j]
            if not (r.length_m > 0 and r.beam_m > 0):
                out["boyu_bilinmeyen_hedef"].add(int(r.track_id))
                continue
            yon = r.heading if (pd.notna(r.heading) and 0 <= r.heading < 360) else r.cog
            hp = dikdortgen(dx[j], dy[j], yon, r.length_m / 2, r.length_m / 2, r.beam_m / 2)
            g = own.distance(hp)
            alan_ihlal |= dom.intersects(hp)
            key = "sg" if supurulen else "g"
            if g < mins[key]:
                mins[key] = g
                if not supurulen:
                    out["en_kotu"] = {"adim": adim_etiket, "track_id": int(r.track_id), "merkez_m": round(float(d[j]), 1), "govde_aralik_m": round(g, 1),
                                      "hedef_boy_m": float(r.length_m), "hedef_yon_kaynak": "heading" if yon == r.heading else "cog"}
            if g == 0:
                (out["supurulen_cakisma_aralik"] if supurulen else out["govde_cakisma_adim"]).append((adim_etiket, int(r.track_id)))
        k = "sm" if supurulen else "m"
        mins[k] = min(mins[k], float(d.min()))
        if alan_ihlal and not supurulen:
            out["alan_ihlal_adim"] += 1

    rows = list(iz.itertuples(index=False))
    for i, r in enumerate(rows):
        olc(r.lat, r.lon, r.cog, r.sog, r.ts, hedefler(r.ts), i)
        if i == 0:
            continue
        p = rows[i - 1]
        for f in np.arange(5, 30, 5) / 30.0:     # adım içi alt örnekler (uçlar zaten ölçüldü)
            T = p.ts + f * (r.ts - p.ts)
            olc(p.lat + f * (r.lat - p.lat), p.lon + f * (r.lon - p.lon), r.cog, r.sog, T, hedefler(T), f"{i - 1}-{i}", supurulen=True)
    out["min_merkez_m"] = round(mins["m"], 1)
    out["min_govde_aralik_m"] = round(mins["g"], 1) if mins["g"] < 1e9 else None
    out["min_supurulen_merkez_m"] = round(min(mins["sm"], mins["m"]), 1)
    out["min_supurulen_govde_m"] = round(min(mins["sg"], mins["g"]), 1) if min(mins["sg"], mins["g"]) < 1e9 else None
    out["boyu_bilinmeyen_hedef"] = len(out["boyu_bilinmeyen_hedef"])
    out["govde_cakisma_adim_sayisi"] = len({a for a, _ in out["govde_cakisma_adim"]})
    out["govde_cakisma_adim"] = out["govde_cakisma_adim"][:10]
    out["supurulen_cakisma_aralik"] = out["supurulen_cakisma_aralik"][:10]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--senaryolar")
    ap.add_argument("--json")
    a = ap.parse_args()
    pkg = find_package_dir()
    sys.path.insert(0, str(pkg / "kod"))
    from bogaz import ilerlet  # noqa: E402
    sdir = Path(a.senaryolar) if a.senaryolar else pkg / "finaller"
    res = []
    for iz in sorted(Path(a.cikti).glob("iz_*.csv")):
        sid = iz.stem[3:]
        r = tani(sdir / f"{sid}.json", iz, ilerlet)
        res.append(r)
        print(f"{sid}: merkez min {r['min_merkez_m']} m · gövde aralığı min {r['min_govde_aralik_m']} m · gövde çakışma adımı "
              f"{r['govde_cakisma_adim_sayisi']} · süpürülen merkez min {r['min_supurulen_merkez_m']} m / gövde {r['min_supurulen_govde_m']} m · "
              f"alan ihlali {r['alan_ihlal_adim']} adım · boyu bilinmeyen hedef {r['boyu_bilinmeyen_hedef']}")
    if a.json:
        Path(a.json).write_text(json.dumps({"not": __doc__.split("\n")[0], "anten_ofseti": "veride yok; referans = gövde merkezi varsayımı",
                                            "alan_tanimi": "ileri L/2+max(L/2, 1 dk yol), geri 0.75L, yan B/2+max(B, L/4) — mühendislik, resmî değil",
                                            "senaryolar": res}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
