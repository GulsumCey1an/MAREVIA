"""End-to-end UI interaction test (real browser clicks, not only API calls).

Requires: running app (scripts/start.ps1 -> http://127.0.0.1:8000), dev dependency `playwright` (requirements-dev.txt) and
an installed Google Chrome (channel="chrome"; no browser download). ALL network requests to hosts other than
127.0.0.1 are BLOCKED, so the run also proves offline operation.
Usage (from backend/): python tools/e2e_ui.py [out_dir]
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = os.environ.get("MAREVIA_URL", "http://127.0.0.1:8000").rstrip("/")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    external = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        pg = b.new_page(viewport={"width": 1680, "height": 980})
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))

        def route(r):
            if r.request.url.startswith(URL):
                return r.continue_()
            external.append(r.request.url[:80])
            return r.abort()
        pg.route("**/*", route)
        pg.add_init_script("localStorage.clear()")
        t0 = time.time()
        pg.goto(URL)
        pg.wait_for_selector(".topbar", timeout=20000)
        check("app loads offline (external requests blocked)", True, f"{time.time() - t0:.1f}s")
        # default workspace = official scenarios: competition ENC map only, no OSM attribution
        pg.wait_for_selector("text=RESMİ ENC HARİTASI", timeout=20000)
        # OSM kıyı çizgisi resmî modda çizilmez; yalnız yer adları (ODbL) görünür ve o durumda atıf zorunludur
        check("official workspace: ENC bridges only (OSM bridge labels hidden)", pg.evaluate("() => { const l = document.querySelectorAll('.maplabel.osm'); return [...l].every(e => e.style.visibility === 'hidden'); }"))
        check("place names shown with OSM attribution in official mode", pg.locator(".maplabel.town").count() > 0 and pg.locator(".maplibregl-ctrl-attrib >> text=OpenStreetMap").count() > 0)
        check("default jury mode", pg.locator(".status .seg button.on").inner_text() == "Jüri")
        check("default tab is Resmî Senaryolar", pg.locator(".tabs button.on").inner_text() == "Resmî Senaryolar")
        # help
        pg.click("text=? Yardım")
        check("help modal explains CPA", pg.locator(".modal >> text=En yakın geçiş mesafesi").count() > 0)
        check("help modal has official-scenario section", pg.locator(".modal >> text=Resmî Senaryolar (yarışma)").count() > 0)
        pg.click("text=Kapat ✕")
        # ---------------- official workspace: state machine, every control, stale responses ----------------
        ph = lambda: pg.locator(".official-player").get_attribute("data-phase")
        def wait_phase(want, timeout_s=180):
            t1 = time.time()
            while time.time() - t1 < timeout_s:
                if ph() in want:
                    return True
                pg.wait_for_timeout(250)
            return False
        step_txt = lambda: pg.locator(".official-player .mono").inner_text()
        pg.wait_for_selector(".sc-list .sc-item", timeout=20000)
        n_sc = pg.locator(".sc-list .sc-item").count()
        check("official scenario list loaded", n_sc >= 3, f"{n_sc} scenarios")
        lst = pg.locator(".sc-list").inner_text()
        check("seven final scenarios listed", all(f"final_{k}" in lst for k in ("01", "03", "06", "07", "10", "11", "12")), f"{n_sc} senaryo")
        check("first scenario auto-selected, preview shows own tanker", pg.locator(".sc-item.on").count() == 1 and pg.locator(".own-label").count() == 1)
        check("phase idle before start", ph() == "idle", ph())
        pg.wait_for_selector("text=RESMİ ENC HARİTASI", timeout=60000)
        check("official ENC map banner shown", True)
        pg.locator(".seg.col button", has_text="temel çizgi").first.click()
        pg.click("text=▶ Simülasyonu Başlat")
        check("start -> calculating/loading/playing", wait_phase({"calculating", "loading", "playing"}, 10), ph())
        check("finished result auto-loads and plays", wait_phase({"playing"}, 180), ph())
        check("decision panel shows the run", pg.locator(".official-dec").count() == 1, pg.locator(".official-dec h3").inner_text())
        try:
            pg.wait_for_selector("[data-testid=statik-danisman]", timeout=20000)
            sd = pg.locator("[data-testid=statik-danisman]").inner_text()
        except Exception:
            sd = ""
        check("static safety advisor shown (separate from official CPA)", "Statik güvenlik" in sd and "Kara" in sd, sd[:80].replace("\n", " "))
        lt = pg.locator("button.legend-toggle")
        if lt.count() and "▸" in lt.inner_text():
            lt.click()
        lg = pg.locator(".legend").inner_text() if pg.locator(".legend").count() else ""
        check("ENC legend: land, 0–10 m danger, depth bands, VERCLR, TSS, axis", all(x in lg for x in ("LNDARE", "0–10 m", "50–100 m", "VERCLR", "TSSLPT", "eksen")), lg[:60].replace("\n", " "))
        check("legend explains rectangular safety domain (not the official rule)", "Güvenlik alanı" in lg and "resmî değil" in lg)
        act = pg.locator("[data-testid=eylem]").inner_text() if pg.locator("[data-testid=eylem]").count() else ""
        check("captain action label in Turkish", any(x in act for x in ("Rotayı koru", "Sancağa dön", "İskeleye dön", "Hızlan", "Yavaşla", "Başlangıç")), act)
        enc = " ".join(pg.locator(".maplabel").all_inner_texts())
        check("ENC bridge labels name the three Bosphorus bridges with VERCLR", all(x in enc for x in ("15 Temmuz Şehitler Köprüsü · VERCLR 58", "Fatih Sultan Mehmet Köprüsü · VERCLR 64", "Yavuz Sultan Selim Köprüsü · VERCLR 66")), enc[:120])
        pg.click(".official-player >> text=❚❚ Duraklat"); check("pause", wait_phase({"paused"}, 5), ph())
        s0 = step_txt(); pg.click(".official-player >> text=▶|"); s1 = step_txt()
        check("next step", s0 != s1, f"{s0} -> {s1}")
        pg.click(".official-player >> text=◀"); check("previous step", step_txt() == s0, step_txt())
        pg.click(".official-player >> text=▶ Devam"); check("resume", wait_phase({"playing"}, 5), ph())
        pg.locator(".official-player input[type=range]").fill("60")
        check("seek pauses at chosen step", wait_phase({"paused"}, 5) and step_txt().startswith("60/"), step_txt())
        # 2D map / 3D bridge / decision panel use the same frame
        hd_bridge = pg.locator(".hud").first.inner_text() if pg.locator(".hud").count() else ""
        dec_cog = pg.locator(".official-dec .action-big b").first.inner_text()
        import re as _re
        mb = _re.search(r"PRUVA\s+(\d+)°", hd_bridge)
        check("3D bridge heading == applied course of the same step", bool(mb) and abs(int(mb.group(1)) - round(float(dec_cog.rstrip("°")))) <= 1,
              f"bridge {mb.group(1) if mb else '?'} vs decision {dec_cog}")
        # CPA/TCPA time series is synchronised: clicking the chart seeks the player
        tl = pg.locator("[data-testid=cpa-timeline]")
        check("CPA/TCPA time series shown for the run", tl.count() == 1 and tl.locator("path.l-cpa").count() == 1)
        box = tl.locator("svg.ts-chart").first.bounding_box()
        if box:
            pg.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
        pg.wait_for_timeout(400)
        s_mid = step_txt()
        check("time-series click seeks to that step", wait_phase({"paused"}, 5) and not s_mid.startswith("60/"), s_mid)
        evb = tl.locator(".ev-list button.ev")
        if evb.count():
            evb.first.click(); pg.wait_for_timeout(300)
            check("risk event click jumps to its step", "on" in (evb.first.get_attribute("class") or ""), evb.first.inner_text()[:60])
        else:
            check("risk event list present (no events in this run)", tl.locator(".ev-list").count() == 1)
        pg.click(".official-player >> text=60×"); pg.click(".official-player >> text=▶ Devam")
        check("plays to completion", wait_phase({"completed"}, 120), ph())
        pg.click(".official-player >> text=■ Durdur"); check("stop -> ready at step 0", ph() == "ready" and step_txt().startswith("0/"), step_txt())
        pg.click(".official-player >> text=↺ Sıfırla"); check("reset -> idle, result closed", wait_phase({"idle"}, 5) and pg.locator(".official-dec").count() == 0, ph())
        pg.wait_for_selector(".panel.official table.tbl tbody tr", timeout=30000)
        check("results table lists the run with official-rule columns", pg.locator(".panel.official table.tbl th", has_text="Çarpışma").count() == 1)
        # rapid switching: start the slow AI run, switch scenario immediately -> the old result must never appear
        pg.locator(".seg.col button", has_text="güvenlik kalkanı").first.click()
        pg.click("text=▶ Simülasyonu Başlat")
        sc2 = pg.locator(".sc-list .sc-item").nth(1)
        sc2_name = sc2.locator("b").inner_text()
        if wait_phase({"calculating"}, 10):
            check("scenario list locked during calculation", sc2.is_disabled())
            pg.click(".calc-box >> text=✕ İptal")
            check("cancel during calculation -> cancelled/idle", wait_phase({"idle", "cancelled"}, 5), ph())
        else:  # sonuç önbellekte: hesaplama anında biter
            check("cached result loads without calculation", ph() in {"playing", "ready", "completed"}, ph())
        sc2.click()
        check("switching scenario -> idle", wait_phase({"idle"}, 5), ph())
        pg.wait_for_timeout(45000)
        check("no stale result loaded after switching", ph() == "idle" and pg.locator(".official-dec").count() == 0, ph())
        check("top bar shows newly selected scenario", sc2_name in pg.locator(".topbar").inner_text())
        # tab switch during calculation: the session survives and still auto-loads
        pg.locator(".seg.col button", has_text="temel çizgi").first.click()
        pg.click("text=▶ Simülasyonu Başlat")
        pg.click(".tabs >> text=Gerçek AIS"); pg.wait_for_timeout(1500); pg.click(".tabs >> text=Resmî Senaryolar")
        check("calculation survives tab switch and auto-loads", wait_phase({"playing"}, 180), ph())
        check("loaded run belongs to the selected scenario", sc2_name in pg.locator(".official-dec h3").inner_text() or sc2_name in pg.locator(".topbar").inner_text())
        ev = pg.locator(".panel.official details.evidence")
        ev.locator("summary").click()
        check("model evidence panel shows backend status", len(ev.inner_text()) > 40, ev.inner_text()[:80].replace("\n", " "))
        pg.screenshot(path=str(OUT / "ui_official.png"))
        # competition centre: 20-criterion evidence matrix, local estimates, model table, submission, reproducibility
        pg.click("button.center-btn"); pg.wait_for_selector("[data-testid=competition-center]", timeout=10000)
        try:
            pg.wait_for_selector("[data-testid=final-sonuclari] table tbody tr", timeout=10000)
            nfin = pg.locator("[data-testid=final-sonuclari] table tbody tr").count()
        except Exception:
            nfin = 0
        check("final results tab: 7 finals from real files", nfin == 7, f"{nfin} satır")
        pg.click(".center-tabs >> text=Jüri İçgörüleri"); pg.wait_for_timeout(300)
        check("jury insights: 6 evidence answers", pg.locator("[data-testid=juri-icgoruleri] .ins").count() == 6)
        pg.click(".center-tabs >> text=Veri Analizi"); pg.wait_for_timeout(1200)
        imgs = pg.evaluate("Array.from(document.querySelectorAll('[data-testid=veri-analizi] img')).map(i => i.complete && i.naturalWidth > 0)")
        check("data analysis: pipeline table + real charts load", pg.locator("[data-testid=veri-analizi] table").count() >= 3 and len(imgs) >= 4 and all(imgs), f"{sum(imgs)}/{len(imgs)} grafik")
        pg.screenshot(path=str(OUT / "ui_veri.png"))
        pg.click(".center-tabs >> text=Anomaliler"); pg.wait_for_timeout(300)
        na = pg.locator("[data-testid=anomaliler] table tbody tr").count()
        opts = pg.locator("[data-testid=anomali-filtre] option").all_inner_texts()
        if len(opts) > 1:
            pg.select_option("[data-testid=anomali-filtre]", label=opts[1])
        nb = pg.locator("[data-testid=anomaliler] table tbody tr").count()
        check("anomaly table: real cases, filter works", na >= 8 and 1 <= nb < na, f"{na} → {nb}")
        pg.click(".center-tabs >> text=Yarışma Kriterleri")
        pg.wait_for_selector(".crit-tbl tbody tr", timeout=10000)
        check("competition centre: 20-criterion evidence matrix", pg.locator(".crit-tbl tbody tr").count() == 20)
        check("no fabricated 100/100 score shown", pg.locator("[data-testid=competition-center] >> text=100/100").count() == 0)
        for t in ("Model Karşılaştırma", "Final Teslim Merkezi", "Tekrarlanabilirlik"):
            pg.click(f".center-tabs >> text={t}"); pg.wait_for_timeout(250)
        check("reproducibility shows model SHA-256", pg.locator("[data-testid=competition-center] >> text=SHA-256").count() > 0)
        pg.screenshot(path=str(OUT / "ui_center.png"))
        pg.click("[data-testid=competition-center] >> text=Kapat ✕")
        # layout at 1366x768: no horizontal overflow, player controls visible
        pg.set_viewport_size({"width": 1366, "height": 768})
        pg.wait_for_timeout(800)
        ov = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        bb = pg.locator(".official-player >> text=■ Durdur").bounding_box()
        check("1366x768: no horizontal overflow, controls visible", ov <= 0 and bb is not None and bb["y"] + bb["height"] <= 768, f"overflow {ov}px, stop button {bb}")
        pg.screenshot(path=str(OUT / "ui_official_1366.png"))
        pg.set_viewport_size({"width": 1920, "height": 1080})
        # page refresh: app recovers cleanly (official session restarts idle)
        pg.reload(); pg.wait_for_selector(".official-player", timeout=20000)
        check("page refresh recovers (idle, no error)", wait_phase({"idle"}, 10), ph())
        pg.set_viewport_size({"width": 1680, "height": 980})
        # jury demo step 1 (synthetic)
        pg.click(".tabs >> text=Jüri demosu")
        pg.wait_for_selector(".demo-step button", timeout=15000)
        n_steps = pg.locator(".demo-step").count()
        check("jury demo plan has steps", n_steps >= 2, f"{n_steps} steps")
        pg.locator(".demo-step button").first.click()
        pg.wait_for_selector(".badge.mode-synthetic_sim.big", timeout=20000)
        check("synthetic demo loads + mode badge", True)
        check("synthetic map hides real coastline banner", pg.locator("text=SENTETİK HARİTA").count() > 0)
        pg.wait_for_timeout(2500)
        check("captain safety status shown", pg.locator(".safety").count() > 0, pg.locator(".safety b").first.inner_text() if pg.locator(".safety").count() else "")
        pg.screenshot(path=str(OUT / "ui_jury_synthetic.png"))
        pg.click("button[title='Duraklat']") if pg.locator("button[title='Duraklat']").count() else None
        # advanced mode, real AIS replay
        pg.click("text=Gelişmiş")
        check("advanced mode shows Kalite/Veri tabs", pg.locator(".tabs >> text=Kalite").count() == 1 and pg.locator(".tabs >> text=Veri").count() == 1)
        pg.click(".tabs >> text=Gerçek AIS")
        pg.wait_for_selector("text=Tarih (UTC)", timeout=30000)
        pg.locator("select").nth(1).select_option(value="2026-09-28")
        pg.wait_for_selector(".trow.st-complete button", timeout=60000)
        pg.locator(".trow.st-complete button").first.click()
        pg.wait_for_selector(".badge.mode-historical_replay.big", timeout=120000)
        check("historical replay loads + TARİHSEL REPLAY badge", True)
        check("loaded-session box shows selected date", "2026-09-28" in pg.locator(".loaded-box").inner_text())
        check("replay view uses the offline OSM basemap (attributed)", pg.locator(".maplibregl-ctrl-attrib >> text=OpenStreetMap").count() > 0)
        check("notice says not live traffic", pg.locator(".notice-banner >> text=canlı trafik DEĞİLDİR").count() > 0)
        check("own tanker label on map", pg.locator(".own-label").count() == 1, pg.locator(".own-label").inner_text())
        pg.click("text=+60s")
        pg.wait_for_timeout(1500)
        rows = pg.locator("table.cpa tbody tr").count()
        check("CPA table populated", rows > 0, f"{rows} rows")
        if rows:
            pg.locator("table.cpa tbody tr").first.click()
            check("row click selects target", pg.locator("table.cpa tr.sel").count() == 1)
        pg.click("text=◎ Takip")
        check("follow toggle", "primary" in (pg.locator("button:has-text('◎ Takip')").get_attribute("class") or ""))
        pg.click("text=⤢ Rotayı sığdır")
        check("fit route button enabled", True)
        if pg.locator(".layers").count() == 0:
            pg.click("text=☰ Katmanlar")
        cb = pg.locator(".layers label:has-text('Tüm CPA hatları') input")
        before = cb.is_checked()
        cb.click()
        check("layer toggle works", cb.is_checked() != before)
        pg.screenshot(path=str(OUT / "ui_replay_advanced.png"))
        # anomalies
        pg.click(".tabs >> text=Anomali")
        pg.click("text=Anomalileri tespit et")
        pg.wait_for_selector(".anom-counts", timeout=120000)
        check("anomaly detection lists events", pg.locator(".tlist .trow").count() > 0, pg.locator(".anom-counts button").first.inner_text())
        # versions / compatibility
        pg.click(".tabs >> text=Veri")
        pg.wait_for_selector("text=UYUMLU", timeout=30000)
        check("dataset version compatibility shown", True)
        pg.screenshot(path=str(OUT / "ui_versions.png"))
        check("no uncaught page errors", not errors, "; ".join(errors[:3]))
        b.close()
    check("no external network requests attempted (air-gapped UI)", not external,
          f"{len(external)} blocked: {external[:3]}")
    (OUT / "e2e_ui_results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    failed = [r for r in results if not r["ok"]]
    print(f"{len(results) - len(failed)}/{len(results)} UI checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
