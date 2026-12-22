"""Пути приложения: из исходников и из onefile .exe."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
# ресурсы только для чтения (frontend/): в .exe распакованы во временную папку
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", _ROOT))
# config.json и кэш: рядом с Kura.exe, иначе пропадут после закрытия
DATA_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else _ROOT
