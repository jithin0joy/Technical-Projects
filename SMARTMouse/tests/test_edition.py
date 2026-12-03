from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from smartmouse.edition import app_data_folder_name, edition_name, is_localized, product_name


class EditionTests(unittest.TestCase):
    def test_only_local_edition_is_available(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(edition_name(), "localized")
            self.assertTrue(is_localized())
            self.assertEqual(product_name(), "SmartMouse")

    def test_localized_edition_has_separate_identity_and_data_folder(self) -> None:
        with patch.dict(os.environ, {"SMARTMOUSE_EDITION": "localized"}):
            self.assertTrue(is_localized())
            self.assertEqual(product_name(), "SmartMouse")
            self.assertEqual(app_data_folder_name(), "SMARTMouse_Localized")


if __name__ == "__main__":
    unittest.main()
