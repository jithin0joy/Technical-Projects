from __future__ import annotations

import os


LOCALIZED_EDITION = "localized"
STANDARD_EDITION = "standard"


def edition_name() -> str:
    return LOCALIZED_EDITION


def is_localized() -> bool:
    return edition_name() == LOCALIZED_EDITION


def product_name() -> str:
    return "SmartMouse"


def app_data_folder_name() -> str:
    # Keep the established local-only data directory after the display-name change.
    return "SMARTMouse_Localized"


def fallback_data_folder_name() -> str:
    return ".smartmouse_localized" if is_localized() else ".smartmouse"
