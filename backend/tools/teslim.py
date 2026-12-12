"""Final teslim hattı: kod/ paketini kurar, senaryoları çalıştırır, determinizmi doğrular, resmî kontrol.py'yi
(varsa) çalıştırır ve MAREVIA.zip üretir.

    python tools/teslim.py                                   # en yeni resmî paketteki senaryolar (deneme)
    python tools/teslim.py --senaryolar <finaller_klasoru>   # yarışma günü
    python tools/teslim.py --kontrol-args "{kontrol} {senaryolar} {cikti}"   # resmî kontrol.py çağrı biçimi

Çıktı: data/derived/teslim/MAREVIA/{cikti,kod,video,sunum} ve data/derived/teslim/MAREVIA.zip
Resmî kontrol.py yoksa kontrol_raporu.txt ÜRETİLMEZ; yerine 'YEREL' etiketli rapor yazılır.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shlex
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build_kod(kod: Path, pkg_dir: Path) -> dict:
    from marevia.official.model import models_dir
    from marevia.official.safety import _calib_path
    if kod.exists():
        shutil.rmtree(kod)
    ign = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(BACKEND / "marevia", kod / "marevia", ignore=ign)
    shutil.copy2(BACKEND / "teslim_sablon" / "calistir.py", kod / "calistir.py")
    shutil.copy2(BACKEND / "requirements.txt", kod / "requirements.txt")
    vk = kod / "veri_kok"
    # official package helpers + map/axis/catalogue (unmodified copies); scenarios are supplied separately
    dst = vk / "official" / pkg_dir.name
    shutil.copytree(pkg_dir / "kod", dst / "kod", ignore=ign)
    # training-only cut passages (kesilmis_gecisler.csv, ~20 MB AIS) are not needed for inference: not shipped
    shutil.copytree(pkg_dir / "veri", dst / "veri", ignore=shutil.ignore_patterns("kesilmis_gecisler.csv"))
    md = models_dir()
    sel = json.loads((md / "selected.json").read_text(encoding="utf-8"))
    mdst = vk / "derived" / "official_ml" / "models"
    mdst.mkdir(parents=True)
    for f in ("selected.json", f"{sel['name']}.joblib", f"{sel['name']}.json"):
        shutil.copy2(md / f, mdst / f)
    ml = md.parent
    for f in list(ml.glob("forbidden_*.npz")) + [_calib_path()] + list(ml.glob("dataset_*.json")):
        if f.exists():
            shutil.copy2(f, vk / "derived" / "official_ml" / f.name)
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = None
    import sklearn
    fp = {"model": sel["name"], "model_sha256": sha256(mdst / f"{sel['name']}.joblib"), "seed": 20260,
          "official_files": {str(p.relative_to(dst)).replace("\\", "/"): sha256(p) for p in sorted(dst.rglob("*")) if p.is_file()},
          "git_commit": commit, "python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__,
          "pandas": pd.__version__, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (kod / "PARMAK_IZI.json").write_text(json.dumps(fp, indent=1), encoding="utf-8")
    (kod / "BENIOKU.md").write_text(KOD_README, encoding="utf-8")
    return fp


KOD_README = """# MAREVIA — kod/

Çalıştırma (Python 3.11, `pip install -r kod/requirements.txt`, internet gerekmez):

    python kod/calistir.py finaller/<senaryo_id>.json cikti
    python kod/calistir.py finaller/ cikti

İçerik:
- `calistir.py`: bağımsız çalıştırıcı. `iz_<id>.csv` ve `cpa_<id>.csv` üretir.
- `marevia/official/`: eğitim ve çıkarım kodu.
  - Eğitim: `python -m marevia.official.cli dataset|train`. Resmî paketteki `veri/kesilmis_gecisler.csv` ve ham günlük AIS gerekir; ikisi de çıkarım için gereksiz olduğundan pakete eklenmedi.
- `veri_kok/derived/official_ml/models/`: eğitilmiş model (ExtraTrees), seçim kaydı (`selected.json`) ve SHA-256.
- `veri_kok/derived/official_ml/shield_calibration.json`: eğitim kümesinden ölçülen kritik mesafe.
- `veri_kok/official/<paket>/`: değiştirilmemiş resmî `bogaz.py`, `harita_kontrol.py`, `eksen.csv` ve harita.
- `PARMAK_IZI.json`: model ve resmî dosyaların SHA-256 özetleri, tohum, sürümler, git commit.

