"""One native window for the life of the tray app.

Edge WebView2 on Windows. The page is the warm-light hub. pywebview's
loop can be started once, so the window is created hidden and shown again
from the tray. The harness never reaches this module.
"""

import json
import os
import sys
import threading
from pathlib import Path

_lock = threading.Lock()
_state = {
    "window": None,
    "enrollment": None,
    "settings": None,
    "started": False,
}


def _page_url(view: str) -> str:
    # No query string: WebView2 in the frozen Windows build treated
    # "app.html?view=..." as a file name and showed "File not found".
    # The page asks get_start_view() instead.
    html = Path(__file__).resolve().parent / "assets" / "app.html"
    return html.as_uri()


def _edge_or_default(start):
    if sys.platform == "win32":
        try:
            start(gui="edgechromium")
            return
        except Exception as exc:
            print(f"[Vistle] Edge WebView2 unavailable ({exc}). Falling back.")
    start()


class VistleApi:
    """Methods the page calls. Names match the product contract."""

    def __init__(self, enrollment, settings):
        self._enrollment = enrollment
        self._settings = settings
        self._lock = threading.RLock()
        self._hidden = self._taking = False
        self._timeout = None
        self._generation = 0
        self._shortcut_timer = None
        self._shortcut_generation = 0

    def begin_shortcut(self):
        """Suspend voice matching only. Keyboard events stay in the focused dialog."""
        with self._lock:
            engine = self._settings.engine
            if (self._hidden or self._taking or self._shortcut_timer or self._settings.calibration.active
                    or (engine and engine.is_calibrating)):
                return {"ok": False, "error": "Finish the current recording or test first."}
            if engine:
                engine.suspend_for_calibration()
            self._shortcut_generation += 1
            token = self._shortcut_generation
            # Recover even if the webview stops responding.
            self._shortcut_timer = threading.Timer(60, self.end_shortcut, args=(token,))
            self._shortcut_timer.daemon = True
            self._shortcut_timer.start()
            return {"ok": True, "token": token}

    def end_shortcut(self, token):
        with self._lock:
            if self._shortcut_timer and token == self._shortcut_generation:
                self._shortcut_timer.cancel()
                self._shortcut_timer = None
                if self._settings.engine:
                    self._settings.engine.resume_after_calibration()
            return {"ok": True}

    def list_phrases(self):
        return self._settings.list_phrases()

    def toggle_phrase(self, phrase_id):
        return self._settings.toggle_phrase(phrase_id)

    def delete_phrase(self, phrase_id):
        return self._settings.delete_phrase(phrase_id)

    def update_phrase(self, phrase_id, name=None, hotkey=None, spoken=None):
        return self._settings.update_phrase(phrase_id, name=name, hotkey=hotkey, spoken=spoken)

    def get_status(self):
        return self._settings.get_status()

    def set_listening(self, on):
        with self._lock:
            if self._shortcut_timer or self._taking or self._settings.calibration.active:
                return {"ok": False, "error": "Finish the recording or test first."}
            return self._settings.set_listening(bool(on))

    def get_start_view(self):
        return {"ok": True, "view": _state.get("start_view") or "hub"}

    def get_platform(self):
        return {"ok": True, "platform": sys.platform}

    def get_version(self):
        from vistle import __build__, __display_version__, __version__
        return {
            "ok": True,
            "version": __version__,
            "build": __build__,
            "display_version": __display_version__,
            "platform": sys.platform,
        }

    def setup_draft(self, data=None):
        """Remember only first-run text and the selected preset, never permission or voice data."""
        from vistle.config import APPDATA_DIR
        path = Path(APPDATA_DIR) / "setup.json"
        with self._lock:
            if data is None:
                try:
                    draft = json.loads(path.read_text(encoding="utf8"))
                except (OSError, ValueError):
                    draft = None
                return {"ok": True, "draft": draft}
            if data:
                clean = {k: str(data.get(k, ""))[:100] for k in ("key", "name", "spoken", "hotkey")}
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(clean), encoding="utf8")
                os.replace(tmp, path)
            else:
                path.unlink(missing_ok=True)
            return {"ok": True}

    def validate_shortcut(self, name, spoken, hotkey):
        from vistle.ui.enrollment_gui import unknown_keys
        if not all(str(v or "").strip() for v in (name, spoken, hotkey)):
            return {"ok": False, "error": "Enter a name, phrase and shortcut."}
        invalid = unknown_keys(hotkey)
        if invalid or any(not k.strip() for k in hotkey.split("+")):
            return {"ok": False, "error": "Use supported keys joined by +, for example ctrl+shift+k."}
        phrases = self._settings.list_phrases()["phrases"]
        if any(p["phrase"].strip().casefold() == spoken.strip().casefold() for p in phrases):
            return {"ok": False, "error": "That phrase is already in use. Try different words."}
        return {"ok": True}

    def request_accessibility(self):
        from vistle.hotkey import accessibility_trusted
        return {"ok": True, "accessibility": sys.platform != "darwin" or accessibility_trusted(prompt=True)}

    def check_microphone(self):
        """Probe the actual input stream only on request. Don't stop a shared stream."""
        from vistle.calibration import mic_error_message
        with self._lock:
            cap = self._enrollment.audio_capture
            if not cap.is_running:
                try:
                    cap.start()
                    cap.stop()
                except Exception as exc:
                    return {"ok": False, "error": mic_error_message(exc)}
            return {"ok": True}

    def start_enrollment(self):
        with self._lock:
            if self._shortcut_timer or self._settings.calibration.active or self._hidden:
                return {"ok": False, "error": "Finish the current test first."}
            if self._enrollment.session.is_recording:
                return self._enrollment.start_enrollment()
            engine = self._settings.engine
            if engine and getattr(engine, "_is_paused", False):
                return {"ok": False, "error": "Finish dictation before recording."}
            if engine:
                engine.suspend_for_calibration()
            self._taking = True
            try:
                result = self._enrollment.start_enrollment()
                if not result.get("recording"):
                    self._release_take()
                else:
                    self._timeout = threading.Timer(12, self._expire_take, args=(self._generation,))
                    self._timeout.daemon = True
                    self._timeout.start()
                return result
            except Exception:
                self._release_take()
                raise

    def _expire_take(self, generation):
        with self._lock:
            if generation == self._generation:
                self.cancel_sample()

    def _release_take(self):
        if not self._taking:
            return
        self._taking = False
        self._generation += 1
        if self._timeout:
            self._timeout.cancel()
            self._timeout = None
        engine = self._settings.engine
        cap = self._enrollment.audio_capture
        try:
            if cap.is_running and not (engine and engine.wants_mic()):
                cap.stop()
        finally:
            if engine:
                engine.resume_after_calibration()

    def sample_status(self):
        from vistle.calibration import meter
        session = self._enrollment.session
        return {"ok": True, "recording": session.is_recording,
                "level": meter(getattr(session, "level", 0.0)), "count": session.recorded_count}

    def cancel_sample(self):
        with self._lock:
            try:
                self._enrollment.session.cancel_sample()
            finally:
                self._release_take()
            return self.sample_status()

    def stop_sample(self):
        with self._lock:
            try:
                return self._enrollment.stop_sample()
            finally:
                self._release_take()

    def discard_take(self, index):
        with self._lock:
            session = self._enrollment.session
            if self._taking or self._settings.calibration.active or not 0 <= index < session.recorded_count:
                return {"ok": False, "error": "Finish the recording or test first."}
            session.recorded_mfccs.pop(index)
            self._enrollment._calibrated_threshold = None
            return self.sample_status()

    def reset_enrollment(self):
        with self._lock:
            self.cancel_sample()
            return self._enrollment.reset_enrollment()

    def start_draft_test(self, spoken, phrase_id=None):
        from vistle.config import PhraseConfig, VistleConfig
        with self._lock:
            session = self._enrollment.session
            if self._shortcut_timer or self._hidden or self._taking or not session.is_complete:
                return {"ok": False, "error": "Finish all three recordings before testing."}
            draft = PhraseConfig(name="New shortcut", phrase=spoken,
                                 threshold=self._enrollment._calibrated_threshold or 2.85)
            if phrase_id:
                draft = next((p for p in VistleConfig.load().phrases if p.id == phrase_id), None)
                if not draft:
                    return {"ok": False, "error": "Shortcut no longer available."}
            return self._settings.calibration.start(None, draft=draft, templates=session.get_templates())

    def _hide(self):
        with self._lock:
            self._hidden = True
            self.end_shortcut(self._shortcut_generation)
            self.cancel_sample()
            self.cancel_calibration()

    def save_phrase(self, name, spoken, hotkey):
        with self._lock:
            check = self.validate_shortcut(name, spoken, hotkey)
            if not check["ok"]:
                return check
            try:
                result = self._enrollment.save_phrase(name, spoken, hotkey)
            except OSError:
                return {"ok": False, "error": "Could not save. Check free disk space and folder permissions, then try again."}
        if result.get("ok"):
            self._settings.config = self._enrollment.config
        return result

    def rerecord_phrase(self, phrase_id):
        # Re-record: new takes for an existing trigger; its on/off, sensitivity and keys stay.
        result = self._enrollment.rerecord_phrase(phrase_id)
        if result.get("ok"):
            self._settings.config = self._enrollment.config
        return result

    # Test my trigger. A dry run: the engine is suspended and no keys are pressed.
    def start_calibration(self, phrase_id):
        with self._lock:
            if self._shortcut_timer or self._hidden or self._taking:
                return {"ok": False, "error": "Finish recording first."}
            return self._settings.start_calibration(phrase_id)

    def poll_calibration(self):
        return self._settings.poll_calibration()

    def cancel_calibration(self):
        return self._settings.cancel_calibration()

    def update_soundalikes(self, phrase_id, reset=False):
        return self._settings.calibration.update_soundalikes(phrase_id, reset)

    def apply_calibration_nudge(self):
        return self._settings.apply_calibration_nudge()

    def close(self):
        self._hide()
        window = _state.get("window")
        if window is not None:
            try:
                window.hide()
            except Exception:
                try:
                    window.destroy()
                except Exception:
                    pass
        return {"ok": True}


