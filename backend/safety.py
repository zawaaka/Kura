"""Оценка папки по пути: safe / warn / system."""
import os
import re

# Всё ниже сверяется с КОНЦОМ пути: метку получает только сама папка кэша
_CHROMIUM = r"\\(cache|code cache|gpucache)"
SAFE = re.compile("(" + "|".join([
    r"\\(google\\chrome|microsoft\\edge|bravesoftware\\brave|yandex\\yandexbrowser)[^\\]*\\user data\\[^\\]+" + _CHROMIUM,
    r"\\opera software\\[^\\]+(\\default)?" + _CHROMIUM,
    r"\\mozilla\\firefox\\profiles\\[^\\]+\\cache2",
    r"\\appdata\\roaming\\discord" + _CHROMIUM,
    r"\\epicgameslauncher\\saved\\webcache(_\d+)?",
    r"\\(nvidia\\(dxcache|glcache)|amd\\dxcache|d3dscache|crashdumps)",
    r"\\(pip\\cache|npm-cache|uv\\cache|yarn\\cache|nuget\\v3-cache|\.gradle\\caches)",
    r"\\appdata\\local\\temp",
    r"^[a-z]:\\windows\\temp",
]) + r")\\?$")
# Можно удалить, но есть последствия: решает человек
CAUTION = re.compile("(" + "|".join([
    r"\\telegram desktop\\tdata\\user_data",
    r"\\service worker\\cachestorage",
    r"\\\.cache\\(huggingface|torch)",
    r"\\steam\\(appcache|depotcache)",
    r"\\windows\\(softwaredistribution\\download|prefetch)",
]) + r")\\?$")
WINDIR = os.environ.get("SystemRoot", r"C:\Windows").lower()


def safety(path: str) -> str:
    """system: не трогать, safe: пересоздаваемый кэш, warn: проверить вручную."""
    p = path.lower().replace("/", "\\").rstrip("\\")
    if SAFE.search(p):
        return "safe"
    if CAUTION.search(p):
        return "warn"
    p += "\\"
    if p.startswith(WINDIR + "\\") or p[2:].startswith(
            ("\\program files", "\\programdata\\", "\\system volume", "\\recovery\\")):
        return "system"
    return "warn"
