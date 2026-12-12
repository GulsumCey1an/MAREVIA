"""Final paketi (12 Aralık) testleri: birleşik paket, göreli zaman, bağımsız CPA doğrulayıcı, kontrol.py ayrıştırma,
statik danışman, hibrit model varyantı."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from marevia.official.package import find_package_dir

PKG = find_package_dir()
TOOLS = Path(__file__).resolve().parents[1] / "tools"
pytestmark = pytest.mark.skipif(PKG is None, reason="official package not extracted under data/official")


@pytest.fixture(scope="module")
def pkg():
    from marevia.official.package import get_package
    return get_package()


def _tool(name):
    sys.path.insert(0, str(TOOLS))
    try:
        return __import__(name)
    finally:
        sys.path.remove(str(TOOLS))


def test_open_scenarios_only_define_training_windows(pkg):
    # finaller eğitim sızıntı pencerelerine (göreli zaman!) karışmamalı
    assert all(p.parent.name == "senaryolar" for p in pkg.scenario_files())
    assert set(pkg.all_scenario_files()) >= set(pkg.scenario_files())


@pytest.mark.skipif(PKG is None or not (PKG / "finaller").exists(), reason="final paketi birleştirilmedi")
def test_final_scenarios_relative_time_and_schema(pkg):
    from marevia.official.scenario import load_scenario
    files = pkg.final_files()
    assert [f.stem for f in files] == ["final_01", "final_03", "final_06", "final_07", "final_10", "final_11", "final_12"]
    n = 0
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        sc = load_scenario(f)
        assert raw["format_surumu"] == "1.0" and raw["tur"] == "final" and "gercek_iz" not in raw
        assert sc.t0 == 0 and raw["adim_sn"] == 30 and raw["bitis"]["max_sure_sn"] == 12000
        assert min(g["ts"] for g in raw["gecmis"]) >= -300 and max(g["ts"] for g in raw["gecmis"]) < 0
        assert 250 <= raw["gemi"]["length_m"] <= 276 and 8.2 <= raw["gemi"]["draft_m"] <= 17.0
        tr = pd.DataFrame(raw["trafik"])
        assert tr.ts.min() >= -300 and tr.ts.max() <= 12000   # göreli saniye; Unix zamanına çevrilmez
        assert tr.lat.between(40, 42).all() and tr.lon.between(28, 30).all()   # WGS84 sırası (lat, lon)
        n += len(tr)
    assert n == 308256


def test_independent_cpa_matches_rules_example(pkg):
    c = _tool("cpa_dogrula")
    il = c._ilerlet_fn(pkg.dir)
    s = json.loads((pkg.dir / "senaryolar" / "acik_01.json").read_text(encoding="utf-8"))
    b = s["baslangic"]
    iz = pd.DataFrame([{"ts": b["ts"], "lat": b["lat"], "lon": b["lon"], "cog": b["cog"], "sog": b["sog"]}])
    r = c.referans(s, iz, il).set_index("track_id")
    # kurallar §8.3 örneği: 401 → 0.308 nm / 194.3 s, 400 → 0.519 / 10.3, 5983 → 0.417 / 254.5
    for tid, cpa, tcpa in ((401, 0.308, 194.3), (400, 0.519, 10.3), (5983, 0.417, 254.5)):
        assert abs(r.loc[tid, "cpa_ref"] - cpa) < 5e-4 and abs(r.loc[tid, "tcpa_ref"] - tcpa) < 0.05


def test_cpa_compare_coverage_and_tolerance():
    c = _tool("cpa_dogrula")
    ref = pd.DataFrame({"ts": [0, 0, 30], "track_id": [1, 2, 1], "cpa_ref": [0.5, 0.3, 0.4], "tcpa_ref": [100.0, 400.0, -20.0], "mesafe_m": [1, 1, 1]})
    sub = pd.DataFrame({"ts": [0, 0, 0, 99], "track_id": [1, 1, 2, 5], "cpa_nm": [0.515, 9.0, 0.3, 0.1], "tcpa_sn": [109.0, 0, 421.0, 0]})
    r = c.karsilastir(ref, sub)
    # (0,1): ilk satır kullanılır, tolerans içinde · (0,2): TCPA 21 s > max(10, %5·400=20) → yanlış · (30,1) yok
    assert r["bulunan"] == 2 and r["dogru"] == 1 and abs(r["kapsama"] - 2 / 3) < 1e-6 and r["dogruluk"] == 0.5 and r["fazla_satir"] == 1


def test_parse_original_kontrol_report():
    f = _tool("final_ozet")
    txt = """kontrol.py raporu - x
=== final_06 ===
  iz: 196 adım, çıkış var
  fizik: ihlal yok
  karaya oturma: 0 adım
  en yakın geçiş: 31 m (adım 38, track_id 130)
  UYARI çarpışma (50 m altı) 2 adımda: [38, 102]
  1-3. maddeler: bu finalde 0 (çarpışma)
  cpa: 0 satır, 0 adımda (değerlerin doğruluğu burada kontrol edilmez)
=== final_07 ===
  iz: 166 adım, çıkış var
  fizik: ihlal yok
  karaya oturma: 0 adım
  en yakın geçiş: 102 m (adım 60, track_id 495)
  1-3. maddeler: puanlanır

