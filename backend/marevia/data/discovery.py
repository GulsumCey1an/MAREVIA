"""Versioned official-dataset discovery, schema inspection and compatibility reporting (future-data readiness).

A new release (e.g. v1.1) is placed under data/official/<version>/. Nothing about its format is assumed:
1. discover_versions(): list version folders with file kinds and sizes;
2. inspect_version(): bounded inspection of a few JSON files (root / vessel / position keys, types, time format)
   and sniffing of map-like files (geo/environment.detect_map_adapter);
3. compatibility(): compare the observed schema with the documented v1.0 nested schema
   -> "compatible" | "compatible_with_extras" | "needs_adapter" (+ exact missing / extra fields).
Only "compatible*" versions are ingested by OfficialStore; "needs_adapter" is reported, never guessed.
Raw files are only read. Inspection never prints records; it returns keys, types and counts.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..geo.environment import detect_map_adapter
from .official_ais import POS_FIELDS, REQUIRED_ROOT, VESSEL_FIELDS

V1_SCHEMA = {
    "root_required": sorted(REQUIRED_ROOT),
    "root_optional": ["window_start_utc", "window_end_utc"],
    "vessel_required": ["track_id", "positions"],
    "vessel_optional": sorted(set(VESSEL_FIELDS) - {"track_id"}),
    "position_required": ["ts", "lat", "lon"],
    "position_optional": sorted(set(POS_FIELDS) - {"ts", "lat", "lon"}),
    "time_format": ["unix_seconds_utc"],
}
MAX_INSPECT_BYTES = 400 * 1024 * 1024  # bounded: larger files are sampled with the streaming parser
SAMPLE_VESSELS = 200
SAMPLE_POSITIONS = 2000


def _kind(p: Path) -> str:
    s = p.suffix.lower()
    if s == ".json":
        return "json"
    if s in (".geojson", ".gpkg", ".shp", ".kml", ".tif", ".tiff", ".nc", ".grib", ".grb2", ".csv", ".parquet", ".zip"):
        return s[1:]
    return "other"


def discover_versions(official_root: Path) -> list[dict]:
    out = []
    if not official_root.exists():
        return out
    for d in sorted(p for p in official_root.iterdir() if p.is_dir()):
        files = [f for f in d.rglob("*") if f.is_file()]
        kinds = Counter(_kind(f) for f in files)
        out.append({"version": d.name, "path": str(d), "files": len(files), "bytes": sum(f.stat().st_size for f in files),
                    "kinds": dict(kinds)})
    return out


def _type(v) -> str:
    if v is None:
        return "null"
    return {bool: "bool", int: "int", float: "float", str: "str", list: "list", dict: "object"}.get(type(v), type(v).__name__)


def _inspect_obj(obj) -> dict:
    root_keys = sorted(obj.keys()) if isinstance(obj, dict) else []
    vt, pt = {}, {}
    vk, pk = Counter(), Counter()
    nv = npos = 0
    vessels = obj.get("vessels") if isinstance(obj, dict) else None
    if isinstance(vessels, list):
        for v in vessels[:SAMPLE_VESSELS]:
            if not isinstance(v, dict):
                continue
            nv += 1
            for k, val in v.items():
                vk[k] += 1
                vt.setdefault(k, set()).add(_type(val))
            for p in (v.get("positions") or [])[: max(1, SAMPLE_POSITIONS // SAMPLE_VESSELS)]:
                if isinstance(p, dict):
                    npos += 1
                    for k, val in p.items():
                        pk[k] += 1
                        pt.setdefault(k, set()).add(_type(val))
    return {"root_keys": root_keys, "time_format": obj.get("time_format") if isinstance(obj, dict) else None,
            "root_types": {k: _type(obj[k]) for k in root_keys if k != "vessels"} if isinstance(obj, dict) else {},
            "vessel_keys": {k: {"present_in": c, "types": sorted(vt[k])} for k, c in vk.items()},
            "position_keys": {k: {"present_in": c, "types": sorted(pt[k])} for k, c in pk.items()},
            "sampled_vessels": nv, "sampled_positions": npos,
            "vessels_is_list": isinstance(vessels, list), "n_vessels": len(vessels) if isinstance(vessels, list) else None}


def inspect_file(p: Path) -> dict:
    size = p.stat().st_size
    if size > MAX_INSPECT_BYTES:
        return {"file": p.name, "bytes": size, "error": "file larger than inspection bound; use the streaming inspector"}
    try:
        import orjson
        obj = orjson.loads(p.read_bytes())
    except Exception as e:  # malformed JSON is reported, not fatal
        return {"file": p.name, "bytes": size, "error": f"JSON parse error: {str(e)[:160]}"}
    r = _inspect_obj(obj)
    r.update({"file": p.name, "bytes": size})
    return r


def compatibility(insp: list[dict]) -> dict:
    """Compare inspected JSON files with V1_SCHEMA."""
    ok = [i for i in insp if "error" not in i]
    errors = [{"file": i["file"], "error": i["error"]} for i in insp if "error" in i]
    if not ok:
        return {"status": "needs_adapter" if insp else "no_json", "errors": errors, "notes": ["no parseable JSON AIS file"]}
    root = set().union(*(set(i["root_keys"]) for i in ok))
    vk = set().union(*(set(i["vessel_keys"]) for i in ok))
    pk = set().union(*(set(i["position_keys"]) for i in ok))
    tf = {i["time_format"] for i in ok}
    miss_root = sorted(set(V1_SCHEMA["root_required"]) - root)
    miss_v = sorted(set(V1_SCHEMA["vessel_required"]) - vk)
    miss_p = sorted(set(V1_SCHEMA["position_required"]) - pk)
    known_v = set(V1_SCHEMA["vessel_required"]) | set(V1_SCHEMA["vessel_optional"])
    known_p = set(V1_SCHEMA["position_required"]) | set(V1_SCHEMA["position_optional"])
    known_r = set(V1_SCHEMA["root_required"]) | set(V1_SCHEMA["root_optional"])
    notes = []
    bad_tf = sorted(str(t) for t in tf if t not in (None, *V1_SCHEMA["time_format"]))
    if bad_tf:
        notes.append(f"unsupported time_format {bad_tf}: needs an adapter (no unit guessing)")
    if not all(i["vessels_is_list"] for i in ok):
        notes.append("'vessels' is not a list in some files")
    status = "compatible"
    if miss_root or miss_v or miss_p or bad_tf or not all(i["vessels_is_list"] for i in ok):
        status = "needs_adapter"
    elif (root - known_r) or (vk - known_v) or (pk - known_p):
        status = "compatible_with_extras"
        notes.append("extra fields are preserved in raw files but ignored by the v1 ingest until an adapter maps them")
    type_issues = []
    for i in ok:
        for k in ("ts", "lat", "lon"):
            ty = set(i["position_keys"].get(k, {}).get("types", [])) - {"int", "float", "null"}
            if ty:
                type_issues.append(f"{i['file']}: position.{k} types {sorted(ty)}")
    if type_issues:
        status = "needs_adapter"
        notes.append("non-numeric core position fields")
    return {"status": status, "missing": {"root": miss_root, "vessel": miss_v, "position": miss_p},
            "extra": {"root": sorted(root - known_r), "vessel": sorted(vk - known_v), "position": sorted(pk - known_p)},
            "time_formats": sorted(str(t) for t in tf), "type_issues": type_issues[:20], "errors": errors, "notes": notes,
            "reference": "documented v1.0 nested schema (data/official_ais.py)"}


def inspect_version(version_dir: Path, max_files: int = 2, cache_dir: Path | None = None) -> dict:
    files = sorted(f for f in version_dir.rglob("*") if f.is_file())
    sig = [(f.name, f.stat().st_size, int(f.stat().st_mtime)) for f in files]
    cache = cache_dir / f"compat_{version_dir.name}.json" if cache_dir else None
    if cache and cache.exists():
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("signature") == sig:
            return c
    js = [f for f in files if _kind(f) == "json"]
    pick = js[:1] + js[-1:] if len(js) > 1 else js  # first and last file (format drift inside a release)
    insp = [inspect_file(f) for f in pick[:max_files]]
    other = [{"file": str(f.relative_to(version_dir)), "kind": _kind(f), "adapter": detect_map_adapter(f)}
             for f in files if _kind(f) != "json"][:50]
    rep = {"version": version_dir.name, "files": len(files), "json_files": len(js), "bytes": sum(f.stat().st_size for f in files),
           "inspected": [{k: v for k, v in i.items() if k != "root_types"} for i in insp],
           "compatibility": compatibility(insp), "non_json": other, "signature": sig}
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(rep, default=str), encoding="utf-8")
    return rep
