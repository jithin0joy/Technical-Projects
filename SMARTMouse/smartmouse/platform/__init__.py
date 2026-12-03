from __future__ import annotations

import sys
from functools import lru_cache

from smartmouse.platform.base import PermissionStatus, PlatformAdapter


@lru_cache(maxsize=1)
def get_platform_adapter() -> PlatformAdapter:
    if sys.platform == "win32":
        from smartmouse.platform.windows import WindowsPlatformAdapter

        return WindowsPlatformAdapter()
    if sys.platform == "darwin":
        from smartmouse.platform.macos import MacOSPlatformAdapter

        return MacOSPlatformAdapter()

    from smartmouse.platform.fallback import FallbackPlatformAdapter

    return FallbackPlatformAdapter()


__all__ = ["PermissionStatus", "PlatformAdapter", "get_platform_adapter"]
