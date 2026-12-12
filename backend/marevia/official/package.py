"""Locate the official competition package and load its helper modules without modifying them.

The package (zip `paket_v1_kalan.zip`) is extracted under data/official/<version>/ and is never written to.
`kod/bogaz.py` (Eksen, ilerlet, xy) and `kod/harita_kontrol.py` (HaritaKontrol) are imported from that folder as-is,
so the official movement and grounding rules are used exactly.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from ..config import Settings

PACKAGE_MARKER = Path("kod") / "bogaz.py"


def find_package_dir(root: Path | None = None) -> Path | None:
    env = os.environ.get("MAREVIA_OFFICIAL_PKG")
    if env and (Path(env) / PACKAGE_MARKER).exists():
        return Path(env)
    base = (root or Settings().data_dir) / "official"
    if not base.exists():
        return None
    hits = sorted(p.parent.parent for p in base.glob("*/kod/bogaz.py"))
    return hits[-1] if hits else None


def _load_module(name: str, path: Path):
    # Never write __pycache__ into data/official/** (read-only provenance): bytecode writing is disabled while the
    # official helpers (and anything they import from their own folder) are loaded.
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
    finally:
        sys.dont_write_bytecode = prev
    return mod


class OfficialPackage:
    def __init__(self, pkg_dir: Path):
        self.dir = Path(pkg_dir)
        self.veri = self.dir / "veri"
        self.bogaz = _load_module("official_bogaz", self.dir / "kod" / "bogaz.py")
        self.harita_kontrol = _load_module("official_harita_kontrol", self.dir / "kod" / "harita_kontrol.py")
        self.eksen = self.bogaz.Eksen(str(self.veri / "eksen.csv"))
        self._hk = None

    @property
    def hk(self):
        """Official grounding checker (HaritaKontrol, default sig_su_m=10.0 exactly as supplied)."""
        if self._hk is None:
            self._hk = self.harita_kontrol.HaritaKontrol(str(self.veri))
        return self._hk

    def ilerlet(self, lat, lon, cog, sog, dt):
        return self.bogaz.ilerlet(lat, lon, cog, sog, dt)

    def xy(self, lat, lon):
        return self.bogaz.xy(lat, lon)

    def scenario_files(self) -> list[Path]:
        """Open (açık) scenarios only: these define the leakage windows excluded from training."""
        return sorted((self.dir / "senaryolar").glob("*.json"))

    def final_files(self) -> list[Path]:
        """Final scenarios (finaller/), present only in an assembled final package. Never used for training."""
        return sorted((self.dir / "finaller").glob("*.json"))

    def all_scenario_files(self) -> list[Path]:
        return self.final_files() + self.scenario_files()

    def kontrol_py(self) -> Path | None:
        p = self.dir / "kontrol.py"
        return p if p.exists() else None

    def fingerprint(self) -> dict:
        out = {}
        for rel in ("kontrol.py", "ornek/calistir.py", "kod/bogaz.py", "kod/harita_kontrol.py", "veri/eksen.csv", "veri/statik_harita.geojson",
                    "veri/harita_kapsami.geojson", "veri/gecis_katalogu.csv", "veri/kesilmis_gecisler.csv"):
            p = self.dir / rel
            if p.exists():
                out[rel] = sha256_file(p)
        return out

    def map_geojson(self) -> dict:
        return json.loads((self.veri / "statik_harita.geojson").read_text(encoding="utf-8"))

    def coverage_geojson(self) -> dict:
        return json.loads((self.veri / "harita_kapsami.geojson").read_text(encoding="utf-8"))


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@lru_cache(maxsize=2)
def _load(pkg_dir: str) -> OfficialPackage:
    return OfficialPackage(Path(pkg_dir))


def get_package(pkg_dir: Path | None = None) -> OfficialPackage:
    d = pkg_dir or find_package_dir()
    if d is None:
        raise FileNotFoundError("official package not found: extract paket_v1_kalan.zip into data/official/<version>/")
    return _load(str(Path(d).resolve()))
