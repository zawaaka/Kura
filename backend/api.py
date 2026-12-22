"""Мост JS -> Python: публичные методы доступны как pywebview.api.*"""
import ctypes
import os
import subprocess
import threading
import webbrowser
from pathlib import Path

import webview

from . import ai_helper, cache, cleaner, config, tree, updater
from .duplicates import DuplicateFinder
from .mft import MftScanner
from .scanner import Scanner, list_drives


class Api:
    # Атрибуты с "_" pywebview не пробрасывает в JS
    def __init__(self):
        self._scanner: Scanner | None = None
        self._thread: threading.Thread | None = None
        self._error = ""
        self._trash_lock = threading.Lock()
        self._dup_finder: DuplicateFinder | None = None
        self._dup_thread: threading.Thread | None = None
        self._dup_error = ""

    def drives(self):
        return list_drives()

    def scan(self, root):
        if root not in {d["path"] for d in list_drives()}:
            return False
        if self._thread and self._thread.is_alive():
            return False
        self._scanner, self._error = Scanner(root), ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def _run(self):
        try:
            self._scan_fast_or_walk()
            if not self._scanner.cancel.is_set():
                cache.save(self._scanner)
        except Exception as e:  # показываем в интерфейсе: консоли в .exe нет
            self._error = str(e)

    def cached(self, root):
        """Поднимает прошлое сканирование диска, если оно сохранено."""
        if self._thread and self._thread.is_alive():
            return None
        found = cache.load(root)
        if not found:
            return None
        self._scanner, saved = found
        return {"time": saved}

    def _scan_fast_or_walk(self):
        root = self._scanner.root.path
        if os.name == "nt" and ctypes.windll.shell32.IsUserAnAdmin():
            self._scanner = MftScanner(root)
            try:
                return self._scanner.run()
            except Exception:  # не NTFS и т.п.: обычный обход
                self._scanner = Scanner(root)
        self._scanner.run()

    def tree(self, path):
        """Вложенное дерево для карты: мелкие папки отсекаются."""
        s = self._scanner
        top = s.index.get(path) if s else None
        if not top:
            return None

        def build(n, depth):
            d = s.info(n)
            if depth < 3:
                d["children"] = [build(c, depth + 1) for c in n.children[:60]
                                 if c.size > top.size * 0.003]
            return d
        return build(top, 0)

    def cancel(self):
        if self._scanner:
            self._scanner.cancel.set()

    def status(self):
        s = self._scanner
        if not s:
            return None
        return {"running": self._thread.is_alive(), "files": s.files,
                "bytes": s.bytes, "denied": s.denied, "root": s.root.path,
                "cancelled": s.cancel.is_set(), "fast": isinstance(s, MftScanner), "error": self._error}

    def results(self):
        s = self._scanner
        if not s or (self._thread and self._thread.is_alive()):
            return None
        downloads = str(Path.home() / "Downloads")
        return {
            "tree": s.folder(s.root.path),
            "candidates": s.candidates(),
            "totals": s.totals,
            "top": {k: [{"path": p, "name": os.path.basename(p), "size": size}
                        for size, p in sorted(v, reverse=True)]
                    for k, v in s.top.items()},
            "downloads": s.folder(downloads),
        }

    def folder(self, path):
        return self._scanner.folder(path) if self._scanner else None

    def dup_start(self, root, min_mb=10):
        if root not in {d["path"] for d in list_drives()} or self._dup_running():
            return False
        self._dup_finder = DuplicateFinder(root, int(min_mb) * 1024 * 1024)
        self._dup_error = ""
        self._dup_thread = threading.Thread(target=self._dup_run, daemon=True)
        self._dup_thread.start()
        return True

    def _dup_run(self):
        try:
            self._dup_finder.run()
        except Exception as e:
            self._dup_error = str(e)

    def _dup_running(self):
        return bool(self._dup_thread and self._dup_thread.is_alive())

    def dup_cancel(self):
        if self._dup_finder:
            self._dup_finder.cancel.set()

    def dup_status(self):
        f = self._dup_finder
        if not f:
            return None
        return {"running": self._dup_running(), "text": f.status_text,
                "progress": f.progress, "root": f.root,
                "cancelled": f.cancel.is_set(), "error": self._dup_error}

    def dup_results(self):
        if not self._dup_finder or self._dup_running():
            return None
        return self._dup_finder.results()

    def get_config(self):
        return config.load()

    def save_config(self, data):
        try:
            return {"ok": True, "config": config.save(data)}
        except Exception as e:
            return {"ok": False, "error": f"Не удалось сохранить настройки: {e}"}

    def ask_ai(self, path):
        try:
            return ai_helper.analyze_folder(path)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def trash(self, paths):
        """Всегда возвращает {deleted, freed, errors}, даже при сбое."""
        return self._remove(lambda: cleaner.trash([paths] if isinstance(paths, str) else list(paths)))

    def clean_contents(self, path):
        """Очищает папку, оставляя её на месте. Ответ как у trash."""
        return self._remove(lambda: cleaner.clean_contents(path))

    def _remove(self, action):
        result = {"deleted": [], "freed": 0, "errors": []}

        def fail(text):
            result["errors"].append({"path": "", "error": text})

        if self._thread and self._thread.is_alive():
            fail("Дождитесь конца сканирования")
            return result
        if self._dup_running():
            fail("Дождитесь конца поиска дубликатов или отмените его")
            return result
        if not self._trash_lock.acquire(blocking=False):
            fail("Предыдущее удаление ещё выполняется")
            return result
        try:
            result = action()
            removed = result.pop("removed")
            if self._scanner and removed:
                tree.prune(self._scanner, removed)
                cache.save(self._scanner)
        except Exception as e:  # файлы могли уже уехать: отдаём то, что есть
            fail(f"Ошибка при удалении или обновлении списка: {e}")
        finally:
            self._trash_lock.release()
        return result

    def check_update(self):
        return updater.check()

    def install_update(self, url):
        # блокировка не даёт закрыть окно посреди удаления
        if not self._trash_lock.acquire(blocking=False):
            return {"ok": False, "msg": "Дождитесь конца удаления"}
        ok = False
        try:
            result = updater.install(url)
            ok = result["ok"]
        except Exception as e:
            result = {"ok": False, "msg": f"Не вышло обновиться: {e}"}
        finally:
            if not ok:  # при успехе блокировка остаётся до выхода
                self._trash_lock.release()
        if ok:  # пауза, чтобы ответ успел дойти до JS
            threading.Timer(0.5, self._close).start()
        return result

    def _close(self):
        for window in list(webview.windows):
            window.destroy()

    def open_release(self, page):
        """Страница релиза в браузере (при запуске из исходников)."""
        if not page.startswith(f"https://github.com/{updater.REPO}/releases/"):
            return False
        return webbrowser.open(page)

    def reveal(self, path):
        """Открывает папку или выделяет файл в проводнике. Файлы не запускает."""
        if os.name != "nt" or not os.path.exists(path):
            return False
        if os.path.isdir(path):
            os.startfile(path)
        else:
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        return True
