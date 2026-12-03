from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon


def asset_path(filename: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS) / "smartmouse"
    else:
        base_path = Path(__file__).resolve().parent
    return base_path / "assets" / filename


def asset_url(filename: str) -> str:
    return asset_path(filename).as_posix()


def icon_asset_path(filename: str) -> Path:
    return asset_path(filename)


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    icon = QIcon()
    for filename in ("app_icon.png", "app_icon.ico", "app_icon.svg"):
        asset_path = icon_asset_path(filename)
        if asset_path.exists():
            icon.addFile(str(asset_path))
    return icon
