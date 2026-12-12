"""Statik güvenlik danışmanı (EK bilgi; resmî puan/çıktı DEĞİLDİR).

Yalnızca paketteki statik haritayı kullanır:
- kara (LNDARE poligon), resmî sığlık (DEPARE, DRVAL2 ≤ 10 m), nokta tipi sabit engel (LNDARE nokta: kaya/adacık),
- konumdaki derinlik bandı (DEPARE DRVAL1–DRVAL2) ve tanker su çekimiyle uyum uyarısı (geniş bant → belirsiz),
- köprü tabliyesi altında olma ve VERCLR (dikey açıklık). Tankerin hava çekimi (air draught) pakette YOK → dikey
  açıklık uygunluğu "bilinmiyor" olarak raporlanır.
- mevcut COG/SOG ile ileriye ışın: ilk statik tehlikeye mesafe ve tahmini varış süresi.

Resmî karaya oturma ölçütü (HaritaKontrol: LNDARE ya da DRVAL2 ≤ 10 m) DEĞİŞMEZ; buradaki uyarılar ayrı bir danışmandır.
Resmî CPA/TCPA (gemi–gemi) ile karıştırılmaz.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

LAT0 = 41.1
KX = 111320.0 * math.cos(math.radians(LAT0))
KY = 110574.0
RAY_M = 3000.0
UKC_PAY_M = 5.0  # VARSAYIM: "uyumlu" demek için DRVAL1 ≥ su çekimi + 5 m


def _xy(lon, lat):
    return (np.asarray(lon, float) - 29.0) * KX, (np.asarray(lat, float) - LAT0) * KY


@lru_cache(maxsize=2)
def _geoms(pkg_dir: str):
    import shapely
    from shapely.geometry import shape
    from shapely.ops import transform
    from .package import get_package
    from pathlib import Path
    gj = get_package(Path(pkg_dir)).map_geojson()

    def tf(g):
        return transform(lambda x, y, z=None: _xy(x, y), g)
    land, shallow, pts, depare, bridges = [], [], [], [], []
    for f in gj["features"]:
        p = f["properties"]; n = p.get("nesne"); g = shape(f["geometry"])
        if n == "LNDARE":
            (pts if g.geom_type == "Point" else land).append(tf(g))
        elif n == "DEPARE" and g.geom_type in ("Polygon", "MultiPolygon"):
            d1, d2 = p.get("DRVAL1"), p.get("DRVAL2")
            depare.append((tf(g), None if d1 is None else float(d1), None if d2 is None else float(d2)))
            if d2 is not None and float(d2) <= 10.0:
                shallow.append(tf(g))
        elif n == "BRIDGE" and g.geom_type in ("Polygon", "MultiPolygon") and p.get("VERCLR") is not None:
            bridges.append((tf(g), float(p["VERCLR"])))
    U = shapely.union_all
    land_u, sh_u = U(land), U(shallow)
    haz = U([land_u, sh_u] + [q.buffer(15.0) for q in pts])
    tree = shapely.STRtree([d[0] for d in depare])
    return {"land": land_u, "shallow": sh_u, "pts": U(pts) if pts else None, "haz": haz, "depare": depare, "tree": tree,
            "bridges": bridges, "n_pts": len(pts)}


def advisor(pkg, traj: list[dict], draft_m: float | None) -> dict:
    import shapely
    from shapely.geometry import LineString, Point
    G = _geoms(str(pkg.dir))
    lat = np.array([r["lat"] for r in traj]); lon = np.array([r["lon"] for r in traj])
    cog = np.array([r["cog"] for r in traj]); sog = np.array([r["sog"] for r in traj])
    x, y = _xy(lon, lat)
    P = shapely.points(x, y)
    d_land = shapely.distance(P, G["land"])
    d_sh = shapely.distance(P, G["shallow"])
    d_pt = shapely.distance(P, G["pts"]) if G["pts"] is not None else np.full(len(P), np.nan)
    rows = []
    for i in range(len(traj)):
        c = math.radians(cog[i])
        ray = LineString([(x[i], y[i]), (x[i] + RAY_M * math.sin(c), y[i] + RAY_M * math.cos(c))])
        hit = ray.intersection(G["haz"])
        ahead = None if hit.is_empty else float(Point(x[i], y[i]).distance(hit))
        v = sog[i] * 1852 / 3600
        t_ahead = None if ahead is None or v <= 0 else ahead / v
        idx = G["tree"].query(P[i], predicate="within")
        d1s = [G["depare"][j][1] for j in idx if G["depare"][j][1] is not None]
        d2s = [G["depare"][j][2] for j in idx if G["depare"][j][2] is not None]
        band = None if not d1s else (min(d1s), min(d2s) if d2s else None)
        if band is None:
            dep = "bilinmiyor"
        elif draft_m is None:
            dep = "su çekimi yok"
        elif band[0] >= draft_m + UKC_PAY_M:
            dep = "uyumlu"
        elif band[0] >= draft_m:
            dep = "sınırda"
        else:
            dep = "olası uyumsuz"
        # köprü altı: bir önceki adımdan bu adıma giden doğru parçası tabliye poligonunu kesiyor mu (30 sn ≈ 150–200 m)
        seg = LineString([(x[i - 1], y[i - 1]), (x[i], y[i])]) if i > 0 else Point(x[i], y[i])
        br = next((vc for g, vc in G["bridges"] if g.intersects(seg)), None)
        lvl = 0
        if min(d_land[i], d_sh[i]) < 100 or (t_ahead is not None and t_ahead < 120):
            lvl = 2
        elif min(d_land[i], d_sh[i]) < 250 or (t_ahead is not None and t_ahead < 300) or dep == "olası uyumsuz":
            lvl = 1
        rows.append({"t": traj[i]["t"], "kara_m": round(float(d_land[i]), 1), "sig_m": round(float(d_sh[i]), 1),
                     "engel_m": None if np.isnan(d_pt[i]) else round(float(d_pt[i]), 1),
                     "ileri_tehlike_m": None if ahead is None else round(ahead, 1),
                     "ileri_tehlike_sn": None if t_ahead is None else round(t_ahead, 1),
                     "derinlik_bandi": None if band is None else list(band), "derinlik_uyum": dep,
                     "kopru_verclr_m": br, "seviye": lvl})
    lv = np.array([r["seviye"] for r in rows])
    ta = [r["ileri_tehlike_sn"] for r in rows if r["ileri_tehlike_sn"] is not None]
    return {"not": "EK statik danışman — resmî puanlama/CPA değildir. Derinlik bantları geniştir: gerçek omurga altı açıklığı (UKC) "
                   "hesaplanamaz. Tanker hava çekimi pakette yok: köprü dikey açıklığı yalnızca bilgi olarak gösterilir.",
            "varsayimlar": {"uyumlu_icin_pay_m": UKC_PAY_M, "isin_m": RAY_M, "nokta_engel_tamponu_m": 15.0,
                            "seviye": "2: kara/sığlığa <100 m ya da ileride <120 sn; 1: <250 m, <300 sn ya da derinlik olası uyumsuz"},
            "ozet": {"min_kara_m": round(float(d_land.min()), 1), "min_sig_m": round(float(d_sh.min()), 1),
                     "min_engel_m": None if np.isnan(d_pt).all() else round(float(np.nanmin(d_pt)), 1),
                     "min_ileri_tehlike_sn": round(min(ta), 1) if ta else None,
                     "adim_seviye2": int((lv == 2).sum()), "adim_seviye1": int((lv == 1).sum()),
                     "derinlik_olasi_uyumsuz_adim": sum(r["derinlik_uyum"] == "olası uyumsuz" for r in rows),
                     "kopru_alti_adim": sum(r["kopru_verclr_m"] is not None for r in rows),
                     "kopru_verclr_m": sorted({vc for _, vc in G["bridges"]}),
                     "nokta_engel_sayisi": G["n_pts"], "kopru_ayagi_geometrisi": "haritada YOK (PYLONS/PILPNT nesnesi bulunmuyor)"},
            "adimlar": rows}