def _cancel_calibration():
    """A hidden window must not leave a trigger test holding the mic and the engine."""
    settings = _state.get("settings")
    controller = getattr(settings, "calibration", None)
    if controller is not None and getattr(controller, "active", False):
        try:
            controller.cancel()
        except Exception as exc:
            print(f"[Vistle] Could not stop the trigger test: {exc}")


def reveal(view: str):
    """Show the already-running window on the hub or on calibration."""
    window = _state.get("window")
    if window is None:
        return False
    try:
        try:
            window.restore()  # un-minimise if needed
        except Exception:
            pass
        if _state.get("api"):
            _state["api"]._hidden = False
        window.show()
        window.evaluate_js(f"window.vistleShow && window.vistleShow({view!r})")
    except Exception as exc:
        print(f"[Vistle] Could not show window: {exc}")
        return False
    return True


def shutdown():
    if _state.get("api"):
        _state["api"]._hide()
    _cancel_calibration()
    window = _state.get("window")
    _state["quitting"] = True
    if window is None:
        return
    try:
        window.destroy()
    except Exception:
        pass
    _state["window"] = None


def reveal_or_launch(enrollment, view: str, on_config_changed=None):
    """
    If the tray already started the Edge loop, just show the window.
    A direct show() with no loop yet starts one and blocks until it closes.
    """
    with _lock:
        already = _state["started"]
    if already and _state.get("window") is not None:
        _state["enrollment"] = enrollment
        if _state.get("settings") is not None:
            _state["settings"].enrollment = enrollment
            _state["settings"].on_config_changed = on_config_changed or _state["settings"].on_config_changed
        reveal(view)
        return

    from vistle.ui.settings_gui import SettingsWindow

    settings = SettingsWindow(
        None,
        enrollment.audio_capture,
        enrollment.config,
        on_config_changed=on_config_changed or enrollment.on_config_changed,
        enrollment=enrollment,
    )
    launch(enrollment, settings, start_view=view)


