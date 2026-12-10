"""Batch normalization pipeline: raw JSON -> canonical AIS parquet parts + validation report.
Memory is bounded by Settings.batch_records. Output lives in data/derived/<dataset_id>/ais/<file_stem>/."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from pydantic import BaseModel

from ..config import CONFIG_VERSION, Settings
from .adapters import NormalizeStats, UnitHints, normalize_frame
from .json_stream import iter_records
from .schema import flatten, inspect_file


class ValidationReport(BaseModel):
    dataset_id: str
    file: str
    source_sha256: str
    config_version: str
    created_at: datetime
    mapping: dict[str, str]
    unit_hints: dict[str, str]
    rows_in: int
    rows_out: int
    dropped: dict[str, int]
    duplicates_removed: int
    sentinel_nulls: dict[str, int]
    invalid_mmsi: int
    transforms: list[str]
    unique_mmsi: int
    time_start: datetime | None
    time_end: datetime | None
    bbox: list[float] | None  # [min_lon, min_lat, max_lon, max_lat]
    field_null_ratio: dict[str, float]
    parts: list[str]


def normalize_ais_file(src: Path, dataset_id: str, sha256: str, out_root: Path, settings: Settings,
                       mapping: dict[str, str] | None = None, hints: UnitHints | None = None) -> ValidationReport:
    hints = hints or UnitHints()
    if mapping is None:
        mapping = inspect_file(src, settings.schema_sample).proposed_mapping
    missing = [c for c in ("mmsi", "timestamp", "lat", "lon") if c not in mapping]
    if missing:
        raise ValueError(f"mapping lacks required AIS fields {missing}")
    out_dir = out_root / "ais" / src.stem
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    stats = NormalizeStats()
    parts: list[str] = []
    dups = 0
    agg = {"mmsi": set(), "t0": None, "t1": None, "bbox": None, "nulls": {}, "n": 0}
    batch: list[dict] = []

    def flush():
        nonlocal dups, batch
        if not batch:
            return
        df = normalize_frame(pd.DataFrame(batch), mapping, hints, stats)
        batch = []
        if df.empty:
            return
        # Exact duplicates within a batch (memory-bounded; cross-batch dedup happens per-track in analytics).
        n0 = len(df)
        df = df[~df.duplicated(subset=["mmsi", "ts", "lat", "lon"])]
        dups += n0 - len(df)
        if df.empty:
            return
        part = out_dir / f"part-{len(parts):05d}.parquet"
        df.to_parquet(part, index=False)
        parts.append(part.name)
        agg["mmsi"].update(df["mmsi"].dropna().unique().tolist())
        t0, t1 = df["ts"].min(), df["ts"].max()
        agg["t0"] = t0 if agg["t0"] is None else min(agg["t0"], t0)
        agg["t1"] = t1 if agg["t1"] is None else max(agg["t1"], t1)
        bb = [df["lon"].min(), df["lat"].min(), df["lon"].max(), df["lat"].max()]
        b = agg["bbox"]
        agg["bbox"] = bb if b is None else [min(b[0], bb[0]), min(b[1], bb[1]), max(b[2], bb[2]), max(b[3], bb[3])]
        for c in df.columns:
            agg["nulls"][c] = agg["nulls"].get(c, 0) + int(df[c].isna().sum())
        agg["n"] += len(df)

    for rec in iter_records(src):
        batch.append(flatten(rec))
        if len(batch) >= settings.batch_records:
            flush()
    flush()
    stats.rows_out -= dups
    rep = ValidationReport(
        dataset_id=dataset_id, file=src.name, source_sha256=sha256, config_version=CONFIG_VERSION,
        created_at=datetime.now(timezone.utc), mapping=mapping, unit_hints=hints.__dict__, rows_in=stats.rows_in,
        rows_out=stats.rows_out, dropped=stats.dropped, duplicates_removed=dups, sentinel_nulls=stats.sentinel_nulls,
        invalid_mmsi=stats.invalid_mmsi, transforms=stats.transforms, unique_mmsi=len(agg["mmsi"]),
        time_start=agg["t0"].to_pydatetime() if agg["t0"] is not None else None,
        time_end=agg["t1"].to_pydatetime() if agg["t1"] is not None else None,
        bbox=[float(x) for x in agg["bbox"]] if agg["bbox"] else None,
        field_null_ratio={c: round(v / agg["n"], 4) for c, v in agg["nulls"].items()} if agg["n"] else {},
        parts=parts,
    )
    (out_dir / "report.json").write_text(rep.model_dump_json(indent=1), encoding="utf-8")
    (out_dir / "mapping.json").write_text(json.dumps({"mapping": mapping, "hints": hints.__dict__}, indent=1), encoding="utf-8")
    return rep


def load_normalized(out_root: Path, stem: str, columns: list[str] | None = None) -> pd.DataFrame:
    d = out_root / "ais" / stem
    parts = sorted(d.glob("part-*.parquet"))
    if not parts:
        raise FileNotFoundError(f"no normalized data for {stem}")
    return pd.concat([pd.read_parquet(p, columns=columns) for p in parts], ignore_index=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
