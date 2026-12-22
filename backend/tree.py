"""Обновление дерева размеров после удаления, без рескана."""
import heapq
import os

from .cleaner import _inside


def prune(s, removed: list[dict]) -> None:
    """Убирает удалённое из дерева, итогов и списков крупных файлов сканера."""
    for item in removed:
        path = item["path"]
        partial = item.get("partial", False)
        node = None if partial else s.index.get(path)
        size, count = (node.size, node.count) if node else (item["size"], item["count"])
        parent = os.path.dirname(path)
        up = s.index.get(parent)
        if not _inside(path, s.root.path):
            continue  # другой диск: этого нет в скане
        if node:
            stack = [node]
            while stack:
                n = stack.pop()
                stack.extend(n.children)
                s.index.pop(n.path, None)
            if up:
                up.children = [c for c in up.children if c is not node]
        if partial:
            path, parent = "", path
        while parent != path:
            n = s.index.get(parent)
            if n:
                n.size = max(0, n.size - size)
                n.count = max(0, n.count - count)
                n.children.sort(key=lambda c: c.size, reverse=True)
            path, parent = parent, os.path.dirname(parent)
        s.bytes = max(0, s.bytes - size)
        s.files = max(0, s.files - count)
        for kind in s.totals:
            s.totals[kind] = max(0, s.totals[kind] - item[kind])
            s.top[kind] = [f for f in s.top[kind] if not _inside(f[1], item["path"])
                           or (partial and os.path.lexists(f[1]))]
            heapq.heapify(s.top[kind])