def launch(enrollment, settings, start_view="hub", start_hidden=False):
    """Blocking. Call from the main thread. Returns when the window is destroyed."""
    import webview

    with _lock:
        if _state["started"]:
            reveal(start_view)
            return
        _state["started"] = True
        _state["start_view"] = start_view
        _state["enrollment"] = enrollment
        _state["settings"] = settings

    api = VistleApi(enrollment, settings)
    _state["api"] = api
    icon_name = "vistle.ico" if sys.platform == "win32" else "vistle.png"
    icon_path = Path(__file__).resolve().parent / "assets" / "icons" / icon_name
    window_kwargs = dict(
        js_api=api,
        width=980,
        height=720,
        min_size=(860, 620),
        background_color="#F7F5F0",
        # Only the sign-in launch (--background) starts hidden in the tray. A launch
        # from the installer, Start menu or a shortcut opens the window. On macOS a
        # hidden first window looks like a failed launch, so the hub always opens.
        hidden=bool(start_hidden) and sys.platform == "win32",
        text_select=True,
    )
    # pywebview accepts `icon`; older versions may not, so fall back cleanly.
    if icon_path.is_file():
        window_kwargs["icon"] = str(icon_path)
    try:
        window = webview.create_window("Vistle", _page_url(start_view), **window_kwargs)
    except TypeError:
        window_kwargs.pop("icon", None)
        window = webview.create_window("Vistle", _page_url(start_view), **window_kwargs)
    _state["window"] = window

    def _on_closing():
        api._hide()
        if _state.get("quitting"):
            return True
        try:
            window.hide()
        except Exception:
            pass
        return False

    window.events.closing += _on_closing

    try:
        _edge_or_default(webview.start)
    finally:
        with _lock:
            _state["started"] = False
            _state["window"] = None
