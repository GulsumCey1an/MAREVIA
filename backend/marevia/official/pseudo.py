"""Catalog-derived evaluation scenarios ("pseudo scenarios") for closed-loop validation/test.

NOT official scenarios. Built in the official scenario format from a catalogued passage so the same runner can
be evaluated on many held-out passages: baslangic = the passage's own AIS record at the entry gate,
gecmis = its records in the 300 s before entry, trafik = daily AIS v1.0 records (all other vessels) from
t0-300 to t0+max_sure_sn, gercek_iz = its own records after entry (evaluation only). fizik / bitis / cpa_kontrol
are copied from the first official open scenario (template) and recorded in `tur`.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import Settings
from ..data.official_ais import OfficialStore
from .dataset import BBOX, catalog
from .package import get_package
from .scenario import Scenario, parse_scenario

FIELDS = ["track_id", "ts", "lat", "lon", "sog", "cog", "heading", "rot_raw", "rot_deg_min", "ship_type", "length_m", "beam_m", "draft_m"]


def _template(pkg):
    f = pkg.scenario_files()[0]
    s = json.loads(f.read_text(encoding="utf-8"))
    return {k: s[k] for k in ("format_surumu", "adim_sn", "fizik", "bitis", "cpa_kontrol")}, s["senaryo_id"]


def _clean_records(df: pd.DataFrame) -> list[dict]:
    df = df.astype(object).where(pd.notna(df), None)
    return df.to_dict("records")


def build_pseudo(passage_id: str, cut: pd.DataFrame | None = None, store: OfficialStore | None = None) -> Scenario:
    pkg = get_package()
    cat = catalog(pkg).set_index("passage_id")
    meta = cat.loc[passage_id]
    if cut is None:
        cut = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", dtype={"passage_id": str})
    g = cut[cut.passage_id == passage_id].drop_duplicates("ts", keep="last").sort_values("ts")
    t0 = float(meta.giris_ts)
    start = g[g.ts == t0]
    if start.empty:
        raise ValueError(f"{passage_id}: no record at the entry gate")
    st = start.iloc[-1]
    tpl, tpl_id = _template(pkg)
    s = Settings()
    store = store or OfficialStore(s.official_dir / "v1.0", s.derived_dir / "official.v1.0")
    t1 = t0 + float(tpl["bitis"]["max_sure_sn"])
    parts = []
    for d in sorted({pd.to_datetime(v, unit="s").strftime("%Y-%m-%d") for v in (t0 - 300, t1)}):
        try:
            p = store.positions(d, t0=t0 - 300, t1=t1, bbox=BBOX, usable_only=False)
            v = store.vessels(d)[["track_id", "ship_type", "length_m", "beam_m", "draft_m"]]
        except KeyError:
            continue
        parts.append(p.merge(v, on="track_id", how="left"))
    tr = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=FIELDS)
    tr = tr[tr.track_id != int(meta.track_id)].rename(columns={"rot": "rot_deg_min"})
    tr = tr.reindex(columns=FIELDS).sort_values("ts", kind="stable")
    num = lambda v: None if pd.isna(v) else float(v)  # noqa: E731
    obj = {**tpl, "senaryo_id": f"pseudo_{passage_id}", "tur": f"katalogdan_turetilmis (sablon {tpl_id}; RESMI DEGIL)",
           "t0_ts": t0, "gemi": {"length_m": num(meta.length_m), "beam_m": num(meta.beam_m), "draft_m": num(meta.draft_m)},
           "baslangic": {"t": 0, "ts": t0, "lat": float(st.lat), "lon": float(st.lon), "sog": num(st.sog), "cog": num(st.cog)},
           "gecmis": _clean_records(g[g.ts < t0][["ts", "lat", "lon", "sog", "cog", "heading"]]),
           "trafik": _clean_records(tr),
           "gercek_iz": _clean_records(g[g.ts >= t0][["ts", "lat", "lon", "sog", "cog", "heading"]])}
    if obj["baslangic"]["sog"] is None or obj["baslangic"]["cog"] is None:
        raise ValueError(f"{passage_id}: entry record lacks sog/cog")
    return parse_scenario(obj, f"pseudo:{passage_id}")
