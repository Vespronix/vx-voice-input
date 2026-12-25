# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for VX Voice Input (macOS .app bundle)."""
import plistlib
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent
APP_SRC = ROOT / "src" / "opt" / "vx-voice-input"
INFO_PLIST_PATH = ROOT / "packaging" / "macos" / "Info.plist"

with open(INFO_PLIST_PATH, "rb") as f:
    plist_data = plistlib.load(f)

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
    [],
    exclude_binaries=True,
    name="VX Voice Input",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="VX Voice Input",
)

app = BUNDLE(
    coll,
    name="VX Voice Input.app",
    icon=str(ROOT / "packaging" / "macos" / "vx-voice-input.icns"),
    bundle_identifier="com.vespronix.vx-voice-input",
    info_plist=plist_data,
)
