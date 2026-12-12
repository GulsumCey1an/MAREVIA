"""Final sonuç tablosu: teslim çıktılarından (cikti/) ve ORİJİNAL kontrol.py raporundan 7 finalin güvenlik ve CPA özeti.

    python tools/final_ozet.py --cikti <teslim/MAREVIA/cikti> [--ornek <örnek kaptan cikti klasörü>]

kontrol.py'nin "biçim hatası yok" satırı çarpışmasız tamamlama KANITI DEĞİLDİR: her senaryonun bloğu ayrıştırılır
(çıkış, fizik, karaya oturma, 50 m altı, 1-3 puanlanır mı). CPA doğruluğu ayrıca tools/cpa_dogrula.py ile hesaplanır.
Çıktı: data/derived/final_sonuclari.json (+ .md)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.dont_write_bytecode = True


def parse_kontrol(txt: str) -> dict:
    out, cur = {}, None
    for line in txt.splitlines():
        m = re.match(r"=== (\S+) ===", line.strip())
        if m:
            cur = out.setdefault(m.group(1), {"satirlar": [], "hata": False}); continue
        if cur is None:
            continue
        L = line.strip(); cur["satirlar"].append(L)
        if L.startswith("HATA"):
            cur["hata"] = True
        if m := re.match(r"iz: (\d+) adım, çıkış (\S+)", L):
            cur["adim"] = int(m.group(1)); cur["cikis"] = m.group(2) == "var"
        if L.startswith("fizik:"):
            cur["fizik_ihlal_adim"] = 0
        if m := re.match(r"UYARI fizik ihlali (\d+) adımda", L):
            cur["fizik_ihlal_adim"] = int(m.group(1))
        if m := re.match(r"karaya oturma: (\d+) adım", L):
            cur["karaya_oturma_adim"] = int(m.group(1))
        if m := re.match(r"en yakın geçiş: (\d+) m \(adım (\d+), track_id (\d+)\)", L):
            cur["en_yakin_m"] = int(m.group(1)); cur["en_yakin_adim"] = int(m.group(2)); cur["en_yakin_track"] = int(m.group(3))
        if m := re.match(r"UYARI çarpışma \(50 m altı\) (\d+) adımda", L):
            cur["carpisma_adim"] = int(m.group(1))
        if L.startswith("1-3. maddeler:"):
            cur["kriter_1_3"] = L.split(":", 1)[1].strip()
        if m := re.match(r"cpa: (\d+) satır, (\d+) adımda", L):
            cur["cpa_satir"] = int(m.group(1)); cur["cpa_adim"] = int(m.group(2))
    for v in out.values():
        v.setdefault("carpisma_adim", 0)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--ornek", help="örnek kaptan (ornek/calistir.py) çıktı klasörü; kontrol_raporu.txt içermeli")
    ap.add_argument("--cpa", help="tools/cpa_dogrula.py --json çıktısı")
    ap.add_argument("--teslim-ozeti", help="cikti/rapor/teslim_ozeti.json (varsayılan)")
    ap.add_argument("--out", default=str(ROOT / "data" / "derived" / "final_sonuclari.json"))
    a = ap.parse_args()
    from marevia.official.package import get_package
    from marevia.official.statik import advisor
    pkg = get_package()
    cik = Path(a.cikti)
    kr = parse_kontrol((cik / "kontrol_raporu.txt").read_text(encoding="utf-8"))
    ornek = parse_kontrol((Path(a.ornek) / "kontrol_raporu.txt").read_text(encoding="utf-8")) if a.ornek else {}
    cpa = json.loads(Path(a.cpa).read_text(encoding="utf-8"))["senaryolar"] if a.cpa else {}
    ozet_p = Path(a.teslim_ozeti) if a.teslim_ozeti else cik / "rapor" / "teslim_ozeti.json"
    tozet = json.loads(ozet_p.read_text(encoding="utf-8")) if ozet_p.exists() else {}
    rows = []
    for f in pkg.final_files():
        sc = json.loads(f.read_text(encoding="utf-8")); sid = sc["senaryo_id"]
        iz = pd.read_csv(cik / f"iz_{sid}.csv")
        loc = json.loads((cik / "rapor" / f"marevia_{sid}.json").read_text(encoding="utf-8"))
        o = loc["kurallar_yerel"]; k = kr.get(sid, {})
        traj = [{"t": float(r.ts), "lat": r.lat, "lon": r.lon, "cog": r.cog, "sog": r.sog} for r in iz.itertuples()]
        st = advisor(pkg, traj, sc["gemi"].get("draft_m"))["ozet"]
        e = pkg.eksen.s_e(iz.lat.to_numpy(), iz.lon.to_numpy())[1]
        row = {"senaryo_id": sid, "gemi": sc["gemi"], "calisma_sn": loc["sure_sn"], "adim": int(len(iz) - 1),
               "tamamlama_sn": float(iz.ts.iloc[-1] - sc["t0_ts"]), "ort_hiz_kn": round(float(iz.sog.mean()), 2),
               "ort_abs_e_m": round(float(np.mean(np.abs(e))), 1), "ort_e_m": round(float(np.mean(e)), 1),
               "yerel": {"carpisma_adim": o["collision_steps"], "min_ayrim_m": round(o["min_official_separation_m"], 1),
                         "karaya_oturma_adim": o["grounding_steps"], "cikis": o["reached_exit"], "gecerli_1_3": o["valid_for_criteria_1_3"],
                         "kalkan_mudahale_orani": (loc.get("kurallar_yerel") or {}).get("override_rate")},
               "resmi_kontrol": {kk: vv for kk, vv in k.items() if kk != "satirlar"},
               "cpa_dogrulama": cpa.get(sid), "statik": st}
        if sid in ornek:
            row["ornek_kaptan_resmi_kontrol"] = {kk: vv for kk, vv in ornek[sid].items() if kk != "satirlar"}
        rows.append(row)
    g = {"senaryo": len(rows),
         "resmi_hepsi_puanlanir": all(r["resmi_kontrol"].get("kriter_1_3") == "puanlanır" for r in rows),
         "toplam_carpisma_adim": sum(r["resmi_kontrol"].get("carpisma_adim", 0) for r in rows),
         "toplam_karaya_oturma": sum(r["resmi_kontrol"].get("karaya_oturma_adim", 0) for r in rows),
         "toplam_fizik": sum(r["resmi_kontrol"].get("fizik_ihlal_adim", 0) for r in rows),
         "min_ayrim_m": min(r["resmi_kontrol"].get("en_yakin_m", 1e9) for r in rows),
         "max_calisma_sn": max(r["calisma_sn"] for r in rows)}
    if ornek:
        g["ornek_kaptan_carpismali_final"] = sum(1 for v in ornek.values() if v.get("carpisma_adim", 0) > 0)
    rep = {"not": "Final senaryolarında gerçek iz YOK: 1–3 puanı hesaplanamaz. Güvenlik değerleri orijinal kontrol.py raporundan; "
                  "CPA doğruluğu bağımsız yerel doğrulayıcıdan (kurallar §8.4).",
           "genel": g, "determinizm": tozet.get("determinizm"), "model": (tozet.get("parmak_izi") or {}).get("model"),
           "model_sha256": (tozet.get("parmak_izi") or {}).get("model_sha256"), "senaryolar": rows}
    Path(a.out).write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    md = ["| Final | Gemi (boy/su çekimi) | Çalışma | Bitiş | Çıkış | Fizik | Karaya | <50 m | Min ayrım | CPA kapsama/doğruluk | Statik min kara/sığlık | kontrol.py 1–3 | Örnek kaptan |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        k = r["resmi_kontrol"]; c = r["cpa_dogrulama"] or {}; o = r.get("ornek_kaptan_resmi_kontrol") or {}
        md.append(f"| {r['senaryo_id']} | {r['gemi']['length_m']:.0f} m / {r['gemi']['draft_m']} m | {r['calisma_sn']:.0f} sn | "
                  f"{r['tamamlama_sn']:.0f} sn | {'var' if k.get('cikis') else 'YOK'} | {k.get('fizik_ihlal_adim')} | {k.get('karaya_oturma_adim')} | "
                  f"{k.get('carpisma_adim')} | {k.get('en_yakin_m')} m | {c.get('kapsama', '—')} / {c.get('dogruluk', '—')} | "
                  f"{r['statik']['min_kara_m']:.0f} / {r['statik']['min_sig_m']:.0f} m | {k.get('kriter_1_3')} | "
                  f"{o.get('en_yakin_m', '—')} m, <50 m: {o.get('carpisma_adim', '—')} |")
    Path(a.out).with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md)); print(json.dumps(g, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
