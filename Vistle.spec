# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Vistle. Build with:  pyinstaller --noconfirm Vistle.spec
# Windows -> dist/Vistle/Vistle.exe (onedir)   macOS -> dist/Vistle.app
import importlib.util
import os
import re
import sys

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

with open("vistle/__init__.py", encoding="utf-8") as f:
    VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', f.read()).group(1)

hiddenimports = [
    "vistle.ui.tray",
    "vistle.ui.host",
    "vistle.ui.settings_gui",
    "vistle.ui.enrollment_gui",
]
# Newer SciPy versions (e.g., 1.18+) lazily import array_api_compat fft helpers.
for _opt in ("scipy._external.array_api_compat.numpy.fft", "scipy._lib.array_api_compat.numpy.fft"):
    try:
        if importlib.util.find_spec(_opt) is not None:
            hiddenimports.append(_opt)
    except ModuleNotFoundError:
        pass
if IS_WIN:
    hiddenimports += ["vistle._keys_win", "pystray._win32", "webview.platforms.edgechromium", "webview.platforms.winforms"]
elif IS_MAC:
    hiddenimports += ["vistle._keys_mac", "pystray._darwin", "webview.platforms.cocoa",
                      "PyObjCTools.AppHelper", "Quartz", "ApplicationServices"]
else:
    hiddenimports += ["vistle._keys_null"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    # The page, its fonts and anything else under assets/ (app.html loads fonts/ relatively).
    datas=[("vistle/ui/assets", "vistle/ui/assets"), ("LICENSE", ".")],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # tkinter is only used by the headless test harness, never by the app.
    excludes=["tkinter", "_tkinter", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

icon = "packaging/icons/vistle.ico" if IS_WIN else ("packaging/icons/vistle.icns" if IS_MAC else None)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Vistle",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=icon,
    target_arch=None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Vistle")

if IS_MAC:
    app = BUNDLE(
        coll,
        name="Vistle.app",
        icon="packaging/icons/vistle.icns",
        bundle_identifier="com.msannan.vistle",
        version=VERSION,
        info_plist={
            "CFBundleName": "Vistle",
            "CFBundleDisplayName": "Vistle",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            # Release wheels require Sonoma. Local builds may target an older
            # system when all dependencies are built for that OS.
            "LSMinimumSystemVersion": os.environ.get("VISTLE_MAC_MIN_VERSION", "14.0"),
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": "Vistle listens on this Mac for the phrases you teach it. Audio is turned into numbers in memory and never saved or sent anywhere.",
            "NSAppleEventsUsageDescription": "Vistle shows a short message if it is already running.",
        },
    )
