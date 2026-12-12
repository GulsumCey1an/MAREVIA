"""Jüri için veri analizi (Türkçe): boru hattı sayıları, alan rolleri, anomali vakaları, Boğaz davranış istatistikleri,
model karşılaştırması ve özellik önemi. Tüm sayılar paketteki gerçek veriden hesaplanır; organizatörün sunumundaki
referans değerler AYRI etiketlenir.

    python tools/veri_analizi.py            # -> data/derived/official_ml/veri_analizi/{veri_analizi.json, *.png}

Yöntem notları:
- Geçiş-farkında istatistik: her geçiş eksen boyunca 100 m eşit aralıklı ızgaraya örneklenir (ilk varış), böylece
  AIS kayıt sıklığı (2–10 sn) bir geçişin ağırlığını değiştirmez. Bölme istatistiği önce geçiş içinde ortalanır.
- Korelasyonlar Spearman ρ'dur; nedensellik iddiası değildir.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.dont_write_bytecode = True

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = ROOT / "data" / "derived" / "official_ml" / "veri_analizi"
GRID = 100.0
SINIF = ["<120", "120–160", "160–200", "200–250", "250+"]
ORG_REF_STD = {"<120": 155, "120–160": 136, "160–200": 103, "200–250": 94, "250+": 92}  # organizatör sunumu
C1, C2, C3, CG = "#1f6f8b", "#e07a2e", "#5b8c3a", "#8a8f98"


def spearman(a, b) -> float:
    a, b = pd.Series(a).rank(), pd.Series(b).rank()
    return float(np.corrcoef(a, b)[0, 1])


def passage_grid(k: pd.DataFrame, eksen) -> pd.DataFrame:
    """Her geçişi (phase == gecis) 100 m s-ızgarasına örnekler; ilk varış, geriye gidiş yok sayılır."""
    rows = []
    g = k[k.phase == "gecis"].sort_values(["passage_id", "ts"])
    for pid, d in g.groupby("passage_id", sort=False):
        ok = d.sog.notna() & (d.sog < 102.2)
        if ok.sum() < 10:
            continue
        s, e, _ = eksen.s_e(d.lat.to_numpy(), d.lon.to_numpy())
        s = np.maximum.accumulate(np.asarray(s, float)); e = np.asarray(e, float)
        first = np.r_[True, np.diff(s) > 0]
        s, e = s[first], e[first]
        t = d.relative_ts.to_numpy(float)[first]
        v = d.sog.to_numpy(float)[first]
        vok = np.isfinite(v) & (v < 102.2)
        rot = d.rot_deg_min.to_numpy(float)[first]
        rok = np.isfinite(rot) & (d.rot_raw.abs().to_numpy()[first] < 127)
        if len(s) < 5:
            continue
        grid = np.arange(np.ceil(s[0] / GRID) * GRID, s[-1] + 1e-9, GRID)
        if len(grid) < 5:
            continue
        rows.append(pd.DataFrame({
            "passage_id": pid, "s": grid, "e": np.interp(grid, s, e), "t": np.interp(grid, s, t),
            "sog": np.interp(grid, s[vok], v[vok]),
            "rot": np.interp(grid, s[rok], rot[rok]) if rok.sum() > 5 else np.nan}))
    return pd.concat(rows, ignore_index=True)


def main() -> int:
    from marevia.official.package import get_package
    pkg = get_package()
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 110})
    cat = pd.read_csv(pkg.veri / "gecis_katalogu.csv", dtype={"passage_id": str})
    k = pd.read_csv(pkg.veri / "kesilmis_gecisler.csv", dtype={"passage_id": str})
    ml = ROOT / "data" / "derived" / "official_ml"
    q = json.loads((ROOT / "data" / "derived" / "official.v1.0" / "ais_v1" / "reports" / "quality.json").read_text(encoding="utf-8"))
    dsm = json.loads((ml / "dataset_d2.json").read_text(encoding="utf-8"))
    rep: dict = {"not": "Tüm değerler paketteki gerçek veriden hesaplanmıştır. 'organizator_referansi' alanları organizatör "
                        "sunumundan alınmıştır ve bizim ölçümümüz değildir."}

    # ------------------------------------------------------------------ A. boru hattı
    tk = cat[cat.egitime_uygun]
    rep["boru_hatti"] = [
        {"asama": "Ham AIS (53 gün, iç içe JSON)", "kayit": q["positions_total"], "not": f"{q['unique_tracks']} iz (track_id), {q['raw_bytes']/1e9:.2f} GB"},
        {"asama": "Kullanılabilir konum kaydı", "kayit": q["positions_usable"],
         "not": f"tekrar {q['flags']['duplicate']}, aynı ts çelişkili {q['flags']['conflict_same_ts']}, sıçrama {q['flags']['jump']} işaretlendi"},
        {"asama": "Tanker (AIS ship_type 80–89) iz-günü", "kayit": q["tanker_track_days"], "not": f"{q['unique_tanker_tracks']} farklı tanker izi"},
        {"asama": "Kuzeye tam geçiş (giriş 41,02° → çıkış 41,22°), bizim çıkarımımız", "kayit": q["transits_northbound_tanker"]["complete_by_gates"],
         "not": f"{q['transits_northbound_tanker']['partial']} kısmi geçiş ayrıca"},
        {"asama": "Organizatör kataloğu (gecis_katalogu.csv)", "kayit": int(len(cat)), "not": "geçiş başına bir satır"},
        {"asama": "Kalite filtresi (egitime_uygun)", "kayit": int(cat.egitime_uygun.sum()),
         "not": f"{int((~cat.egitime_uygun).sum())} geçiş dışarıda; medyan boşluk oranı %{cat[~cat.egitime_uygun].bosluk_orani.median():.1f} (geçenlerde %{tk.bosluk_orani.median():.1f})"},
        {"asama": "kesilmis_gecisler.csv kayıtları", "kayit": int(len(k)), "not": f"{k.passage_id.nunique()} geçiş, ön gözlem 300 sn dahil"},
        {"asama": "Eğitim / doğrulama / test (geçiş)", "kayit": int(sum(dsm["passages_by_split"].values())),
         "not": f"eğitim {dsm['passages_by_split']['train']}, doğrulama {dsm['passages_by_split']['val']}, test {dsm['passages_by_split']['test']} · {dsm['split_rule']}"},
        {"asama": "Karar örnekleri (30 sn adım)", "kayit": int(dsm["rows"]),
         "not": f"eğitim {dsm['rows_by_split']['train']}, doğrulama {dsm['rows_by_split']['val']}, test {dsm['rows_by_split']['test']}"},
    ]
    rep["dislama_nedenleri"] = dsm["excluded"]
    rep["ham_eksik_alan"] = q["missing_fields"]

    # ------------------------------------------------------------------ alan rolleri
    rep["alanlar"] = [
        {"alan": "track_id", "rol": "kimlik", "aciklama": "Bir AIS izini tanımlar; MMSI ya da gemi adı DEĞİLDİR. Modelde girdi olarak kullanılmaz; yalnızca geçişleri ayırmak ve gemi-ayrık bölme için."},
        {"alan": "ship_type", "rol": "filtre", "aciklama": "Gemi kategorisi (AIS kodu). 80–89 = tanker. Tanker seçimi için kullanılır, model girdisi değildir."},
        {"alan": "passage_id, gun", "rol": "kimlik", "aciklama": "Geçiş kimliği ve UTC günü; bölme (eğitim/doğrulama/test) için."},
        {"alan": "lat, lon (WGS84)", "rol": "özellik (dönüştürülmüş)", "aciklama": "Doğrudan değil, eksene göre s (ilerleme, m) ve e (yanal sapma, m; kuzeye giderken sağ +) olarak."},
        {"alan": "SOG (kn)", "rol": "hedef + özellik", "aciklama": "Yere göre hız. Hedef: bir sonraki adımın hızı/hız değişimi. Önceki hız ve giriş hızı özellik."},
        {"alan": "COG (°)", "rol": "hedef + özellik", "aciklama": "Yere göre hareket yönü. Hedef: bir sonraki rota (eksene göre / değişim). ilerlet() geminin COG ile ilerlediğini varsayar."},
        {"alan": "heading (°)", "rol": "dışlandı", "aciklama": "Pruvanın baktığı yön; akıntı/rüzgârda COG'dan ayrılır. Simülasyon COG ile ilerlediği için modele girmez; %{:.0f} eksik.".format(100 * q["missing_fields"]["heading"] / q["positions_total"])},
        {"alan": "ROT (rot_raw, rot_deg_min)", "rol": "analiz", "aciklama": "Dönüş hızı. ±127 doygunluk/‘bilgi yok’ değeri geçersiz sayılır. Modelde yerine 30 sn'lik gerçek rota değişimi (dcog_prev) kullanılır."},
        {"alan": "length_m, beam_m, draft_m", "rol": "özellik", "aciklama": "Gemi ölçüleri (len_m, beam_m, draft_m). Anten ofsetleri (A/B/C/D) pakette yok; boy/genişlik bunlardan türetilmiş kabul edilir."},
        {"alan": "ts", "rol": "zaman", "aciklama": "AIS/açık senaryolarda UTC Unix saniyesi, finallerde t0_ts = 0'a göreli saniye. Göreli saniye tarihe çevrilmez."},
        {"alan": "trafik kayıtları", "rol": "özellik (özet)", "aciklama": "Yalnızca ts ≤ T ve son 180 sn kayıtlar: 1/2 nm içindeki gemi sayısı, en yakın gemi, en küçük CPA/TCPA, karşıdan gelen/kesen gemi sayısı."},
        {"alan": "statik harita", "rol": "özellik", "aciklama": "Kara/sığlık ışın mesafeleri (ray_*), eksen eğriliği (curv_*)."},
    ]

    # ------------------------------------------------------------------ B. anomaliler (gerçek örnekler)
    an = []
    def add(kat, row, deger, neden, islem, kaynak):
        an.append({"kategori": kat, "kaynak": kaynak, "ts": None if row is None else int(row["ts"]),
                   "track_id": None if row is None else int(row["track_id"]), "deger": deger, "neden": neden, "islem": islem})
    s102 = k[k.sog >= 102.2]
    for _, r in s102.head(2).iterrows():
        add("SOG geçersiz (≥102,2 kn)", r, f"SOG {r.sog} kn", "AIS'te 102,3 = 'hız yok'; ≥102,2 kurallarda geçersiz.",
            "Yalnızca bu KAYDIN hızı yok sayılır (gemi değil). Eğitimde bu geçiş temkin için tümüyle dışlandı (veri_hatasi).", "kesilmis_gecisler")
    big = k[(k.sog > 30) & (k.sog < 102.2)]
    for _, r in big.head(3).iterrows():
        add("Fiziksel olarak imkânsız hız", r, f"SOG {r.sog} kn", "Tanker için >30 kn mümkün değil; komşu kayıtlarla tutarsız.",
            "Kayıt hız istatistiklerinden çıkarılır; geçiş veri_hatasi işaretli → eğitim dışı.", "kesilmis_gecisler")
    hd = k[(k.track_id == 368) & k.heading.notna() & k.cog.notna()]
    hd = hd[((hd.heading - hd.cog + 180) % 360 - 180).abs() > 45]
    if len(hd):
        r = hd.iloc[0]
        add("Heading–COG tutarsızlığı", r, f"heading {r.heading}°, COG {r.cog}°", ">45° fark; heading donmuş/yanlış olabilir.",
            "Heading modele girmez; COG kullanılır.", "kesilmis_gecisler")
    r127 = k[k.rot_raw.abs() == 127]
    if len(r127):
        r = r127.iloc[0]
        add("ROT doygun/geçersiz (±127)", r, f"rot_raw {r.rot_raw:.0f}", "AIS'te ±127: dönüş göstergesi yok / >5°/30 sn; derece/dk karşılığı yok.",
            "ROT analizinde geçersiz sayılır.", "kesilmis_gecisler")
    hdn = k[k.heading.isna()]
    if len(hdn):
        add("Heading eksik", hdn.iloc[0], "heading boş", f"{len(hdn)} kayıtta heading yok.", "Modelde kullanılmaz.", "kesilmis_gecisler")
    cn = k[k.cog.isna()]
    if len(cn):
        add("COG eksik", cn.iloc[0], "COG boş", f"{len(cn)} kayıtta COG yok.", "Kayıt rota istatistiğinden çıkarılır; konum korunur.", "kesilmis_gecisler")
    rotbig = k[(k.rot_deg_min.abs() > 30) & (k.rot_raw.abs() < 127)]
    if len(rotbig):
        r = rotbig.iloc[0]
        add("Olağandışı dönüş hızı", r, f"ROT {r.rot_deg_min} °/dk, SOG {r.sog} kn",
            "Büyük gemi için >30 °/dk olağandışı; COG değişimiyle karşılaştırılmalı.", "Analizde işaretlenir; veri silinmez.", "kesilmis_gecisler")
    for f in sorted((ROOT / "data" / "derived" / "official.v1.0" / "ais_v1" / "reports").glob("anomalies_*.json")):
        evs = json.loads(f.read_text(encoding="utf-8"))["events"]
        for typ, kat, islem in (("position_jump", "Konum sıçraması", "Kayıt replay/analizden çıkarıldı (Q_JUMP)."),
                                ("ais_gap", "Veri boşluğu", "Boşluk enterpolasyonla doldurulmaz; raporlanır."),
                                ("sog_inconsistent", "SOG–konum tutarsızlığı", "Raporlanır; bildirilen SOG ile konum türevi ayrı gösterilir.")):
            e = next((x for x in evs if x["type"] == typ), None)
            if e and not any(a["kategori"] == kat for a in an):
                an.append({"kategori": kat, "kaynak": f"ham AIS {f.stem[10:]}", "ts": int(e["t_start"]), "track_id": int(e["track_id"]),
                           "deger": e.get("detail", ""), "neden": e["rule"], "islem": islem})
    gap = cat.sort_values("bosluk_orani", ascending=False).iloc[0]
    an.append({"kategori": "Geçiş içi veri boşluğu", "kaynak": "gecis_katalogu", "ts": int(gap.giris_ts), "track_id": int(gap.track_id),
               "deger": f"boşluk %{gap.bosluk_orani}, en uzun {gap.en_buyuk_sn:.0f} sn", "neden": "60 sn'den uzun aralıklar geçişin büyük kısmında.",
               "islem": "egitime_uygun=False → eğitim dışı." if not gap.egitime_uygun else "eğitimde"})
    dims = cat[(cat.beam_m > 0) & (cat.length_m > 0)].copy(); dims["oran"] = dims.length_m / dims.beam_m
    odd = dims[(dims.oran < 3) | (dims.oran > 9)]
    if len(odd):
        r = odd.iloc[0]
        an.append({"kategori": "Tutarsız gemi ölçüsü", "kaynak": "gecis_katalogu", "ts": int(r.giris_ts), "track_id": int(r.track_id),
                   "deger": f"boy {r.length_m} m, genişlik {r.beam_m} m (oran {r.oran:.1f})", "neden": "Tankerler için boy/genişlik ≈ 4–8.",
                   "islem": "İşaretlendi; ölçüler model girdisi olduğundan kontrol edilmeli."})
    nodraft = cat[cat.draft_m.isna()]
    rep["anomali_sayilari"] = {
        "ham_ais": {"toplam_kayit": q["positions_total"], **q["flags"], "eksik_alanlar": q["missing_fields"],
                    "sentinel_lat91_lon181": q["sentinels_as_unavailable"]["position_91_181"],
                    "sentinel_sog_102_3": q["sentinels_as_unavailable"]["sog_102_3"],
                    "not": "Ham AIS'te |lat|>90 ve SOG=102,3 sentinel sayımı ingest raporunda 0'dır; geçersiz hız kayıtları kesilmis_gecisler'de bulundu."},
        "kesilmis_gecisler": {"kayit": int(len(k)), "sog_ge_102_2": int((k.sog >= 102.2).sum()), "sog_30_102": int(len(big)),
                              "sog_eksik": int(k.sog.isna().sum()), "cog_eksik": int(k.cog.isna().sum()), "heading_eksik": int(k.heading.isna().sum()),
                              "rot_127": int(len(r127)), "lat_gecersiz": int((k.lat.abs() > 90).sum()),
                              "tekrar_ts": int(k.duplicated(["passage_id", "ts"]).sum()), "veri_hatasi_gecis": int(cat.veri_hatasi.sum())},
        "katalog": {"draft_eksik_gecis": int(len(nodraft)), "olcu_orani_disinda": int(len(odd)), "uygun_degil": int((~cat.egitime_uygun).sum())},
    }
    fin = {"satir": 0, "sog_eksik": 0, "cog_eksik": 0, "sog_ge_102_2": 0, "cog_ge_360": 0, "lat_gecersiz": 0, "heading_eksik": 0}
    for f in pkg.final_files():
        tr = pd.DataFrame(json.loads(f.read_text(encoding="utf-8"))["trafik"])
        fin["satir"] += len(tr); fin["sog_eksik"] += int(tr.sog.isna().sum()); fin["cog_eksik"] += int(tr.cog.isna().sum())
        fin["sog_ge_102_2"] += int((tr.sog >= 102.2).sum()); fin["cog_ge_360"] += int((tr.cog >= 360).sum())
        fin["lat_gecersiz"] += int((tr.lat.abs() > 90).sum() + (tr.lon.abs() > 180).sum()); fin["heading_eksik"] += int(tr.heading.isna().sum())
    fin["not"] = ("CPA referansı için eğitim temizliği UYGULANMAZ: yalnızca kurallar §8.4 (|lat|>90, boş/≥102,2 SOG, boş/≥360 COG o adımda "
                  "hesaba katılmaz). Eğitim filtreleri ile resmî değerlendirme uygunluğu ayrıdır.")
    rep["anomali_sayilari"]["final_trafik"] = fin
    rep["anomali_ornekleri"] = an
    rep["anomali_108kn_notu"] = ("Jürinin '108 kn' örneği: geçersiz bir HIZ KAYDI, kurallardaki eşik (≥102,2 kn) ile reddedilir; gemi ya da iz "
                                 "tümden silinmez. Veride 108 kn bulunmadı; bulunan gerçek örnekler: " +
                                 ", ".join(f"track {int(t)}: en çok {g.sog.max():.1f} kn ({len(g)} kayıt)"
                                           for t, g in pd.concat([s102, big]).groupby("track_id")) + ".")

    # ------------------------------------------------------------------ C. davranış
    g = passage_grid(k, pkg.eksen)
    g = g.merge(cat[["passage_id", "length_m", "beam_m", "draft_m", "sinif"]], on="passage_id", how="left")
    npass = g.passage_id.nunique()
    seg = 1000.0
    g["seg_km"] = (g.s // seg).astype(int)
    pp = g.groupby(["passage_id", "seg_km"]).agg(sog=("sog", "mean"), e=("e", "mean")).reset_index()
    prof = pp.groupby("seg_km").sog.agg(n="count", ort="mean", medyan="median", std="std",
                                        p10=lambda x: x.quantile(.1), p90=lambda x: x.quantile(.9)).reset_index()
    prof = prof[prof.n >= 20]
    # hızlanma/yavaşlama: geçiş içinde ardışık km farkı, geçişler arası medyan ve işaret payı
    pp = pp.sort_values(["passage_id", "seg_km"])
    pp["dv"] = pp.groupby("passage_id").sog.diff()
    acc = pp.dropna(subset=["dv"]).groupby("seg_km").dv.agg(n="count", medyan="median", ort="mean",
                                                             hizlanan=lambda x: float((x > 0.1).mean()),
                                                             yavaslayan=lambda x: float((x < -0.1).mean())).reset_index()
    acc = acc[acc.n >= 20]
    rep["hiz_profili"] = {"yontem": f"{npass} geçiş, 100 m ızgara, 1 km bölmede önce geçiş içi ortalama sonra geçişler arası istatistik",
                          "bolmeler": prof.round(3).to_dict("records"), "ivme": acc.round(3).to_dict("records")}
    top_acc = acc.nlargest(3, "medyan"); top_dec = acc.nsmallest(3, "medyan")
    rep["hiz_bulgulari"] = {"hizlanma_km": top_acc[["seg_km", "medyan", "hizlanan", "n"]].round(3).to_dict("records"),
                            "yavaslama_km": top_dec[["seg_km", "medyan", "yavaslayan", "n"]].round(3).to_dict("records"),
                            "en_yavas_km": int(prof.loc[prof.medyan.idxmin(), "seg_km"]), "en_hizli_km": int(prof.loc[prof.medyan.idxmax(), "seg_km"]),
                            "medyan_min": float(prof.medyan.min()), "medyan_max": float(prof.medyan.max())}

    # boy sınıfına göre yanal sapma std
    gk = k[k.phase == "gecis"].merge(cat[["passage_id", "sinif"]], on="passage_id")
    _, e_raw, _ = pkg.eksen.s_e(gk.lat.to_numpy(), gk.lon.to_numpy())
    gk["e"] = e_raw
    cls = []
    for c in SINIF:
        a = gk[gk.sinif == c]; b = g[g.sinif == c]
        per = b.groupby("passage_id").e.std()
        cls.append({"sinif": c, "gecis": int(b.passage_id.nunique()), "kayit_std_m": round(float(a.e.std()), 1),
                    "izgara_std_m": round(float(b.e.std()), 1), "gecis_ici_std_medyan_m": round(float(per.median()), 1),
                    "ort_e_m": round(float(b.e.mean()), 1), "hiz_medyan_kn": round(float(b.sog.median()), 2),
                    "hiz_std_kn": round(float(b.groupby("passage_id").sog.mean().std()), 2),
                    "organizator_referansi_std_m": ORG_REF_STD[c]})
    rep["boy_sinifi"] = {"yontem": "kayit_std_m: 'gecis' fazındaki tüm AIS kayıtlarının e std'si (organizatör yöntemine en yakın tahminimiz); "
                                   "izgara_std_m: 100 m ızgarada geçiş-farkında std; organizator_referansi_std_m: organizatör sunumu.",
                         "siniflar": cls}
    pv = g.groupby("passage_id").agg(L=("length_m", "first"), e_std=("e", "std"), e_ort=("e", "mean")).dropna()
    rep["boy_e_iliskisi"] = {"n_gecis": int(len(pv)), "spearman_boy_e_std": round(spearman(pv.L, pv.e_std), 3)}

    # e işareti, segmentlere göre
    ps = g.groupby(["passage_id", "seg_km"]).agg(pos=("e", lambda x: float((x > 0).mean())), e=("e", "mean")).reset_index()
    sg = ps.groupby("seg_km").agg(n=("pos", "count"), sag_payi=("pos", "mean"), sd=("pos", "std"), e_ort=("e", "mean"),
                                  e_medyan=("e", "median"), e_p10=("e", lambda x: x.quantile(.1)), e_p90=("e", lambda x: x.quantile(.9))).reset_index()
    sg["ci95"] = 1.96 * sg.sd / np.sqrt(sg.n)
    sg = sg[sg.n >= 20]
    rep["e_isareti"] = {"aciklama": "e > 0: kuzeye giderken referans eksenin SAĞI; e < 0: SOLU. sag_payi = bölmede e>0 olan ızgara noktalarının "
                                    "geçiş başına payının ortalaması (±%95 GA).",
                        "bolmeler": sg.drop(columns="sd").round(3).to_dict("records"),
                        "genel_sag_payi": round(float((g.e > 0).mean()), 3)}

    # ROT ve hız
    rv = k[(k.phase == "gecis") & (k.rot_raw.abs() < 127) & k.rot_deg_min.notna() & k.sog.notna() & (k.sog < 30)].copy()
    rv["hiz_kn"] = (rv.sog // 1).clip(3, 13)
    rt = rv.groupby("hiz_kn").rot_deg_min.agg(n="count", abs_ort=lambda x: float(x.abs().mean()), abs_medyan=lambda x: float(x.abs().median()),
                                              abs_p90=lambda x: float(x.abs().quantile(.9))).reset_index()
    rt = rt[rt.n >= 200]
    rep["rot_hiz"] = {"n_kayit": int(len(rv)), "bolmeler": rt.round(3).to_dict("records"),
                      "spearman_abs_rot_sog": round(spearman(rv.rot_deg_min.abs(), rv.sog), 3)}
    gr = g.dropna(subset=["rot"])
    gr2 = gr.groupby(["passage_id", "seg_km"]).rot.apply(lambda x: float(np.abs(x).mean())).reset_index()
    rseg = gr2.groupby("seg_km").rot.agg(n="count", medyan="median").reset_index()
    rep["rot_segment"] = rseg[rseg.n >= 20].round(3).to_dict("records")

    # trafik yoğunluğu (eğitim karar örnekleri; yalnız ts ≤ T trafik)
    d = pd.read_parquet(ml / "dataset_d2.parquet", columns=["n_1nm", "y_sog", "e_m", "len_m", "passage_id", "s_km", "split"])
    d["yog"] = pd.cut(d.n_1nm, [-1, 10, 20, 30, 45, 60, 1000], labels=["0–10", "11–20", "21–30", "31–45", "46–60", ">60"])
    tg = d.groupby(["passage_id", "yog"], observed=True).agg(sog=("y_sog", "mean"), ae=("e_m", lambda x: float(np.abs(x).mean()))).reset_index()
    ty = tg.groupby("yog", observed=True).agg(n_gecis=("sog", "count"), hiz_medyan=("sog", "median"), abs_e_medyan=("ae", "median")).reset_index()
    ty["yog"] = ty.yog.astype(str)
    rep["trafik"] = {"aciklama": "n_1nm: karar anında 1 nm içindeki gemi sayısı (son 180 sn kayıtları). Geçiş-farkında: önce geçiş içi ortalama.",
                     "bolmeler": ty.round(3).to_dict("records"),
                     "spearman_n1nm_sog": round(spearman(d.n_1nm, d.y_sog), 3), "spearman_n1nm_abs_e": round(spearman(d.n_1nm, d.e_m.abs()), 3),
                     "spearman_s_n1nm": round(spearman(d.s_km, d.n_1nm), 3),
                     "uyari": "Trafik yoğunluğu boğaz içi konumla (s) da ilişkili; korelasyon nedensellik değildir."}

    # ------------------------------------------------------------------ model karşılaştırma + özellik önemi
    models = []
    for f in sorted((ml / "models").glob("policy_*.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        jb = f.with_suffix(".joblib")
        models.append({"ad": m["name"], "algo": m["algo"], "varyant": m["variant"], "egitim_sn": m.get("fit_s"),
                       "cikarim_ms_15": m.get("infer_ms_batch15"), "boyut_mb": round(jb.stat().st_size / 1e6, 2) if jb.exists() else None,
                       "rota_mae": round(m["val"]["course_mae_deg"], 3), "hiz_mae": round(m["val"]["speed_mae_kn"], 3)})
    sel = json.loads((ml / "models" / "selected.json").read_text(encoding="utf-8"))
    rep["modeller"] = {"aday": models, "secili": sel["name"], "secim_olcutu": sel["selected_by"],
                       "kapali_dongu_dogrulama": sel["closed_loop_val"],
                       "persistans_rota_mae": round(json.loads((ml / "models" / "policy_et_axis.json").read_text(encoding="utf-8"))["val_persistence"]["course_mae_deg"], 3),
                       "ozellik_onemi": sel["feature_importance"],
                       "onem_notu": "Permütasyon önemi (doğrulama MAE artışı): modelin hangi girdiye DAYANDIĞINI gösterir, nedensellik değildir."}
    for nm in ("val_closed_loop_agg.json", "test_closed_loopfinal_agg.json"):
        p = ml / "eval" / nm
        if p.exists():
            rep.setdefault("kapali_dongu", {})[nm] = json.loads(p.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ grafikler
    fig, ax = plt.subplots(figsize=(9, 3.6))
    x = prof.seg_km + 0.5
    ax.fill_between(x, prof.p10, prof.p90, color=C1, alpha=.15, label="%10–%90")
    ax.plot(x, prof.medyan, color=C1, lw=2, label="medyan")
    ax.plot(x, prof.ort, color=C1, lw=1, ls="--", label="ortalama")
    ax.set_xlabel("Eksen boyunca ilerleme s (km)"); ax.set_ylabel("SOG (kn)")
    ax.set_title(f"Tanker hız profili — {npass} gerçek geçiş, 1 km bölmeler (geçiş-farkında)")
    ax2 = ax.twinx(); ax2.bar(acc.seg_km + 1.0, acc.medyan, width=.6, color=[C3 if v > 0 else C2 for v in acc.medyan], alpha=.5)
    ax2.set_ylabel("medyan Δhız / km (kn)"); ax2.spines["top"].set_visible(False)
    ax.legend(loc="lower left", frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "hiz_profili.png"); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    cd = pd.DataFrame(cls)
    xx = np.arange(len(cd))
    ax[0].bar(xx - .2, cd.kayit_std_m, .4, color=C1, label="bizim ölçüm (kayıt)")
    ax[0].bar(xx + .2, cd.organizator_referansi_std_m, .4, color=CG, label="organizatör referansı")
    ax[0].set_xticks(xx, cd.sinif); ax[0].set_ylabel("e std (m)"); ax[0].set_xlabel("boy sınıfı (m)")
    ax[0].set_title("Yanal sapma std — boy sınıfı"); ax[0].legend(frameon=False, fontsize=8)
    for i, n in enumerate(cd.gecis):
        ax[0].text(i, 5, f"n={n}", ha="center", fontsize=7, color="white")
    ax[1].scatter(pv.L, pv.e_std, s=8, color=C1, alpha=.6)
    ax[1].set_xlabel("boy (m)"); ax[1].set_ylabel("geçiş içi e std (m)")
    ax[1].set_title(f"Boy ↔ e değişkenliği (Spearman ρ={rep['boy_e_iliskisi']['spearman_boy_e_std']:.2f})")
    fig.tight_layout(); fig.savefig(OUT / "boy_sinifi_e.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 3.4))
    xs = sg.seg_km + .5
    ax.fill_between(xs, sg.e_p10, sg.e_p90, color=C2, alpha=.15, label="e %10–%90")
    ax.plot(xs, sg.e_medyan, color=C2, lw=2, label="e medyan (m)")
    ax.axhline(0, color="k", lw=.8)
    ax.set_xlabel("s (km)"); ax.set_ylabel("e (m)   (+ sağ / − sol)")
    ax3 = ax.twinx(); ax3.errorbar(xs, sg.sag_payi, yerr=sg.ci95, fmt="o", ms=3, color=C1, label="sağda olma payı")
    ax3.set_ylim(0, 1); ax3.set_ylabel("e>0 payı"); ax3.spines["top"].set_visible(False)
    ax.set_title("Eksene göre yanal konum — kuzey yönlü gerçek geçişler")
    ax.legend(loc="upper left", frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "e_isareti.png"); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
    ax[0].bar(rt.hiz_kn.astype(int).astype(str), rt.abs_ort, color=C1, label="ortalama")
    ax[0].plot(rt.hiz_kn.astype(int).astype(str), rt.abs_p90, "o-", color=C2, ms=3, label="%90")
    ax[0].set_xlabel("SOG (kn)"); ax[0].set_ylabel("|ROT| (°/dk)"); ax[0].set_title("Dönüş hızı ↔ hız (geçerli ROT)"); ax[0].legend(frameon=False, fontsize=8)
    ax[1].bar(ty.yog, ty.hiz_medyan, color=C3)
    ax[1].set_ylim(max(0, ty.hiz_medyan.min() - 1), ty.hiz_medyan.max() + .5)
    ax[1].set_xlabel("1 nm içindeki gemi sayısı"); ax[1].set_ylabel("hız medyanı (kn)"); ax[1].set_title("Trafik yoğunluğu ↔ hız")
    fig.tight_layout(); fig.savefig(OUT / "rot_trafik.png"); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    md = pd.DataFrame(models)
    ax[0].barh(md.ad.str.replace("policy_", ""), md.rota_mae, color=[C2 if a == sel["name"] else C1 for a in md.ad])
    ax[0].set_xlabel("doğrulama rota MAE (°)"); ax[0].set_title("Aday modeller (açık döngü)")
    fi = pd.DataFrame(sel["feature_importance"]["course"]).head(8)[::-1]
    ax[1].barh(fi.feature, fi.mae_increase, color=C1)
    ax[1].set_xlabel("permütasyon: rota MAE artışı (°)"); ax[1].set_title(f"Özellik önemi — {sel['name'].replace('policy_', '')}")
    fig.tight_layout(); fig.savefig(OUT / "model_onem.png"); plt.close(fig)

    rep["grafikler"] = sorted(p.name for p in OUT.glob("*.png"))
    (OUT / "veri_analizi.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print("Yazıldı:", OUT, rep["grafikler"])
    print(json.dumps({"boy_sinifi": cls, "hiz": rep["hiz_bulgulari"], "e": rep["e_isareti"]["genel_sag_payi"],
                      "trafik": {k2: v for k2, v in rep["trafik"].items() if k2.startswith("spearman")},
                      "rot": rep["rot_hiz"]["spearman_abs_rot_sog"], "boy_e": rep["boy_e_iliskisi"]}, ensure_ascii=False, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
