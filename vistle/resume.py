"""When does Vistle stop waiting and listen again after pressing a shortcut?

Signals, in order of preference. Each resume is logged with the signal that fired.
  mic-released     another app had the mic open and has let go for ~1s (primary)
  mic-never-used   no app picked up the mic within 10s, so nothing is dictating
  modifier-combo   the trigger's modifier keys (e.g. Ctrl+Win) were pressed again
  fn-key           the Fn key was pressed (macOS)
  enter / escape   dismiss keys
  cap              5 minutes passed (last resort)
"""
import threading
import time
from typing import Callable, Iterable, List, Optional

MODIFIER_NAMES = {
    "ctrl", "control", "shift", "alt", "menu", "opt", "option",
    "win", "windows", "super", "meta", "cmd", "command",
}


class ResumeWatcher:
    def __init__(
        self,
        hotkey_spec: str,
        on_resume: Callable[[str], None],
        vk_map: dict,
        key_down: Callable[[int], bool],
        dismiss_keys: Iterable[int] = (),
        mic_apps: Optional[Callable[[], List[str]]] = None,
        fn_down: Optional[Callable[[], bool]] = None,
        key_grace: float = 0.5,
        key_poll: float = 0.05,
        mic_poll: float = 0.4,
        mic_start_timeout: float = 10.0,
        mic_release_hold: float = 1.0,
        cap: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.on_resume = on_resume
        self.key_down = key_down
        self.dismiss_keys = list(dismiss_keys)
        self.mic_apps = mic_apps
        self.fn_down = fn_down
        self.key_grace = key_grace
        self.key_poll = key_poll
        self.mic_poll = mic_poll
        self.mic_start_timeout = mic_start_timeout
        self.mic_release_hold = mic_release_hold
        self.cap = cap
        self._clock = clock
        self._sleep = sleep
        self.reason: Optional[str] = None

        parts = [p.strip().lower() for p in (hotkey_spec or "").split("+") if p.strip()]
        self.modifier_vks = [vk_map[p] for p in parts if p in MODIFIER_NAMES and p in vk_map]

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._baseline: set = set()
        self.snapshot()

    def snapshot(self):
        """Remember who already has the mic. Call before pressing the shortcut."""
        self._baseline = set()
        if self.mic_apps:
            try:
                self._baseline = set(self.mic_apps())
            except Exception as exc:
                print(f"[Vistle Resume] Could not read mic usage: {exc}")
                self.mic_apps = None

    def _new_mic_users(self) -> Optional[List[str]]:
        if not self.mic_apps:
            return None
        try:
            return [a for a in self.mic_apps() if a not in self._baseline]
        except Exception as exc:
            print(f"[Vistle Resume] Mic usage reader failed ({exc}); relying on key signals.")
            self.mic_apps = None
            return None

    def _check_keys(self, state: dict) -> Optional[str]:
        for vk in self.dismiss_keys:
            if self.key_down(vk):
                return "enter-or-escape"
        if self.modifier_vks:
            if all(self.key_down(vk) for vk in self.modifier_vks):
                # Ignore keys still held from the press Vistle itself sent.
                if state["mods_released_once"]:
                    return "modifier-combo"
            else:
                state["mods_released_once"] = True
        if self.fn_down is not None:
            down = bool(self.fn_down())
            if down and not state["fn_prev"]:
                return "fn-key"
            state["fn_prev"] = down
        return None

    def _run(self):
        t0 = self._clock()
        state = {"mods_released_once": False, "fn_prev": bool(self.fn_down()) if self.fn_down else False}
        mic_active = False
        release_since: Optional[float] = None
        next_mic = t0
        reason = None
        while not self._stop.is_set():
            now = self._clock()
            elapsed = now - t0
            if elapsed >= self.key_grace:
                reason = self._check_keys(state)
                if reason:
                    break
            if self.mic_apps is not None and now >= next_mic:
                next_mic = now + self.mic_poll
                users = self._new_mic_users()
                if users is not None:
                    if users:
                        if not mic_active:
                            print(f"[Vistle Resume] Mic picked up by {users[0]} after {elapsed:.1f}s.")
                        mic_active = True
                        release_since = None
                    elif mic_active:
                        if release_since is None:
                            release_since = now
                        elif now - release_since >= self.mic_release_hold:
                            reason = "mic-released"
                            break
                    elif elapsed >= self.mic_start_timeout:
                        reason = "mic-never-used"
                        break
            if elapsed >= self.cap:
                reason = "cap"
                break
            self._sleep(self.key_poll)
        if reason and not self._stop.is_set():
            self.reason = reason
            print(f"[Vistle Resume] Resuming listening: signal={reason} after {self._clock() - t0:.1f}s.")
            self.on_resume(reason)

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=0.3)
