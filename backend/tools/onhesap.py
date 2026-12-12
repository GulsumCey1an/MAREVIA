"""Arayüz için final (ve açık) senaryoların AI + kalkan sonuçlarını önceden hesaplar; jüri "Sonuçlar" tablosundan anında açar.
Aynı kod yolunu (runner.run_file) kullanır; sonuçlar data/derived/official_ml/runs/pkg_<id>_ai.json.
Kullanım: python tools/onhesap.py [--workers 4] [--acik]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from marevia.config import Settings  # noqa: E402
from marevia.official.package import find_package_dir, OfficialPackage  # noqa: E402

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def one(path: str) -> str:
    from marevia.official.runner import run_file
    r = run_file(path, "ai")
    d = Settings().derived_dir / "official_ml" / "runs"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{_SAFE.sub('_', f'pkg:{Path(path).stem}|ai')}.json"
    out.write_text(json.dumps(r, default=float, ensure_ascii=False), encoding="utf-8")
    m = r["metrics"]
    return f"{Path(path).stem}: {r['status']} · min ayrım {m.get('min_official_separation_m')} m · çarpışma {m.get('collision_steps')} · karaya {m.get('grounding_steps')}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--acik", action="store_true")
    a = ap.parse_args()
    pkg = OfficialPackage(find_package_dir())
    files = [str(p) for p in pkg.final_files()] + ([str(p) for p in pkg.scenario_files()] if a.acik else [])
    with ProcessPoolExecutor(a.workers) as ex:
        for line in ex.map(one, files):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
