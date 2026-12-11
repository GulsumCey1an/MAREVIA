"""End-to-end UI interaction test (real browser clicks, not only API calls).

Requires: running app (scripts/start.ps1 -> http://127.0.0.1:8000), dev dependency `playwright` (requirements-dev.txt) and
an installed Google Chrome (channel="chrome"; no browser download). ALL network requests to hosts other than
127.0.0.1 are BLOCKED, so the run also proves offline operation.
Usage (from backend/): python tools/e2e_ui.py [out_dir]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8000"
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
        pg.wait_for_selector("text=Görsel kıyı altlığı (OSM)", timeout=20000)
        check("offline OSM basemap rendered", True)
        check("default jury mode", pg.locator(".status .seg button.on").inner_text() == "Jüri")
        check("default tab is Resmî Senaryolar", pg.locator(".tabs button.on").inner_text() == "Resmî Senaryolar")
        # help
        pg.click("text=? Yardım")
        check("help modal explains CPA", pg.locator(".modal >> text=En yakın geçiş mesafesi").count() > 0)
        check("help modal has official-scenario section", pg.locator(".modal >> text=Resmî Senaryolar (yarışma)").count() > 0)
        pg.click("text=Kapat ✕")
        # official scenarios: list, run baseline (fast, deterministic), open in player
        pg.wait_for_selector(".sc-list .sc-item", timeout=20000)
        n_sc = pg.locator(".sc-list .sc-item").count()
        check("official scenario list loaded", n_sc >= 3, f"{n_sc} scenarios")
        pg.locator(".sc-list .sc-item").first.click()
        pg.locator(".seg.col button", has_text="temel çizgi").first.click()
        pg.click("text=Senaryoyu çalıştır")
        pg.wait_for_selector(".official-dec", timeout=180000)
        check("official run opens decision panel", True, pg.locator(".official-dec h3").inner_text())
        pg.wait_for_selector("text=RESMİ ENC HARİTASI", timeout=60000)  # ~9 MB official layers load after the run opens
        check("official ENC map banner shown", True)
        check("official player present", pg.locator(".official-player").count() == 1)
        pg.wait_for_selector(".panel.official table.tbl tbody tr", timeout=30000)
        check("results table lists the run", pg.locator(".panel.official table.tbl tbody tr").count() >= 1)
        ev = pg.locator(".panel.official details.evidence")
        ev.locator("summary").click()
        check("model evidence panel shows backend status", len(ev.inner_text()) > 40, ev.inner_text()[:80].replace("\n", " "))
        pg.screenshot(path=str(OUT / "ui_official.png"))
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
