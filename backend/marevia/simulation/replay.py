"""Build historical-replay and counterfactual sessions from the official AIS store.

Assumption (documented): the tanker's own recorded track over the window is used as its passage plan
(route + reference speed). This uses knowledge of the recorded future path; it stands in for the real
passage plan, which is not part of the dataset.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
from shapely.geometry import LineString

from ..core.geo import LocalProjection
from ..core.models import VesselDimensions
from ..data.official_ais import OfficialStore
from ..dynamics.tanker import KN, ShipState, TankerParams
from ..geo.nautical_map import NauticalMap
from ..navigation.route import Route
from .engine import OwnSpec, SessionSpec
from .traffic import HistoricalTraffic

MAX_WINDOW_S = 4 * 3600
MARGIN_S = 600
COUNTERFACTUAL_TIME_FACTOR = 1.3  # simulated own ship may need longer than the recorded passage


def _nz(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else v


def build_replay_spec(store: OfficialStore, dataset_id: str, date: str, track_id: int, mode: str,
                      transit: dict | None = None, t0: float | None = None, t1: float | None = None,
                      profile: dict | None = None, nmap: NauticalMap | None = None, ai_enabled: bool = True,
                      domain=None, use_basemap: bool = True, current: dict | None = None,
                      reactive_targets: bool = False) -> SessionSpec:
    """current: optional uniform current {"set_deg": direction TOWARDS (deg true), "speed_kn", "source"} — explicit input
    only (operator/official). Without it the current is UNKNOWN and not modelled."""
    if mode not in ("historical_replay", "counterfactual"):
        raise ValueError("mode must be historical_replay or counterfactual")
    if nmap is not None and nmap.synthetic:
        raise ValueError("synthetic map must never be combined with official AIS")
    days = store.days()
    if date not in days:
        raise KeyError(f"date not ingested: {date}")
    vs = store.vessels(date)
    row = vs[vs["track_id"] == int(track_id)]
    if row.empty:
        raise KeyError(f"track {track_id} not found on {date}")
    st = row.iloc[0].to_dict()
    if t0 is None:
        t0 = (transit or {}).get("t_south")
        t0 = (t0 - MARGIN_S) if t0 is not None else st["t_first"]
    if t1 is None:
        t1 = (transit or {}).get("t_north")
        t1 = (t1 + MARGIN_S) if t1 is not None else st["t_last"]
    t1 = min(t1, t0 + MAX_WINDOW_S)
    # load window across midnight if needed (track_id is dataset-wide; verified in linkage report)
    use_days = [date]
    i = days.index(date)
    if t1 > pd.Timestamp(date, tz="UTC").timestamp() + 86400 and i + 1 < len(days):
        use_days.append(days[i + 1])
    t_load = t0 + (t1 - t0) * COUNTERFACTUAL_TIME_FACTOR if mode == "counterfactual" else t1
    if t_load > pd.Timestamp(date, tz="UTC").timestamp() + 86400 and i + 1 < len(days) and days[i + 1] not in use_days:
        use_days.append(days[i + 1])
    pos = pd.concat([store.positions(d, t0=t0 - MARGIN_S, t1=t_load) for d in use_days], ignore_index=True)
    statics = {}
    for d in use_days:
        for r in store.vessels(d).to_dict("records"):
            statics.setdefault(int(r["track_id"]), r)
    own_pos = pos[pos["track_id"] == int(track_id)].sort_values("ts").drop_duplicates("ts")
    own_pos = own_pos[(own_pos["ts"] >= t0) & (own_pos["ts"] <= t1)]
    if len(own_pos) < 2:
        raise ValueError("own track has fewer than 2 usable positions in the window")
    t0 = float(own_pos["ts"].iloc[0])  # start exactly on a measured own sample
    t1 = float(own_pos["ts"].iloc[-1])
    traffic = HistoricalTraffic(pos, statics, epoch_unix=t0)
    vid = f"T{int(track_id)}"
    first = own_pos.iloc[0]
    proj = LocalProjection(float(first["lat"]), float(first["lon"]))
    x, y = proj.to_xy(own_pos["lat"].to_numpy(), own_pos["lon"].to_numpy())
    line = LineString(np.column_stack([x, y])).simplify(10.0)
    rxy = np.asarray(line.coords)
    # reference speed at simplified vertices: nearest recorded sample
    sog = own_pos["sog"].to_numpy(dtype=float)
    near = np.argmin(np.hypot(x[None, :] - rxy[:, 0:1], y[None, :] - rxy[:, 1:2]), axis=1)
    sp_kn = pd.Series(sog[near]).ffill().bfill().to_numpy()
    route = Route(rxy, sp_kn)
    params = TankerParams.from_sources(_nz(st.get("length_m")), _nz(st.get("beam_m")), _nz(st.get("draft_m")), profile)
    dims = VesselDimensions(length_m=_nz(st.get("length_m")), beam_m=_nz(st.get("beam_m")), draught_m=_nz(st.get("draft_m")))
    crs0 = _nz(first["heading"]) if _nz(first["heading"]) is not None else _nz(first["cog"])
    if crs0 is None:
        crs0 = float(route.course_at(np.array([0.0]))[0])
    sog0 = _nz(first["sog"]) or float(np.nanmedian(sog))
    name = f"Tanker #{int(track_id)}"
    own = OwnSpec(vessel_id=vid, name=name, params=params, dims=dims, simulated=(mode == "counterfactual"),
                  init=ShipState(0.0, 0.0, float(crs0), 0.0, float(sog0) * KN), route=route, base_course=float(crs0),
                  u_ref_kn=float(np.nanmedian(sog)), ship_type=int(st["ship_type"]) if _nz(st.get("ship_type")) is not None else None,
                  track_id=str(int(track_id)))
    day = date
    bm = None
    if nmap is None and use_basemap:
        from ..geo.basemap import load_basemap
        bm = load_basemap()
    cur_en, cur_src = current_vector(current)
    if mode == "historical_replay":
        notice = (f"TARİHSEL AIS KAYDI ({day}) — canlı trafik DEĞİLDİR. Kaptan önerileri yalnızca danışma amaçlıdır; "
                  "kayıttaki gemi bu önerileri almamış ve uygulamamıştır.")
    else:
        notice = (f"KARŞI-OLGUSAL SİMÜLASYON ({day}) — kendi tanker simüle edilir (tarihsel başlangıç durumundan); diğer gemiler "
                  "tarihsel kayıttan oynatılır ve simüle gemiye TEPKİ VERMEZ.")
        if reactive_targets:
            notice = (f"KARŞI-OLGUSAL SİMÜLASYON ({day}) — kendi tanker simüle; diğer gemiler kayıtlı izlerinde ilerler ve VARSAYILAN "
                      "reaktif modelle yakın tehlikede yavaşlar (gerçek davranış değil, duyarlılık analizi).")
    return SessionSpec(
        session_id=f"{dataset_id}/{date}/T{int(track_id)}/{mode}", title=f"{name} · {date}", mode=mode, origin="official",
        epoch_utc=datetime.fromtimestamp(t0, tz=timezone.utc),
        duration_s=(t1 - t0) * (COUNTERFACTUAL_TIME_FACTOR if mode == "counterfactual" else 1.0), dt_s=1.0, seed=0, own=own, traffic=traffic,
        proj=proj, nmap=nmap, ai_enabled=ai_enabled if mode == "counterfactual" else False, context_rules=["COLREG-9"],
        notice=notice, **({"domain": domain} if domain is not None else {}), basemap=bm,
        current_en=cur_en if mode == "counterfactual" else None, current_source=cur_src if mode == "counterfactual" else None,
        reactive_targets=reactive_targets and mode == "counterfactual",
        meta={"dataset_id": dataset_id, "date": date, "track_id": int(track_id), "t0_unix": t0, "t1_unix": t1,
              "transit": transit, "n_tracks_in_window": len(traffic.tracks),
              "route_assumption": "recorded own track used as passage plan"})


def current_vector(current: dict | None) -> tuple[tuple[float, float] | None, str | None]:
    """{"set_deg", "speed_kn", "source"} -> ((east, north) m/s, source label). Validated; never defaulted."""
    if not current:
        return None, None
    sk, sd = float(current.get("speed_kn", 0.0)), float(current.get("set_deg", 0.0))
    if not (0.0 <= sk <= 8.0) or not (0.0 <= sd <= 360.0):
        raise ValueError("current: speed_kn must be 0..8 and set_deg 0..360")
    if sk == 0.0:
        return None, None
    v = sk * KN
    return (v * float(np.sin(np.radians(sd))), v * float(np.cos(np.radians(sd)))), str(current.get("source") or "operator_input")
