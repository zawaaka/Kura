"""Настройки приложения: config.json рядом с программой."""
import json
import os
import sys
from pathlib import Path

# в .exe (PyInstaller) __file__ указывает во временную папку: берём папку самого .exe
APP_DIR = (Path(sys.executable).parent if getattr(sys, "frozen", False)
           else Path(__file__).resolve().parent.parent)
PATH = APP_DIR / "config.json"

DEFAULTS = {
    "ai_base_url": "https://api.groq.com/openai/v1",
    "ai_api_key": "",
    "ai_model": "openai/gpt-oss-120b",
}


def load() -> dict:
    try:
        data = json.loads(PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {k: data[k] if isinstance(data.get(k), str) else v for k, v in DEFAULTS.items()}


def save(data: dict) -> dict:
    """Сохраняет только известные ключи. Пустые URL и модель: значения по умолчанию."""
    cfg = load()
    for key in DEFAULTS:
        if isinstance(data.get(key), str):
            cfg[key] = data[key].strip() or DEFAULTS[key]
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PATH)  # атомарно: сбой не оставит половину файла
    return cfg
