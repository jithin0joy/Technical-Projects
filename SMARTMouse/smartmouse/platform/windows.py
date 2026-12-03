from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path

from smartmouse.platform.base import PermissionStatus, PlatformAdapter


class WindowsPlatformAdapter(PlatformAdapter):
    name = "windows"

    def default_app_data_dir(self) -> Path:
        root = os.environ.get("APPDATA")
        return (Path(root) if root else Path.home() / "AppData" / "Roaming") / "SMARTMouse"

    def get_pixel_color(self, x: int, y: int) -> str:
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        hdc = user32.GetDC(0)
        if not hdc:
            return "#000000"
        try:
            color = gdi32.GetPixel(hdc, int(x), int(y))
        finally:
            user32.ReleaseDC(0, hdc)
        if color == -1:
            return "#000000"
        red = color & 0x0000FF
        green = (color & 0x00FF00) >> 8
        blue = (color & 0xFF0000) >> 16
        return f"#{red:02X}{green:02X}{blue:02X}"

    def get_active_window_title(self) -> str:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value

    def list_window_titles(self) -> list[str]:
        user32 = ctypes.windll.user32
        titles: list[str] = []

        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def collect(hwnd, _lparam) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value.strip()
            if title and title not in titles:
                titles.append(title)
            return len(titles) < 100

        try:
            user32.EnumWindows(callback_type(collect), 0)
        except (AttributeError, OSError):
            return super().list_window_titles()
        return titles

    def permission_status(self) -> PermissionStatus:
        return PermissionStatus(accessibility=True, input_monitoring=True, screen_recording=True)
