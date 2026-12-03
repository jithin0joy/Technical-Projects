from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from smartmouse.models import HotkeyProfile
from smartmouse.edition import app_data_folder_name, fallback_data_folder_name, is_localized
from smartmouse.platform import get_platform_adapter


def app_data_dir() -> Path:
    platform_default = get_platform_adapter().default_app_data_dir()
    edition_default = platform_default.parent / app_data_folder_name()
    fallback_name = fallback_data_folder_name()
    candidates = [edition_default]
    candidates.append(Path.cwd() / fallback_name)

    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            probe = base / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return base
        except OSError:
            continue

    fallback = Path.cwd() / fallback_name
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def default_script_dir() -> Path:
    candidates = [app_data_dir() / "Scripts", Path.cwd() / fallback_data_folder_name() / "Scripts"]
    for target in candidates:
        try:
            target.mkdir(parents=True, exist_ok=True)
            return target
        except OSError:
            continue

    fallback = Path.cwd() / fallback_data_folder_name() / "Scripts"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def settings_file() -> Path:
    return app_data_dir() / "settings.json"


@dataclass
class AppSettings:
    script_directory: str = field(default_factory=lambda: str(default_script_dir()))
    last_script_path: str = ""
    global_hotkeys: HotkeyProfile = field(default_factory=HotkeyProfile)
    last_window_size: list[int] = field(default_factory=lambda: [1560, 920])
    recording_mode: str = "both"
    recording_mode_confirmed: bool = True
    hud_position: str = "top_right"
    hud_visible: bool = True
    confirm_before_playback: bool = True


def load_settings() -> AppSettings:
    path = settings_file()
    if not path.exists():
        return AppSettings()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return AppSettings()
    if not isinstance(data, dict):
        return AppSettings()
    hotkeys = data.get("global_hotkeys", {})
    stored_recording_mode = (
        data.get("recording_mode", "both")
        if data.get("recording_mode", "both") in {"both", "mouse", "keyboard"}
        else "both"
    )
    # Builds before 2.1.1 allowed a combo box inside the scrolling page to
    # change modes from incidental wheel input. Reset that legacy value once;
    # selections saved by corrected builds carry the confirmation marker.
    recording_mode = stored_recording_mode if data.get("recording_mode_confirmed") is True else "both"
    return AppSettings(
        script_directory=data.get("script_directory", str(default_script_dir())),
        last_script_path=data.get("last_script_path", ""),
        global_hotkeys=HotkeyProfile(
            start_recording=hotkeys.get("start_recording", "ctrl+alt+r"),
            stop_action=hotkeys.get("stop_action", "ctrl+alt+s"),
            toggle_playback=hotkeys.get("toggle_playback", "ctrl+alt+p"),
            pause_playback=hotkeys.get("pause_playback", "ctrl+alt+space"),
            open_hotkeys=hotkeys.get("open_hotkeys", "ctrl+alt+h"),
            quick_run=hotkeys.get("quick_run", ""),
        ),
        last_window_size=data.get("last_window_size", [1560, 920]),
        recording_mode=recording_mode,
        recording_mode_confirmed=True,
        hud_position=data.get("hud_position", "top_right")
        if data.get("hud_position", "top_right")
        in {"top_left", "top_center", "top_right", "bottom_left", "bottom_right"}
        else "top_right",
        hud_visible=bool(data.get("hud_visible", True)),
        confirm_before_playback=bool(data.get("confirm_before_playback", True)),
    )


def save_settings(settings: AppSettings) -> None:
    payload = asdict(settings)
    if is_localized():
        payload = {key: value for key, value in payload.items() if not key.startswith("telemetry_")}
    settings_file().write_text(json.dumps(payload, indent=2), encoding="utf-8")
