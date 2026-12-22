"""Многопоточный сканер размеров. Только чтение, ничего не удаляет."""
import ctypes
import gc
import heapq
import os
import shutil
import string
import threading
from concurrent.futures import ThreadPoolExecutor

from .safety import WINDIR, safety

VIDEO = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv"}
ARCHIVE = {".zip", ".rar", ".7z", ".tar", ".gz", ".iso"}
CLOUD_ONLY = 0x400000  # файл только в облаке, места на диске не занимает
TOP_FILES = 30


def list_drives() -> list[dict]:
    if os.name == "nt":
        roots = os.listdrives()
    else:
        roots = ["/"]
    drives = []
    for root in roots:
        label = ""
        if os.name == "nt":
            k32 = ctypes.windll.kernel32
            if k32.GetDriveTypeW(root) not in (2, 3):  # съёмные и локальные
                continue
            buf = ctypes.create_unicode_buffer(261)
            if k32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0):
                label = buf.value
        try:
            u = shutil.disk_usage(root)
        except OSError:
            continue
        drives.append({"path": root, "label": label, "total": u.total,
                       "used": u.total - u.free, "free": u.free})
    return drives


class Node:
    __slots__ = ("path", "name", "size", "count", "children")

    def __init__(self, path: str, name: str):
        self.path, self.name = path, name
        self.size = self.count = 0
        self.children: list["Node"] = []


class Stats:
    """Счётчики одного потока: общий замок берётся раз в пачку папок."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.dirs = self.files = self.bytes = self.denied = 0
        self.found = []


class Scanner:
    def __init__(self, root: str, skip_winsxs: bool = True):
        self._skip = WINDIR + "\\winsxs" if skip_winsxs else None
        self._shared: list[Node] = []
        self._active = self._idle = 0
        self._cond = threading.Condition()
        self.root = Node(root, root)
        self.files = self.bytes = self.denied = 0
        self.index: dict[str, Node] = {}
        self.top = {"video": [], "archive": []}
        self.totals = {"video": 0, "archive": 0}
        self.cancel = threading.Event()
        self._lock = threading.Lock()

    def _read(self, node: Node, st_: Stats) -> None:
        """Читает одну папку: файлы суммирует, подпапки добавляет в children."""
        size = count = denied = 0
        found = st_.found
        try:
            with os.scandir(node.path) as entries:
                for e in entries:
                    try:
                        # ссылки и junction пропускаем: иначе двойной счёт и циклы
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            node.children.append(Node(e.path, e.name))
                            continue
                        st = e.stat(follow_symlinks=False)
                        if getattr(st, "st_file_attributes", 0) & CLOUD_ONLY:
                            continue
                        size += st.st_size
                        count += 1
                        ext = os.path.splitext(e.name)[1].lower()
                        kind = "video" if ext in VIDEO else "archive" if ext in ARCHIVE else None
                        if kind:
                            found.append((kind, st.st_size, e.path))
                    except OSError:
                        denied += 1
        except OSError:  # включая PermissionError
            denied += 1
        node.size, node.count = size, count
        st_.dirs += 1
        st_.files += count
        st_.bytes += size
        st_.denied += denied

    def _flush(self, st_: Stats) -> None:
        with self._lock:
            self.files += st_.files
            self.bytes += st_.bytes
            self.denied += st_.denied
            for kind, s, path in st_.found:
                self.totals[kind] += s
                heapq.heappush(self.top[kind], (s, path))
                if len(self.top[kind]) > TOP_FILES:
                    heapq.heappop(self.top[kind])
        st_.reset()

    def _worker(self) -> None:
        """Берёт папки из общего стека и делится своими, когда другие простаивают."""
        st_, cond = Stats(), self._cond
        while True:
            with cond:
                while not self._shared and self._active:
                    self._idle += 1
                    cond.wait()
                    self._idle -= 1
                if not self._shared:
                    cond.notify_all()
                    return
                local = [self._shared.pop()]
                self._active += 1
            try:
                while local and not self.cancel.is_set():
                    node = local.pop()
                    self._read(node, st_)
                    local.extend(c for c in node.children
                                 if c.path.lower() != self._skip)
                    if st_.dirs >= 100:  # чтобы прогресс в окне оставался живым
                        self._flush(st_)
                    if self._idle and not self._shared and len(local) > 1:
                        half = len(local) // 2
                        with cond:
                            self._shared.extend(local[:half])
                            cond.notify_all()
                        del local[:half]
            finally:
                self._flush(st_)
                with cond:
                    self._active -= 1
                    cond.notify_all()

    def run(self, workers: int = 16) -> None:
        self._shared = [self.root]
        gc.disable()  # без этого сборщик мусора периодически подвешивает обход
        try:
            with ThreadPoolExecutor(workers) as pool:
                for f in [pool.submit(self._worker) for _ in range(workers)]:
                    f.result()
        finally:
            gc.enable()
        self._finish()

    def _finish(self) -> None:
        # Суммируем снизу вверх
        order = [self.root]
        for n in order:
            order.extend(n.children)
        for n in reversed(order):
            for c in n.children:
                n.size += c.size
                n.count += c.count
            n.children.sort(key=lambda c: c.size, reverse=True)
            self.index[n.path] = n

    def folder(self, path: str, limit: int = 40) -> dict | None:
        n = self.index.get(path)
        if not n:
            return None
        return {"path": n.path, "size": n.size,
                "children": [self.info(c) for c in n.children[:limit]]}

    def info(self, n: Node) -> dict:
        name = n.name
        if n.path.lower() == self._skip:
            name += " (не сканировалась)"
        return {"path": n.path, "name": name, "size": n.size,
                "count": n.count, "safety": safety(n.path)}

    def candidates(self) -> list[dict]:
        found = [self.info(n) for n in self.index.values()
                 if n.size > 10 * 1024**2 and safety(n.path) == "safe"]
        return sorted(found, key=lambda x: x["size"], reverse=True)[:50]
