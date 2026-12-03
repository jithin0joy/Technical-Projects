from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PermissionStatus:
    accessibility: bool | None = None
    input_monitoring: bool | None = None
    screen_recording: bool | None = None


class PlatformAdapter:
    name = "unknown"

    def default_app_data_dir(self) -> Path:
        return Path.home() / ".smartmouse"

    def get_pixel_color(self, x: int, y: int) -> str:
        raise NotImplementedError

    def get_active_window_title(self) -> str:
        raise NotImplementedError

    def list_window_titles(self) -> list[str]:
        """Return visible window titles for condition selection when available."""
        title = self.get_active_window_title()
        return [title] if title else []

    def permission_status(self) -> PermissionStatus:
        return PermissionStatus()
