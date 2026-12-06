import os
import sys

from vistle.config import APPDATA_DIR

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\Vistle_SingleInstance_Mutex_98234"
_lock_handle = None  # kept open for the life of the process


def _show_message(title: str, text: str, error: bool = False):
    if IS_WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10 if error else 0x40)
    elif IS_MAC:
        import subprocess
        safe = text.replace("\\", "\\\\").replace('"', '\\"')
        safe_title = title.replace('"', '\\"')
        try:
            subprocess.run(
                ["osascript", "-e", f'display dialog "{safe}" with title "{safe_title}" buttons {{"OK"}} default button 1'],
                timeout=60,
            )
        except Exception:
            pass
    print(f"[{title}] {text}")


def acquire_single_instance_lock():
    """Windows: named mutex (unchanged). macOS/other: an exclusive file lock."""
    global _lock_handle
    if IS_WINDOWS:
        import ctypes
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
        last_error = ctypes.windll.kernel32.GetLastError()
        if last_error == ERROR_ALREADY_EXISTS:
            if mutex:
                ctypes.windll.kernel32.CloseHandle(mutex)
            return None
        _lock_handle = mutex
        return mutex

    import fcntl
    path = os.path.join(APPDATA_DIR, "vistle.lock")
    handle = open(path, "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    _lock_handle = handle
    return handle


def selftest(out_path=None) -> int:
    """Import the whole bundle and check assets without opening a window or the mic.

    Used by CI on the built Vistle.exe / Vistle.app. A windowed build has no
    console, so the result is also written to out_path.
    """
    lines = []
    ok = True
    try:
        from pathlib import Path
        import numpy, scipy, sounddevice  # noqa: F401
        import pystray, webview  # noqa: F401
        from vistle import __version__
        from vistle.ui import tray  # noqa: F401
        from vistle.hotkey import VK_MAP
        from vistle.ui.host import _page_url
        assets = Path(tray.__file__).resolve().parent / "assets"
        for rel in ("app.html", "fonts/Inter-var-latin.woff2"):
            if not (assets / rel).exists():
                ok = False
                lines.append(f"missing asset: {rel}")
        for key in ("ctrl", "shift", "space"):
            if key not in VK_MAP:
                ok = False
                lines.append(f"missing key: {key}")
        lines.append(f"version {__version__} platform {sys.platform}")
        lines.append(f"page {_page_url('hub')}")
        lines.append(f"data dir {APPDATA_DIR}")
    except Exception as exc:
        ok = False
        import traceback
        lines.append(traceback.format_exc())
        lines.append(f"error: {exc}")
    lines.append("VISTLE SELFTEST OK" if ok else "VISTLE SELFTEST FAILED")
    text = "\n".join(lines)
    print(text)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        out = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else None
        sys.exit(selftest(out))

    # Enforce single instance
    if acquire_single_instance_lock() is None:
        where = "menu bar" if IS_MAC else "system tray"
        _show_message(
            "Vistle Already Running",
            f"Vistle is already running in your {where}.\nLook for the Vistle icon there.",
        )
        sys.exit(0)

    try:
        from vistle.ui.tray import TrayApp
        app = TrayApp()
        app.run()
    except Exception as e:
        print(f"[Vistle Fatal Error] {e}")
        _show_message("Vistle Error", f"Vistle encountered an error:\n\n{e}", error=True)


if __name__ == "__main__":
    main()
