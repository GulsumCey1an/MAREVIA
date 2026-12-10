"""AIS analytics on normalized parquet: summaries and track extraction for map display.
Learning of tanker behaviour (speed profiles, lane offsets, turn points) is P2."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..data.normalize import load_normalized


def tracks_geojson(out_root: Path, stem: str, max_tracks: int = 200, max_points: int = 400,
                   mmsi: str | None = None) -> dict:
    df = load_normalized(out_root, stem, columns=["mmsi", "ts", "lat", "lon", "sog_kn", "name"])
    if mmsi:
        df = df[df["mmsi"] == mmsi]
    df = df.dropna(subset=["mmsi"]).sort_values(["mmsi", "ts"])
    feats = []
    counts = df.groupby("mmsi").size().sort_values(ascending=False)
    for m in counts.index[:max_tracks]:
        g = df[df["mmsi"] == m]
        g = g[~g.duplicated(subset=["ts"])]
        if len(g) > max_points:
            g = g.iloc[np.linspace(0, len(g) - 1, max_points).astype(int)]
        if len(g) < 2:
            continue
        name = g["name"].dropna()
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": g[["lon", "lat"]].round(6).values.tolist()},
                      "properties": {"mmsi": m, "points": int(counts[m]), "name": str(name.iloc[0]) if len(name) else None,
                                     "t_start": g["ts"].iloc[0].isoformat(), "t_end": g["ts"].iloc[-1].isoformat()}})
    return {"type": "FeatureCollection", "features": feats, "truncated": len(counts) > max_tracks}


def summary(out_root: Path, stem: str) -> dict:
    df = load_normalized(out_root, stem, columns=["mmsi", "ts", "sog_kn"])
    per = df.groupby("mmsi").agg(n=("ts", "size"), t0=("ts", "min"), t1=("ts", "max"), sog_med=("sog_kn", "median"))
    return {"rows": int(len(df)), "vessels": int(len(per)),
            "msgs_per_vessel_median": float(per["n"].median()) if len(per) else None,
            "sog_kn_quantiles": {str(q): float(df["sog_kn"].quantile(q)) for q in (0.05, 0.5, 0.95)} if df["sog_kn"].notna().any() else None,
            "time_start": df["ts"].min().isoformat() if len(df) else None,
            "time_end": df["ts"].max().isoformat() if len(df) else None}
