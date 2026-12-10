"""Dataset discovery & provenance registry.

Layout (raw data is NEVER modified):
  data/official/<version>/...      official competition files (copied in manually; v1.0, v1.1, final ...)
  data/uploads/<sha12>/<file>      dashboard uploads (+ _provenance.json sidecar)
  backend/fixtures/synthetic/      clearly labelled synthetic fixtures (tests & demo only)
  data/derived/<dataset_id>/       manifests, normalized parquet, reports (regenerable)
New dataset versions are new folders: nothing is rewritten.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from ..config import Settings
from ..core.models import DataOrigin, Provenance

DATA_EXT = {".json", ".jsonl", ".ndjson", ".geojson", ".gz", ".csv", ".zip"}


class FileInfo(BaseModel):
    rel_path: str
    size_bytes: int
    sha256: str
    suffix: str


class DatasetInfo(BaseModel):
    dataset_id: str
    origin: DataOrigin
    version: str
    root: str
    files: list[FileInfo]
    provenance: Provenance


def sha256_file(path: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def safe_id(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)


class Registry:
    def __init__(self, settings: Settings):
        self.s = settings
        self.s.ensure_dirs()

    # ---------- discovery ----------
    def _roots(self) -> list[tuple[DataOrigin, str, Path]]:
        roots: list[tuple[DataOrigin, str, Path]] = []
        if self.s.official_dir.exists():
            for d in sorted(p for p in self.s.official_dir.iterdir() if p.is_dir()):
                roots.append(("official", d.name, d))
        if self.s.uploads_dir.exists():
            for d in sorted(p for p in self.s.uploads_dir.iterdir() if p.is_dir()):
                roots.append(("upload", d.name, d))
        if self.s.fixtures_dir.exists():
            roots.append(("synthetic", "fixtures", self.s.fixtures_dir))
        return roots

    def dataset_dir(self, dataset_id: str) -> Path:
        d = self.s.derived_dir / safe_id(dataset_id)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _manifest(self, origin: DataOrigin, version: str, root: Path) -> DatasetInfo:
        dataset_id = f"{origin}.{safe_id(version)}"
        mpath = self.dataset_dir(dataset_id) / "manifest.json"
        cache: dict = {}
        if mpath.exists():
            old = json.loads(mpath.read_text(encoding="utf-8"))
            cache = {f["rel_path"]: f for f in old.get("files", [])}
            cache["__prov__"] = old.get("provenance")
        files: list[FileInfo] = []
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.name.startswith("_") or p.suffix.lower() not in DATA_EXT:
                continue
            rel = p.relative_to(root).as_posix()
            st = p.stat()
            c = cache.get(rel)
            sha = c["sha256"] if c and c["size_bytes"] == st.st_size and c.get("mtime") == st.st_mtime else sha256_file(p)
            files.append(FileInfo(rel_path=rel, size_bytes=st.st_size, sha256=sha, suffix=p.suffix.lower()))
        agg = hashlib.sha256("".join(f.sha256 for f in files).encode()).hexdigest()
        prov_old = cache.get("__prov__")
        side = root / "_provenance.json"
        note = json.loads(side.read_text(encoding="utf-8")).get("note") if side.exists() else None
        prov = Provenance(
            origin=origin, source_path=str(root), sha256=agg, size_bytes=sum(f.size_bytes for f in files),
            registered_at=(datetime.fromisoformat(prov_old["registered_at"]) if prov_old and prov_old.get("sha256") == agg
                           else datetime.now(timezone.utc)),
            dataset_version=version, note=note or ("SYNTHETIC — not official data" if origin == "synthetic" else None),
        )
        info = DatasetInfo(dataset_id=dataset_id, origin=origin, version=version, root=str(root), files=files, provenance=prov)
        dump = info.model_dump(mode="json")
        mt = {p.relative_to(root).as_posix(): p.stat().st_mtime for p in root.rglob("*") if p.is_file()}
        for f in dump["files"]:
            f["mtime"] = mt.get(f["rel_path"])
        mpath.write_text(json.dumps(dump, indent=1), encoding="utf-8")
        return info

    def list(self) -> list[DatasetInfo]:
        return [self._manifest(o, v, r) for o, v, r in self._roots()]

    def get(self, dataset_id: str) -> DatasetInfo:
        for o, v, r in self._roots():
            if f"{o}.{safe_id(v)}" == dataset_id:
                return self._manifest(o, v, r)
        raise KeyError(dataset_id)

    def file_path(self, dataset_id: str, rel_path: str) -> Path:
        info = self.get(dataset_id)
        root = Path(info.root).resolve()
        p = (root / rel_path).resolve()
        if root not in p.parents or not p.is_file():
            raise KeyError(rel_path)
        return p

    # ---------- uploads ----------
    def store_upload(self, tmp_path: Path, filename: str, sha256: str, note: str | None = None) -> DatasetInfo:
        name = Path(filename).name or "upload.json"
        dest_dir = self.s.uploads_dir / sha256[:12]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / safe_id(name)
        shutil.move(str(tmp_path), dest)
        if dest.suffix.lower() == ".zip":
            safe_extract_zip(dest, dest_dir / "extracted")
        (dest_dir / "_provenance.json").write_text(json.dumps({
            "original_filename": name, "sha256": sha256, "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "note": note}, indent=1), encoding="utf-8")
        return self.get(f"upload.{sha256[:12]}")


def safe_extract_zip(zpath: Path, dest: Path, max_total: int = 20 * 1024**3) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zpath) as z:
        total = sum(i.file_size for i in z.infolist())
        if total > max_total:
            raise ValueError("zip too large when extracted")
        for i in z.infolist():
            target = (dest / i.filename).resolve()
            if root != target and root not in target.parents:
                raise ValueError(f"unsafe zip entry: {i.filename}")
        z.extractall(dest)
