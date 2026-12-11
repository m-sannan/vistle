"""Press a shortcut and watch for the user ending a dictation session.

The platform backend supplies VK_MAP, send_chord, is_key_down and DISMISS_KEYS:
  Windows -> vistle/_keys_win.py (Win32 SendInput, unchanged behaviour)
  macOS   -> vistle/_keys_mac.py (Quartz CGEvent; needs Accessibility)
  other   -> vistle/_keys_null.py (no-op, used by Linux CI)
"""
import sys
import time
import threading
from typing import Callable, Optional

if sys.platform == "win32":
    from vistle import _keys_win as _backend
elif sys.platform == "darwin":
    from vistle import _keys_mac as _backend
else:
    from vistle import _keys_null as _backend

VK_MAP = _backend.VK_MAP
accessibility_trusted = _backend.accessibility_trusted
is_key_down = _backend.is_key_down
DISMISS_KEYS = list(_backend.DISMISS_KEYS)
is_fn_down = getattr(_backend, "is_fn_down", None)  # macOS only


class HotkeySender:
    """Sends keystrokes through the platform backend."""

    @classmethod
    def send(cls, hotkey_spec: str) -> bool:
        """Sends a hotkey combo like 'ctrl+shift+space' or 'alt+f4'.

        Returns True when the chord was handed to the key backend without an
        error, False for an empty spec, an unknown key or a backend failure.
        """
        if not hotkey_spec:
            return False

        parts = [p.strip().lower() for p in hotkey_spec.split("+") if p.strip()]
        if not parts:
            return False

        vk_codes = []
        for part in parts:
            vk = VK_MAP.get(part)
            if vk is None:
                print(f"[Vistle Hotkey] Warning: Unknown key '{part}' in '{hotkey_spec}'")
                return False
            vk_codes.append(vk)

        print(f"[Vistle Hotkey] Sending: {hotkey_spec} (VKs: {[hex(v) for v in vk_codes]})")
        try:
            result = _backend.send_chord(vk_codes)
        except Exception as exc:
            print(f"[Vistle Hotkey] Could not press {hotkey_spec}: {exc}")
            return False
        if result is False:
            print(f"[Vistle Hotkey] The key backend did not press {hotkey_spec}.")
            return False
        return True


class StopKeyWatcher:
    """
    Watches for the user to press the stop hotkey (or Escape) to submit dictation.
    Triggers an instant resume without waiting for window detection.
    """
    def __init__(self, hotkey_spec: str, on_stop_pressed: Callable[[], None]):
        self.hotkey_spec = hotkey_spec
        self.on_stop_pressed = on_stop_pressed
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        parts = [p.strip().lower() for p in hotkey_spec.split("+") if p.strip()]
        self.target_vks = [VK_MAP[p] for p in parts if p in VK_MAP]
        self.dismiss_vks = list(_backend.DISMISS_KEYS)

    def _watch_loop(self):
        # Grace delay to ignore the keys that Vistle itself just simulated
        time.sleep(0.5)

        while not self._stop_event.is_set():
            # 1. Check toggle chord
            if self.target_vks:
                all_down = all(_backend.is_key_down(vk) for vk in self.target_vks)
                if all_down:
                    print("[Vistle StopKeyWatcher] Toggle hotkey detected! Instantly resuming wake listening.")
                    if self.on_stop_pressed:
                        self.on_stop_pressed()
                    break

            # 2. Check dismiss keys (Escape / Enter)
            for d_vk in self.dismiss_vks:
                if _backend.is_key_down(d_vk):
                    print("[Vistle StopKeyWatcher] Dismissal key (Esc/Enter) detected! Instantly resuming wake listening.")
                    if self.on_stop_pressed:
                        self.on_stop_pressed()
                    return

            time.sleep(0.03)  # 30ms check

    def start(self):
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._watch_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            if threading.current_thread() != self._thread:
                self._thread.join(timeout=0.1)
