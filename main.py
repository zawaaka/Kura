"""Точка входа: только создаёт окно."""
import webview

from backend import updater
from backend.api import Api
from backend.paths import RESOURCE_DIR

if __name__ == "__main__":
    updater.cleanup()
    webview.create_window(
        "Kura", str(RESOURCE_DIR / "frontend" / "index.html"), js_api=Api(),
        width=1240, height=840, min_size=(900, 600), background_color="#121215")
    webview.start()
