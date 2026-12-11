"""Explainable rule-based AIS anomaly detection on official data (BONUS requirement).

Deterministic rules with stated thresholds (no ML, nothing trained). Every event carries the rule, the measured
values, location and time window, so the operator/jury can verify it. Detected per UTC day from the ingested
parquet (bounded, one day at a time) and cached.

Rules (thresholds are ASSUMED engineering values unless a source is given):
  position_jump        record flagged by ingest: implied speed > 50 kn over > 250 m (GNSS/identity error)
  ais_gap              vessel >= 50 m: > 10 min without a fix while moving inside the strait ("dark period")
  speed_limit          cargo/tanker (AIS 70-89) above 10 kn SOG for >= 2 min inside the strait (reference: Turkish
                       Straits traffic regulation 10 kn over-ground limit; permits/exemptions are not in the data)
  sog_inconsistent     reported SOG differs from position-derived speed by > 5 kn (sustained >= 3 fixes)
  heading_cog_mismatch |heading - COG| > 60 deg at SOG > 4 kn for vessels >= 50 m (sustained >= 3 fixes)
  unexpected_stop      vessel >= 50 m (not pilot/tug/tender) below 0.5 kn for >= 10 min >= 250 m off the
                       OSM coastline inside the strait (stopped in the fairway)
  static_inconsistent  AIS dimensions: a + b differs from reported length by > 2 m
  transit_speed_outlier tanker transit whose median SOG deviates > 3 robust z (MAD) from all tanker transits
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.official_ais import Q_JUMP, Q_UNUSABLE, OfficialStore, _haversine_np

STRAIT_LAT = (41.0, 41.22)
SERVICE = {50, 52, 53}
MAX_PER_TYPE = 400

RULES_TR = {
    "position_jump": "Konum sıçraması (fiziksel olarak imkânsız hız: >50 kn, >250 m)",
    "ais_gap": "AIS sessizliği: ≥50 m gemi boğaz içinde hareket hâlindeyken >10 dk veri yok",
    "speed_limit": "Hız sınırı aşımı: yük gemisi/tanker (AIS 70-89) boğaz içinde ≥2 dk >10 kn (referans eşik 10 kn: Türk Boğazları Deniz Trafik Düzeni Tüzüğü'ndeki yer hızı sınırı olarak alınmıştır, resmî metinle teyit edilmeli; dümen tutma amaçlı izin/muafiyet verisi yok)",
    "sog_inconsistent": "Bildirilen SOG ile konumdan türetilen hız arasında >5 kn fark (≥3 ardışık kayıt)",
    "heading_cog_mismatch": "Pruva ile rota (COG) arasında >60° fark, SOG >4 kn (sensör hatası veya aşırı sürüklenme)",
    "unexpected_stop": "Kanalda beklenmeyen duruş: ≥50 m gemi, kıyıdan ≥250 m açıkta ≥10 dk <0.5 kn",
    "static_inconsistent": "Statik veri tutarsızlığı: a+b ≠ bildirilen boy (>2 m)",
    "transit_speed_outlier": "Geçiş hızı aykırı: medyan SOG tüm tanker geçişlerine göre >3 robust z",
}
SEVERITY = {"position_jump": "medium", "ais_gap": "medium", "speed_limit": "low", "sog_inconsistent": "low",
            "heading_cog_mismatch": "low", "unexpected_stop": "high", "static_inconsistent": "low", "transit_speed_outlier": "low"}


def _runs(df: pd.DataFrame, cond: np.ndarray, min_n: int, min_dur_s: float) -> pd.DataFrame:
    """Contiguous runs of `cond` per track with >= min_n fixes and >= min_dur_s duration."""
    if not cond.any():
        return pd.DataFrame()
    tid = df["track_id"].to_numpy()
    brk = np.r_[True, (tid[1:] != tid[:-1]) | (cond[1:] != cond[:-1])]
    rid = np.cumsum(brk)
    sub = df.assign(_rid=rid)[cond]
    g = sub.groupby("_rid")
    r = pd.DataFrame({"track_id": g["track_id"].first(), "t_start": g["ts"].min(), "t_end": g["ts"].max(), "n": g.size(),
                      "lat": g["lat"].first(), "lon": g["lon"].first()})
    return r[(r["n"] >= min_n) & (r["t_end"] - r["t_start"] >= min_dur_s)]


def _ev(kind, row, detail, vs) -> dict:
    tid = int(row["track_id"])
    st = vs.get(tid, {})
    return {"type": kind, "severity": SEVERITY[kind], "rule": RULES_TR[kind], "track_id": tid,
            "ship_type": None if pd.isna(st.get("ship_type")) else int(st.get("ship_type")),
            "type_class": st.get("type_class"), "length_m": None if pd.isna(st.get("length_m")) else float(st.get("length_m")),
            "t_start": float(row["t_start"]), "t_end": float(row["t_end"]), "lat": round(float(row["lat"]), 6),
            "lon": round(float(row["lon"]), 6), "detail": detail}


def detect_day(store: OfficialStore, date: str, basemap=None) -> dict:
    raw = store.positions(date, usable_only=False)
    vdf = store.vessels(date)
    vs = {int(r["track_id"]): r for r in vdf.to_dict("records")}
    raw = raw.sort_values(["track_id", "ts"], kind="stable").reset_index(drop=True)
    events: list[dict] = []
    # --- position jumps (flagged at ingest)
    j = raw[(raw["q"].to_numpy() & Q_JUMP) != 0]
    for _, r in j.head(MAX_PER_TYPE).iterrows():
        events.append(_ev("position_jump", {"track_id": r["track_id"], "t_start": r["ts"], "t_end": r["ts"], "lat": r["lat"], "lon": r["lon"]},
                          "kayıt replay/analizden çıkarıldı (Q_JUMP)", vs))
    df = raw[(raw["q"].to_numpy() & Q_UNUSABLE) == 0].reset_index(drop=True)
    if df.empty:
        return {"date": date, "events": events, "counts": _counts(events)}
    tid = df["track_id"].to_numpy()
    ts = df["ts"].to_numpy(float)
    la, lo = df["lat"].to_numpy(float), df["lon"].to_numpy(float)
    sog = df["sog"].to_numpy(float)
    same = np.r_[False, tid[1:] == tid[:-1]]
    dt = np.r_[np.nan, np.diff(ts)]
    in_strait = (la >= STRAIT_LAT[0]) & (la <= STRAIT_LAT[1])
    length = df["track_id"].map(lambda t: vs.get(int(t), {}).get("length_m")).to_numpy(float)
    stype = df["track_id"].map(lambda t: vs.get(int(t), {}).get("ship_type")).to_numpy(float)
    big = length >= 50
    # --- AIS gaps while moving inside the strait
    prev_sog = np.r_[np.nan, sog[:-1]]
    prev_in = np.r_[False, in_strait[:-1]]
    gi = np.where(same & big & (dt > 600) & prev_in & in_strait & ((prev_sog >= 2) | (sog >= 2)))[0]
    for i in gi[:MAX_PER_TYPE]:
        events.append(_ev("ais_gap", {"track_id": tid[i], "t_start": ts[i - 1], "t_end": ts[i], "lat": la[i - 1], "lon": lo[i - 1]},
                          f"{dt[i] / 60:.1f} dk veri yok; önce {prev_sog[i]:.1f} kn, sonra {sog[i]:.1f} kn", vs))
    # --- speed limit (sustained)
    cargo_tanker = (stype >= 70) & (stype <= 89)
    r = _runs(df, cargo_tanker & in_strait & (sog > 10.0), 3, 120)
    for _, x in r.head(MAX_PER_TYPE).iterrows():
        m = df[(df.track_id == x.track_id) & df.ts.between(x.t_start, x.t_end)]["sog"]
        events.append(_ev("speed_limit", x, f"{(x.t_end - x.t_start) / 60:.1f} dk, maks. {m.max():.1f} kn, medyan {m.median():.1f} kn", vs))
    # --- SOG vs position-derived speed
    d = np.r_[np.nan, _haversine_np(la[:-1], lo[:-1], la[1:], lo[1:])]
    with np.errstate(divide="ignore", invalid="ignore"):
        v_impl = d / dt * 3600 / 1852
    cond = same & (dt >= 20) & (dt <= 300) & (d > 100) & (np.abs(v_impl - sog) > 5)
    r = _runs(df, cond, 3, 60)
    for _, x in r.head(MAX_PER_TYPE).iterrows():
        sel = (tid == x.track_id) & (ts >= x.t_start) & (ts <= x.t_end) & cond
        events.append(_ev("sog_inconsistent", x, f"bildirilen medyan {np.nanmedian(sog[sel]):.1f} kn, konumdan {np.nanmedian(v_impl[sel]):.1f} kn", vs))
    # --- heading vs COG
    hd, cg = df["heading"].to_numpy(float), df["cog"].to_numpy(float)
    diff = np.abs(((cg - hd + 180) % 360) - 180)
    cond = big & (sog > 4) & (diff > 60)
    r = _runs(df, np.nan_to_num(cond, nan=False).astype(bool), 3, 60)
    for _, x in r.head(MAX_PER_TYPE).iterrows():
        sel = (tid == x.track_id) & (ts >= x.t_start) & (ts <= x.t_end)
        events.append(_ev("heading_cog_mismatch", x, f"medyan fark {np.nanmedian(diff[sel]):.0f}°", vs))
    # --- unexpected stop in the fairway
    off = np.ones(len(df), bool)
    if basemap is not None:
        from shapely import distance, points
        cand = np.where(big & in_strait & (sog < 0.5))[0]
        if len(cand):
            dd = distance(basemap.land.boundary, points(lo[cand], la[cand])) * 111_320 * np.cos(np.radians(41.1))
            off[:] = False
            off[cand] = dd >= 250
    cond = big & in_strait & (sog < 0.5) & off & ~np.isin(stype, list(SERVICE))
    r = _runs(df, cond, 3, 600)
    for _, x in r.head(MAX_PER_TYPE).iterrows():
        events.append(_ev("unexpected_stop", x, f"{(x.t_end - x.t_start) / 60:.0f} dk durağan, kıyıdan ≥250 m" +
                          ("" if basemap is not None else " (kıyı altlığı yok: kıyı mesafesi kontrol edilmedi)"), vs))
    # --- static inconsistencies
    for t, st in vs.items():
        if bool(st.get("dims_inconsistent")) and st.get("n_usable", 0) > 0 and len(events) < 20000:
            events.append(_ev("static_inconsistent", {"track_id": t, "t_start": st.get("t_first"), "t_end": st.get("t_last"),
                                                       "lat": st.get("lat_first"), "lon": st.get("lon_first")},
                              f"a+b={float((st.get('a') or 0) + (st.get('b') or 0)):.0f} m, boy={float(st.get('length_m')):.0f} m", vs))
    return {"date": date, "events": events, "counts": _counts(events)}


def transit_speed_outliers(transits: list[dict], z_max: float = 3.0) -> list[dict]:
    v = np.array([t.get("sog_median") if t.get("sog_median") is not None else np.nan for t in transits], float)
    ok = ~np.isnan(v)
    if ok.sum() < 10:
        return []
    med = float(np.median(v[ok]))
    mad = float(np.median(np.abs(v[ok] - med))) * 1.4826 or 1e-6
    out = []
    for t, x in zip(transits, v):
        if not np.isnan(x) and abs(x - med) / mad > z_max:
            out.append({"type": "transit_speed_outlier", "severity": SEVERITY["transit_speed_outlier"],
                        "rule": RULES_TR["transit_speed_outlier"], "track_id": t["track_id"], "date": t.get("date"),
                        "t_start": t.get("t_south"), "t_end": t.get("t_north"), "lat": None, "lon": None,
                        "detail": f"medyan {x:.1f} kn; tüm geçişler medyan {med:.1f} kn, robust z {(x - med) / mad:+.1f}"})
    return out


def _counts(events: list[dict]) -> dict:
    c: dict[str, int] = {}
    for e in events:
        c[e["type"]] = c.get(e["type"], 0) + 1
    return c
