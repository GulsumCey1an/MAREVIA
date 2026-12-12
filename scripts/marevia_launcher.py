"""MAREVIA tek tık başlatıcı (Windows, yönetici gerekmez, çevrimdışı).

    python scripts/marevia_launcher.py baslat [--tarayici-yok]
    python scripts/marevia_launcher.py durdur
    python scripts/marevia_launcher.py yeniden
    python scripts/marevia_launcher.py durum
    python scripts/marevia_launcher.py kisayol
    python scripts/marevia_launcher.py derle          (yalnızca arayüzü parmak iziyle derle)

Kurallar
- Yalnızca DOĞRULANMIŞ MAREVIA süreçleri yönetilir: komut satırında `marevia.api.app` bulunan, çalışma klasörü bu
  projenin backend/ klasörü olan ve /api/health yanıtında app=MAREVIA + aynı proje kökünü bildiren uvicorn süreci.
  Başka hiçbir uygulama kapatılmaz.
- 8000 portu doluysa: bu projenin sağlıklı ve güncel sunucusu ise yeniden kullanılır; bu projenin eski/bozuk sunucusu
  ise durdurulur; başka bir uygulamaysa 8001–8099 arasında boş bir port seçilir.
- Arayüz kaynakları değiştiyse (parmak izi) önce `npm run build` yapılır; sunucu ve arayüz derleme parmak izi aynı
  olmadan tarayıcı açılmaz.
- Günlükler: data/logs/baslatici.log ve data/logs/sunucu_<port>.log
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONT = ROOT / "frontend"
DIST = FRONT / "dist"
RUN = ROOT / "data" / "run"
LOGS = ROOT / "data" / "logs"
STATE = RUN / "sunucu.json"
LOCK = RUN / "baslatici.lock"
PORTS = [8000] + list(range(8001, 8100))
HEALTH_TIMEOUT_S = 90

try:
    import psutil
except ImportError:  # psutil requirements'ta var; yine de anlaşılır hata ver
    psutil = None


def log(msg: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(msg, flush=True)
    with open(LOGS / "baslatici.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def hata(msg: str, kod: int = 1) -> int:
    log(f"HATA: {msg}")
    return kod


# ---------------- frontend build fingerprint ----------------
FP_FILES = ["index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json"]


def source_fp() -> str:
    h = hashlib.sha256()
    files = sorted(p for p in (FRONT / "src").rglob("*") if p.is_file()) + [FRONT / f for f in FP_FILES if (FRONT / f).exists()]
    for p in files:
        h.update(str(p.relative_to(FRONT)).replace("\\", "/").encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def dist_fp() -> str | None:
    try:
        return json.loads((DIST / "build.json").read_text(encoding="utf-8"))["fp"]
    except (OSError, ValueError, KeyError):
        return None


def ensure_build() -> str | None:
    fp = source_fp()
    if dist_fp() == fp and (DIST / "index.html").exists():
        log(f"Arayüz derlemesi güncel ({fp}).")
        return fp
    log(f"Arayüz kaynakları değişmiş: yeniden derleniyor ({fp})…")
    npm = "npm.cmd" if os.name == "nt" else "npm"
    if not (FRONT / "node_modules").exists():
        return hata("frontend/node_modules yok. Önce scripts\\setup.ps1 çalıştırın (bir kez, internet gerekir).") and None
    env = {**os.environ, "MAREVIA_BUILD_FP": fp}
    with open(LOGS / "arayuz_derleme.log", "w", encoding="utf-8") as lf:
        r = subprocess.run([npm, "run", "build"], cwd=FRONT, env=env, stdout=lf, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        hata("Arayüz derlenemedi. Ayrıntı: data/logs/arayuz_derleme.log")
        return None
    (DIST / "build.json").write_text(json.dumps({"fp": fp, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}),
                                     encoding="utf-8")
    log("Arayüz derlendi.")
    return fp


# ---------------- process verification ----------------
def health(port: int, timeout: float = 2.0) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def is_ours(proc) -> bool:
    """Command line runs marevia.api.app and the working directory is this project's backend/."""
    try:
        cmd = " ".join(proc.cmdline())
        cwd = Path(proc.cwd()).resolve()
    except (psutil.Error, OSError):
        return False
    return "marevia.api.app" in cmd and cwd == BACKEND.resolve()


def listener_pid(port: int) -> int | None:
    try:
        for c in psutil.net_connections(kind="tcp"):
            if c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN:
                return c.pid
    except (psutil.Error, OSError):
        pass
    return None


def our_servers() -> list:
    out = []
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower().startswith("python") and is_ours(p):
            out.append(p)
    return out


def stop_tree(proc) -> None:
    try:
        kids = proc.children(recursive=True)
    except psutil.Error:
        kids = []
    for k in kids + [proc]:
        try:
            k.terminate()
        except psutil.Error:
            pass
    gone, alive = psutil.wait_procs(kids + [proc], timeout=8)
    for k in alive:
        try:
            k.kill()
        except psutil.Error:
            pass


def healthy_current(port: int, fp: str) -> bool:
    h = health(port)
    return bool(h and h.get("app") == "MAREVIA" and Path(h.get("root", "")).resolve() == ROOT.resolve() and h.get("frontend_build") == fp)


