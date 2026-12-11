"""Versioned runtime configuration. All paths resolve relative to the repo root unless overridden."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_VERSION = "p3.0"


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("MAREVIA_DATA_DIR", REPO_ROOT / "data")))
    fixtures_dir: Path = REPO_ROOT / "backend" / "fixtures" / "synthetic"
    # Max upload size (bytes). Official datasets are expected to be placed in data/official manually.
    max_upload_bytes: int = int(os.environ.get("MAREVIA_MAX_UPLOAD_MB", "4096")) * 1024 * 1024
    # Records per normalization batch (bounds memory on large AIS files).
    batch_records: int = 200_000
    # Schema inspection sample size.
    schema_sample: int = 2_000
    # Deterministic seed for any stochastic component.
    seed: int = 20260
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @property
    def official_dir(self) -> Path:
        return self.data_dir / "official"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def derived_dir(self) -> Path:
        return self.data_dir / "derived"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.official_dir, self.uploads_dir, self.derived_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
