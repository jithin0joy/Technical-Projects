# -*- mode: python ; coding: utf-8 -*-
import re


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[('smartmouse/assets', 'smartmouse/assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['keyring'],
    noarchive=False,
    optimize=0,
)
# Qt on Windows imports the unversioned Windows ICU API. A Python/toolchain
# ICU DLL with version-suffixed exports may otherwise shadow that system DLL,
# causing "specified procedure could not be found" when QtWidgets loads.
a.binaries = [entry for entry in a.binaries
              if entry[0].lower() != 'icuuc.dll'
              and not re.fullmatch(r'icudt\d+\.dll', entry[0].lower())]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SmartMouse',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    version='version_info.txt',
    icon=['smartmouse/assets/app_icon.ico'],
)
