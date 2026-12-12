"""Hesaplama verimliliği ölçümü (gerçek ölçüm): model çıkarım süresi, final başına süre, tepe bellek, model boyutu.

    python tools/performans.py --kod <teslim/MAREVIA/kod> --senaryo <finaller/final_01.json>

ExtraTrees çıkarımı CPU'da (scikit-learn, tek iş parçacığı) çalışır; GPU/NPU kullanılmaz. Çıktı: data/derived/performans.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.dont_write_bytecode = True


def cpu_name() -> str:
    if os.name == "nt":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kod", required=True); ap.add_argument("--senaryo", required=True)
    a = ap.parse_args()
    from marevia.official.dataset import DATASET_VERSION
    from marevia.official.features import FEATURES
    from marevia.official.model import load_policy, models_dir
    import pandas as pd
    pol = load_policy()
    d = pd.read_parquet(ROOT / "data" / "derived" / "official_ml" / f"dataset_{DATASET_VERSION}.parquet")
    va = d[d.split == "val"].sample(500, random_state=0)
    X = va[FEATURES].to_numpy(float)
    for i in range(20):  # ısınma
        pol.predict(X[i:i + 1], va.axis_dir.to_numpy()[i:i + 1], va.prev_cog.to_numpy()[i:i + 1], va.prev_sog.to_numpy()[i:i + 1])
    ts = []
    for i in range(len(X)):
        t = time.perf_counter()
        pol.predict(X[i:i + 1], va.axis_dir.to_numpy()[i:i + 1], va.prev_cog.to_numpy()[i:i + 1], va.prev_sog.to_numpy()[i:i + 1])
        ts.append((time.perf_counter() - t) * 1000)
    mfile = models_dir() / f"{pol.name}.joblib"
    out = tempfile.mkdtemp(prefix="marevia_perf_")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("MAREVIA_OFFICIAL_PKG", None); env.pop("MAREVIA_DATA_DIR", None)
    t0 = time.time()
    p = psutil.Popen([sys.executable, str(Path(a.kod) / "calistir.py"), a.senaryo, out], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    peak, cpu_s = 0, 0.0
    while p.poll() is None:
        try:
            # .venv python.exe Windows'ta asıl yorumlayıcıyı alt süreç olarak başlatır: tüm ağaç ölçülür
            procs = [p] + p.children(recursive=True)
            rss = sum(q.memory_info().rss for q in procs); peak = max(peak, rss)
            cpu_s = max(cpu_s, sum(q.cpu_times().user + q.cpu_times().system for q in procs))
        except psutil.Error:
            pass
        time.sleep(0.2)
    wall = time.time() - t0
    rep = json.loads((Path(out) / "rapor" / f"marevia_{Path(a.senaryo).stem}.json").read_text(encoding="utf-8"))
    steps = rep["adim_sayisi"]
    res = {"cpu": cpu_name(), "mantiksal_cekirdek": psutil.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 1e9, 1),
           "gpu_npu": "KULLANILMIYOR — ExtraTrees (scikit-learn) CPU'da, tek iş parçacığı; hızlandırıcı kodu yok",
           "model": pol.name, "model_mb": round(mfile.stat().st_size / 1e6, 2),
           "model_ms_karar": round(float(np.median(ts)), 3), "model_ms_karar_p95": round(float(np.percentile(ts, 95)), 3),
           "senaryo": Path(a.senaryo).stem, "final_sn_ort": round(wall, 1), "adim": steps, "adim_ms_ort": round(1000 * wall / max(1, steps), 1),
           "tepe_bellek_mb": round(peak / 1e6, 0), "cpu_sn": round(cpu_s, 1),
           "not": "final_sn: süreç başlatma + model/harita yükleme + simülasyon + CPA tablosu; adım süresinin çoğu güvenlik kalkanının ileri bakış simülasyonu."}
    (ROOT / "data" / "derived" / "performans.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