Tohum 20260. Çıkarım tek iş parçacığında çalışır, bu nedenle tekrarlı çalıştırmalar aynı sonucu verir.
"""


def compare_runs(a: Path, b: Path) -> dict:
    out = {}
    for fa in sorted(a.glob("iz_*.csv")):
        fb = b / fa.name
        da, db = pd.read_csv(fa), pd.read_csv(fb)
        same_rows = len(da) == len(db)
        dmax = float(np.max(np.abs(da[["lat", "lon"]].to_numpy() - db[["lat", "lon"]].to_numpy()))) if same_rows else None
        ca, cb = pd.read_csv(a / fa.name.replace("iz_", "cpa_")), pd.read_csv(b / fa.name.replace("iz_", "cpa_"))
        out[fa.stem[3:]] = {"rows": len(da), "rows_equal": same_rows, "max_coord_diff_deg": dmax,
                            "cpa_rows_equal": len(ca) == len(cb), "ok": bool(same_rows and dmax is not None and dmax <= 1e-6 and len(ca) == len(cb))}
    return out


def local_spec_check(cikti: Path, senaryolar: list[Path]) -> list[str]:
    """YEREL (resmî olmayan) biçim denetimi."""
    lines = ["YEREL BİÇİM DENETİMİ — resmî kontrol.py DEĞİLDİR", ""]
    for s in senaryolar:
        sc = json.loads(s.read_text(encoding="utf-8"))
        sid = sc["senaryo_id"]
        iz, cpa = cikti / f"iz_{sid}.csv", cikti / f"cpa_{sid}.csv"
        if not iz.exists():
            lines.append(f"{sid}: iz dosyası YOK"); continue
        d = pd.read_csv(iz)
        b = sc["baslangic"]
        ok = [list(d.columns) == ["t", "ts", "lat", "lon", "cog", "sog"],
              cpa.exists() and list(pd.read_csv(cpa).columns) == ["ts", "track_id", "cpa_nm", "tcpa_sn"],
              d.t.iloc[0] == 0 and abs(d.lat.iloc[0] - b["lat"]) < 1e-7 and abs(d.lon.iloc[0] - b["lon"]) < 1e-7,
              bool((np.diff(d.t) == 1).all() and (np.diff(d.ts) == sc["adim_sn"]).all() and d.ts.iloc[0] == sc["t0_ts"]),
              bool((d.lat >= sc["bitis"]["cikis_enlemi"]).sum() <= 1),
              float(d.ts.iloc[-1] - sc["t0_ts"]) <= sc["bitis"]["max_sure_sn"]]
        names = ["iz sütunları", "cpa sütunları", "0. adım = baslangic", "t adım no + ts 30 sn", "ilk çıkış adımında bitiş", "maks süre"]
        lines.append(f"{sid}: " + " · ".join(f"{n}={'OK' if o else 'HATA'}" for n, o in zip(names, ok)))
    return lines


def main() -> int:
    for akim in (sys.stdout, sys.stderr):  # Windows konsolu (cp1254) Türkçe/ok karakterlerinde çökmesin
        try:
            akim.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    from marevia.official.package import find_package_dir
    ap = argparse.ArgumentParser()
    ap.add_argument("--senaryolar", help="senaryo klasörü (varsayılan: en yeni resmî paketteki finaller/ ya da senaryolar/)")
    ap.add_argument("--paket", help="resmî paket klasörü (varsayılan: data/official altındaki en yeni)")
    ap.add_argument("--cikis", default=str(ROOT / "data" / "derived" / "teslim"))
    ap.add_argument("--kontrol-args", default="{kontrol} {senaryolar} {cikti}",
                    help="resmî kontrol.py çağrısı; {kontrol} {senaryolar} {cikti} yer tutucuları")
    ap.add_argument("--zip-yok", action="store_true")
    a = ap.parse_args()
    pkg = Path(a.paket) if a.paket else find_package_dir()
    if pkg is None:
        print("HATA: resmî paket bulunamadı (data/official/<paket>/kod/bogaz.py)"); return 1
    pkg = pkg.resolve()  # alt süreçler farklı cwd ile çalışır: tüm yollar mutlak
    sdir = Path(a.senaryolar).resolve() if a.senaryolar else next((pkg / d for d in ("finaller", "senaryolar") if (pkg / d).exists()), None)
    if sdir is None or not list(sdir.glob("*.json")):
        print(f"HATA: senaryo klasörü boş ya da yok: {sdir}"); return 1
    scen = sorted(sdir.glob("*.json"))
    out = Path(a.cikis).resolve(); mar = out / "MAREVIA"
    mar.mkdir(parents=True, exist_ok=True)
    print(f"Paket: {pkg}\nSenaryolar ({len(scen)}): {sdir}")
    fp = build_kod(mar / "kod", pkg)
    print(f"kod/ hazır · model {fp['model']} · sha256 {fp['model_sha256'][:12]}…")
    py = sys.executable
    import os
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}  # never write into data/official
    cikti = mar / "cikti"
    if cikti.exists():
        shutil.rmtree(cikti)
    t = time.time()
    r1 = subprocess.run([py, str(mar / "kod" / "calistir.py"), str(sdir), str(cikti)], capture_output=True, text=True, encoding="utf-8", env=env)
    print((r1.stdout or "").strip())
    if r1.returncode:
        print((r1.stderr or "").strip()[-2000:])
    t1 = time.time() - t
    tmp = out / "_tekrar"
    if tmp.exists():
        shutil.rmtree(tmp)
    subprocess.run([py, str(mar / "kod" / "calistir.py"), str(sdir), str(tmp)], capture_output=True, text=True, encoding="utf-8", env=env)
    det = compare_runs(cikti, tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    def _rel(p: Path) -> str:  # no absolute user paths inside the submission
        try:
            return str(Path(p).resolve().relative_to(ROOT))
        except ValueError:
            return Path(p).name
    rep = {"paket": _rel(pkg), "senaryolar": [s.name for s in scen], "sure_sn_ilk_calisma": round(t1, 1),
           "determinizm": det, "calistir_rc": r1.returncode, "parmak_izi": fp}
    kontrol = [pkg / "kontrol.py"] if (pkg / "kontrol.py").exists() else []
    if kontrol:
        cmd = [x.format(kontrol=kontrol[0], senaryolar=sdir, cikti=cikti) for x in shlex.split(a.kontrol_args)]
        kr = subprocess.run([py, *cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=mar, env=env)
        # kontrol.py writes cikti/kontrol_raporu.txt itself (original, untouched); console output kept separately.
        (cikti / "rapor").mkdir(parents=True, exist_ok=True)
        (cikti / "rapor" / "kontrol_konsol.txt").write_text((kr.stdout or "") + ("\n" + kr.stderr if kr.stderr else ""), encoding="utf-8")
        rep["resmi_kontrol"] = {"dosya": _rel(kontrol[0]), "rc": kr.returncode,
                                "rapor_var": (cikti / "kontrol_raporu.txt").exists()}
        print(f"Resmî kontrol.py çalıştırıldı (rc={kr.returncode}) → cikti/kontrol_raporu.txt")
        if kr.returncode not in (0, 1) or not (cikti / "kontrol_raporu.txt").exists():
            print("HATA: resmî kontrol.py çalışmadı ya da rapor yazmadı — cikti/rapor/kontrol_konsol.txt")
            rep["resmi_kontrol"]["hata"] = True
    else:
        rep["resmi_kontrol"] = None
        print("Resmî kontrol.py bulunamadı: kontrol_raporu.txt üretilmedi (yalnızca YEREL denetim).")
    (cikti / "rapor").mkdir(parents=True, exist_ok=True)
    (cikti / "rapor" / "yerel_bicim_denetimi.txt").write_text("\n".join(local_spec_check(cikti, scen)), encoding="utf-8")
    (cikti / "rapor" / "teslim_ozeti.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    for sub, src in (("video", ROOT / "teslim_icerik" / "video"), ("sunum", ROOT / "sunum")):
        d = mar / sub
        if d.exists():
            shutil.rmtree(d)  # only the current video/presentation files go into the ZIP
        d.mkdir()
        if src.exists():
            for f in src.iterdir():
                if f.is_file() and f.suffix.lower() in (".mp4", ".pptx", ".pdf", ".md"):
                    shutil.copy2(f, d / f.name)
    if not a.zip_yok:
        z = out / "MAREVIA.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(mar.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(mar))  # ZIP root = cikti/ kod/ video/ sunum/
        with zipfile.ZipFile(z) as zf:
            bad = zf.testzip()
            names = zf.namelist()
        rep["zip"] = {"yol": _rel(z), "boyut_mb": round(z.stat().st_size / 1e6, 1), "dosya": len(names), "butunluk": bad is None,
                      "klasorler": sorted({n.split("/")[0] for n in names if "/" in n})}
        print(f"ZIP: {z} · {rep['zip']['boyut_mb']} MB · {len(names)} dosya · bütünlük {'OK' if bad is None else 'HATA ' + bad}")
    print("Determinizm:", {k: v["ok"] for k, v in det.items()})
    (cikti / "rapor" / "teslim_ozeti.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    kontrol_ok = not (rep.get("resmi_kontrol") or {}).get("hata")
    return 0 if r1.returncode == 0 and all(v["ok"] for v in det.values()) and kontrol_ok else 1


if __name__ == "__main__":
    sys.exit(main())
