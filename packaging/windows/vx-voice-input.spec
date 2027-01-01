# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for VX Voice Input (Windows standalone executable)."""
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent
APP_SRC = ROOT / "src" / "opt" / "vx-voice-input"

a = Analysis(
    [str(APP_SRC / "launcher.py")],
    pathex=[str(APP_SRC)],
    binaries=[],
    datas=[
        (str(APP_SRC / "app"), "app"),
        (str(APP_SRC / "backend"), "backend"),
    ],
    hiddenimports=[
        "PyQt6.QtWebEngineWidgets",
        "PyQt6.QtWebEngineCore",
        "platformdirs",
        "pyaudio",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VX-Voice-Input",
    icon=str(ROOT / "packaging" / "windows" / "vx-voice-input.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
