"""Explainable deterministic captain (decision support for SIMULATION; not certified, not for real ship control).

Every DECIDE_EVERY_S seconds:
 1. Assess each target within range: CPA/TCPA, relative bearing, COLREG encounter, risk score, data quality.
 2. Generate candidate manoeuvres: course offset relative to the route x speed reduction (+ emergency).
 3. Roll out own ship with the tanker dynamics model (alteration held HOLD_S, then pure-pursuit back to
    route) and targets with constant-turn-rate prediction; compute safety-domain intrusion over the horizon.
 4. Cost = intrusion + predicted contact + COLREG compliance + route deviation + map hazards + speed loss +
    manoeuvre size + hysteresis. Pick the minimum; keep the active manoeuvre unless clearly better (hysteresis).
 5. Explain: situation, why it matters, applicable rules, selected action, rejected alternatives, confidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..core.geo import bearing_deg
from ..core.models import CaptainDecision, RejectedOption, TargetAssessment
from ..core.units import angle_diff, norm_deg
from ..dynamics.tanker import KN, TankerParams, step_batch
from ..risk.cpa import cpa_tcpa_xy
from ..risk.scoring import SafetyDomain, level_of, predict_ctrv, risk_score
from .colreg import classify
from .route import Route

QUALITY_WEIGHT = {"measured": 1.0, "simulated": 1.0, "interpolated": 0.9, "stale": 0.6}


@dataclass
class CaptainConfig:
    decide_every_s: float = 5.0
    horizon_s: float = 480.0
    pred_dt_s: float = 10.0
    hold_s: float = 150.0
    offsets_deg: tuple[float, ...] = (-30, -20, -10, 0, 10, 20, 30)
    speed_steps_kn: tuple[float, ...] = (0.0, 2.0)  # narrow channel: large slow-downs lose steerage / meet following traffic
    consider_range_m: float = 5556.0  # 3 nm
    corridor_half_m: float = 150.0
    lookahead_L: float = 3.0
    min_hold_s: float = 90.0
    switch_margin: float = 4.0
    clear_after_s: float = 45.0
    stale_ignore_s: float = 600.0
    w_intrusion: float = 100.0
    w_contact: float = 1000.0
    w_rule: float = 80.0  # near-hard: departing from Rules 14/15/17(c) only to avoid immediate danger (Rule 2(b))
    w_side_switch: float = 30.0  # reversing the side of an ongoing alteration (port <-> starboard)
    w_stand_on: float = 6.0
    w_dev: float = 4.0
    w_map: float = 800.0
    w_tss: float = 20.0
    w_speed: float = 15.0  # tuned on real counterfactuals: cheap slow-downs created new encounters
    w_manoeuvre: float = 1.0
    w_hysteresis: float = 4.0
    imminent_s: float = 180.0
    tail_s: float = 600.0  # linear CPA look-ahead beyond the rollout horizon
    tail_weight: float = 0.6  # predicted contact/critical intrusion within this time => emergency warning
    small_craft_m: float = 20.0  # COLREG 9(b): vessels < 20 m shall not impede in a narrow channel
    ukc_m: float = 1.0  # under-keel clearance required when depth is charted
    # Without an official chart, water outside the corridor of the recorded (actually sailed) track is UNKNOWN and is
    # never treated as safe: leaving it is penalised like a near-hazard (fraction of predicted time outside).
    unknown_water_m: float = 200.0
    # minimal intervention (Rule 8: no unnecessary manoeuvres; narrow-channel practice): keep the passage plan while
    # its predicted min domain index stays >= act_threshold with no predicted contact/hazard. 0 disables the gate.
    act_threshold: float = 0.6
    w_unknown_water: float = 400.0


@dataclass
class OwnKin:
    x: float
    y: float
    psi: float  # heading deg
    r: float  # deg/s
    u: float  # m/s
    quality: str = "simulated"
    course_known: bool = True
    speed_known: bool = True
    cog: float | None = None  # course over ground (deg); None => heading. Velocity for CPA uses COG (P3 audit fix:
    #                           tanker COG-heading difference measured median 4.2 deg, p90 13.4 deg in the Bosphorus)

    @property
    def course(self) -> float:
        return self.psi if self.cog is None or np.isnan(self.cog) else self.cog


@dataclass
class Targets:
    ids: list[str]
    x: np.ndarray
    y: np.ndarray
    cog: np.ndarray  # nan if unknown
    sog: np.ndarray  # nan if unknown
    rot: np.ndarray  # nan if unknown
    length: np.ndarray  # nan if unknown
    quality: list[str]
    age: np.ndarray
    names: list[str] = field(default_factory=list)

    def subset(self, m: np.ndarray) -> "Targets":
        idx = np.where(m)[0]
        return Targets([self.ids[i] for i in idx], self.x[idx], self.y[idx], self.cog[idx], self.sog[idx], self.rot[idx],
                       self.length[idx], [self.quality[i] for i in idx], self.age[idx],
                       [self.names[i] for i in idx] if self.names else [])


@dataclass
class MapView:
    """Vectorized map hazard queries in ENU via a lat/lon converter. Any None -> UNKNOWN."""
    to_latlon: object
    land: object | None = None
    shallow: object | None = None  # union of charted areas with depth < draft + UKC
    separation: object | None = None
    coverage: object | None = None
    depth_known: bool = True  # False for the OSM visual basemap: land is known, water depth is NOT
    source: str = "official_map"

    def hazards(self, X: np.ndarray, Y: np.ndarray):
        import shapely

        lat, lon = self.to_latlon(X, Y)
        z = np.zeros(X.shape, bool)
        known = shapely.contains_xy(self.coverage, lon, lat) if self.coverage is not None else z
        land = shapely.contains_xy(self.land, lon, lat) & known if self.land is not None else z
        shallow = shapely.contains_xy(self.shallow, lon, lat) & known if self.shallow is not None else z
        sep = shapely.contains_xy(self.separation, lon, lat) & known if self.separation is not None else z
        return known, land | shallow, sep


@dataclass
class _Active:
    offset: float = 0.0
    dspeed: float = 0.0
    since: float = -1e9
    emergency: bool = False


class Captain:
    def __init__(self, params: TankerParams, cfg: CaptainConfig | None = None, domain: SafetyDomain | None = None,
                 narrow_channel: bool = True):
        self.p = params
        self.cfg = cfg or CaptainConfig()
        self.dom = domain or SafetyDomain()
        self.narrow_channel = narrow_channel
        self.active = _Active()
        self.last: CaptainDecision | None = None
        self.last_t = -1e9
        self.clear_since: float | None = None
        self.current_en: tuple[float, float] | None = None  # explicit operator/official input only (m/s)

    def reset(self):
        self.active, self.last, self.last_t, self.clear_since = _Active(), None, -1e9, None

    # ---------------- assessments ----------------
    def predict_own_along_route(self, own: OwnKin, route: Route | None, taus: np.ndarray):
        """Own predicted positions/headings when following the passage plan at current speed, keeping the current
        cross-track offset. None without a route (then linear CPA is the only prediction)."""
        if route is None:
            return None
        s0, xte0, _ = route.project(np.array([own.x]), np.array([own.y]))
        s = s0[0] + own.u * taus
        px, py = route.point_at(s)
        crs = route.course_at(np.minimum(s, route.length - 1e-6))
        cr = np.radians(crs)
        e = float(xte0[0])
        return px + e * np.cos(cr), py - e * np.sin(cr), crs

    def assess(self, own: OwnKin, tg: Targets, t: float, route: Route | None = None) -> list[TargetAssessment]:
        """Per-target risk. CPA/TCPA = standard linear relative-motion values (own COG/SOG). With a passage plan the
        risk score uses the ROUTE-AWARE predicted closest approach instead (own ship follows the plan around the
        bends, targets constant-turn-rate): straight-line CPA in the curved Bosphorus pointed at moored craft on the
        shore and produced false high risk (P3 audit: 113/128 high/critical assessments on stationary targets)."""
        L = self.p.length_m.value
        out = []
        sog_own = own.u / KN
        M = len(tg.ids)
        pr = None
        if M:
            taus = np.arange(0.0, self.dom.t_horizon_s + 1e-6, 10.0)
            po = self.predict_own_along_route(own, route, taus)
            if po is not None:
                Xt, Yt = predict_ctrv(tg.x, tg.y, tg.cog, tg.sog, tg.rot, taus, max_rot_deg_min=self.p.rot_max_deg_min.value)
                D = np.hypot(Xt - po[0][None], Yt - po[1][None])
                k = D.argmin(axis=1)
                ar = np.arange(M)
                hd = np.radians(po[2][k])
                dxk, dyk = Xt[ar, k] - po[0][k], Yt[ar, k] - po[1][k]
                rel_k = np.degrees(np.arctan2(dxk * np.cos(hd) - dyk * np.sin(hd), dxk * np.sin(hd) + dyk * np.cos(hd))) % 360
                Lt_all = np.nan_to_num(tg.length, nan=0.0)
                idx_k = self.dom.index(dxk * np.sin(hd) + dyk * np.cos(hd), dxk * np.cos(hd) - dyk * np.sin(hd), L, Lt_all)
                pr = (D[ar, k], taus[k], rel_k, idx_k)
        for i, tid in enumerate(tg.ids):
            dx, dy = tg.x[i] - own.x, tg.y[i] - own.y
            rng = float(np.hypot(dx, dy))
            brg = float(norm_deg(np.degrees(np.arctan2(dx, dy))))
            rel = norm_deg(brg - own.psi)
            cog, sog = tg.cog[i], tg.sog[i]
            unknown_motion = np.isnan(cog) or np.isnan(sog)
            vt = (0.0, 0.0) if unknown_motion else (sog * KN * np.sin(np.radians(cog)), sog * KN * np.cos(np.radians(cog)))
            vo = (own.u * np.sin(np.radians(own.course)), own.u * np.cos(np.radians(own.course)))
            cpa, tcpa, _ = cpa_tcpa_xy((own.x, own.y), vo, (tg.x[i], tg.y[i]), vt)
            enc = classify(own.psi, sog_own, brg, None if unknown_motion else float(cog), None if unknown_motion else float(sog))
            Lt = 0.0 if np.isnan(tg.length[i]) else float(tg.length[i])
            if self.narrow_channel and 0 < Lt < self.cfg.small_craft_m and enc.encounter not in ("stationary", "unknown", "overtaken"):
                enc.own_role = "stand_on"  # small craft shall not impede a vessel confined to the channel
                enc.rules = ["COLREG-9"] + [r for r in enc.rules if r not in ("COLREG-16",)] + (["COLREG-17"] if "COLREG-17" not in enc.rules else [])
            # domain radius along the direction of the CPA point
            cx, cy = dx + (vt[0] - vo[0]) * max(tcpa, 0), dy + (vt[1] - vo[1]) * max(tcpa, 0)
            rel_cpa = norm_deg(np.degrees(np.arctan2(cx, cy)) - own.psi) if np.hypot(cx, cy) > 1 else rel
            d_safe = float(self.dom.radius_along(rel_cpa, L, Lt))
            p_min = p_t = p_idx = None
            if pr is not None:
                p_min, p_t, p_idx = float(pr[0][i]), float(pr[1][i]), float(pr[3][i])
                d_safe_p = float(self.dom.radius_along(pr[2][i], L, Lt))
                # closest approach now (t=0) => range opening along the plan => diverging
                sc = risk_score(p_min, p_t if p_t > 0 else -1.0, rng, d_safe_p, self.dom)
            else:
                sc = risk_score(cpa, tcpa, rng, d_safe, self.dom)
            q = tg.quality[i]
            uncertain = bool(unknown_motion or q == "stale")
            note = None
            if unknown_motion:
                note = "Hedefin rota/hız verisi yok: durağan varsayıldı (belirsiz)"
            elif q == "stale":
                note = f"Son AIS verisi {tg.age[i]:.0f} sn önce: konum güncel olmayabilir"
            out.append(TargetAssessment(
                target_id=tid, range_m=rng, bearing_deg=brg, relative_bearing_deg=rel, cpa_m=float(cpa), tcpa_s=float(tcpa),
                predicted_min_dist_m=None if p_min is None else round(p_min, 1), predicted_t_min_s=p_t,
                domain_index=None if p_idx is None else round(p_idx, 3),
                encounter=enc.encounter, own_role=enc.own_role, rules=enc.rules, risk_score=round(sc, 4),
                risk_level=level_of(sc, uncertain), data_quality=q, uncertain=uncertain, note=note))
        return out

    # ---------------- planning ----------------
    def _candidates(self, u_ref_kn: float):
        c = self.cfg
        cands = []
        for ds in c.speed_steps_kn:
            for off in c.offsets_deg:
                u = max(u_ref_kn - ds, self.p.min_speed_kn.value) if ds > 0 else u_ref_kn
                if ds > 0 and u >= u_ref_kn - 1e-6:
                    continue
                cands.append((float(off), float(ds), u, False))
        cands.append((float(max(c.offsets_deg)), 99.0, 0.0, True))  # emergency: hard starboard + crash stop
        seen, out = set(), []
        for cd in cands:
            k = (cd[0], round(cd[2], 2), cd[3])
            if k not in seen:
                seen.add(k)
                out.append(cd)
        return out

    def _rollout(self, own: OwnKin, cands, route: Route | None, base_course: float):
        c = self.cfg
        N = len(cands)
        T = int(round(c.horizon_s / c.pred_dt_s))
        x = np.full(N, own.x)
        y = np.full(N, own.y)
        psi = np.full(N, own.psi)
        r = np.full(N, own.r)
        u = np.full(N, own.u)
        off = np.array([cd[0] for cd in cands])
        ucmd = np.array([cd[2] for cd in cands]) * KN
        emer = np.array([cd[3] for cd in cands])
        X, Y, PSI, XTE = (np.empty((N, T)) for _ in range(4))
        look = c.lookahead_L * self.p.length_m.value + 200.0
        for k in range(T):
            tau = (k + 1) * c.pred_dt_s
            if route is not None:
                crs, _, xte = route.pursuit(x, y, look)
            else:
                crs, xte = np.full(N, base_course), np.zeros(N)
            cmd = np.where(tau <= c.hold_s, crs + off, crs)  # same law as command(): pursuit + offset
            x, y, psi, r, u = step_batch(x, y, psi, r, u, cmd % 360, ucmd, self.p, c.pred_dt_s, emer, self.current_en)
            X[:, k], Y[:, k], PSI[:, k], XTE[:, k] = x, y, psi, (xte if route is not None else 0.0)
        if route is not None:  # final xte at end positions
            XTE[:, -1] = route.project(x, y)[1]
        return X, Y, PSI, XTE

    def decide(self, own: OwnKin, tg: Targets, t: float, route: Route | None, mapview: MapView | None,
               base_course: float | None = None, u_ref_kn: float | None = None, context_rules: list[str] | None = None,
               advisory: bool = False, force: bool = False) -> CaptainDecision:
        c = self.cfg
        if not force and self.last is not None and t - self.last_t < c.decide_every_s - 1e-9:
            return self.last
        self.last_t = t
        L = self.p.length_m.value
        base_course = own.psi if base_course is None else base_course
        u_ref_kn = (own.u / KN) if u_ref_kn is None else u_ref_kn
        warnings: list[str] = []
        unc: list[str] = []
        if not (own.course_known and own.speed_known):
            d = CaptainDecision(t=t, action="insufficient_data", course_offset_deg=0.0, target_heading_deg=None,
                                target_sog_kn=None, situation="Kendi geminin rota/hız verisi eksik.",
                                why_it_matters="Çatışma geometrisi (CPA/TCPA) ve manevra tahmini hesaplanamaz.",
                                rules=["COLREG-5", "COLREG-7"], selected_reason="Veri yetersiz: mevcut rota ve hız korunur, operatör uyarılır.",
                                confidence=0.1, confidence_factors={"own_data": 0.1}, warnings=["YETERSİZ VERİ: karar desteği devre dışı"],
                                uncertainties=["Kendi gemi SOG/COG yok"], advisory_only=advisory,
                                safety_status="unknown", safety_note="Kendi gemi verisi eksik: güvenlik değerlendirilemez")
            self.last = d
            return d

        # targets in range and not too stale
        rng = np.hypot(tg.x - own.x, tg.y - own.y)
        keep = (rng <= c.consider_range_m) & (tg.age <= c.stale_ignore_s)
        tg = tg.subset(keep)
        assessments = self.assess(own, tg, t, route)

        cands = self._candidates(u_ref_kn)
        X, Y, PSI, XTE = self._rollout(own, cands, route, base_course)
        N, T = X.shape
        taus = (np.arange(T) + 1) * c.pred_dt_s
        M = len(tg.ids)
        cost = np.zeros(N)
        terms = {k: np.zeros(N) for k in ("intrusion", "contact", "rule", "stand_on", "deviation", "unknown_water", "map", "tss", "speed",
                                          "manoeuvre", "hysteresis")}
        smin = np.full((N, M), np.inf)
        dmin = np.full((N, M), np.inf)
        tmin = np.zeros((N, M))
        if M:
            Xt, Yt = predict_ctrv(tg.x, tg.y, tg.cog, tg.sog, tg.rot, taus, max_rot_deg_min=self.p.rot_max_deg_min.value)
            dx = Xt[None] - X[:, None]
            dy = Yt[None] - Y[:, None]
            ps = np.radians(PSI)[:, None]
            ahead = dx * np.sin(ps) + dy * np.cos(ps)
            stbd = dx * np.cos(ps) - dy * np.sin(ps)
            Lt = np.nan_to_num(tg.length, nan=0.0)[None, :, None]
            idx = self.dom.index(ahead, stbd, L, Lt)
            dist = np.hypot(dx, dy)
            k = idx.argmin(axis=2)
            smin = np.take_along_axis(idx, k[..., None], 2)[..., 0]
            tmin = taus[k]
            dmin = dist.min(axis=2)
            wq = np.array([QUALITY_WEIGHT.get(q, 0.6) for q in tg.quality])[None]
            tw = np.where(tmin <= 180, 1.0, 1.0 - 0.5 * (tmin - 180) / max(c.horizon_s - 180, 1))
            terms["intrusion"] = c.w_intrusion * (wq * tw * np.maximum(0, 1 - smin) ** 2).sum(1)
            # tail: linear CPA after the horizon from the final predicted states. Prevents "kicking the can"
            # (e.g. slowing down only pushes the encounter beyond the horizon without resolving it).
            dt_end = c.pred_dt_s
            vox = ((X[:, -1] - X[:, -2]) / dt_end)[:, None]
            voy = ((Y[:, -1] - Y[:, -2]) / dt_end)[:, None]
            vtx = ((Xt[:, -1] - Xt[:, -2]) / dt_end)[None]
            vty = ((Yt[:, -1] - Yt[:, -2]) / dt_end)[None]
            rx, ry = dx[..., -1], dy[..., -1]
            wx, wy = vtx - vox, vty - voy
            ww = np.maximum(wx ** 2 + wy ** 2, 1e-9)
            tc = np.clip(-(rx * wx + ry * wy) / ww, 0, c.tail_s)
            cx, cy = rx + wx * tc, ry + wy * tc
            pe = np.radians(PSI[:, -1])[:, None]
            s_tail = self.dom.index(cx * np.sin(pe) + cy * np.cos(pe), cx * np.cos(pe) - cy * np.sin(pe), L, Lt[..., 0])
            terms["intrusion"] += c.w_intrusion * c.tail_weight * (wq * np.maximum(0, 1 - s_tail) ** 2).sum(1)
            contact = 0.5 * (L + Lt[..., 0])
            terms["contact"] = c.w_contact * (dmin < contact).sum(1)
            # COLREG compliance
            relevant = smin[[i for i, cd in enumerate(cands) if cd[0] == 0 and cd[1] == 0][0]] < 1.3
            offs = np.array([cd[0] for cd in cands])
            for j, a in enumerate(assessments):
                if not relevant[j]:
                    continue
                if a.own_role in ("give_way", "both_give_way") and a.encounter != "stationary":
                    terms["rule"] += c.w_rule * (offs < 0)  # Rule 14/15/16: avoid port alterations
                if a.encounter == "crossing_stand_on":
                    terms["rule"] += c.w_rule * (offs < 0)  # Rule 17(c): do not turn to port for vessel on port side
            keep_i = [i for i, cd in enumerate(cands) if cd[0] == 0 and cd[1] == 0][0]
            rel_roles = [a.own_role for j, a in enumerate(assessments) if relevant[j]]
            if rel_roles and all(r == "stand_on" for r in rel_roles) and smin[keep_i][relevant].min() >= 0.5:
                is_man = np.array([cd[0] != 0 or cd[1] != 0 for cd in cands])
                terms["stand_on"] = c.w_stand_on * is_man  # Rule 17(a)(i): keep course and speed
        else:
            relevant = np.zeros(0, bool)
        # route deviation
        maxdev = np.abs(XTE).max(axis=1)
        terms["deviation"] = c.w_dev * (maxdev / c.corridor_half_m) ** 2 + c.w_dev * 5 * np.maximum(0, maxdev / c.corridor_half_m - 1)
        if (mapview is None or not mapview.depth_known) and route is not None:
            terms["unknown_water"] = c.w_unknown_water * (np.abs(XTE) > c.unknown_water_m).mean(axis=1)
        # map hazards (known coverage only); unknown -> uncertainty, never "safe"
        map_known_frac = 0.0
        if mapview is not None:
            known, hazard, sep = mapview.hazards(X, Y)
            terms["map"] = c.w_map * hazard.any(axis=1)
            terms["tss"] = c.w_tss * sep.mean(axis=1)
            map_known_frac = float(known.mean()) if mapview.depth_known else 0.0
        terms["speed"] = c.w_speed * np.array([(u_ref_kn - cd[2]) / max(u_ref_kn, 1e-6) for cd in cands])
        terms["manoeuvre"] = c.w_manoeuvre * np.abs([cd[0] for cd in cands]) / 30.0
        act_i = next((i for i, cd in enumerate(cands) if cd[0] == self.active.offset and cd[1] == self.active.dspeed
                      and cd[3] == self.active.emergency), None)
        terms["hysteresis"] = c.w_hysteresis * np.array([i != act_i for i in range(N)], float)
        if self.active.offset != 0:
            terms["hysteresis"] += c.w_side_switch * np.array([cd[0] * self.active.offset < 0 for cd in cands], float)
        for v in terms.values():
            cost += v
        # emergency (crash stop) is only eligible when the best ordinary manoeuvre still predicts imminent
        # contact / critical intrusion (Rule 8(e) as last resort; Rule 8(a)/(b): early, substantial alteration first)
        emer_i = next(i for i, cd in enumerate(cands) if cd[3])
        ordinary = [i for i in range(N) if i != emer_i]
        b0 = min(ordinary, key=lambda i: cost[i])
        if M:
            j0 = int(smin[b0].argmin())
            imminent0 = tmin[b0][j0] <= c.imminent_s and (smin[b0][j0] < 0.25 or terms["contact"][b0] > 0)
        else:
            imminent0 = False
        if not imminent0:
            cost[emer_i] = np.inf
        best = int(np.argmin(cost))
        gated = False
        if c.act_threshold > 0 and M and best != keep_i:
            ok_keep = (smin[keep_i].min() >= c.act_threshold and terms["contact"][keep_i] == 0 and terms["map"][keep_i] == 0
                       and terms["unknown_water"][keep_i] == 0)
            if ok_keep and (self.active.offset == 0 and self.active.dspeed == 0 or t - self.active.since >= c.min_hold_s):
                best, gated = keep_i, True
        # hysteresis: keep the active manoeuvre unless the new option is clearly better; inside min_hold_s the
        # margin is doubled. Emergency is never forced: it is chosen only if its predicted cost is lowest.
        if act_i is not None and best != act_i and not gated:
            margin = c.switch_margin * (2.0 if t - self.active.since < c.min_hold_s else 1.0)
            # P4 fix: hysteresis must not hold an option that itself predicts imminent contact/critical intrusion
            act_imminent = False
            if M:
                ja = int(smin[act_i].argmin())
                act_imminent = tmin[act_i][ja] <= c.imminent_s and (smin[act_i][ja] < 0.25 or terms["contact"][act_i] > 0)
            if cost[best] > cost[act_i] - margin and not act_imminent:
                best = act_i
        if M:
            jm = int(smin[best].argmin())
            imminent = tmin[best][jm] <= c.imminent_s and (smin[best][jm] < 0.25 or dmin[best][jm] < 0.5 * (L + float(np.nan_to_num(tg.length[jm], nan=0.0))))
            if imminent:
                warnings.append("ACİL DURUM UYARISI: en iyi manevra ile bile yakın temas/ciddi domen ihlali öngörülüyor — operatör müdahalesi gerekli")
        sel = cands[best]
        # ---- P3: is any evaluated option demonstrably safe? (no contact, no map hazard, no domain intrusion,
        # inside the known corridor). Reported explicitly; never hidden behind the chosen option.
        safety_status, safety_note, best_clear, sel_idx, n_ok = "no_risk", None, None, None, N
        if M and relevant.any():
            cf = self.dom.critical_fraction
            ok = (terms["contact"] == 0) & (terms["map"] == 0)
            n_ok = int(ok.sum())
            min_idx = smin.min(axis=1)  # predicted min domain index of every option (same definition everywhere)
            sel_idx = float(min_idx[best])
            sel_clear = sel_idx if ok[best] else 0.0
            # P4 fix: the best index is taken only over hazard-free options; options with predicted contact or
            # map hazard are EXCLUDED (previously masked as 0.00, which looked like a measured index)
            best_clear = float(min_idx[ok].max()) if ok.any() else None
            in_corr = terms["unknown_water"][best] == 0
            if best_clear is None or best_clear < cf:
                safety_status = "no_safe_option"
                if best_clear is None:
                    safety_note = (f"Değerlendirilen {N} seçeneğin hepsinde ufuk içinde temas veya harita tehlikesi öngörülüyor "
                                   f"(seçilen planın min domen indeksi {sel_idx:.2f}). ")
                else:
                    safety_note = (f"Değerlendirilen {N} seçenekten temas/harita tehlikesi olmayan {n_ok} seçeneğin en iyisinin min domen "
                                   f"indeksi {best_clear:.2f} < kritik sınır {cf:.2f} (seçilen planın indeksi {sel_idx:.2f}). ")
                safety_note += ("Seçilen manevra en düşük toplam maliyetli seçenektir (riski en aza indirir, güvenli değildir); "
                                "operatör/kılavuz kaptan kararı gerekir.")
                warnings.append("GÜVENLİ SEÇENEK YOK: " + safety_note)
            elif sel_clear >= 1.0 and in_corr:
                safety_status = "clear"
                safety_note = "Seçilen planda öngörü ufku boyunca domen ihlali, temas veya kara teması öngörülmüyor."
            else:
                safety_status = "marginal"
                safety_note = (f"Seçilen planda öngörülen min domen indeksi {sel_clear:.2f} (1'in altı = domen ihlali)"
                               + ("" if in_corr else "; plan kayıtlı geçiş koridoru dışına çıkıyor (derinlik BİLİNMİYOR)")
                               + ". Güvenli geçiş kanıtlanamıyor; yakın izleme gerekir.")
        if M and sel[0] < 0 and terms["rule"][best] > 0:
            warnings.append("COLREG 14/15'ten sapma: sancak tarafındaki manevralar daha büyük tehlike (kara/sığlık/temas) öngörüyor; "
                            "iskele manevrası yalnızca Kural 2(b) kapsamında, operatör onayı gerekir")
        if (sel[0], sel[1], sel[3]) != (self.active.offset, self.active.dspeed, self.active.emergency):
            self.active = _Active(sel[0], sel[1], t, sel[3])

        # threats cleared -> resume route (no offset)
        any_risk = bool(M) and bool(relevant.any())
        if not any_risk:
            self.clear_since = self.clear_since if self.clear_since is not None else t
        else:
            self.clear_since = None

        action = _action_label(sel)
        if action == "keep_course" and any(w.startswith("ACİL DURUM UYARISI") for w in warnings):
            # P4 fix: never present "keep course" as a normal decision while an emergency is predicted
            action = "hold_no_better_option"
        if action == "keep_course" and self.last is not None and self.last.action not in ("keep_course", "resume_route", "insufficient_data"):
            action = "resume_route"
        route_course = float(route.pursuit(np.array([own.x]), np.array([own.y]), c.lookahead_L * L + 200)[0][0]) if route is not None else base_course

        # ---------- explanation ----------
        rel_idx = [j for j in range(M) if relevant[j]] if M else []
        rel_idx.sort(key=lambda j: smin[keep_i][j] if M else 0)
        names = {tid: (tg.names[i] if tg.names and tg.names[i] else tid) for i, tid in enumerate(tg.ids)}
        situation_parts = []
        for j in rel_idx[:3]:
            a = assessments[j]
            situation_parts.append(
                f"{names[a.target_id]}: {_ENC_TR.get(a.encounter, a.encounter)}, kerteriz {a.bearing_deg:03.0f}° (göreli {a.relative_bearing_deg:03.0f}°), "
                f"mesafe {a.range_m/1852:.2f} nm, CPA {a.cpa_m/1852:.2f} nm, TCPA {_mmss(a.tcpa_s)}")
        situation = "; ".join(situation_parts) if situation_parts else "Değerlendirme menzilinde çatışma riski taşıyan hedef yok."
        if M and rel_idx:
            j0 = rel_idx[0]
            why = (f"Mevcut plan korunursa {names[assessments[j0].target_id]} ile öngörülen en yakın geçiş {dmin[keep_i][j0]:.0f} m "
                   f"({tmin[keep_i][j0]:.0f} sn sonra), emniyet domeni indeksi {smin[keep_i][j0]:.2f} (<1 = domen ihlali).")
        else:
            why = "Risk yok: rota ve hız korunur (Kural 8 gereği gereksiz manevradan kaçınılır)."
        rules = []
        for j in rel_idx:
            for rr in assessments[j].rules:
                if rr not in rules:
                    rules.append(rr)
        if rel_idx:
            rules = ["COLREG-5", "COLREG-7"] + rules
            rules += [r for r in (context_rules or []) if r not in rules]
            if "COLREG-6" not in rules:
                rules.append("COLREG-6")
        selected_reason = _reason(sel, smin[best] if M else None, dmin[best] if M else None, maxdev, terms, best, u_ref_kn)
        rejected = _rejected(cands, cost, terms, best, smin if M else None, maxdev)
        if gated:
            selected_reason += (f"; asgari müdahale: plan korunursa öngörülen min domen indeksi {float(smin[keep_i].min()):.2f} ≥ "
                                f"{c.act_threshold:.2f} ve temas öngörülmüyor (Kural 8: gereksiz manevradan kaçın)")

        # ---------- confidence ----------
        own_f = QUALITY_WEIGHT.get(own.quality, 0.6)
        tgt_f = float(np.mean([QUALITY_WEIGHT.get(tg.quality[j], 0.6) * (0.5 if assessments[j].uncertain else 1.0) for j in rel_idx])) if rel_idx else 1.0
        map_f = 0.75 + 0.25 * map_known_frac if mapview is not None else 0.75
        # P4 fix: only data-derived indicators (the former constant 'prediction_model' 0.85 and 'environment' 0.9
        # factors made the value look like a calibrated ~52 % probability). NOT a probability, not calibrated.
        factors = {"own_data": round(own_f, 3), "target_data": round(tgt_f, 3), "map": round(map_f, 3)}
        conf = float(np.prod(list(factors.values())))
        if mapview is None or map_known_frac < 1.0:
            unc.append("Resmi harita/batimetri yok veya kapsam dışı: karaya oturma ve sabit engel riski BİLİNMİYOR")
        if self.current_en is None:
            unc.append("Akıntı/rüzgâr verisi yok: sürüklenme modellenmedi")
        else:
            unc.append(f"Akıntı girdisi kullanıldı ({np.hypot(*self.current_en) / KN:.1f} kn, tek düzeyli varsayım; ölçüm değil ise operatör girdisidir)")
        if rel_idx:
            from ..risk.scoring import position_uncertainty_m
            j0 = rel_idx[0]
            r5 = float(position_uncertainty_m(tg.sog[j0], 300.0, tg.age[j0]))
            unc.append(f"Tahmin belirsizliği (varsayılan model): en kritik hedefin 5 dk sonraki konumu ±{r5:.0f} m")
        if any(assessments[j].uncertain for j in rel_idx):
            unc.append("Bazı hedeflerin verisi eksik/eski: tahmin belirsiz")
        if any(a.encounter == "overtaking" for a in assessments) and self.narrow_channel:
            unc.append("Dar kanalda yetişme (Kural 9(e)): gerçek seyirde ses işareti/mutabakat gerekir")
        timeline = []
        if M:
            risk_t = np.clip(1 - idx[best], 0, 1).max(axis=0) if M else np.zeros(T)
            dist_t = dist[best].min(axis=0)
            timeline = [{"tau": float(taus[i]), "risk": round(float(risk_t[i]), 3), "min_dist_m": round(float(dist_t[i]), 1)}
                        for i in range(T)]
        d = CaptainDecision(
            t=t, action=action, course_offset_deg=sel[0],
            target_heading_deg=float(norm_deg(route_course + sel[0])),
            target_sog_kn=float(sel[2]), situation=situation, why_it_matters=why, rules=rules,
            selected_reason=selected_reason, rejected=rejected, confidence=round(conf, 3), confidence_factors=factors,
            uncertainties=unc, warnings=warnings, advisory_only=advisory, prediction=timeline, cost=round(float(cost[best]), 3),
            safety_status=safety_status, safety_note=safety_note,
            best_clearance_index=None if best_clear is None else round(best_clear, 3),
            selected_clearance_index=None if sel_idx is None else round(sel_idx, 3), n_options=N, n_options_hazard_free=n_ok)
        self.last = d
        self._assessments = assessments
        self._plan = (X[best], Y[best])
        return d

    def command(self, route: Route | None, x: float, y: float, base_course: float, u_ref_kn: float):
        """Heading/speed command for the current active manoeuvre (applied every sim step)."""
        L = self.p.length_m.value
        look = self.cfg.lookahead_L * L + 200.0
        crs = float(route.pursuit(np.array([x]), np.array([y]), look)[0][0]) if route is not None else base_course
        a = self.active
        if a.emergency:
            return norm_deg(crs + a.offset), 0.0, True
        u = max(u_ref_kn - a.dspeed, self.p.min_speed_kn.value) if a.dspeed > 0 else u_ref_kn
        return norm_deg(crs + a.offset), u, False


_ENC_TR = {"head_on": "baş başa", "crossing_give_way": "kesişme (yol veren)", "crossing_stand_on": "kesişme (yol hakkı bizde)",
           "overtaking": "yetişme (yetişen biziz)", "overtaken": "yetişilen", "stationary": "durağan hedef",
           "none": "risk dışı", "unknown": "bilinmiyor"}


def _mmss(s: float) -> str:
    if s < 0:
        return "geçti"
    return f"{int(s // 60)}:{int(s % 60):02d}"


def _action_label(sel) -> str:
    off, ds, _, emer = sel
    if emer:
        return "emergency"
    if off > 0:
        return "alter_starboard_slow" if ds > 0 else "alter_starboard"
    if off < 0:
        return "alter_port_slow" if ds > 0 else "alter_port"
    return "slow_down" if ds > 0 else "keep_course"


def _label_tr(sel) -> str:
    off, ds, u, emer = sel
    if emer:
        return "Acil: tam sancak + tam tornistan"
    parts = []
    if off > 0:
        parts.append(f"sancağa {off:.0f}°")
    elif off < 0:
        parts.append(f"iskeleye {-off:.0f}°")
    else:
        parts.append("rotayı koru")
    if ds > 0:
        parts.append(f"hız {u:.1f} kn")
    return " + ".join(parts)


_TERM_TR = {"intrusion": "emniyet domeni ihlali öngörülüyor", "contact": "temas/çatışma öngörülüyor",
            "rule": "COLREG ile uyumsuz (iskele dönüşü yol veren gemi için yasak)", "stand_on": "yol hakkı olan gemi rota/hızı korumalı (Kural 17)",
            "deviation": "rota koridorundan aşırı sapma",
            "unknown_water": "kayıtlı geçiş koridoru dışı: haritasız bölge BİLİNMİYOR, güvenli sayılmaz", "map": "karaya/sığlığa giriş öngörülüyor", "tss": "ayırım bölgesine giriş (Kural 10)",
            "speed": "gereksiz hız kaybı", "manoeuvre": "gereksiz büyük manevra", "hysteresis": "manevra değiştirme maliyeti"}


def _reason(sel, smin_row, dmin_row, maxdev, terms, i, u_ref) -> str:
    s = _label_tr(sel)
    if smin_row is not None and len(smin_row):
        s += f": öngörülen min domen indeksi {float(np.min(smin_row)):.2f}, min mesafe {float(np.min(dmin_row)):.0f} m"
    s += f", maks. rota sapması {maxdev[i]:.0f} m"
    dom = [k for k in ("contact", "intrusion", "map", "rule") if terms[k][i] > 0]
    if not dom:
        s += "; ihlal öngörülmüyor"
    return s


def _rejected(cands, cost, terms, best, smin, maxdev, n=4) -> list[RejectedOption]:
    groups = {"keep": lambda c: c[0] == 0 and c[1] == 0 and not c[3], "port": lambda c: c[0] < 0 and not c[3],
              "stbd": lambda c: c[0] > 0 and not c[3], "slow": lambda c: c[0] == 0 and c[1] > 0 and not c[3],
              "emergency": lambda c: c[3]}
    out = []
    for g, f in groups.items():
        idx = [i for i, c in enumerate(cands) if f(c) and i != best]
        if not idx:
            continue
        i = min(idx, key=lambda k: cost[k])
        if not np.isfinite(cost[i]):
            out.append(RejectedOption(label=_label_tr(cands[i]), cost=None,
                                      reason="Uygun değil: Kural 8(e) son çare — yakın temas öngörülmüyor, önce erken ve belirgin manevra"))
            continue
        dom = max(terms, key=lambda k: terms[k][i] - terms[k][best])
        reason = _TERM_TR[dom]
        if smin is not None and smin.shape[1]:
            reason += f" (min domen indeksi {float(smin[i].min()):.2f}, sapma {maxdev[i]:.0f} m)"
        out.append(RejectedOption(label=_label_tr(cands[i]), cost=round(float(cost[i]), 2), reason=reason))
    return sorted(out, key=lambda r: (r.cost is None, r.cost or 0))[:n]
