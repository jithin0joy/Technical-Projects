from __future__ import annotations

from PIL import ImageGrab

from smartmouse.platform.base import PlatformAdapter


class FallbackPlatformAdapter(PlatformAdapter):
    name = "unsupported"

    def get_pixel_color(self, x: int, y: int) -> str:
        try:
            image = ImageGrab.grab(bbox=(int(x), int(y), int(x) + 1, int(y) + 1))
            red, green, blue = image.convert("RGB").getpixel((0, 0))
            return f"#{red:02X}{green:02X}{blue:02X}"
        except Exception:
            return "#000000"

    def get_active_window_title(self) -> str:
        return ""
