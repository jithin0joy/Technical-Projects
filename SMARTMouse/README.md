<p align="center">
  <img src="smartmouse/assets/app_icon.png" width="112" alt="SmartMouse icon">
</p>

# SmartMouse

**Record repetitive mouse and keyboard actions, organize them into steps, and replay them from a desktop app.**

SmartMouse is a Python and Qt desktop automation tool for Windows and macOS. Recordings, settings, and run logs are stored on your computer. No account or server setup is required.

## Features

- Record mouse actions, keyboard actions, or both.
- Edit recorded steps and organize them into named blocks.
- Move selected steps between blocks while preserving their relative timing.
- Adjust playback speed, repeat count, start delay, and time between loops.
- Add pixel-color and window-title conditions to blocks.
- Start, stop, pause, and resume with configurable global hotkeys.
- Save and load scripts as JSON, and inspect or export run logs.
- Choose playback confirmation and the on-screen recording indicator in Settings.

## Quick start

Install Git and Python 3.12. Clone this repository using the HTTPS URL from GitHub's **Code** button, then open a terminal in the cloned folder.

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### macOS (Terminal)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

In **System Settings > Privacy & Security**, allow Accessibility, Input Monitoring, and Screen Recording for the terminal or Python app used to launch SmartMouse. Restart SmartMouse after granting permissions.

## Record and replay

1. Open SmartMouse and create a new script.
2. Choose mouse, keyboard, or combined recording.
3. Click **Record**, perform your actions, and press **Ctrl+Alt+S** to stop.
4. Review the recorded steps. Edit delays or organize steps into blocks as needed.
5. Save the script, then click **Play** to replay it.

Use **Settings** to customize shortcuts and playback confirmation. Start with a short recording in a text editor to learn the controls.

| Action | Default shortcut |
| --- | --- |
| Start recording | Ctrl+Alt+R |
| Stop recording or playback | Ctrl+Alt+S |
| Toggle playback | Ctrl+Alt+P |
| Pause or resume playback | Ctrl+Alt+Space |
| Open hotkey settings | Ctrl+Alt+H |

## Build a desktop app

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Output: `dist/SmartMouse.exe`. Run it directly. To reuse an installed build environment, pass `-SkipInstall`.

### macOS

```sh
bash build_macos.sh
```

Run this command on a Mac. Output: `dist/SmartMouse.app` and a ZIP for that Mac's Python architecture.

## Development

The app uses PySide6 for the interface, pynput for mouse and keyboard input, Pillow for screen pixels, and PyInstaller for desktop packaging.

```text
app.py              Application entry point
smartmouse/         Recording, playback, storage, and settings
smartmouse/ui/      Qt windows and dialogs
smartmouse/platform/ Windows and macOS adapters
smartmouse/assets/  Application icons
tests/              Automated test suite
```

Run tests from the repository root after installing the dependencies:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS, use `.venv/bin/python` in place of the Windows interpreter path.

## License

MIT. See [LICENSE](LICENSE).
