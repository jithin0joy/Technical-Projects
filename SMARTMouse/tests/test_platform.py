from __future__ import annotations

import sys
import unittest
from pathlib import Path

from smartmouse.platform import get_platform_adapter
from smartmouse.platform.base import PermissionStatus


class PlatformAdapterTests(unittest.TestCase):
    def test_current_platform_adapter_is_selected(self) -> None:
        adapter = get_platform_adapter()
        expected = "windows" if sys.platform == "win32" else "macos" if sys.platform == "darwin" else "unsupported"
        self.assertEqual(adapter.name, expected)

    def test_adapter_provides_an_application_data_path(self) -> None:
        self.assertIsInstance(get_platform_adapter().default_app_data_dir(), Path)

    def test_permission_status_has_stable_fields(self) -> None:
        status = get_platform_adapter().permission_status()
        self.assertIsInstance(status, PermissionStatus)
        self.assertTrue(hasattr(status, "accessibility"))
        self.assertTrue(hasattr(status, "input_monitoring"))
        self.assertTrue(hasattr(status, "screen_recording"))
