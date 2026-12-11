"""COLREG encounter classification (geometry-based, deterministic).

Sectors (COLREG Rule 21/13): stern sector = 112.5 deg abaft the beam on either side -> relative bearing (112.5, 247.5).
- head_on (Rule 14): each vessel within +/-HEAD_ON_SECTOR of the other's bow and courses nearly reciprocal.
- overtaking (Rule 13): own approaches target from target's stern sector and is faster -> own gives way.
- overtaken: target approaches from own stern sector and is faster -> own stands on (Rule 13/17).
- crossing (Rule 15/16/17): target on own starboard (0..112.5) -> own gives way; on port side -> own stands on.
Context rules always attached when relevant: Rule 5 (lookout), 6 (safe speed), 7 (risk of collision),
8 (action to avoid collision), 9 (narrow channels), 10 (TSS).
This is decision-support logic for simulation, not a legal interpretation.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..core.units import angle_diff, norm_deg

HEAD_ON_SECTOR = 10.0
RECIPROCAL_TOL = 20.0
STERN_LO, STERN_HI = 112.5, 247.5
STATIONARY_KN = 0.5

RULE_TITLES = {
    "COLREG-5": "Kural 5 · Gözcülük",
    "COLREG-6": "Kural 6 · Emniyetli hız",
    "COLREG-7": "Kural 7 · Çatışma tehlikesi",
    "COLREG-8": "Kural 8 · Çatışmayı önleme manevrası (erken, belirgin, yeterli)",
    "COLREG-9": "Kural 9 · Dar kanallar (sancak tarafında seyir; 9(b) <20 m tekne kanalı kullanan gemiyi engelleyemez)",
    "COLREG-10": "Kural 10 · Trafik ayırım düzenleri",
    "COLREG-13": "Kural 13 · Yetişme durumu (yetişen yol verir)",
    "COLREG-14": "Kural 14 · Baş başa durum (her iki gemi sancağa)",
    "COLREG-15": "Kural 15 · Kesişme (sancağında gemi gören yol verir)",
    "COLREG-16": "Kural 16 · Yol veren geminin manevrası",
    "COLREG-17": "Kural 17 · Yol veren olmayan gemi (rota/hızı koru; gerekirse manevra)",
    "COLREG-19": "Kural 19 · Kısıtlı görüş",
}


@dataclass
class Encounter:
    encounter: str
    own_role: str
    rules: list[str]
    rel_bearing_tgt: float  # target bearing relative to own bow [0,360)
    rel_bearing_own: float | None  # own bearing relative to target bow, None if target course unknown


def classify(own_course: float, own_sog: float, bearing_to_tgt: float, tgt_course: float | None,
             tgt_sog: float | None) -> Encounter:
    rel_t = norm_deg(bearing_to_tgt - own_course)
    if tgt_sog is None or tgt_course is None:
        return Encounter("unknown", "unknown", ["COLREG-7"], rel_t, None)
    if tgt_sog < STATIONARY_KN:
        return Encounter("stationary", "give_way", ["COLREG-8"], rel_t, None)
    rel_o = norm_deg(bearing_to_tgt + 180.0 - tgt_course)
    reciprocal = abs(abs(angle_diff(own_course, tgt_course)) - 180.0) <= RECIPROCAL_TOL
    in_bow_t = abs(angle_diff(rel_t, 0)) <= HEAD_ON_SECTOR
    in_bow_o = abs(angle_diff(rel_o, 0)) <= HEAD_ON_SECTOR
    if reciprocal and in_bow_t and in_bow_o:
        return Encounter("head_on", "both_give_way", ["COLREG-14", "COLREG-8"], rel_t, rel_o)
    if STERN_LO < rel_o < STERN_HI and own_sog > tgt_sog:
        return Encounter("overtaking", "give_way", ["COLREG-13", "COLREG-16", "COLREG-8"], rel_t, rel_o)
    if STERN_LO < rel_t < STERN_HI and tgt_sog > own_sog:
        return Encounter("overtaken", "stand_on", ["COLREG-13", "COLREG-17"], rel_t, rel_o)
    if STERN_LO < rel_o < STERN_HI and abs(angle_diff(own_course, tgt_course)) < 67.5:
        # own is in the target's stern sector on a similar course but not faster: following, range opening or
        # constant -> no crossing situation (P3 audit fix: was misclassified as crossing_give_way)
        return Encounter("none", "none", ["COLREG-9"], rel_t, rel_o)
    if 0 <= rel_t <= STERN_LO:
        return Encounter("crossing_give_way", "give_way", ["COLREG-15", "COLREG-16", "COLREG-8"], rel_t, rel_o)
    if rel_t >= STERN_HI:
        return Encounter("crossing_stand_on", "stand_on", ["COLREG-15", "COLREG-17"], rel_t, rel_o)
    return Encounter("none", "none", [], rel_t, rel_o)  # target astern and not closing faster
