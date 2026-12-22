"""Удаление в Корзину и обновление дерева размеров без рескана."""
import ctypes
import os
import threading
import time
from pathlib import Path

import send2trash

from .safety import WINDIR, safety
from .scanner import ARCHIVE, CLOUD_ONLY, VIDEO

BUDGET = 60  # секунд на весь вызов
BATCH = 50
_stuck: threading.Thread | None = None


def _key(path: str) -> str:
    return os.path.normcase(path).rstrip("\\/")


def _inside(path: str, parent: str) -> bool:
    return _key(path) == _key(parent) or _key(path).startswith(_key(parent) + os.sep)


def _blocked(path: str) -> str:
    """Причина запрета или пустая строка."""
    home = str(Path.home())
    appdata = os.path.join(home, "AppData")
    keep = [appdata] + [os.path.join(appdata, n) for n in ("Local", "LocalLow", "Roaming")]
    # realpath: чтобы junction или короткое имя не обошли проверку
    for p in (path, os.path.realpath(path)):
        if os.path.dirname(p) == p:
            return "Корень диска удалять нельзя"
        if safety(p) == "system" or _inside(WINDIR, p):
            return "Системная папка"
        if (_inside(home, p) or _key(os.path.dirname(p)) == _key(os.path.dirname(home))
                or _key(p) in map(_key, keep)):
            return "Папку профиля удалять нельзя"
    # на съёмных и сетевых дисках Корзины нет: удаление было бы окончательным
    if os.name == "nt":
        drive = os.path.splitdrive(path)[0] + "\\"
        if ctypes.windll.kernel32.GetDriveTypeW(drive) != 3:
            return "На этом диске нет Корзины"
    return ""


def _is_link(path: str) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def _measure(path: str) -> dict:
    """Размер и число файлов по тем же правилам, что у сканера."""
    m = {"size": 0, "count": 0, "video": 0, "archive": 0}
    stack = [path]
    while stack:
        p = stack.pop()
        try:
            if _is_link(p):
                continue
            if os.path.isdir(p):
                with os.scandir(p) as entries:
                    stack.extend(e.path for e in entries)
                continue
            st = os.stat(p, follow_symlinks=False)
        except OSError:
            continue
        if getattr(st, "st_file_attributes", 0) & CLOUD_ONLY:
            continue
        m["size"] += st.st_size
        m["count"] += 1
        ext = os.path.splitext(p)[1].lower()
        if ext in VIDEO:
            m["video"] += st.st_size
        elif ext in ARCHIVE:
            m["archive"] += st.st_size
    return m


def _children(path: str) -> list[str]:
    with os.scandir(path) as entries:
        return [e.path for e in entries if not _is_link(e.path)]


def _batches(paths: list[str]) -> list[list[str]]:
    return [paths[i:i + BATCH] for i in range(0, len(paths), BATCH)]


def _send(paths: list[str], timeout: float) -> str:
    """send2trash в отдельном потоке: зависший вызов Windows не держит интерфейс."""
    global _stuck
    error = []

    def work():
        if os.name == "nt":  # оболочке Windows нужен COM в каждом потоке
            ctypes.windll.ole32.CoInitialize(None)
        try:
            send2trash.send2trash([os.path.normpath(p) for p in paths])
        except Exception as e:
            error.append(str(e) or type(e).__name__)
        finally:
            if os.name == "nt":
                ctypes.windll.ole32.CoUninitialize()

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        _stuck = thread
        raise TimeoutError
    return error[0] if error else ""


def _delete(path: str, deadline: float, result: dict, contents: bool) -> None:
    # safe-папка или clean_contents: убираем содержимое, саму папку оставляем программам
    emptying = (contents or safety(path) == "safe") and os.path.isdir(path)
    queue = _batches(_children(path)) if emptying else [[path]]
    busy, example, reason, done = 0, "", "", False
    timed_out = False
    while queue and not timed_out:
        left = deadline - time.monotonic()
        if left <= 0:
            timed_out = True
            break
        batch = queue.pop(0)
        infos = [_measure(t) | {"path": t, "dir": os.path.isdir(t)}
                 for t in batch if os.path.lexists(t)]
        try:
            reason = _send([i["path"] for i in infos], max(left, 5)) or reason
        except TimeoutError:
            timed_out = True
        left_over = []
        for info in infos:
            if os.path.lexists(info["path"]):
                left_over.append(info)
                continue
            done = True
            result["removed"].append(info)
            result["freed"] += info["size"]
        if timed_out:
            break
        if len(batch) > 1:  # пачка прервалась: пробуем по одному
            queue[:0] = [[i["path"]] for i in left_over]
            continue
        for info in left_over:
            t = info["path"]
            try:
                inner = _children(t) if emptying and info["dir"] else []
            except OSError:
                inner = []
            if inner:  # в подпапке что-то занято: спускаемся внутрь
                queue[:0] = _batches(inner)
                continue
            if info["dir"]:  # часть папки могла уже уехать в Корзину
                now = _measure(t)
                diff = {k: info[k] - now[k] for k in now}
                if diff["count"] > 0:
                    done = True
                    result["removed"].append(diff | {"path": t, "dir": True, "partial": True})
                    result["freed"] += diff["size"]
            if not (emptying and info["dir"] and info["count"] == 0):
                busy, example = busy + 1, os.path.basename(t)
    if done:
        result["deleted"].append(path)
    name = os.path.basename(path) or path
    if timed_out:
        result["errors"].append({"path": path, "error":
            f"«{name}»: не успел за отведённое время, очищено не всё. Повторите позже"})
    elif busy:
        result["errors"].append({"path": path, "error":
            f"«{name}»: не удалось переместить {busy} (например, {example}). "
            "Файлы заняты программой или нет доступа" + (f" [{reason}]" if reason else "")})


def trash(paths: list[str], contents: bool = False) -> dict:
    """deleted: запрошенные пути, где что-то удалено; removed: что именно ушло."""
    result = {"deleted": [], "freed": 0, "errors": [], "removed": []}
    deadline = time.monotonic() + BUDGET
    for raw in paths:
        fail = lambda text: result["errors"].append({"path": raw, "error": text})
        try:
            if _stuck and _stuck.is_alive():
                fail("Windows ещё не закончила прошлое удаление. Подождите или перезапустите программу")
                break
            if not isinstance(raw, str) or not os.path.isabs(raw):
                fail("Нужен полный путь")
                continue
            path = os.path.abspath(raw)  # убирает ".." до проверки
            if not os.path.lexists(path):
                if not any(_inside(path, d) for d in result["deleted"]):
                    fail("Уже не существует")
                    # убираем из списков и то, что удалили мимо программы
                    result["removed"].append({"path": path, "dir": True, "size": 0,
                                              "count": 0, "video": 0, "archive": 0})
                continue
            blocked = "Это ссылка на другую папку" if _is_link(path) else _blocked(path)
            if blocked:
                fail(blocked)
                continue
            if contents and not os.path.isdir(path):
                fail("Это не папка")
                continue
            _delete(path, deadline, result, contents)
        except Exception as e:  # один сбойный путь не отменяет остальные
            fail(str(e) or type(e).__name__)
    return result


def clean_contents(folder_path: str) -> dict:
    """Всё внутри папки в Корзину, саму папку оставляем. Проверки те же, что у trash."""
    return trash([folder_path], contents=True)
