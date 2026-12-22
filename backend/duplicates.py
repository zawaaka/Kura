"""Поиск дубликатов: размер -> быстрый хэш -> полный SHA-256."""
import hashlib
import os
import stat
import threading
from concurrent.futures import ThreadPoolExecutor

SKIP = {"windows", "winsxs", "program files", "program files (x86)",
        "programdata", "$recycle.bin", "system volume information"}
# OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS: чтение скачало бы файл из облака
CLOUD = 0x1000 | 0x40000 | 0x400000
EDGE = 16 * 1024
CHUNK = 1024 * 1024
WORKERS = 12
PROGRAM = {".exe", ".dll", ".sys", ".pyd", ".pak", ".bin"}
SAFE = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".mp3", ".flac", ".wav",
        ".jpg", ".jpeg", ".png", ".zip", ".rar", ".7z", ".tar", ".gz", ".iso", ".img"}


def classify(path, root):
    """Возвращает (ключ сортировки, program, auto). Чем меньше ключ, тем ценнее копия."""
    parts = os.path.relpath(path, root).replace("\\", "/").lower().split("/")
    dirs, ext = parts[:-1], os.path.splitext(parts[-1])[1]
    temp = any(d in ("temp", "tmp") or "updater" in d for d in dirs)
    downloads = "downloads" in dirs
    cache = any("cache" in d for d in dirs)
    program = ext in PROGRAM
    if program:  # в рабочих папках и кэшах программы только вручную
        auto = temp or downloads
    else:
        auto = temp or downloads or cache or ext in SAFE or ext == ".tmp"
    rank = 3 if temp else 2 if downloads or cache else 1 if "appdata" in dirs else 0
    return (ext == ".tmp", rank), program, auto


class DuplicateFinder:
    def __init__(self, root, min_size=10 * CHUNK):
        self.root = root
        self.min_size = min_size
        self.status_text = ""
        self.progress = None  # 0..1, None пока объём неизвестен
        self.cancel = threading.Event()
        self.groups = []
        self._lock = threading.Lock()  # общие счётчики потоков
        self._done = 0

    def run(self):
        by_size = self._walk()
        files = [f for same in by_size.values() if len(same) > 1 for f in same]
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            by_quick = self._quick_stage(pool, files)
            self._full_stage(pool, [g for g in by_quick.values() if len(g) > 1])

    def _walk(self):
        by_size, stack, seen = {}, [self.root], 0
        while stack and not self.cancel.is_set():
            try:
                with os.scandir(stack.pop()) as entries:
                    for e in entries:
                        if self.cancel.is_set():
                            break
                        try:
                            if e.is_symlink() or e.is_junction():
                                continue
                            if e.is_dir(follow_symlinks=False):
                                if e.name.lower() not in SKIP:
                                    stack.append(e.path)
                                continue
                            st = e.stat(follow_symlinks=False)
                            if (not stat.S_ISREG(st.st_mode) or st.st_size < self.min_size
                                    or getattr(st, "st_file_attributes", 0) & CLOUD):
                                continue
                            by_size.setdefault(st.st_size, []).append(e.path)
                            seen += 1
                            self.status_text = f"Обход диска, крупных файлов: {seen}"
                        except OSError:
                            pass
            except OSError:
                pass
        return by_size

    def _quick_stage(self, pool, paths):
        self._done = 0
        total = len(paths)

        def quick(path):
            if self.cancel.is_set():
                return None
            try:
                st = os.stat(path)  # на Windows scandir не даёт st_ino
                with open(path, "rb") as f:
                    data = f.read(EDGE)
                    f.seek(max(0, st.st_size - EDGE))
                    data += f.read(EDGE)
                return path, st, hashlib.sha256(data).digest()
            except OSError:
                return None
            finally:
                with self._lock:
                    self._done += 1
                    self.status_text = f"Быстрое сравнение: {self._done} из {total}"
                    self.progress = self._done / total

        result, inodes = {}, set()
        # map сохраняет порядок paths: из жёстких ссылок всегда остаётся одна и та же
        for found in pool.map(quick, paths):
            if not found:
                continue
            path, st, digest = found
            key = (st.st_dev, st.st_ino)
            if st.st_ino and key in inodes:  # жёсткая ссылка: место не освободит
                continue
            inodes.add(key)
            item = (path, st.st_size, st.st_mtime)
            result.setdefault((st.st_size, digest), []).append(item)
        return result

    def _full_hash(self, path, total):
        """SHA-256 всего файла; None при ошибке или отмене."""
        if self.cancel.is_set():
            return None
        self.status_text = f"Полная проверка: {os.path.basename(path)}"
        digest = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                while not self.cancel.is_set():
                    chunk = f.read(CHUNK)
                    if not chunk:
                        return digest.hexdigest()
                    digest.update(chunk)
                    with self._lock:
                        self._done += len(chunk)
                        self.progress = min(self._done / total, 1)
        except OSError:
            pass
        return None  # недочитанный хэш не сравниваем

    def _full_stage(self, pool, candidates):
        total = sum(size for g in candidates for _, size, _ in g) or 1
        self._done, self.progress = 0, 0
        # сначала ставим в очередь всё: потоки не простаивают между группами
        jobs = [[(item, pool.submit(self._full_hash, item[0], total)) for item in g]
                for g in candidates]
        for group in jobs:
            same = {}
            for (path, size, mtime), job in group:
                digest = job.result()
                if digest:
                    same.setdefault((size, digest), []).append(
                        {"path": path, "name": os.path.basename(path), "mtime": mtime})
            for (size, digest), files in same.items():
                if len(files) > 1:
                    self.groups.append({"hash": digest, "size": size,
                                        "wasted": size * (len(files) - 1),
                                        "files": self._order(files)})
        self.groups.sort(key=lambda g: g["wasted"], reverse=True)

    def _order(self, files):
        """Первым идёт оригинал: не временный, из обычной папки, самый старый."""
        ranked = []
        for f in files:
            key, program, auto = classify(f["path"], self.root)
            ranked.append(((*key, f["mtime"]), {**f, "program": program, "auto": auto}))
        return [f for _, f in sorted(ranked, key=lambda pair: pair[0])]

    def results(self):
        """Группы без удалённых и изменённых после поиска файлов."""
        def unchanged(f, size):
            try:
                st = os.stat(f["path"])
                return st.st_size == size and st.st_mtime == f["mtime"]
            except OSError:
                return False

        out = []
        for g in list(self.groups):
            files = [f for f in g["files"] if unchanged(f, g["size"])]
            if len(files) > 1:
                out.append({**g, "files": files, "wasted": g["size"] * (len(files) - 1)})
        return sorted(out, key=lambda g: g["wasted"], reverse=True)
