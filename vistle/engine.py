import sys
import time
import threading
import numpy as np
from typing import List, Dict, Callable, Optional
from vistle.audio import AudioCapture
from vistle.config import VistleConfig, PhraseConfig
from vistle.mfcc import MfccExtractor
from vistle.vad import VoiceActivityDetector
from vistle.template_store import TemplateStore
from vistle.spotter import evaluate as spot_phrase

POST_TEST_QUIET_S = 0.4   # quiet needed after "Test my trigger" before matching again
POST_TEST_MAX_S = 10.0    # never stay deaf longer than this after a test

class WakeWordEngine:
    """
    On-device spotter.
    1. VAD segments an utterance, keeping a short onset so fast phrases are intact.
    2. Clicks and long stretches of speech are refused before matching.
    3. Compare natural and normalized timing, then check local sound coverage.
    4. Reject a closer match to a soundalike explicitly taught by the user.
    Templates stay numerical. No audio is written.
    """
    def __init__(
        self,
        audio_capture: AudioCapture,
        config: VistleConfig,
        on_wake_detected: Optional[Callable[[PhraseConfig], None]] = None,
        on_status_change: Optional[Callable[[str], None]] = None
    ):
        self.audio_capture = audio_capture
        self.config = config
        self.on_wake_detected = on_wake_detected
        self.on_status_change = on_status_change

        self.mfcc_extractor = MfccExtractor()
        self.templates: Dict[str, List[np.ndarray]] = {}  # phrase_id -> list of MFCC templates
        self.ignored = {}
        self.avg_durations: Dict[str, float] = {}          # phrase_id -> average frame count
        # Adaptive loudness: thresholds follow the mic's noise floor.
        self.vad = VoiceActivityDetector(on_speech_segment=self._on_speech_detected, adaptive=True)

        self._is_listening = False
        self._is_paused = False
        # "Test my trigger" runs its own dry-run pipeline on the shared mic. While it
        # does, this engine must not match or fire anything (see suspend_for_calibration).
        self._calibrating = False
        # After a test, the phrase the user was saying may still be going. Until the
        # mic has been quiet for POST_TEST_QUIET_S, nothing reaches the VAD, so no
        # segment that began before the test ended can match (see _audio_callback).
        self._post_test_hold = False
        self._post_test_quiet = 0
        self._post_test_held = 0
        self._mic_was_running = True
        self._last_trigger_time = 0.0
        self.last_error: Optional[str] = None
        self._lock = threading.Lock()
        # Listening is wanted until the user turns it off. A failed start (mic busy
        # at launch, device unplugged) leaves this True so ensure_listening() can retry.
        self._stopped_by_user = not getattr(config, "start_listening_on_launch", True)
        # macOS reports "mic running somewhere" for Vistle's own stream too, so the
        # mic must really be released while paused for the resume signal to work.
        self.release_mic_on_pause = sys.platform == "darwin"
        self.last_frame_at = 0.0
        self._frames_seen = 0
        self._peak_rms = 0.0
        self._utterances = 0

        self.reload_phrases()

    def reload_phrases(self):
        """Reloads active phrases, their numerical templates, and timing baselines."""
        with self._lock:
            self.config = VistleConfig.load()
            self.templates.clear()
            self.ignored.clear()
            self.avg_durations.clear()

            for phrase in self.config.phrases:
                if phrase.enabled:
                    loaded, self.ignored[phrase.id] = TemplateStore.load_bank(phrase.id)
                    if loaded:
                        # Auto-upgrade any legacy 13-D templates to 39-D dynamic features
                        upgraded = []
                        for t in loaded:
                            if t.ndim == 2 and t.shape[1] == 13:
                                d = MfccExtractor.compute_deltas(t)
                                dd = MfccExtractor.compute_deltas(d)
                                t = np.hstack([t, d, dd]).astype(np.float32)
                            upgraded.append(t)
                        self.templates[phrase.id] = upgraded
                        frame_lens = [tmpl.shape[0] for tmpl in upgraded if tmpl.shape[0] > 0]
                        avg_f = float(np.mean(frame_lens)) if frame_lens else 80.0
                        self.avg_durations[phrase.id] = avg_f
                        print(f"[Vistle Engine] Loaded '{phrase.name}' ({len(upgraded)} templates, avg {avg_f:.0f} frames / ~{avg_f*10:.0f}ms)")
                    else:
                        print(f"[Vistle Engine] No template found for '{phrase.name}' ({phrase.id})")

    def _on_speech_detected(self, speech_samples: np.ndarray):
        """Called by VAD when speech ends. Applies multi-stage anti-false-positive filtering."""
        now = time.time()
        with self._lock:
            if not self._is_listening or self._is_paused or self._calibrating:
                return
            if (now - self._last_trigger_time) * 1000 < self.config.cooldown_ms:
                return

        # 1. Extract MFCC features
        query_mfcc = self.mfcc_extractor.extract(speech_samples)
        query_frames = query_mfcc.shape[0]
        if query_frames < 5:
            return

        self._utterances += 1
        print(f"[Vistle Engine] Heard utterance: {query_frames} frames (~{query_frames * 10}ms)")

        best_match: Optional[PhraseConfig] = None
        best_distance = float("inf")

        with self._lock:
            enabled_phrases = [p for p in self.config.phrases if p.enabled and p.id in self.templates]
            templates_snapshot = {p.id: list(self.templates.get(p.id, [])) for p in enabled_phrases}
            ignored = dict(self.ignored)
            durations_snapshot = dict(self.avg_durations)

        if not enabled_phrases:
            print("[Vistle Engine] No enabled phrases loaded in engine.")
            return

        for phrase in enabled_phrases:
            phrase_templates = templates_snapshot.get(phrase.id, [])
            avg_duration = durations_snapshot.get(phrase.id, 80.0)
            examples = ignored.get(phrase.id)
            result = spot_phrase(query_mfcc, phrase_templates, phrase.threshold, avg_duration,
                                 **({"ignored": examples} if examples else {}))
            print(
                f"[Vistle Engine] Phrase '{phrase.name}' {result.reason} "
                f"distance {result.distance:.3f} (thresh {phrase.threshold:.2f}, "
                f"enrolled ~{avg_duration:.0f}f, heard {query_frames}f)"
            )
            if result.accept and result.distance < best_distance:
                best_distance = result.distance
                best_match = phrase

        if best_match is not None:
            with self._lock:
                # Scoring runs outside the lock. Ignore a result invalidated by
                # pausing, training, editing or disabling the shortcut.
                if (not self._is_listening or self._is_paused or self._calibrating
                        or not best_match.enabled or not any(
                            p is best_match for p in self.config.phrases)):
                    return
                self._last_trigger_time = now
            print(f"🎯 [Vistle Engine] TRIGGERED: '{best_match.name}' (distance: {best_distance:.3f})")
            if self.on_wake_detected:
                try:
                    self.on_wake_detected(best_match)
                except Exception as e:
                    print(f"[Vistle Engine] Error in wake handler: {e}")

    def _audio_callback(self, samples: np.ndarray):
        self.last_frame_at = time.monotonic()
        self._frames_seen += 1
        if len(samples):
            rms = float(np.sqrt(np.mean((samples - np.mean(samples)) ** 2)))
            if rms > self._peak_rms:
                self._peak_rms = rms
        if self._is_listening and not self._is_paused and not self._calibrating:
            if self._post_test_hold and not self._post_test_check(samples, rms if len(samples) else 0.0):
                return
            self.vad.process(samples)

    def _post_test_check(self, samples: np.ndarray, rms: float) -> bool:
        """True once the hold after a test is over. Speech that was going when the
        test ended is dropped, not cut into a segment; matching starts again only
        after POST_TEST_QUIET_S of quiet (the VAD's own end-of-phrase rule), or
        POST_TEST_MAX_S as a failsafe for a room that never goes quiet."""
        with self._lock:
            if not self._post_test_hold:
                return True
            n = len(samples)
            self._post_test_held += n
            if rms < self.vad.speech_threshold:
                self._post_test_quiet += n
            else:
                self._post_test_quiet = 0
            sr = self.vad.sample_rate
            if (self._post_test_quiet >= POST_TEST_QUIET_S * sr
                    or self._post_test_held >= POST_TEST_MAX_S * sr):
                self._post_test_hold = False
                self.vad.reset()
            return False

    def has_enabled_phrases(self) -> bool:
        with self._lock:
            return any(p.enabled and p.id in self.templates for p in self.config.phrases)

    def ensure_listening(self) -> bool:
        """Start listening if the user has not turned it off and it is not running.

        Called after a trigger is saved and by the tray's watchdog, so a mic that
        was busy at launch does not leave the app deaf for the rest of the session.
        Returns True when the engine is listening afterwards.
        """
        if self._stopped_by_user:
            return self.is_listening
        if self._is_listening:
            if not self._is_paused and not self.audio_capture.is_running:
                return self._reopen_mic()
            return self.is_listening
        if not self.has_enabled_phrases():
            return False
        print("[Vistle Engine] Not listening although triggers exist; starting.")
        self.start()
        return self.is_listening

    def _reopen_mic(self) -> bool:
        """Listening is wanted but the mic is closed (a failed reopen, a dead stream).
        Try to open it again. Returns True when the mic is running afterwards."""
        self.audio_capture.add_callback(self._audio_callback)
        try:
            self.audio_capture.start()
        except Exception as e:
            self.last_error = str(e)
            print(f"[Vistle Engine] Mic still unavailable: {e}")
            return False
        self.last_error = None
        print("[Vistle Engine] Mic reopened")
        if self.on_status_change:
            self.on_status_change("Listening")
        return True

    def follow_default_mic(self) -> bool:
        """If Vistle follows the system default mic and the user switched it (AirPods,
        a headset, a USB mic), reopen on the new one. Only while listening and not
        paused, so a dictation in progress is never interrupted. Called by the tray's
        watchdog. Returns True when it switched."""
        cap = self.audio_capture
        if self._stopped_by_user or not self._is_listening or self._is_paused or self._calibrating:
            # Never swap the mic under a running "Test my trigger" either.
            return False
        if not cap.is_running or not getattr(cap, "default_changed", None) or not cap.default_changed():
            return False
        print("[Vistle Engine] Default microphone changed; switching to it.")
        cap.stop()
        # A new mic has its own noise floor: learn it again.
        self.vad.reset_floor()
        if hasattr(cap, "request_device_refresh"):
            cap.request_device_refresh()
        if self._reopen_mic():
            return True
        if self.on_status_change:
            self.on_status_change("Error")
        return False

    def health_line(self) -> str:
        peak, self._peak_rms = self._peak_rms, 0.0
        frames, self._frames_seen = self._frames_seen, 0
        age = (time.monotonic() - self.last_frame_at) if self.last_frame_at else -1.0
        floor = self.vad.noise_floor
        floor_txt = f"{floor:.4f}" if floor is not None else "warmup"
        return (
            f"[Vistle Health] listening={self._is_listening} paused={self._is_paused} "
            f"stopped_by_user={self._stopped_by_user} mic_running={self.audio_capture.is_running} "
            f"frames={frames} peak_rms={peak:.4f} last_frame_age={age:.1f}s "
            f"phrases_loaded={len(self.templates)} utterances={self._utterances} "
            f"calibrating={self._calibrating} "
            f"noise_floor={floor_txt} speech_thr={self.vad.speech_threshold:.4f} "
            f"silence_thr={self.vad.silence_threshold:.4f} last_error={self.last_error}"
        )

    def start(self):
        with self._lock:
            self._stopped_by_user = False
            # Already listening with a live mic: nothing to do. With a dead mic, go on
            # and open it again, so "start listening" is a real retry.
            if self._is_listening and not self._is_paused and self.audio_capture.is_running:
                return
            self._is_listening = True
            self._is_paused = False
            self.vad.reset()

        self.audio_capture.add_callback(self._audio_callback)
        if not self.audio_capture.is_running:
            try:
                self.audio_capture.start()
            except Exception as e:
                print(f"[Vistle Engine] Failed to start audio: {e}")
                self.last_error = str(e)
                self._is_listening = False
                self.audio_capture.remove_callback(self._audio_callback)
                if self.on_status_change:
                    self.on_status_change("Stopped")
                return
        self.last_error = None

        print("[Vistle Engine] Started listening")
        if self.on_status_change:
            self.on_status_change("Listening")

    def stop(self):
        with self._lock:
            self._stopped_by_user = True
            if not self._is_listening:
                return
            self._is_listening = False
            self._is_paused = False
            self.vad.reset()

        self.audio_capture.remove_callback(self._audio_callback)
        if not self._calibrating and self.audio_capture.is_running:
            self.audio_capture.stop()
        print("[Vistle Engine] Stopped listening")
        if self.on_status_change:
            self.on_status_change("Stopped")

    def pause(self):
        with self._lock:
            self._is_paused = True
            self.vad.reset()
        if self.release_mic_on_pause:
            try:
                self.audio_capture.stop()
            except Exception as e:
                print(f"[Vistle Engine] Could not release the mic while paused: {e}")
        print("[Vistle Engine] Paused listening (mic freed for target app)")
        if self.on_status_change:
            self.on_status_change("Paused")

    def resume(self):
        with self._lock:
            self._is_paused = False
            self.vad.reset()
            self._last_trigger_time = time.time()
        if not self._is_listening:
            # The user turned listening off while the action was running.
            print("[Vistle Engine] Resumed, but listening is off")
            if self.on_status_change:
                self.on_status_change("Stopped")
            return
        if not self.audio_capture.is_running:
            try:
                self.audio_capture.start()
            except Exception as e:
                # Do not claim "Listening" while deaf. The tray watchdog calls
                # ensure_listening() every few seconds, which retries the mic.
                print(f"[Vistle Engine] Failed to reopen the mic on resume: {e}")
                self.last_error = str(e)
                if self.on_status_change:
                    self.on_status_change("Error")
                return
            self.last_error = None
        print("[Vistle Engine] Resumed listening")
        if self.on_status_change:
            self.on_status_change("Listening")

    # ---- "Test my trigger" (vistle/calibration.py) ----

    def suspend_for_calibration(self):
        """Stop matching and firing while a dry-run test uses the shared mic.

        The mic stream and the listening state are left exactly as they are, so
        PortAudio is never opened twice and nothing has to be re-opened afterwards.
        """
        with self._lock:
            self._calibrating = True
            self._mic_was_running = bool(self.audio_capture.is_running)
            self.vad.reset()
        print("[Vistle Engine] Trigger test running: matching is off, no keys will be pressed")

    def resume_after_calibration(self):
        """Undo suspend_for_calibration(). The phrase the user may still be saying
        must not fire: the VAD's open segment is dropped and the engine holds off
        until the mic has been quiet (see _post_test_check), so only speech that
        starts after the test can trigger. If the test reopened a mic the engine had
        lost, the tray is told it is listening again."""
        with self._lock:
            if not self._calibrating:
                return
            self._calibrating = False
            self.vad.reset()
            self._post_test_hold = True
            self._post_test_quiet = 0
            self._post_test_held = 0
            self._last_trigger_time = time.time()
            recovered = self.is_listening and (not self._mic_was_running or self.last_error is not None)
            if recovered:
                self.last_error = None
        print("[Vistle Engine] Trigger test finished: matching is back to its previous state")
        if recovered and self.on_status_change:
            self.on_status_change("Listening")

    @property
    def is_calibrating(self) -> bool:
        return self._calibrating

    def wants_mic(self) -> bool:
        """True when listening needs the mic open right now (on, and not paused with
        the mic released for another app)."""
        if not self._is_listening:
            return False
        return not (self._is_paused and self.release_mic_on_pause)

    @property
    def is_listening(self) -> bool:
        """True only while listening is wanted, not paused, and the mic is really open."""
        return self._is_listening and not self._is_paused and self.audio_capture.is_running
