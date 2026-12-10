"""Scenario discovery/parsing. Internal format = `Scenario` model. Official scenario files have an
undocumented schema until release: files that do not parse are listed as `needs_adapter` (never guessed)."""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ValidationError

from ..core.models import Scenario
from ..data.registry import DatasetInfo


class ScenarioEntry(BaseModel):
    scenario_id: str
    title: str
    dataset_id: str
    file: str
    origin: str
    status: str  # "ok" | "needs_adapter"
    error: str | None = None


def _looks_like_scenario(name: str) -> bool:
    n = name.lower()
    return "scenario" in n or "senaryo" in n


def discover(datasets: list[DatasetInfo]) -> tuple[list[ScenarioEntry], dict[str, Scenario]]:
    entries: list[ScenarioEntry] = []
    loaded: dict[str, Scenario] = {}
    for ds in datasets:
        for f in ds.files:
            if not _looks_like_scenario(f.rel_path) or f.suffix not in (".json",):
                continue
            p = Path(ds.root) / f.rel_path
            try:
                obj = json.loads(p.read_text(encoding="utf-8-sig"))
                obj.setdefault("origin", ds.origin)
                if obj["origin"] != ds.origin:  # origin is decided by data location, never by file content
                    obj["origin"] = ds.origin
                sc = Scenario.model_validate(obj)
                sid = f"{ds.dataset_id}/{sc.scenario_id}"
                loaded[sid] = sc
                entries.append(ScenarioEntry(scenario_id=sid, title=sc.title, dataset_id=ds.dataset_id, file=f.rel_path,
                                             origin=ds.origin, status="ok"))
            except (ValidationError, KeyError, json.JSONDecodeError, TypeError) as e:
                entries.append(ScenarioEntry(scenario_id=f"{ds.dataset_id}/{Path(f.rel_path).stem}", title=Path(f.rel_path).stem,
                                             dataset_id=ds.dataset_id, file=f.rel_path, origin=ds.origin,
                                             status="needs_adapter", error=str(e).splitlines()[0][:200]))
    return entries, loaded
