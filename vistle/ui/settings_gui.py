"""Trigger dashboard. The window is the same warm-light page as calibration."""

import sys

from vistle.audio import AudioCapture
from vistle.calibration import CalibrationController
from vistle.config import VistleConfig
from vistle.template_store import TemplateStore
from vistle.ui.enrollment_gui import EnrollmentWindow, _watch_target, unknown_keys


def _phrase_payload(phrase):
    return {
        "id": phrase.id,
        "name": phrase.name,
        "phrase": phrase.phrase,
        "hotkey_spec": phrase.hotkey_spec or "",
        "enabled": bool(phrase.enabled),
        "threshold": float(phrase.threshold) if phrase.threshold is not None else 2.85,
        "action_type": phrase.action_type or "hotkey",
    }


class SettingsWindow:
    """
    Hub of saved triggers.
    Phrase changes go through list / toggle / delete / update, which the page calls.
    """

    def __init__(self, parent, audio_capture: AudioCapture, config: VistleConfig, on_config_changed=None, enrollment: EnrollmentWindow = None):
        self.audio_capture = audio_capture
        self.config = config
        self.on_config_changed = on_config_changed
        self.engine = None  # set by TrayApp so the page can show live status
        # "Test my trigger": dry run on the shared mic; the engine is suspended meanwhile.
        self.calibration = CalibrationController(
            audio_capture,
            engine_getter=lambda: self.engine,
            on_config_changed=self._calibration_config_changed,
        )
        self.enrollment = enrollment or EnrollmentWindow(
            parent,
            audio_capture,
            config,
            on_phrase_saved=self._on_phrase_saved,
            on_config_changed=on_config_changed,
        )

    def _on_phrase_saved(self, phrase):
        self.config = VistleConfig.load()
        self.enrollment.config = self.config
        if self.on_config_changed:
            self.on_config_changed()

    def _calibration_config_changed(self):
        self._reload()
        if self.on_config_changed:
            self.on_config_changed()

    # ---- Test my trigger (the page calls these) ----

    def start_calibration(self, phrase_id):
        return self.calibration.start(phrase_id)

    def poll_calibration(self):
        return self.calibration.poll()

    def cancel_calibration(self):
        return self.calibration.cancel()

    def apply_calibration_nudge(self):
        return self.calibration.apply_recommendation()

    def show(self):
        from vistle.ui.host import reveal_or_launch
        reveal_or_launch(self.enrollment, "hub", on_config_changed=self.on_config_changed)

    def _reload(self):
        self.config = VistleConfig.load()
        if self.enrollment is not None:
            self.enrollment.config = self.config
        return self.config

    def list_phrases(self):
        config = self._reload()
        return {"ok": True, "phrases": [_phrase_payload(p) for p in config.phrases]}

    def toggle_phrase(self, phrase_id):
        config = self._reload()
        found = None
        for phrase in config.phrases:
            if phrase.id == phrase_id:
                phrase.enabled = not bool(phrase.enabled)
                found = phrase
                break
        if found is None:
            return {"ok": False, "error": "Trigger not found"}
        config.save()
        self.config = config
        if self.on_config_changed:
            self.on_config_changed()
        return {"ok": True, "phrase": _phrase_payload(found), "phrases": [_phrase_payload(p) for p in config.phrases]}

    def delete_phrase(self, phrase_id):
        config = self._reload()
        before = len(config.phrases)
        config.phrases = [p for p in config.phrases if p.id != phrase_id]
        if len(config.phrases) == before:
            return {"ok": False, "error": "Trigger not found"}
        config.save()
        TemplateStore.delete(phrase_id)
        self.config = config
        if self.on_config_changed:
            self.on_config_changed()
        return {"ok": True, "phrases": [_phrase_payload(p) for p in config.phrases]}

    def update_phrase(self, phrase_id, name=None, hotkey=None, spoken=None):
        config = self._reload()
        found = None
        for phrase in config.phrases:
            if phrase.id == phrase_id:
                if name is not None and str(name).strip():
                    phrase.name = str(name).strip()
                if spoken is not None and str(spoken).strip():
                    phrase.phrase = str(spoken).strip()
                if hotkey is not None and str(hotkey).strip():
                    bad = unknown_keys(hotkey)
                    if bad:
                        return {"ok": False, "error": f"Vistle can't press: {', '.join(bad)}"}
                    phrase.hotkey_spec = str(hotkey).strip()
                name_or_key = any(v is not None and str(v).strip() for v in (name, hotkey))
                if name_or_key and (phrase.action_type or "hotkey") == "hotkey":
                    # Keep the watch target in step with the new name/shortcut, the
                    # same way calibration sets it (only Wispr Flow triggers get one).
                    w = _watch_target(phrase.name, phrase.hotkey_spec)
                    phrase.process_name = w
                    phrase.window_title = w
                found = phrase
                break
        if found is None:
            return {"ok": False, "error": "Trigger not found"}
        config.save()
        self.config = config
        if self.on_config_changed:
            self.on_config_changed()
        return {"ok": True, "phrase": _phrase_payload(found), "phrases": [_phrase_payload(p) for p in config.phrases]}

    def get_status(self):
        engine = self.engine
        if engine is None:
            return {"ok": False, "error": "Engine not attached"}
        enabled = len([p for p in self.config.phrases if p.enabled])
        last_error = str(getattr(engine, "last_error", "") or "")
        if getattr(engine, "is_calibrating", False):
            state = "testing"
        elif engine.is_listening:
            state = "listening"
        elif getattr(engine, "_is_listening", False) and getattr(engine, "_is_paused", False):
            state = "paused"
        elif last_error:
            state = "error"
        else:
            state = "stopped"
        err_low = last_error.lower()
        perm_denied = bool(
            state == "error"
            and any(tok in err_low for tok in ("permission", "denied", "not authorized", "access"))
        )
        result = {
            "ok": True,
            "state": state,
            "phrases": enabled,
            "platform": sys.platform,
            "permission_denied": perm_denied,
        }
        if sys.platform == "darwin":
            try:
                from vistle.hotkey import accessibility_trusted
                result["accessibility"] = bool(accessibility_trusted(prompt=False))
            except Exception:
                result["accessibility"] = False
        return result

    def set_listening(self, on):
        engine = self.engine
        if engine is None:
            return {"ok": False, "error": "Engine not attached"}
        if on:
            if getattr(engine, "_is_paused", False) and getattr(engine, "_is_listening", False):
                engine.resume()
            else:
                engine.start()
        else:
            engine.stop()
        status = self.get_status()
        if on and status.get("state") == "error":
            status["error"] = "Vistle could not open the microphone."
        return status
