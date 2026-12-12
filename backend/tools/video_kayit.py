"""Record the simulation video (MP4) from the running MAREVIA dashboard.

Drives the real UI with Playwright (headless Chrome, 1920x1080): select scenario + policy, "Simülasyonu Başlat",
play at a visible speed multiplier (e.g. 60×) with the synchronised 2D map + 3D bridge view on screen.
The calculation wait is trimmed off; output is re-encoded to H.264 MP4 at a constant 25 FPS, ≤ 180 s.

Usage (from backend/, server running — e.g. MAREVIA_BASLAT.bat):
  python tools/video_kayit.py --senaryo acik_01 [--politika ai] [--hiz 60] [--url http://127.0.0.1:8000]
Tomorrow: pass the designated video scenario id (upload it first via "Senaryo JSON yükle" or put it in the package).
Output: <repo>/teslim_icerik/video/marevia_<senaryo>.mp4 (+ .json with measured duration/fps)
Dev-only deps: playwright, imageio-ffmpeg (requirements-dev.txt). Never used at runtime.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POL_LABEL = {"ai": "güvenlik kalkanı", "ai_raw": "kalkansız", "baseline": "temel çizgi", "recorded": "Kayıtlı iz"}
FPS = 25
MAX_S = 180.0


def _url(a) -> str:
    if a.url:
        return a.url.rstrip("/")
    f = ROOT / "data" / "run" / "adres.txt"
    return f.read_text(encoding="utf-8").strip().rstrip("/") if f.exists() else "http://127.0.0.1:8000"


def probe(ffmpeg: str, path: Path) -> dict:
    """Duration / fps / size as reported by ffmpeg itself (not assumed)."""
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    t = r.stderr
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    fps = re.search(r"([\d.]+) fps", t)
    size = re.search(r"Video: (\w+).*?, (\d{3,5})x(\d{3,5})", t)
    return {"duration_s": int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else None,
            "fps": float(fps.group(1)) if fps else None, "codec": size.group(1) if size else None,
            "width": int(size.group(2)) if size else None, "height": int(size.group(3)) if size else None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--senaryo", default="acik_01")
    ap.add_argument("--politika", default="ai", choices=list(POL_LABEL))
    ap.add_argument("--hiz", type=int, default=60, choices=[1, 5, 10, 30, 60])
    ap.add_argument("--url", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-s", type=float, default=175.0)
    a = ap.parse_args()
    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    url = _url(a)
    out = Path(a.out) if a.out else ROOT / "teslim_icerik" / "video" / f"marevia_{a.senaryo}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="marevia_video_"))
    external: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(tmp),
                            record_video_size={"width": 1920, "height": 1080})
        pg = ctx.new_page()
        t_ctx = time.time()

        def route(r):
            if r.request.url.startswith(url):
                return r.continue_()
            external.append(r.request.url[:80])
            return r.abort()
        pg.route("**/*", route)
        pg.goto(url)
        ph = lambda: pg.locator(".official-player").get_attribute("data-phase")  # noqa: E731

        def wait_phase(want, timeout_s):
            t1 = time.time()
            while time.time() - t1 < timeout_s:
                if ph() in want:
                    return True
                pg.wait_for_timeout(200)
            return False
        pg.wait_for_selector(".sc-list .sc-item", timeout=30000)
        item = pg.locator(".sc-list .sc-item", has_text=a.senaryo)
        if item.count() == 0:
            print(f"HATA: senaryo bulunamadı: {a.senaryo} (önce arayüzden JSON yükleyin)")
            ctx.close(); b.close()
            return 2
        item.first.click()
        pg.locator(".seg.col button", has_text=POL_LABEL[a.politika]).first.click()
        pg.click("text=▶ Simülasyonu Başlat")
        if not wait_phase({"playing"}, 600):
            print("HATA: sonuç oynatıcıya yüklenmedi:", ph())
            ctx.close(); b.close()
            return 3
        pg.click(".official-player >> text=❚❚ Duraklat")
        pg.locator(".official-player input[type=range]").fill("0")
        pg.click(f".official-player >> text={a.hiz}×")
        fb = pg.locator("button", has_text="Takip").first  # follow the own tanker on the 2D map
        if fb.count() and "primary" not in (fb.get_attribute("class") or ""):
            fb.click()
        for _ in range(2):  # closer map view around the tanker
            zi = pg.locator(".maplibregl-ctrl-zoom-in")
            if zi.count():
                zi.first.click(); pg.wait_for_timeout(250)
        pg.wait_for_timeout(600)
        t_start = time.time() - t_ctx
        pg.click(".official-player >> text=▶ Devam")
        wait_phase({"completed"}, a.max_s - 4)
        pg.wait_for_timeout(2500)
        t_end = time.time() - t_ctx
        vid = pg.video.path() if pg.video else None
        ctx.close(); b.close()
    if not vid or not Path(vid).exists():
        print("HATA: tarayıcı videosu oluşmadı")
        return 4
    dur = min(t_end - t_start + 0.5, a.max_s, MAX_S)
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, t_start - 0.5):.2f}", "-i", str(vid),
           "-t", f"{dur:.2f}", "-r", str(FPS), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        print("HATA: ffmpeg:", r.stderr[-800:])
        return 5
    info = probe(ffmpeg, out) | {"senaryo": a.senaryo, "politika": a.politika, "hiz_carpani": a.hiz,
                                  "dis_istek": len(external), "dosya": out.name, "boyut_mb": round(out.stat().st_size / 1e6, 2)}
    ok = (info["duration_s"] or 999) <= MAX_S and (info["fps"] or 0) >= 24 and info["codec"] == "h264"
    info["gecerli"] = ok
    out.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False))
    print("TAMAM" if ok else "UYARI: video koşulları sağlanmadı (≤ 180 s, ≥ 24 FPS, H.264)")
    return 0 if ok else 6


if __name__ == "__main__":
    sys.exit(main())
