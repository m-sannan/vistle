import os
import sys
import time

from vistle.config import APPDATA_DIR

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\Vistle_SingleInstance_Mutex_98234"
_lock_handle = None  # kept open for the life of the process


SHOW_EVENT_NAME = "Local\\Vistle_ShowWindow_Event_98234"


def _setup_logging():
    """Write everything Vistle prints to <data dir>/vistle.log (kept to ~1 MB).

    The installed app has no console, so without this a problem like "my trigger
    does nothing" leaves nothing to look at.
    """
    try:
        from vistle.logfile import SizeCappedLog

        def _point_faulthandler(f):
            try:
                import faulthandler
                faulthandler.enable(f)
            except Exception:
                pass

        path = os.path.join(APPDATA_DIR, "vistle.log")
        # Rotates to vistle.log.1 whenever the file would pass 1 MB, at startup or later.
        log = SizeCappedLog(path, max_bytes=1_000_000, on_rotate=_point_faulthandler)

        class _Tee:
            def __init__(self, other):
                self._other = other

            def write(self, text):
                try:
                    if text and text.strip():
                        log.write_line(time.strftime("%Y-%m-%d %H:%M:%S ") + text.rstrip("\n"))
                except Exception:
                    pass
                if self._other is not None:
                    try:
                        self._other.write(text)
                    except Exception:
                        pass
                return len(text or "")

            def flush(self):
                try:
                    log.flush()
                    if self._other is not None:
                        self._other.flush()
                except Exception:
                    pass

            def isatty(self):
                return False

        sys.stdout = _Tee(sys.stdout)
        sys.stderr = _Tee(sys.stderr)
        _point_faulthandler(log.file)
        try:
            from vistle import __version__, __build__
            tag = f"{__version__} build {__build__}"
        except Exception:
            tag = "unknown"
        print(f"---- Vistle {tag} starting (pid {os.getpid()}, exe {sys.executable}, argv {sys.argv[1:]}) ----")
    except Exception:
        pass


def signal_existing_instance() -> bool:
    """Windows: ask the running Vistle to show its window. True if it heard us."""
    if not IS_WINDOWS:
        return False
    import ctypes
    k32 = ctypes.windll.kernel32
    k32.OpenEventW.restype = ctypes.c_void_p
    k32.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    k32.SetEvent.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.OpenEventW(0x0002, False, SHOW_EVENT_NAME)  # EVENT_MODIFY_STATE
    if not handle:
        return False
    k32.SetEvent(handle)
    k32.CloseHandle(handle)
    return True


def start_show_listener():
    """Windows: bring the window to the front when a second launch signals us."""
    if not IS_WINDOWS:
        return
    import ctypes
    import threading
    k32 = ctypes.windll.kernel32
    k32.CreateEventW.restype = ctypes.c_void_p
    k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    handle = k32.CreateEventW(None, False, False, SHOW_EVENT_NAME)  # auto-reset
    if not handle:
        return

    def _loop():
        while True:
            if k32.WaitForSingleObject(handle, 0xFFFFFFFF) != 0:
                time.sleep(1)
                continue
            print("[Vistle] Another launch asked for the window.")
            from vistle.ui.host import reveal
            for _ in range(40):  # the window may still be starting
                if reveal("hub"):
                    break
                time.sleep(0.25)

    threading.Thread(target=_loop, daemon=True).start()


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
        for rel in ("app.html", "app.js", "app.css", "fonts/Inter-var-latin.woff2"):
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

    _setup_logging()
    background = "--background" in sys.argv

    # Enforce single instance. A second launch brings the first one's window up.
    if acquire_single_instance_lock() is None:
        if not background and signal_existing_instance():
            sys.exit(0)
        if background:
            sys.exit(0)
        where = "menu bar" if IS_MAC else "system tray"
        _show_message(
            "Vistle Already Running",
            f"Vistle is already running in your {where}.\nLook for the Vistle icon there.",
        )
        sys.exit(0)

    try:
        start_show_listener()
        from vistle.ui.tray import TrayApp
        app = TrayApp(background=background)
        app.run()
    except Exception as e:
        import traceback
        print(f"[Vistle Fatal Error] {e}\n{traceback.format_exc()}")
        _show_message("Vistle Error", f"Vistle encountered an error:\n\n{e}", error=True)


if __name__ == "__main__":
    main()
