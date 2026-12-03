from __future__ import annotations

from pathlib import Path

from PIL import ImageGrab

from smartmouse.platform.base import PermissionStatus, PlatformAdapter


class MacOSPlatformAdapter(PlatformAdapter):
    name = "macos"

    def default_app_data_dir(self) -> Path:
        return Path.home() / "Library" / "Application Support" / "SMARTMouse"

    def get_pixel_color(self, x: int, y: int) -> str:
        try:
            image = ImageGrab.grab(bbox=(int(x), int(y), int(x) + 1, int(y) + 1))
            red, green, blue = image.convert("RGB").getpixel((0, 0))
            return f"#{red:02X}{green:02X}{blue:02X}"
        except Exception:
            return "#000000"

    def get_active_window_title(self) -> str:
        try:
            import Quartz
            from AppKit import NSWorkspace

            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None:
                return ""
            pid = app.processIdentifier()
            options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
            windows = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID)
            for window in windows:
                if window.get(Quartz.kCGWindowOwnerPID) != pid:
                    continue
                if window.get(Quartz.kCGWindowLayer, 0) != 0:
                    continue
                title = window.get(Quartz.kCGWindowName)
                if title:
                    return str(title)
            return str(app.localizedName() or "")
        except Exception:
            return ""

    def permission_status(self) -> PermissionStatus:
        accessibility: bool | None = None
        input_monitoring: bool | None = None
        screen_recording: bool | None = None
        try:
            import ApplicationServices

            accessibility = bool(ApplicationServices.AXIsProcessTrusted())
        except Exception:
            pass
        try:
            import Quartz

            if hasattr(Quartz, "CGPreflightListenEventAccess"):
                input_monitoring = bool(Quartz.CGPreflightListenEventAccess())
            if hasattr(Quartz, "CGPreflightScreenCaptureAccess"):
                screen_recording = bool(Quartz.CGPreflightScreenCaptureAccess())
        except Exception:
            pass
        return PermissionStatus(
            accessibility=accessibility,
            input_monitoring=input_monitoring,
            screen_recording=screen_recording,
        )