7/7 senaryoda biçim hatası yok."""
    k = f.parse_kontrol(txt)
    assert k["final_06"]["carpisma_adim"] == 2 and k["final_06"]["en_yakin_m"] == 31 and k["final_06"]["kriter_1_3"].startswith("bu finalde 0")
    assert k["final_07"]["carpisma_adim"] == 0 and k["final_07"]["kriter_1_3"] == "puanlanır" and k["final_07"]["cikis"]


def test_static_advisor_flags_land_and_depth_uncertainty(pkg):
    from marevia.official.statik import advisor
    # 1) boğaz ortası, eksen üzerinde, kuzeye  2) kıyıya çok yakın bir nokta, karaya doğru
    ax = pkg.eksen
    i = len(ax.lat) // 2
    traj = [{"t": 0, "lat": float(ax.lat[i]), "lon": float(ax.lon[i]), "cog": 0.0, "sog": 10.0}]
    a = advisor(pkg, traj, 17.0)
    r = a["adimlar"][0]
    assert r["kara_m"] > 100 and r["derinlik_uyum"] in ("uyumlu", "sınırda", "olası uyumsuz", "bilinmiyor")
    assert a["ozet"]["kopru_ayagi_geometrisi"].startswith("haritada YOK")
    assert sorted(a["ozet"]["kopru_verclr_m"])[-3:] == [58.0, 64.0, 66.0]
    # kıyıya doğru seyreden adım: ileride tehlike bulunmalı
    lat, lon = float(ax.lat[i]), float(ax.lon[i])
    west = [{"t": 0, "lat": lat, "lon": lon, "cog": 270.0, "sog": 10.0}]
    east = [{"t": 0, "lat": lat, "lon": lon, "cog": 90.0, "sog": 10.0}]
    w, e = advisor(pkg, west, 17.0)["adimlar"][0], advisor(pkg, east, 17.0)["adimlar"][0]
    assert (w["ileri_tehlike_m"] is not None) or (e["ileri_tehlike_m"] is not None)


def test_hybrid_policy_uses_absolute_speed():
    from marevia.official.model import Policy

    class C:
        def __init__(self, v):
            self.v = v

        def predict(self, X):
            return np.full(len(X), self.v)
    p = Policy("h", "hybrid", "et", C(2.0), C(9.5), {})
    cog, sog = p.predict(np.zeros((2, 3)), axis_dir=[10, 10], prev_cog=[350, 5], prev_sog=[12, 12])
    assert np.allclose(cog, [352, 7]) and np.allclose(sog, [9.5, 9.5])   # hız önceki hıza eklenmez


def test_hull_gap_lower_bound_geometry():
    """Gövde aralığı alt sınırı: aynı hatta (arkadan yaklaşma) boyların yarısı, yan yana genişliklerin yarısı düşülür;
    sonuç gerçek dikdörtgen mesafesinden büyük olamaz (muhafazakâr)."""
    from shapely.geometry import Polygon
    from marevia.official.safety import Shield, ShieldConfig, Targets

    class Ctx:
        L, B = 270.0, 46.0
    sh = Shield.__new__(Shield); sh.c = Ctx(); sh.cfg = ShieldConfig(hull_margin_m=25.0)
    e = np.array([])
    # hedef tam önde 200 m, aynı yönde, 130 m x 19 m  -> 200 - 135 - 65 = 0
    tg = Targets(e, e, e, e, np.array([0.0]), np.array([9.8]), np.array([130.0]), [1], beam=np.array([19.0]), hdg=np.array([0.0]))
    g = sh._hull_gap_lb(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([200.0]), tg)
    assert abs(g[0] - 0.0) < 1e-6
    # yan yana 100 m: 100 - 23 - 9.5 = 67.5
    g = sh._hull_gap_lb(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([100.0]), np.array([0.0]), tg)
    assert abs(g[0] - 67.5) < 1e-6
    # çapraz konumda alt sınır gerçek mesafeyi aşmaz
    def rect(cx, cy, hdg, L, B):
        a = np.radians(hdg); f = np.array([np.sin(a), np.cos(a)]); s = np.array([np.cos(a), -np.sin(a)])
        return Polygon([tuple(np.array([cx, cy]) + f * u + s * v) for u, v in ((L / 2, B / 2), (L / 2, -B / 2), (-L / 2, -B / 2), (-L / 2, B / 2))])
    tg2 = Targets(e, e, e, e, np.array([45.0]), np.array([5.0]), np.array([130.0]), [2], beam=np.array([19.0]), hdg=np.array([45.0]))
    for (tx, ty) in ((150.0, 180.0), (-120.0, 210.0), (230.0, -40.0)):
        lb = sh._hull_gap_lb(np.array([0.0]), np.array([0.0]), np.array([10.0]), np.array([tx]), np.array([ty]), tg2)[0]
        true = rect(0, 0, 10.0, 270, 46).distance(rect(tx, ty, 45.0, 130, 19))
        assert lb <= true + 1e-6
    # boyu bilinmeyen hedef = nokta: yalnız kendi gövde yarı uzunluğu düşülür
    tg3 = Targets(e, e, e, e, np.array([0.0]), np.array([0.0]), np.array([np.nan]), [3])
    g = sh._hull_gap_lb(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([300.0]), tg3)
    assert abs(g[0] - 165.0) < 1e-6
