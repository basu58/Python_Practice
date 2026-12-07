# -*- mode: python ; coding: utf-8 -*-

import os

a = Analysis(
    [os.path.join(SPECPATH, "study_app.py")],
    pathex=[SPECPATH],
    binaries=[],
    datas=[(os.path.join(SPECPATH, "study_companion.ico"), ".")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DEAIStudyCompanion",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    icon=os.path.join(SPECPATH, "study_companion.ico"),
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
