"""Memory-bounded JSON record iteration for large AIS files.

Supported layouts (detected, never assumed):
- NDJSON / JSON Lines: one object per line
- top-level JSON array of objects (streamed incrementally, constant memory per record)
- top-level object holding the record list under some key (e.g. {"data": [...]}, GeoJSON "features")
- a single top-level object (yielded once)
Gzip-compressed variants (*.gz) are read transparently.
"""
from __future__ import annotations

import gzip
import io
import json
from pathlib import Path
from typing import Iterator, Literal

import orjson

Layout = Literal["ndjson", "array", "object_list", "object", "empty", "invalid"]
_CHUNK = 1 << 20  # 1 MiB
_WHOLE_FILE_LIMIT = 512 * 1024 * 1024  # object layouts above this are streamed heuristically


def open_text(path: Path) -> io.TextIOBase:
    if path.suffix.lower() == ".gz":
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8-sig")
    return open(path, "r", encoding="utf-8-sig")


def _first_chars(path: Path, n: int = 65536) -> str:
    with open_text(path) as f:
        return f.read(n)


def detect_layout(path: Path) -> tuple[Layout, str | None]:
    """Return (layout, list_key). list_key is set for object_list layouts."""
    head = _first_chars(path)
    s = head.lstrip()
    if not s:
        return "empty", None
    if s[0] == "[":
        return "array", None
    if s[0] != "{":
        return "invalid", None
    # NDJSON if first line is a complete object and the next non-empty line starts another
    lines = [ln for ln in head.splitlines() if ln.strip()]
    if len(lines) >= 2:
        try:
            json.loads(lines[0])
            if lines[1].lstrip().startswith("{"):
                return "ndjson", None
        except json.JSONDecodeError:
            pass
    size = path.stat().st_size
    if path.suffix.lower() != ".gz" and size <= _WHOLE_FILE_LIMIT:
        obj = orjson.loads(path.read_bytes())
        key = _largest_list_key(obj)
        return ("object_list", key) if key else ("object", None)
    # Large single-object file: find first key whose value opens an array
    key = _sniff_list_key(head)
    return ("object_list", key) if key else ("object", None)


def _largest_list_key(obj: dict) -> str | None:
    best, best_len = None, 0
    for k, v in obj.items():
        if isinstance(v, list) and v and isinstance(v[0], dict) and len(v) > best_len:
            best, best_len = k, len(v)
    return best


def _sniff_list_key(head: str) -> str | None:
    import re

    m = re.search(r'"([^"\\]+)"\s*:\s*\[\s*\{', head)
    return m.group(1) if m else None


def _iter_array_stream(f: io.TextIOBase, buf: str, pos: int) -> Iterator[object]:
    """Incrementally decode elements of a JSON array; buf[pos] is just after '['."""
    dec = json.JSONDecoder()
    eof = False
    while True:
        # skip whitespace / commas
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos < len(buf) or eof:
                break
            chunk = f.read(_CHUNK)
            if not chunk:
                eof = True
            buf, pos = buf[pos:] + chunk, 0
        if pos >= len(buf):
            raise ValueError("unterminated JSON array")
        if buf[pos] == "]":
            return
        while True:
            try:
                obj, end = dec.raw_decode(buf, pos)
                if end == len(buf) and not eof:
                    raise json.JSONDecodeError("need more", buf, end)  # scalar may be truncated
                break
            except json.JSONDecodeError:
                if eof:
                    raise
                chunk = f.read(_CHUNK)
                if not chunk:
                    eof = True
                buf, pos = buf[pos:] + chunk, 0
        yield obj
        pos = end


def iter_records(path: Path, limit: int | None = None) -> Iterator[dict]:
    layout, key = detect_layout(path)
    n = 0

    def _emit(it):
        nonlocal n
        for r in it:
            if isinstance(r, dict):
                yield r
                n += 1
                if limit is not None and n >= limit:
                    return

    if layout == "ndjson":
        with open_text(path) as f:
            yield from _emit(orjson.loads(ln) for ln in f if ln.strip())
    elif layout == "array":
        with open_text(path) as f:
            buf = f.read(_CHUNK)
            start = buf.index("[") + 1
            yield from _emit(_iter_array_stream(f, buf, start))
    elif layout == "object_list":
        if path.suffix.lower() != ".gz" and path.stat().st_size <= _WHOLE_FILE_LIMIT:
            obj = orjson.loads(path.read_bytes())
            yield from _emit(iter(obj[key]))
        else:
            with open_text(path) as f:
                buf = f.read(_CHUNK)
                import re

                m = re.search(r'"' + re.escape(key) + r'"\s*:\s*\[', buf)
                if not m:
                    raise ValueError(f"list key {key!r} not found in file head")
                yield from _emit(_iter_array_stream(f, buf, m.end()))
    elif layout == "object":
        yield from _emit(iter([orjson.loads(path.read_bytes())]))
    elif layout == "invalid":
        raise ValueError(f"{path.name}: not a JSON object/array/NDJSON file")
