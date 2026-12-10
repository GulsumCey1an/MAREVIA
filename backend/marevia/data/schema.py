"""Schema inspection: sample records, flatten nested keys, infer types, propose canonical mapping.
Nothing here assumes an official schema; proposals carry confidence and are overridable."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .adapters import propose_mapping
from .json_stream import detect_layout, iter_records


class FieldStat(BaseModel):
    path: str
    present: int
    null: int
    types: dict[str, int]
    examples: list[Any]
    num_min: float | None = None
    num_max: float | None = None


class SchemaReport(BaseModel):
    file: str
    layout: str
    list_key: str | None
    sampled: int
    fields: list[FieldStat]
    proposed_mapping: dict[str, str]
    mapping_confidence: dict[str, float]
    role_guess: str
    notes: list[str]


def flatten(rec: dict, prefix: str = "", out: dict | None = None, depth: int = 0) -> dict:
    """Flatten nested dicts to dot paths. Short numeric lists (e.g. GeoJSON coords) are expanded by index."""
    out = {} if out is None else out
    for k, v in rec.items():
        p = f"{prefix}{k}"
        if isinstance(v, dict) and depth < 4:
            flatten(v, p + ".", out, depth + 1)
        elif isinstance(v, list) and 0 < len(v) <= 4 and all(isinstance(x, (int, float)) for x in v):
            for i, x in enumerate(v):
                out[f"{p}.{i}"] = x
        else:
            out[p] = v
    return out


def _tname(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    return type(v).__name__


def guess_role(path: Path, keys: set[str], layout: str, list_key: str | None) -> str:
    name = path.name.lower()
    if list_key == "vessels" and "track_id" in keys and "positions" in keys:
        return "official_ais_nested"
    if list_key == "features" or "geometry.type" in keys or name.endswith(".geojson"):
        return "nautical_map"
    if "scenario" in name or {"scenario_id", "vessels"} <= keys:
        return "scenario"
    if "catalog" in name or "katalog" in name:
        return "transit_catalog"
    if "transit" in name or "gecis" in name:
        return "transit_records"
    if any(k.lower().endswith("mmsi") for k in keys):
        return "ais"
    return "unknown"


def inspect_file(path: Path, sample: int = 2000) -> SchemaReport:
    layout, list_key = detect_layout(path)
    notes: list[str] = []
    stats: dict[str, dict] = defaultdict(lambda: {"present": 0, "null": 0, "types": Counter(), "ex": [], "min": None, "max": None})
    n = 0
    if layout in ("empty", "invalid"):
        notes.append(f"layout={layout}; no records parsed")
    else:
        for rec in iter_records(path, limit=sample):
            n += 1
            for k, v in flatten(rec).items():
                s = stats[k]
                s["present"] += 1
                t = _tname(v)
                s["types"][t] += 1
                if v is None:
                    s["null"] += 1
                elif t in ("int", "float"):
                    s["min"] = v if s["min"] is None else min(s["min"], v)
                    s["max"] = v if s["max"] is None else max(s["max"], v)
                if v is not None and len(s["ex"]) < 3 and not isinstance(v, (dict, list)):
                    if v not in s["ex"]:
                        s["ex"].append(v if not isinstance(v, str) else v[:80])
    fields = [
        FieldStat(path=k, present=s["present"], null=s["null"], types=dict(s["types"]), examples=s["ex"],
                  num_min=s["min"], num_max=s["max"])
        for k, s in sorted(stats.items())
    ]
    mapping, conf = propose_mapping([f.path for f in fields])
    role = guess_role(path, set(stats), layout, list_key)
    if role == "official_ais_nested":
        notes.append("Resmî iç içe AIS şeması (vessels[].positions[]): 'Gerçek AIS' sekmesinden içe aktarın; genel normalizasyon kullanılmaz.")
    if role == "ais":
        missing = [c for c in ("mmsi", "timestamp", "lat", "lon") if c not in mapping]
        if missing:
            notes.append(f"required AIS fields not auto-mapped: {missing} — supply a mapping override")
    return SchemaReport(file=path.name, layout=layout, list_key=list_key, sampled=n, fields=fields,
                        proposed_mapping=mapping, mapping_confidence=conf, role_guess=role, notes=notes)
