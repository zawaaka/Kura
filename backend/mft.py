"""Быстрый скан NTFS: читает таблицу $MFT напрямую. Только чтение, нужен админ."""
import gc
import heapq
import os
from struct import unpack_from as un

from .scanner import ARCHIVE, TOP_FILES, VIDEO, Node, Scanner


def _fix(rec: bytearray) -> bool:
    """NTFS подменяет хвост каждых 512 байт записи: возвращаем на место."""
    off, n = un("<HH", rec, 4)
    for i in range(1, n):
        end = i * 512
        if rec[end - 2:end] != rec[off:off + 2]:
            return False
        rec[end - 2:end] = rec[off + 2 * i:off + 2 * i + 2]
    return True


def _attrs(rec):
    off = un("<H", rec, 20)[0]
    while off + 24 <= len(rec):
        kind, length = un("<II", rec, off)
        if kind == 0xFFFFFFFF or not length:
            return
        yield kind, off
        off += length


def _runs(rec, off):
    """Где на диске лежат куски файла: пары (кластер, длина)."""
    p, lcn = off + un("<H", rec, off + 32)[0], 0
    while rec[p]:
        a, b = rec[p] & 15, rec[p] >> 4
        length = int.from_bytes(rec[p + 1:p + 1 + a], "little")
        lcn += int.from_bytes(rec[p + 1 + a:p + 1 + a + b], "little", signed=True)
        yield lcn, length
        p += 1 + a + b


class MftScanner(Scanner):
    def __init__(self, root: str, device: str | None = None):
        super().__init__(root)
        self._skip = None  # здесь WinSxS читается бесплатно
        self._device = device or "\\\\.\\" + root[:2]

    def run(self, workers: int = 1) -> None:
        gc.disable()
        try:
            with open(self._device, "rb", buffering=0) as disk:
                self._parse(disk)
        finally:
            gc.enable()

    def _parse(self, disk) -> None:
        boot = disk.read(4096)
        if boot[3:7] != b"NTFS":
            raise ValueError("не NTFS")
        cluster = un("<H", boot, 11)[0] * boot[13]
        raw = un("<b", boot, 64)[0]
        rsize = 1 << -raw if raw < 0 else raw * cluster
        disk.seek(un("<Q", boot, 48)[0] * cluster)
        first = bytearray(disk.read(max(rsize, 4096))[:rsize])
        _fix(first)
        data = next(o for k, o in _attrs(first) if k == 0x80)
        total = un("<Q", first, data + 48)[0]
        runs = list(_runs(first, data))
        if sum(n for _, n in runs) * cluster < total:
            raise ValueError("слишком фрагментированный MFT")

        names, sizes, dirs = {}, {}, set()
        number, left = 0, total
        for lcn, length in runs:
            disk.seek(lcn * cluster)
            todo = min(length * cluster, left)
            while todo > 0 and not self.cancel.is_set():
                chunk = disk.read(min(todo, 1024 * cluster))
                if not chunk:
                    raise OSError("MFT прочитан не полностью")
                todo -= len(chunk)
                left -= len(chunk)
                for at in range(0, len(chunk) - rsize + 1, rsize):
                    idx, number = number, number + 1
                    if chunk[at:at + 4] != b"FILE":
                        continue
                    rec = bytearray(chunk[at:at + rsize])
                    flags = un("<H", rec, 22)[0]
                    if not flags & 1 or not _fix(rec):  # удалённые пропускаем
                        continue
                    base = un("<Q", rec, 32)[0] & 0xFFFFFFFFFFFF or idx
                    if flags & 2:
                        dirs.add(base)
                    for kind, o in _attrs(rec):
                        if kind == 0x30:
                            c = o + un("<H", rec, o + 20)[0]
                            if rec[c + 65] != 2 and base not in names:  # 2 = короткое DOS-имя
                                name = rec[c + 66:c + 66 + rec[c + 64] * 2].decode("utf-16le", "replace")
                                names[base] = (un("<Q", rec, c)[0] & 0xFFFFFFFFFFFF, name)
                        elif kind == 0x80 and not rec[o + 9]:  # основной поток
                            if not rec[o + 8]:
                                self._size(sizes, base, un("<I", rec, o + 16)[0])
                            elif not un("<Q", rec, o + 16)[0]:
                                packed = un("<H", rec, o + 12)[0] & 0x8001  # сжатый/разреженный
                                self._size(sizes, base, un("<Q", rec, o + (64 if packed else 48))[0])
                self.files = max(len(names) - len(dirs), 0)  # только файлы, без папок
        self._build(names, sizes, dirs)

    def _size(self, sizes, base, value) -> None:
        self.bytes += value - sizes.get(base, 0)  # прогресс растёт по ходу чтения
        sizes[base] = value

    def _build(self, names, sizes, dirs) -> None:
        kids = {}
        for idx, (parent, _) in names.items():
            if idx != parent:
                kids.setdefault(parent, []).append(idx)
        files = total = 0  # счётчики в окне не обнуляем
        queue = [(5, self.root)]  # запись 5 = корень тома
        for number, node in queue:
            for i in kids.get(number, ()):
                name = names[i][1]
                if i in dirs:
                    child = Node(os.path.join(node.path, name), name)
                    node.children.append(child)
                    queue.append((i, child))
                    continue
                s = sizes.get(i, 0)
                node.size += s
                node.count += 1
                ext = os.path.splitext(name)[1].lower()
                kind = "video" if ext in VIDEO else "archive" if ext in ARCHIVE else None
                if kind:
                    self.totals[kind] += s
                    heapq.heappush(self.top[kind], (s, os.path.join(node.path, name)))
                    if len(self.top[kind]) > TOP_FILES:
                        heapq.heappop(self.top[kind])
            files += node.count
            total += node.size
        self.files, self.bytes = files, total
        self._finish()
