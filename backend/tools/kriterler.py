"""Local estimate of official criteria 1-3 (+ safety validity) on the open scenarios, with s/e plots.

EVALUATION ONLY: gercek_iz is used here to score, never as a decision input; nothing is tuned on these results.
Scores are LOCAL ESTIMATES (official kontrol.py / jury scoring is authoritative).

Usage (from backend/):  python tools/kriterler.py [--out DIR]
Output: <out>/kriterler.json, <out>/<senaryo>_kriterler.png
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marevia.official.geo import Axis  # noqa: E402
from marevia.official.package import get_package  # noqa: E402
from marevia.official.rules import criteria_1_3, imitation_errors  # noqa: E402
from marevia.official.runner import run_file  # noqa: E402
from marevia.official.scenario import load_scenario  # noqa: E402

POLICIES = ("ai", "ai_raw", "baseline")
LABEL = {"ai": "Eğitilmiş AI + kalkan", "ai_raw": "Eğitilmiş AI (kalkansız)", "baseline": "Resmî temel çizgi (9.1 kn)",
         "real": "Gerçek iz (yalnız değerlendirme)"}
COLOR = {"ai": "#1d9e98", "ai_raw": "#8a63d2", "baseline": "#e08a4a", "real": "#222222"}


def _plot(sid: str, prof: dict, iz: dict, real: pd.DataFrame, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.5), dpi=110)
    a0, a1, a2, a3 = ax.ravel()
    a0.plot(real.lon, real.lat, color=COLOR["real"], lw=2.2, label=LABEL["real"])
    for p, d in iz.items():
        a0.plot(d.lon, d.lat, color=COLOR[p], lw=1.2, label=LABEL[p])
    a0.set_title("Rota (coğrafi)"); a0.set_xlabel("boylam"); a0.set_ylabel("enlem"); a0.set_aspect(1 / np.cos(np.radians(41.1)))
    first = True
    for p, pr in prof.items():
        s = np.asarray(pr["s_m"]) / 1000
        if first:
            a1.plot(s, pr["real"]["e"], color=COLOR["real"], lw=2.2, label=LABEL["real"])
            a2.plot(s, pr["real"]["sog"], color=COLOR["real"], lw=2.2)
            a3.plot(s, np.asarray(pr["real"]["t"]) / 60, color=COLOR["real"], lw=2.2)
            first = False
        a1.plot(s, pr["model"]["e"], color=COLOR[p], lw=1.2, label=LABEL[p])
        a2.plot(s, pr["model"]["sog"], color=COLOR[p], lw=1.2)
        a3.plot(s, np.asarray(pr["model"]["t"]) / 60, color=COLOR[p], lw=1.2)
    a1.set_title("Yanal sapma e (m) – s (km)"); a1.set_xlabel("s (km)"); a1.set_ylabel("e (m)"); a1.axhline(0, color="#999", lw=0.6)
    a2.set_title("Hız (kn) – s (km)"); a2.set_xlabel("s (km)"); a2.set_ylabel("SOG (kn)")
    a3.set_title("Varış zamanı (dk) – s (km), ilk varış"); a3.set_xlabel("s (km)"); a3.set_ylabel("t (dk)")
    for a in (a0, a1, a2, a3):
        a.grid(alpha=0.3)
    a0.legend(fontsize=7, loc="lower right")
    fig.suptitle(f"{sid} · taklit karşılaştırması (100 m ızgara, ilk varış) · YEREL TAHMİN", fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    pkg = get_package()
    from marevia.config import Settings
    out = Path(a.out) if a.out else Settings().derived_dir / "official_ml" / "kriterler"
    out.mkdir(parents=True, exist_ok=True)
    axis = Axis(pkg)
    summary = {"not": "YEREL TAHMİN · resmî kontrol.py/jüri puanı değildir · gercek_iz yalnız değerlendirmede kullanıldı",
               "formul": "puan = 5 × max(0, 1 − hata / max(temel_hata, taban)); taban: 25 m, 30 s, 0.2 kn",
               "senaryolar": []}
    for f in pkg.scenario_files():
        sc = load_scenario(f)
        sid = sc.id
        real = sc.recorded
        if real is None or len(real) < 3:
            print(sid, "gerçek iz yok: atlanıyor", flush=True)
            continue
        errs, rules, prof, izs = {}, {}, {}, {}
        for p in POLICIES:
            t = time.time()
            r = run_file(f, p, record_frames=False)
            iz = pd.DataFrame(r["iz"])
            ie = imitation_errors(axis, iz, real, sc.t0)
            prof[p] = ie.pop("_profile", None)
            errs[p] = ie
            orl = r["metrics"]["official_rules"]
            rules[p] = {k: orl.get(k) for k in ("valid_for_criteria_1_3", "invalid_reasons", "collision_steps",
                                                 "min_official_separation_m", "grounding_steps", "out_of_coverage_steps",
                                                 "physical_violations", "reached_exit", "step0_matches_baslangic")}
            rules[p]["sure_s"] = float(iz.t.iloc[-1])
            izs[p] = iz
            print(sid, p, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in ie.items()},
                  "geçerli" if rules[p]["valid_for_criteria_1_3"] else rules[p]["invalid_reasons"], f"{time.time() - t:.0f}s", flush=True)
        crit = {p: criteria_1_3(errs[p], errs["baseline"], bool(rules[p]["valid_for_criteria_1_3"])) for p in ("ai", "ai_raw")}
        png = out / f"{sid}_kriterler.png"
        _plot(sid, {p: v for p, v in prof.items() if v}, izs, real, png)
        summary["senaryolar"].append({"senaryo_id": sid, "hatalar": errs, "guvenlik": rules, "kriter_1_3": crit,
                                      "grafik": png.name})
    (out / "kriterler.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("yazıldı:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