# ---------------- commands ----------------
def durdur() -> int:
    if psutil is None:
        return hata("psutil yüklü değil (pip install -r backend/requirements.txt).")
    procs = our_servers()
    if not procs:
        log("Çalışan MAREVIA sunucusu yok.")
    for p in procs:
        log(f"MAREVIA sunucusu durduruluyor (PID {p.pid}).")
        stop_tree(p)
    STATE.unlink(missing_ok=True)
    return 0


def baslat(open_browser: bool = True) -> int:
    if psutil is None:
        return hata("psutil yüklü değil (pip install -r backend/requirements.txt).")
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
        log(f"Uyarı: .venv bulunamadı, {py} kullanılıyor.")
    fp = ensure_build()
    if fp is None:
        return 1
    # reuse a healthy, current instance of THIS project
    for p in our_servers():
        for c in p.net_connections(kind="tcp"):
            if c.status == psutil.CONN_LISTEN and healthy_current(c.laddr.port, fp):
                return _ac(c.laddr.port, open_browser, f"Çalışan güncel MAREVIA sunucusu kullanılıyor (PID {p.pid}).")
    # stale instances of THIS project (old build / unhealthy): stop them
    for p in our_servers():
        log(f"Eski MAREVIA sunucusu durduruluyor (PID {p.pid}).")
        stop_tree(p)
    port = None
    for cand in PORTS:
        if port_free(cand):
            port = cand
            break
        pid = listener_pid(cand)
        owner = None
        try:
            owner = psutil.Process(pid).name() if pid else None
        except psutil.Error:
            pass
        log(f"Port {cand} başka bir uygulama tarafından kullanılıyor ({owner or 'bilinmiyor'}, PID {pid}); dokunulmadı.")
    if port is None:
        return hata("8000–8099 arasında boş port yok.")
    LOGS.mkdir(parents=True, exist_ok=True)
    out = open(LOGS / f"sunucu_{port}.log", "a", encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.Popen([str(py), "-m", "uvicorn", "marevia.api.app:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=BACKEND, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags, env=env)
    RUN.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"pid": proc.pid, "port": port, "fp": fp, "started": time.time()}), encoding="utf-8")
    log(f"MAREVIA sunucusu başlatılıyor (PID {proc.pid}, port {port})…")
    t0 = time.time()
    while time.time() - t0 < HEALTH_TIMEOUT_S:
        if proc.poll() is not None:
            return hata(f"Sunucu başlarken kapandı (çıkış kodu {proc.returncode}). Ayrıntı: data/logs/sunucu_{port}.log")
        if healthy_current(port, fp):
            return _ac(port, open_browser, f"MAREVIA hazır ({time.time() - t0:.1f} s).")
        time.sleep(0.5)
    return hata(f"Sunucu {HEALTH_TIMEOUT_S} s içinde sağlık denetimini geçmedi. Ayrıntı: data/logs/sunucu_{port}.log")


def _ac(port: int, open_browser: bool, msg: str) -> int:
    url = f"http://127.0.0.1:{port}/?b={dist_fp()}"
    log(f"{msg} Adres: http://127.0.0.1:{port}")
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "adres.txt").write_text(f"http://127.0.0.1:{port}\n", encoding="utf-8")
    if open_browser:
        webbrowser.open(url)
    return 0


def durum() -> int:
    if psutil is None:
        return hata("psutil yüklü değil.")
    procs = our_servers()
    if not procs:
        log("MAREVIA sunucusu çalışmıyor.")
        return 1
    for p in procs:
        ports = [c.laddr.port for c in p.net_connections(kind="tcp") if c.status == psutil.CONN_LISTEN]
        for port in ports:
            h = health(port)
            log(f"PID {p.pid} · port {port} · sağlık {'OK' if h else 'YANIT YOK'} · arayüz {h.get('frontend_build') if h else '-'} "
                f"· kaynak {source_fp()}")
    return 0


def kisayol() -> int:
    desk = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    lnk = desk / "MAREVIA.lnk"
    target = ROOT / "MAREVIA_BASLAT.bat"
    ico = ROOT / "frontend" / "public" / "favicon.ico"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{target}';"
          f"$s.WorkingDirectory='{ROOT}';$s.Description='MAREVIA — Boğaz tanker kaptanı';"
          + (f"$s.IconLocation='{ico}';" if ico.exists() else "") + "$s.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, text=True)
    if r.returncode != 0:
        return hata(f"Masaüstü kısayolu oluşturulamadı: {r.stderr.strip()[:200]}")
    log(f"Masaüstü kısayolu oluşturuldu: {lnk}")
    return 0


class Kilit:
    """Aynı anda iki başlatıcı çalışmasın."""

    def __enter__(self):
        RUN.mkdir(parents=True, exist_ok=True)
        if LOCK.exists():
            try:
                pid = int(LOCK.read_text())
                if psutil and psutil.pid_exists(pid) and pid != os.getpid():
                    raise SystemExit(hata("Başka bir MAREVIA başlatıcısı zaten çalışıyor. Birkaç saniye bekleyip tekrar deneyin.", 3))
            except ValueError:
                pass
        LOCK.write_text(str(os.getpid()))
        return self

    def __exit__(self, *a):
        LOCK.unlink(missing_ok=True)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "baslat"
    nob = "--tarayici-yok" in a
    if cmd == "durum":
        return durum()
    if cmd == "kisayol":
        return kisayol()
    if cmd == "derle":
        return 0 if ensure_build() else 1
    with Kilit():
        if cmd == "durdur":
            return durdur()
        if cmd == "yeniden":
            durdur()
            return baslat(not nob)
        if cmd == "baslat":
            return baslat(not nob)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
