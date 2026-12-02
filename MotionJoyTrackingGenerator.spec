# -*- mode: python ; coding: utf-8 -*-
# Build with: pyinstaller MotionJoyTrackingGenerator.spec --noconfirm

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=[
        ("assets/logo.png", "assets"),
        ("assets/icon.png", "assets"),
    ],
    hiddenimports=["psutil"],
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
    name="MotionJoyTrackingGenerator",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="MotionJoyTrackingGenerator",
)
