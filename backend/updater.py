"""Автообновление через GitHub Releases + ссылка доната.

Как выпустить обновление:
  1. Поднять VERSION ниже (например 1.0.1), запустить build.bat.
  2. На GitHub: Releases -> Draft a new release, тег v1.0.1, прикрепить dist\\Kura.exe
     (имя файла должно остаться Kura.exe), нажать Publish.
  3. У всех при следующем запуске появится кнопка «Обновить».
"""
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.0.0"
REPO = "zawaaka/Kura"          # "твойник/названиерепозитория" на GitHub; пусто = автообновление выключено
DONATE_URL = "https://pay.cloudtips.ru/p/d640dfcb"    # ссылка на донат (СБП/Т-Банк, Boosty, DonationAlerts...); пусто = кнопки нет
ASSET = "Kura.exe"
UA = {"User-Agent": "Kura-updater"}


def _ver(s):
    m = re.search(r"\d+(?:\.\d+)*", s or "")
    v = [int(x) for x in m.group().split(".")] if m else []
    while v and v[-1] == 0:
        v.pop()
    return tuple(v)


def frozen():
    return bool(getattr(sys, "frozen", False)) and os.name == "nt"


def cleanup():
    """Убирает хвост прошлого обновления."""
    if frozen():
        try:
            Path(sys.executable).with_name("Kura.old").unlink(missing_ok=True)
        except OSError:
            pass


def check():
    if not REPO:
        return {"ok": False, "off": True}
    try:
        # /releases/latest редиректит на /releases/tag/<тег>: без API и лимитов запросов
        with urllib.request.urlopen(urllib.request.Request(f"https://github.com/{REPO}/releases/latest", headers=UA), timeout=8) as r:
            tag = r.geturl().rstrip("/").rsplit("/", 1)[-1]
    except Exception:
        return {"ok": False, "msg": "Не получилось связаться с GitHub"}
    if not _ver(tag):
        return {"ok": True, "new": False, "version": VERSION}
    base = f"https://github.com/{REPO}/releases"
    return {"ok": True, "new": _ver(tag) > _ver(VERSION), "version": tag.lstrip("vV"), "auto": frozen(),
            "url": f"{base}/download/{tag}/{ASSET}", "page": f"{base}/tag/{tag}"}


def install(url):
    if not frozen():
        return {"ok": False, "msg": "Автообновление работает только в собранном Kura.exe"}
    if not REPO or not url.startswith(f"https://github.com/{REPO}/releases/download/"):
        return {"ok": False, "msg": "Недопустимая ссылка обновления"}
    exe = Path(sys.executable)
    new, old = exe.with_name("Kura.new"), exe.with_name("Kura.old")
    try:
        got = 0
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r, open(new, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
        with open(new, "rb") as f:
            head = f.read(2)
        if got < 5_000_000 or (total and got != total) or head != b"MZ":
            raise ValueError("файл повреждён или скачался не полностью")
    except Exception as e:
        new.unlink(missing_ok=True)
        return {"ok": False, "msg": f"Не вышло скачать: {e}"}
    pid, bat = os.getpid(), Path(tempfile.gettempdir()) / "kura_update.bat"
    bat.write_text(
        "@echo off\r\nchcp 65001 >nul\r\n:w\r\n"
        f'tasklist /fi "PID eq {pid}" 2>nul | find "{pid}" >nul\r\n'
        "if not errorlevel 1 (ping 127.0.0.1 -n 2 >nul & goto w)\r\n"
        "ping 127.0.0.1 -n 3 >nul\r\n"
        f'del /f /q "{old}" >nul 2>&1\r\nmove /y "{exe}" "{old}" >nul 2>&1\r\n'
        f'move /y "{new}" "{exe}" >nul 2>&1\r\n'
        f'if errorlevel 1 move /y "{old}" "{exe}" >nul 2>&1\r\n'
        f'start "" "{exe}"\r\nping 127.0.0.1 -n 6 >nul\r\ndel /f /q "{old}" >nul 2>&1\r\ndel /f /q "%~f0"\r\n',
        encoding="utf-8")
    # без этих переменных новый exe PyInstaller решит, что он «дочерний» и упадёт
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI") and k != "_MEIPASS2"}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(["cmd", "/c", str(bat)], env=env, creationflags=0x08000000 | 0x00000200, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}
