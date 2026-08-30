# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller definition for the Windows one-folder distribution."""

from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata


PROJECT_ROOT = Path(SPECPATH).resolve()

datas = [
    (str(PROJECT_ROOT / "backend" / "static"), "backend/static"),
]
binaries = []
hiddenimports = []

# The maintained PyInstaller Ultralytics hook collects its YAML data and
# preserves Python sources needed by JIT without pulling optional trackers.

# Packages that query their installed distribution metadata at runtime need
# the corresponding dist-info directory in a frozen application.
for distribution in (
    "huggingface-hub",
    "onnxruntime",
    "pywebview",
    "torch",
    "torchvision",
    "ultralytics",
):
    datas += copy_metadata(distribution)

a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        # Tracking is outside this application's detection/segmentation scope
        # and otherwise triggers Ultralytics' optional `lap` auto-installer.
        "ultralytics.trackers",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AutoCensoring",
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

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AutoCensoring",
)
