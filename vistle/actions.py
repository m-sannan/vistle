import subprocess
import threading
import time
from typing import Callable, Optional
from vistle.config import PhraseConfig
from vistle.hotkey import HotkeySender, StopKeyWatcher, VK_MAP, DISMISS_KEYS, is_key_down, is_fn_down
from vistle.resume import ResumeWatcher
from vistle import mic_usage
from vistle.window_monitor import WindowMonitor

class ActionExecutor:
    """
    Executes configured trigger actions and provides dual instant resumption:
    1. Precision WindowMonitor (detects floating pill dismiss, alpha=0, or off-screen move)
    2. StopKeyWatcher (detects user pressing the stop hotkey to submit dictation)
    Whichever detects first immediately resumes wake listening!
    """
    def __init__(
        self,
        on_action_started: Optional[Callable[[PhraseConfig], None]] = None,
        on_action_finished: Optional[Callable[[PhraseConfig], None]] = None,
        mic_apps="auto",
        resume_timings: Optional[dict] = None,
    ):
        # mic_apps: function returning the apps using the mic, None to disable, "auto" for this platform's reader.
        self.mic_apps = mic_usage.create_reader() if mic_apps == "auto" else mic_apps
        self.resume_timings = resume_timings or {}
        self._current_resume: Optional[ResumeWatcher] = None
        self.on_action_started = on_action_started
        self.on_action_finished = on_action_finished
        self._current_monitor: Optional[WindowMonitor] = None
        self._current_key_watcher: Optional[StopKeyWatcher] = None
        self._action_in_flight = False
        self._session_id = 0
        self._lock = threading.Lock()

    def execute(self, phrase: PhraseConfig):
        """Executes the action associated with the phrase."""
        with self._lock:
            self._session_id += 1
            session_id = self._session_id
            if self._current_monitor:
                self._current_monitor.stop()
                self._current_monitor = None
            if self._current_key_watcher:
                self._current_key_watcher.stop()
                self._current_key_watcher = None
            if self._current_resume:
                self._current_resume.stop()
                self._current_resume = None
            self._action_in_flight = True

        if self.on_action_started:
            self.on_action_started(phrase)

        print(f"[Vistle Actions] Executing '{phrase.name}' action: {phrase.action_type}")

        # Dictation apps (a phrase with a watch target) are tracked by mic usage.
        resume = None
        if (self.mic_apps and phrase.action_type == "hotkey" and phrase.hotkey_spec
                and (phrase.process_name or phrase.window_title)):
            def on_resume(reason, _sid=session_id):
                with self._lock:
                    if self._session_id != _sid:
                        return
                finish(reason)
            resume = ResumeWatcher(
                phrase.hotkey_spec, on_resume, VK_MAP, is_key_down,
                dismiss_keys=DISMISS_KEYS, mic_apps=self.mic_apps, fn_down=is_fn_down,
                **{"snapshot_settle": mic_usage.SNAPSHOT_SETTLE, **self.resume_timings},
            )  # snapshots who has the mic before the shortcut is pressed
            with self._lock:
                self._current_resume = resume

        def finish(reason="timer"):
            handle_completion()

        # Combined completion handler
        def handle_completion():
            with self._lock:
                if not self._action_in_flight or self._session_id != session_id:
                    return
                self._action_in_flight = False
                mon = self._current_monitor
                kw = self._current_key_watcher
                rs = self._current_resume
                self._current_monitor = None
                self._current_key_watcher = None
                self._current_resume = None
            if rs:
                try:
                    rs.stop()
                except Exception as e:
                    print(f"[Vistle Actions] Error stopping resume watcher: {e}")

            if mon:
                try:
                    mon.stop()
                except Exception as e:
                    print(f"[Vistle Actions] Error stopping monitor: {e}")
            if kw:
                try:
                    kw.stop()
                except Exception as e:
                    print(f"[Vistle Actions] Error stopping key watcher: {e}")

            print(f"[Vistle Actions] Dictation session finished for '{phrase.name}'.")
            if self.on_action_finished:
                self.on_action_finished(phrase)

        shortcut_failed = False
        try:
            if phrase.action_type == "hotkey":
                if phrase.hotkey_spec:
                    if HotkeySender.send(phrase.hotkey_spec) is False:
                        shortcut_failed = True
            elif phrase.action_type == "launch_app":
                if phrase.app_path:
                    subprocess.Popen([phrase.app_path])
            else:
                print(f"[Vistle Actions] Unknown action type: {phrase.action_type}")
        except Exception as e:
            print(f"[Vistle Actions] Failed to execute action: {e}")
            if phrase.action_type == "hotkey":
                shortcut_failed = True

        if shortcut_failed:
            # Nothing was started, so there is nothing to wait for: drop the
            # watcher and resume listening straight away (on its own thread, so
            # the caller's pause/resume is not re-entered from inside execute).
            print("[Vistle Actions] Shortcut was not pressed; resuming now.")
            if resume is not None:
                try:
                    resume.stop()
                except Exception as e:
                    print(f"[Vistle Actions] Error stopping resume watcher: {e}")
            threading.Thread(target=handle_completion, daemon=True).start()
            return

        if resume is not None:
            resume.start()
            return

        # 1. Start Stop Key Watcher (if shortcut configured)
        if phrase.action_type == "hotkey" and phrase.hotkey_spec:
            key_watcher = StopKeyWatcher(phrase.hotkey_spec, on_stop_pressed=handle_completion)
            with self._lock:
                self._current_key_watcher = key_watcher
            key_watcher.start()

        # 2. Start Window Monitor
        if phrase.process_name or phrase.window_title:
            monitor = WindowMonitor(
                process_name=phrase.process_name,
                window_title=phrase.window_title,
                on_window_closed=handle_completion
            )
            with self._lock:
                self._current_monitor = monitor
            monitor.start()

            # 3. 180s Safety ceiling (prevents permanent lock if user walks away)
            def safety_timeout():
                time.sleep(180.0)
                with self._lock:
                    if self._session_id != session_id or not self._action_in_flight:
                        return
                print(f"[Vistle Actions] Safety ceiling (180s) reached for '{phrase.name}'.")
                handle_completion()
            threading.Thread(target=safety_timeout, daemon=True).start()
        else:
            def delay_finish():
                time.sleep(0.4)
                handle_completion()
            threading.Thread(target=delay_finish, daemon=True).start()

    def stop(self):
        with self._lock:
            self._action_in_flight = False
            if self._current_monitor:
                self._current_monitor.stop()
                self._current_monitor = None
            if self._current_key_watcher:
                self._current_key_watcher.stop()
                self._current_key_watcher = None
            if self._current_resume:
                self._current_resume.stop()
                self._current_resume = None
