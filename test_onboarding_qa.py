"""Simulate the desktop onboarding bridge without hardware or real shortcuts.

Run with python test_onboarding_qa.py. test_calibration supplies a temporary
VISTLE_DATA_DIR before importing Vistle, the fake capture, and synthetic voice.
"""

import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import test_calibration as T
from vistle import config, template_store
from vistle.config import VistleConfig
from vistle.template_store import TemplateStore
from vistle.ui import host
from vistle.ui.enrollment_gui import EnrollmentWindow
from vistle.ui.settings_gui import SettingsWindow


class OnboardingQA(unittest.TestCase):
    def setUp(self):
        # Redirect even when a test runner already imported vistle.config.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        templates = os.path.join(directory.name, "templates")
        for overrides in (
            patch.multiple(config, APPDATA_DIR=directory.name,
                           CONFIG_PATH=os.path.join(directory.name, "config.json"),
                           TEMPLATES_DIR=templates),
            patch.object(template_store, "TEMPLATES_DIR", templates),
        ):
            overrides.start()
            self.addCleanup(overrides.stop)
        self.rng = np.random.default_rng(51)
        self.rig = T.Rig(listening=False)
        self.cap = self.rig.cap
        self.enroll = EnrollmentWindow(None, self.cap, VistleConfig.load())
        self.settings = SettingsWindow(None, self.cap, self.enroll.config, enrollment=self.enroll)
        self.settings.engine = self.rig.engine
        self.api = host.VistleApi(self.enroll, self.settings)
        self.addCleanup(self.api.reset_enrollment)
        self.addCleanup(self.api.cancel_calibration)

    def take(self):
        started = self.api.start_enrollment()
        self.assertTrue(started["ok"], started)
        self.cap.feed(np.concatenate([T.room(0.5, self.rng), T.say(T.PHRASE, self.rng),
                                      T.room(0.5, self.rng)]))
        result = self.api.stop_sample()
        self.assertTrue(result["ok"], result)
        return result

    def train(self):
        for _ in range(3):
            self.take()

    def test_permission_failure_then_retry(self):
        self.cap.fail_start = PermissionError("Microphone denied")
        self.assertFalse(self.api.start_enrollment()["ok"])
        self.assertFalse(self.enroll.session.is_recording)
        self.assertFalse(self.cap.callbacks)
        self.cap.fail_start = None
        self.assertEqual(self.take()["count"], 1)

    def test_microphone_probe_respects_existing_stream(self):
        self.cap.fail_start = PermissionError("Denied")
        self.assertFalse(self.api.check_microphone()["ok"])
        self.cap.fail_start = None
        self.assertTrue(self.api.check_microphone()["ok"])
        self.assertFalse(self.cap.is_running)
        self.rig.engine.start()
        self.assertTrue(self.api.check_microphone()["ok"])
        self.assertTrue(self.rig.engine.is_listening)

    def test_draft_only_restores_text(self):
        fields = dict(name="Search", spoken="Find it", key="spot", hotkey="ctrl+space")
        self.assertTrue(self.api.setup_draft(dict(fields, takes=[1, 2], permission=True))["ok"])
        reopened = host.VistleApi(self.enroll, self.settings)
        self.assertEqual(reopened.setup_draft()["draft"], fields)
        reopened.setup_draft({})
        self.assertIsNone(self.api.setup_draft()["draft"])

    def test_accessibility_denial_is_not_permission(self):
        with patch("vistle.hotkey.accessibility_trusted", return_value=False) as trust, \
                patch.object(host.sys, "platform", "darwin"):
            self.assertFalse(self.api.request_accessibility()["accessibility"])
            trust.assert_called_once_with(prompt=True)

    def test_bad_shortcut_before_permission(self):
        for keys in ("ctrl+missing-key", "ctrl++x", " "):
            self.assertFalse(self.api.validate_shortcut("Search", "Find it", keys)["ok"])
        self.assertTrue(self.api.validate_shortcut("Search", "Find it", "ctrl+space")["ok"])
        self.assertEqual(self.cap.starts, 0)

    def test_cancel_and_redo_preserve_other_takes(self):
        self.train()
        before = self.enroll.session.get_templates()
        self.assertFalse(self.api.discard_take(-1)["ok"])
        self.assertEqual(self.api.discard_take(1)["count"], 2)
        self.assertFalse(self.api.start_draft_test("Find it")["ok"])
        self.assertTrue(self.api.start_enrollment()["ok"])
        self.cap.feed(T.say(T.PHRASE, self.rng))
        self.assertTrue(self.api.sample_status()["recording"])
        self.assertEqual(self.api.cancel_sample()["count"], 2)
        self.assertFalse(self.cap.is_running)
        self.assertTrue(self.take()["ready"])
        after = self.enroll.session.get_templates()
        for retained in (before[0], before[2]):
            self.assertTrue(any(np.array_equal(retained, t) for t in after))

    def test_unsaved_draft_passes_without_keys_or_disk_writes(self):
        self.train()
        started = self.api.start_draft_test("Find it")
        self.assertTrue(started["ok"], started)
        self.assertFalse(self.api.start_enrollment()["ok"])
        self.cap.feed(T.test_stream([T.say(T.PHRASE, self.rng)], rng=self.rng))
        status = self.api.poll_calibration()
        self.assertFalse(status["active"])
        self.assertEqual(status["result"]["status"], "pass")
        self.assertFalse(self.rig.fired)
        self.assertFalse(self.rig.engine.is_calibrating)
        self.assertFalse(self.cap.is_running)
        self.assertFalse(VistleConfig.load().phrases)
        self.assertFalse(os.listdir(config.TEMPLATES_DIR))

    def test_silence_does_not_count(self):
        self.assertTrue(self.api.start_enrollment()["ok"])
        self.cap.feed(np.zeros(T.SR, dtype=np.float32))
        result = self.api.stop_sample()
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["count"], 0)
        self.assertEqual(self.take()["count"], 1)

    def test_save_rejects_partial_training(self):
        self.take()
        self.assertFalse(self.api.save_phrase("Search", "Find it", "ctrl+space")["ok"])
        self.assertEqual(VistleConfig.load().phrases, [])

    def test_training_cannot_fire_an_existing_phrase(self):
        T.add_trigger()
        self.rig.engine.reload_phrases()
        self.rig.engine.start()
        self.take()
        self.assertFalse(self.rig.fired)
        self.api.reset_enrollment()
        self.assertFalse(self.rig.engine.is_calibrating)
        self.assertTrue(self.rig.engine.is_listening)

    def test_stop_during_shared_test_cannot_leak_mic(self):
        trigger = T.add_trigger()
        self.rig.engine.reload_phrases()
        self.rig.engine.start()
        self.assertTrue(self.api.start_calibration(trigger.id)["ok"])
        with patch("vistle.hotkey.accessibility_trusted", return_value=True):
            result = self.api.set_listening(False)
            self.api.cancel_calibration()
            if not result["ok"]:
                # A busy bridge may decline the first stop. Retry after the test.
                self.assertTrue(self.api.set_listening(False)["ok"])
        self.assertFalse(self.rig.engine.is_listening)
        self.assertFalse(self.cap.is_running)

    def test_stop_during_matching_suppresses_inflight_action(self):
        T.add_trigger()
        self.rig.engine.reload_phrases()
        self.rig.engine.start()

        def pause_before_returning(*args):
            self.rig.engine.stop()
            return T.SpotResult(True, 1.0, "simulated")

        with patch("vistle.engine.spot_phrase", side_effect=pause_before_returning) as match:
            self.rig.engine._on_speech_detected(T.say(T.PHRASE, self.rng))
        match.assert_called_once()
        self.assertFalse(self.rig.fired)

    def test_close_releases_capture_mid_recording(self):
        with patch.dict(host._state, window=None, settings=self.settings, enrollment=self.enroll):
            self.assertTrue(self.api.start_enrollment()["ok"])
            self.cap.feed(T.say(T.PHRASE, self.rng))
            self.api.close()
        self.assertFalse(self.enroll.session.is_recording)
        self.assertFalse(self.cap.callbacks)
        self.assertFalse(self.cap.is_running)
        self.assertFalse(self.rig.engine.is_calibrating)

    def test_invalid_key_does_not_lose_takes(self):
        self.train()
        self.assertFalse(self.api.save_phrase("Search", "Find it", "ctrl+missing-key")["ok"])
        self.assertFalse(VistleConfig.load().phrases)
        self.assertTrue(self.api.save_phrase("Search", "Find it", "ctrl+space")["ok"])
        loaded = VistleConfig.load().phrases
        self.assertEqual(len(loaded), 1)
        self.assertEqual(len(TemplateStore.load(loaded[0].id)), 3)

    def test_duplicate_spoken_phrase_cannot_replace_another_action(self):
        old = T.add_trigger(name="Search", spoken="Find it")
        self.api.list_phrases()
        self.train()
        self.assertFalse(self.api.save_phrase("Launcher", " FIND IT ", "ctrl+space")["ok"])
        self.assertEqual([x.id for x in VistleConfig.load().phrases], [old.id])
        self.assertIsNotNone(TemplateStore.load(old.id))

    def test_same_label_different_spoken_phrase_preserves_old_action(self):
        old = T.add_trigger(name="Search", spoken="Find it")
        self.api.list_phrases()
        self.train()
        self.assertTrue(self.api.save_phrase("Search", "Web search", "ctrl+space")["ok"])
        self.assertEqual(len(VistleConfig.load().phrases), 2)
        self.assertIsNotNone(TemplateStore.load(old.id))

    def test_failed_config_commit_cannot_report_success(self):
        self.train()
        replace = os.replace

        def fail_commit(src, dst):
            if os.fspath(dst) == config.CONFIG_PATH:
                raise OSError("Simulated disk full")
            return replace(src, dst)

        with patch.object(os, "replace", side_effect=fail_commit):
            result = self.api.save_phrase("Search", "Find it", "ctrl+space")
        self.assertFalse(result["ok"], result)
        self.assertFalse(VistleConfig.load().phrases)
        self.assertTrue(self.api.save_phrase("Search", "Find it", "ctrl+space")["ok"])
        self.assertEqual(len(VistleConfig.load().phrases), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
