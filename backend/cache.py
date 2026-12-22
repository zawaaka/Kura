"""Последнее сканирование на диске: открывается без повторного обхода."""
import gc
import gzip
import json
import os
import time
from pathlib import Path

from .scanner import Node, Scanner

DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "StorageKomban"


def _file(root: str) -> Path:
    return DIR / ("scan_" + "".join(c for c in root if c.isalnum()) + ".json.gz")


def save(s: Scanner) -> None:
    order, rows = [s.root], [[-1, s.root.path, s.root.size, s.root.count]]
    for i, node in enumerate(order):  # список растёт по ходу: обход в ширину
        for c in node.children:
            order.append(c)
            rows.append([i, c.name, c.size, c.count])
    DIR.mkdir(parents=True, exist_ok=True)
    data = {"time": time.time(), "denied": s.denied, "totals": s.totals,
            "top": s.top, "rows": rows}
    with gzip.open(_file(s.root.path), "wt", encoding="utf-8", compresslevel=1) as f:
        json.dump(data, f)


def load(root: str) -> tuple[Scanner, float] | None:
    gc.disable()  # сотни тысяч объектов: сборщик мусора только тормозит
    try:
        with gzip.open(_file(root), "rt", encoding="utf-8") as f:
            data = json.load(f)
        s, nodes = Scanner(root), []
        for parent, name, size, count in data["rows"]:
            if parent < 0:
                node = s.root
            else:
                node = Node(os.path.join(nodes[parent].path, name), name)
                nodes[parent].children.append(node)
            node.size, node.count = size, count
            nodes.append(node)
            s.index[node.path] = node
        s.denied, s.totals, s.top = data["denied"], data["totals"], data["top"]
        return s, data["time"]
    except (OSError, ValueError, KeyError, IndexError):
        return None  # нет файла или он повреждён: просто сканируем заново
    finally:
        gc.enable()
