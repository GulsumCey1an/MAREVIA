"""Session analysis tools: risk heatmap, what-if manoeuvre, baseline-vs-AI comparison, exportable report.
All outputs are computed; comparisons use identical initial conditions and the same metric code."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable

import numpy as np

from ..config import CONFIG_VERSION
from ..core.units import norm_deg
from ..dynamics.tanker import KN
from ..navigation.colreg import RULE_TITLES
from ..risk.scoring import predict_ctrv
from .engine import Session, SessionSpec

DISCLAIMER = ("MAREVIA bir yarışma simülasyonu ve karar destek prototipidir; sertifikalı bir seyir sistemi değildir ve gerçek gemi "
              "kontrolünde kullanılamaz.")


def _downsample(rows: list, n: int = 400) -> list:
    if len(rows) <= n:
        return rows
    idx = np.linspace(0, len(rows) - 1, n).astype(int)
    return [rows[i] for i in idx]


# ---------------- heatmap ----------------
def heatmap(sess: Session, half_m: float = 2778.0, n: int = 41, horizon_s: float = 300.0, step_s: float = 15.0) -> dict:
    """Predicted traffic-occupancy risk field around own ship (targets predicted with CTRV over the horizon).
    value(p) = max_{target,tau} exp(-(|p - x_target(tau)| / r_target)^2) * (1 - 0.5 tau/H)."""
    with sess.lock:
        own = sess.own_vessel()
        if own is None:
            return {"cells": [], "note": "own ship has no data"}
        kin = sess._kin(own)
        tg, _, _ = sess._tarr()
    taus = np.arange(0, horizon_s + 1e-9, step_s)
    gx = np.linspace(kin.x - half_m, kin.x + half_m, n)
    gy = np.linspace(kin.y - half_m, kin.y + half_m, n)
    GX, GY = np.meshgrid(gx, gy)
    val = np.zeros_like(GX)
    near = np.hypot(tg.x - kin.x, tg.y - kin.y) <= half_m * 2
    sub = tg.subset(near)
    L = sess.spec.own.params.length_m.value
    if len(sub.ids):
        X, Y = predict_ctrv(sub.x, sub.y, sub.cog, sub.sog, sub.rot, taus)
        r = np.maximum(150.0, L) + 0.5 * np.nan_to_num(sub.length, nan=0.0)
        w = 1 - 0.5 * taus / horizon_s
        for m in range(len(sub.ids)):
            d2 = (GX[..., None] - X[m][None, None]) ** 2 + (GY[..., None] - Y[m][None, None]) ** 2
            val = np.maximum(val, (np.exp(-d2 / r[m] ** 2) * w[None, None]).max(-1))
    lat, lon = sess.spec.proj.to_latlon(GX, GY)
    k = val > 0.05
    cells = [[round(float(a), 6), round(float(b), 6), round(float(v), 3)] for a, b, v in zip(lon[k], lat[k], val[k])]
    return {"t": sess.t, "cell_m": 2 * half_m / (n - 1), "horizon_s": horizon_s, "cells": cells,
            "note": "Öngörülen trafik doluluk riski (hedefler CTRV ile tahmin edildi); olasılık değildir."}


# ---------------- what-if ----------------
def whatif(sess: Session, offset_deg: float, speed_kn: float | None, hold_s: float | None = None) -> dict:
    """Roll out a user manoeuvre and the 'keep plan' option from the current state with the same models the
    captain uses. Does not change the session."""
    with sess.lock:
        own = sess.own_vessel()
        if own is None:
            raise ValueError("own ship has no data at this time")
        kin = sess._kin(own)
        tg, _, _ = sess._tarr()
        base, uref, _ = sess._route_ref(kin.x, kin.y)
        cap = sess.captain
        cfg = cap.cfg
        route = sess.spec.own.route
    rng = np.hypot(tg.x - kin.x, tg.y - kin.y)
    tg = tg.subset(rng <= cfg.consider_range_m)
    u_user = uref if speed_kn is None else float(np.clip(speed_kn, 0.0, cap.p.max_speed_kn.value))
    plans = [(0.0, 0.0, uref, False), (float(np.clip(offset_deg, -45, 45)), max(0.0, uref - u_user), u_user, False)]
    old_hold = cfg.hold_s
    if hold_s is not None:
        cfg.hold_s = float(np.clip(hold_s, 0, cfg.horizon_s))
    try:
        X, Y, PSI, XTE = cap._rollout(kin, plans, route, base)
    finally:
        cfg.hold_s = old_hold
    T = X.shape[1]
    taus = (np.arange(T) + 1) * cfg.pred_dt_s
    out = []
    L = cap.p.length_m.value
    for k, label in enumerate(("Mevcut plan (rota takibi)", "Senin manevran")):
        res = {"label": label, "offset_deg": plans[k][0], "speed_kn": round(plans[k][2], 2),
               "max_route_deviation_m": round(float(np.abs(XTE[k]).max()), 1)}
        if len(tg.ids):
            Xt, Yt = predict_ctrv(tg.x, tg.y, tg.cog, tg.sog, tg.rot, taus)
            dx, dy = Xt - X[k][None], Yt - Y[k][None]
            ps = np.radians(PSI[k])[None]
            idx = cap.dom.index(dx * np.sin(ps) + dy * np.cos(ps), dx * np.cos(ps) - dy * np.sin(ps), L,
                                np.nan_to_num(tg.length, nan=0.0)[:, None])
            dist = np.hypot(dx, dy)
            res["targets"] = sorted([{"target_id": tg.ids[m], "min_dist_m": round(float(dist[m].min()), 1),
                                      "t_min_s": float(taus[dist[m].argmin()]), "min_domain_index": round(float(idx[m].min()), 3)}
                                     for m in range(len(tg.ids))], key=lambda r: r["min_domain_index"])[:8]
            res["min_domain_index"] = round(float(idx.min()), 3)
            res["min_dist_m"] = round(float(dist.min()), 1)
            res["timeline"] = [{"tau": float(taus[i]), "risk": round(float(np.clip(1 - idx[:, i], 0, 1).max()), 3),
                                "min_dist_m": round(float(dist[:, i].min()), 1)} for i in range(T)]
        else:
            res["targets"], res["min_domain_index"], res["min_dist_m"], res["timeline"] = [], None, None, []
        if sess.mapview is not None:
            known, hazard, sep = sess.mapview.hazards(X[k][None], Y[k][None])
            res["map"] = {"known_fraction": round(float(known.mean()), 3), "hazard": bool(hazard.any()), "separation_zone": bool(sep.any())}
        else:
            res["map"] = {"known_fraction": 0.0, "hazard": None, "separation_zone": None,
                          "note": "Harita yok: karaya oturma riski BİLİNMİYOR"}
        lat, lon = sess.spec.proj.to_latlon(X[k], Y[k])
        res["track"] = [[round(float(b), 6), round(float(a), 6)] for a, b in zip(lat, lon)]
        out.append(res)
    return {"t": sess.t, "horizon_s": cfg.horizon_s, "hold_s": hold_s if hold_s is not None else cfg.hold_s, "plans": out,
            "assumptions": "Hedefler sabit dönüş hızıyla (CTRV, 120 sn) sonra düz tahmin edilir; tepki vermezler. Akıntı/rüzgâr yok."}


# ---------------- comparison ----------------
def run_variant(spec_factory: Callable[[], SessionSpec], log_dir, label: str) -> dict:
    t0 = time.time()
    s = Session(spec_factory(), log_dir)
    m = s.run_to_end()
    track = [[r["lon"], r["lat"]] for r in _downsample(s.timeline, 600) if "lon" in r]
    return {"label": label, "mode": s.spec.mode, "ai_enabled": s.spec.ai_enabled, "metrics": m,
            "decision_changes": sum(1 for a in s.audit if a["type"] == "decision"),
            "timeline": _downsample(s.timeline, 300), "track": track, "compute_s": round(time.time() - t0, 1),
            "log": str(s.log_path.name), "_session": s}


def compare(variants: list[tuple[str, Callable[[], SessionSpec]]], log_dir, progress: Callable[[str], None] | None = None) -> dict:
    res = []
    for label, fac in variants:
        if progress:
            progress(label)
        r = run_variant(fac, log_dir, label)
        r.pop("_session")
        res.append(r)
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "variants": res, "summary": _compare_summary(res),
            "fairness": "Tüm varyantlar aynı başlangıç durumu, aynı hedef trafiği, aynı zaman adımı ve aynı metrik koduyla çalıştırıldı.",
            "limitations": _limitations(res)}


def _compare_summary(res: list[dict]) -> list[str]:
    out = []
    by = {r["label"]: r["metrics"] for r in res}
    base = next((r for r in res if not r["ai_enabled"] and r["mode"] != "historical_replay"), None)
    ai = next((r for r in res if r["ai_enabled"]), None)
    if base and ai:
        b, a = base["metrics"], ai["metrics"]
        for key, name, unit in (("min_distance_m", "Minimum mesafe", "m"), ("critical_risk_s", "Kritik risk süresi", "sn"),
                                ("high_risk_s", "Yüksek risk süresi", "sn"), ("collision_events", "Çatışma (gövde teması, hizmet tekneleri hariç)", ""),
                                ("service_craft_contacts", "Pilot/römorkör/liman teknesi teması", ""),
                                ("near_miss_events", "Yakın geçiş (domen kritik)", ""), ("route_deviation_max_m", "Maks. rota sapması", "m"),
                                ("route_completed_t_s", "Rota tamamlama süresi", "sn")):
            out.append(f"{name}: yardımsız {_fmt(b.get(key))} {unit} → AI destekli {_fmt(a.get(key))} {unit}")
    return out


def _fmt(v):
    return "—" if v is None else (f"{v:.0f}" if isinstance(v, float) else str(v))


def _limitations(res) -> list[str]:
    lim = ["Hedef gemiler simüle edilen kendi gemiye tepki vermez (tarihsel kayıt veya sabit hız)."
           , "Akıntı, rüzgâr ve sığ su etkileri modellenmedi (veri yok).",
           "Tanker modeli indirgenmiş dereceli bir modeldir; parametrelerin bir kısmı varsayımdır (kaynak etiketli).",
           "Risk skoru sezgisel bir göstergedir, olasılık değildir.",
           "Pilot botu, römorkör ve liman teknesi (AIS tip 50/52/53) temasları çatışma sayısından ayrı raporlanır: gerçekte tankere yanaşırlar."]
    if any(r["mode"] != "synthetic_sim" for r in res):
        lim.append("Resmî harita/batimetri olmadığından karaya oturma ve sabit engel güvenliği BİLİNMİYOR.")
        lim.append("Kendi tankerin kayıtlı izi geçiş planı (rota) olarak kullanıldı.")
    return lim


# ---------------- report ----------------
def report(sess: Session, comparison: dict | None = None) -> dict:
    sp = sess.spec
    with sess.lock:
        f = sess.frame()
        return {
            "generated_utc": datetime.now(timezone.utc).isoformat(), "config_version": CONFIG_VERSION, "disclaimer": DISCLAIMER,
            "session": {"id": sp.session_id, "title": sp.title, "mode": sp.mode, "origin": sp.origin, "notice": sp.notice,
                        "epoch_utc": sp.epoch_utc.isoformat(), "duration_s": sp.duration_s, "dt_s": sp.dt_s, "seed": sp.seed,
                        "ai_enabled": sp.ai_enabled, "t": sess.t, "status": sess.status.value, "meta": sp.meta,
                        "log_file": sess.log_path.name},
            "own_ship": {"id": sp.own.vessel_id, "name": sp.own.name, "params": sp.own.params.describe()},
            "safety_domain": sp.domain.to_dict(), "captain_config": {k: v for k, v in sp.captain_cfg.__dict__.items()},
            "metrics": sess.metrics.summary(), "latest_decision": f.captain.model_dump() if f.captain else None,
            "audit_trail": sess.audit, "risk_timeline": _downsample(sess.timeline, 500),
            "rules_reference": RULE_TITLES, "comparison": comparison,
        }


def report_markdown(r: dict) -> str:
    s = r["session"]
    m = r["metrics"]
    lines = [f"# MAREVIA Simülasyon Raporu — {s['title']}", "", f"> {r['disclaimer']}", "",
             f"- Oluşturma (UTC): {r['generated_utc']}", f"- Mod: **{s['mode']}** · Veri kaynağı: **{s['origin']}**",
             f"- Uyarı: {s['notice'] or '-'}", f"- Başlangıç (UTC): {s['epoch_utc']} · Süre: {s['duration_s']:.0f} sn · dt: {s['dt_s']} sn",
             f"- AI kaptan: {'açık' if s['ai_enabled'] else 'kapalı'} · Log: `{s['log_file']}`", "", "## Metrikler", "",
             "| Metrik | Değer |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in m.items()]
    lines += ["", "## Kendi gemi parametreleri (kaynak etiketli)", "", "| Parametre | Değer | Kaynak | Not |", "|---|---|---|---|"]
    lines += [f"| {k} | {v['value']} | {v['source']} | {v['note']} |" for k, v in r["own_ship"]["params"].items()]
    d = r.get("latest_decision")
    if d:
        lines += ["", "## Son kaptan kararı", "", f"- Eylem: **{d['action']}** (güven {d['confidence']:.2f})",
                  f"- Durum: {d['situation']}", f"- Neden önemli: {d['why_it_matters']}",
                  f"- Kurallar: {', '.join(RULE_TITLES.get(x, x) for x in d['rules'])}", f"- Seçim gerekçesi: {d['selected_reason']}"]
        lines += [f"- Reddedilen: {o['label']} — {o['reason']}" for o in d["rejected"]]
    lines += ["", "## Denetim kaydı (karar ve risk değişimleri)", "", "| t (sn) | Tür | Ayrıntı |", "|---|---|---|"]
    for a in r["audit_trail"][:400]:
        if a["type"] == "decision":
            lines.append(f"| {a['t']:.0f} | karar | {a['action']} ({a['offset_deg']:+.0f}°) · {a['selected_reason']} |")
        else:
            lines.append(f"| {a['t']:.0f} | risk | {a['target']} → {a['level']} |")
    c = r.get("comparison")
    if c:
        lines += ["", "## Karşılaştırma (aynı başlangıç koşulları)", ""] + [f"- {x}" for x in c["summary"]]
        lines += ["", "Sınırlamalar:"] + [f"- {x}" for x in c["limitations"]]
    return "\n".join(lines) + "\n"


def course_label(offset: float) -> str:
    return "rotayı koru" if offset == 0 else (f"sancağa {offset:.0f}°" if offset > 0 else f"iskeleye {-offset:.0f}°")


__all__ = ["heatmap", "whatif", "compare", "report", "report_markdown", "norm_deg", "KN"]
