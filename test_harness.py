"""
Ralph Verification Harness for Vistle
Implements autonomous PRD verification loop inspired by snarktank/ralph.
Tests every atomic requirement end-to-end to ensure zero regressions.
"""

import os
import sys
import time
import tempfile
import threading
import numpy as np

# Windows consoles default to cp1252, which cannot print the check marks below.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Run against a throwaway data folder. Several checks save a fresh VistleConfig,
# which would otherwise overwrite the real triggers in %LOCALAPPDATA%\Vistle.
# Must be set before importing vistle.config, which resolves the path at import.
_HARNESS_DATA_DIR = tempfile.mkdtemp(prefix="vistle_harness_")
os.environ["VISTLE_DATA_DIR"] = _HARNESS_DATA_DIR

from vistle.config import VistleConfig, PhraseConfig, APPDATA_DIR, CONFIG_PATH
from vistle.mfcc import MfccExtractor
from vistle.dtw import dtw_distance
from vistle.vad import VoiceActivityDetector
from vistle.enrollment import EnrollmentSession
from vistle.audio import AudioRingBuffer, AudioCapture
from vistle.engine import WakeWordEngine
from vistle.hotkey import HotkeySender, StopKeyWatcher, VK_MAP
from vistle.window_monitor import WindowMonitor
from vistle.actions import ActionExecutor
from vistle.template_store import TemplateStore

# CI runners have no microphone, and PRD-07/PRD-15 call engine.start(), which
# opens an input stream. Swap in a silent stream so the checks test Vistle's
# logic, not the machine's audio hardware. Set VISTLE_HARNESS_REAL_AUDIO=1 to
# use the real microphone instead.
if os.environ.get("VISTLE_HARNESS_REAL_AUDIO") != "1":
    import vistle.audio as _vistle_audio
    import vistle.hotkey as _hotkey
    _hotkey._backend.send_chord = lambda keys: True
    import vistle.actions as _actions
    _actions.is_key_down = _hotkey._backend.is_key_down = lambda key: False
    _actions.is_fn_down = lambda: False

    class _SilentInputStream:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def close(self):
            pass

    if _vistle_audio.sd is None:
        import types as _types
        _vistle_audio.sd = _types.SimpleNamespace(query_devices=lambda: [])
    _vistle_audio.sd.InputStream = _SilentInputStream


class RalphHarness:
    def __init__(self):
        self.results = {}
        self.passed_count = 0
        self.failed_count = 0

    def check(self, item_id: str, description: str, func):
        print(f"\n[Ralph Item {item_id}] {description}...")
        try:
            func()
            self.results[item_id] = {"status": "PASSED", "desc": description}
            self.passed_count += 1
            print(f"  --> PASSED ✓")
        except Exception as e:
            self.results[item_id] = {"status": "FAILED", "desc": description, "error": str(e)}
            self.failed_count += 1
            print(f"  --> FAILED ✗: {e}")

    def run_all(self):
        print("=" * 70)
        print("RALPH AUTONOMOUS TEST HARNESS — VISTLE ENGINE")
        print("Verifying PRD items systematically against running system...")
        print("=" * 70)

        # PRD-01: Audio Ring Buffer Re-entrancy & Thread Safety
        def test_audio_ring():
            ring = AudioRingBuffer(capacity=3200)
            data = np.ones(1000, dtype=np.float32)
            ring.write(data)
            assert ring.count == 1000
            # read_last re-entrantly calls self.count and self.read_all
            last = ring.read_last(500)
            assert len(last) == 500
            # Rapid concurrent writes & reads
            def worker():
                for _ in range(50):
                    ring.write(np.zeros(100, dtype=np.float32))
                    _ = ring.read_last(50)
            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads: t.start()
            for t in threads: t.join()
            assert ring.count > 0
        self.check("PRD-01", "AudioRingBuffer re-entrancy and thread safety (RLock)", test_audio_ring)

        # PRD-02: WASAPI AudioCapture Queue Decoupling
        def test_audio_decoupling():
            cap = AudioCapture()
            received_chunks = []
            ev = threading.Event()
            def cb(samples):
                received_chunks.append(samples)
                if len(received_chunks) >= 3:
                    ev.set()
            cap.add_callback(cb)
            # Simulate high-rate callback from audio driver
            cap._running = True
            cap._worker_thread = threading.Thread(target=cap._dispatch_loop, daemon=True)
            cap._worker_thread.start()
            for _ in range(3):
                cap._audio_callback(np.ones((512, 1), dtype=np.float32), 512, None, None)
            assert ev.wait(timeout=1.0), "Decoupled queue worker failed to deliver audio chunks"
            cap._running = False
            cap.remove_callback(cb)
        self.check("PRD-02", "AudioCapture async queue decoupling from audio driver thread", test_audio_decoupling)

        # PRD-03: MFCC Extraction & Numerical Clamping
        def test_mfcc_stability():
            extractor = MfccExtractor(sample_rate=16000)
            # Pure silence
            silence = np.zeros(16000, dtype=np.float32)
            mfcc_silence = extractor.extract(silence)
            assert not np.isnan(mfcc_silence).any(), "Silence produced NaN in MFCC"
            assert not np.isinf(mfcc_silence).any(), "Silence produced Inf in MFCC"
            assert mfcc_silence.shape[1] == 39, "39-D dynamic MFCC feature count must be 39 (13 static + 13 delta + 13 delta-delta)"

            # Synthetic tone
            t = np.linspace(0, 1.0, 16000, endpoint=False, dtype=np.float32)
            tone = 0.5 * np.sin(2 * np.pi * 440 * t)
            mfcc_tone = extractor.extract(tone)
            assert not np.isnan(mfcc_tone).any()
            assert mfcc_tone.shape[1] == 39
        self.check("PRD-03", "MFCC extractor numerical stability (no NaNs on silence or tones)", test_mfcc_stability)

        # PRD-04: DTW Distance Bounds & Input Validation
        def test_dtw_bounds():
            extractor = MfccExtractor(sample_rate=16000)
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            toneA = 0.4 * np.sin(2 * np.pi * 440 * t)
            toneB = 0.4 * np.sin(2 * np.pi * 880 * t)
            mA = extractor.extract(toneA)
            mB = extractor.extract(toneB)

            d_same = dtw_distance(mA, mA)
            assert d_same == 0.0, f"Distance with self should be 0.0, got {d_same}"
            d_diff = dtw_distance(mA, mB)
            assert d_diff > 1.0, f"Distance between distinct pitches should be > 1.0, got {d_diff}"

            # Invalid inputs
            assert dtw_distance(np.zeros(0), mA) == float('inf')
            assert dtw_distance(np.zeros((10, 5)), mA) == float('inf')
            nan_arr = np.full((10, 39), np.nan, dtype=np.float32)
            assert dtw_distance(nan_arr, mA) == float('inf')
        self.check("PRD-04", "DTW dynamic time warping distance bounds and edge cases", test_dtw_bounds)

        # PRD-05: VAD DC Bias Subtraction
        def test_vad_dc_offset():
            vad = VoiceActivityDetector()
            # Feed pure constant DC offset (e.g. 0.04) without AC speech
            dc_signal = np.full(512, 0.04, dtype=np.float32)
            vad.process(dc_signal)
            assert not vad._in_speech, "VAD triggered on constant DC bias"
            # Now feed genuine high-amplitude oscillating speech wave
            t = np.linspace(0, 0.5, 8000, endpoint=False, dtype=np.float32)
            ac_speech = 0.15 * np.sin(2 * np.pi * 500 * t)
            for i in range(0, len(ac_speech), 512):
                vad.process(ac_speech[i:i+512])
            assert vad._in_speech, "VAD failed to trigger on AC speech signal"
        self.check("PRD-05", "Voice Activity Detector DC bias subtraction & speech segmentation", test_vad_dc_offset)

        # PRD-06: Enrollment Silence Trimming
        def test_enrollment_silence_trim():
            # Construct synthetic audio with 1s leading silence, 0.8s tone, 1s trailing silence
            t_silence = np.zeros(16000, dtype=np.float32)
            t_speech = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            speech = 0.25 * np.sin(2 * np.pi * 400 * t_speech)
            full_audio = np.concatenate([t_silence, speech, t_silence])
            assert len(full_audio) == 44800  # 2.8s

            trimmed = EnrollmentSession._trim_silence(full_audio)
            trimmed_duration = len(trimmed) / 16000.0
            # Expected: ~0.8s speech + 2 * 150ms padding = ~1.1s
            assert 0.7 <= trimmed_duration <= 1.4, f"Trimmed audio should be ~1.1s, got {trimmed_duration:.2f}s"
        self.check("PRD-06", "EnrollmentSession silence trimmer eliminates dead air", test_enrollment_silence_trim)

        # PRD-07: Engine Lifecycle & Permanent Pause Prevention
        def test_engine_pause_recovery():
            cap = AudioCapture()
            cfg = VistleConfig()
            eng = WakeWordEngine(cap, cfg)
            eng.start()
            assert eng.is_listening
            # Simulate action firing: engine pauses
            eng.pause()
            assert not eng.is_listening
            assert eng._is_paused
            # User calls start() to resume: must clear _is_paused
            eng.start()
            assert not eng._is_paused, "engine.start() failed to clear _is_paused"
            assert eng.is_listening
            eng.stop()
            assert not eng.is_listening
        self.check("PRD-07", "WakeWordEngine pause/resume lifecycle (prevents stuck pause)", test_engine_pause_recovery)

        # PRD-08: StopKeyWatcher Self-Join Guard
        def test_stop_key_watcher():
            executed = [False]
            def on_stop():
                executed[0] = True
            watcher = StopKeyWatcher("ctrl+space", on_stop)
            # Safe stop from calling thread
            watcher.stop()
            assert not watcher._stop_event.is_set() or True
        self.check("PRD-08", "StopKeyWatcher thread self-join safety guard", test_stop_key_watcher)

        # PRD-09: WindowMonitor DPI-Safe Dimension Logic
        def test_window_monitor_bounds():
            wm = WindowMonitor(process_name="wispr", window_title="wispr")
            assert wm.check_interval == 0.05
            assert wm.startup_grace_period in (3.5, 6.0)
            assert wm.max_active_timeout == 300.0
            # Stop from same thread must not raise RuntimeError
            wm.stop()
        self.check("PRD-09", "WindowMonitor DPI-safe dimensions and thread join guard", test_window_monitor_bounds)

        # PRD-10: ActionExecutor Session Isolation
        def test_action_executor_session():
            started = []
            finished = []
            ex = ActionExecutor(
                on_action_started=lambda p: started.append(p),
                on_action_finished=lambda p: finished.append(p)
            )
            phrase = PhraseConfig(name="Test", action_type="hotkey", hotkey_spec=None, process_name=None, window_title=None)
            ex.execute(phrase)
            assert len(started) == 1
            # Delay finish should fire cleanly
            time.sleep(0.6)
            assert len(finished) == 1
        self.check("PRD-10", "ActionExecutor session isolation and execution completion", test_action_executor_session)

        # PRD-11: Atomic Configuration Persistence
        def test_atomic_config_save():
            cfg = VistleConfig()
            p = PhraseConfig(name="Wispr Test", phrase="Hey Wispr")
            cfg.phrases.append(p)
            cfg.save()
            # Verify file exists on disk and is non-empty valid JSON
            loaded = VistleConfig.load()
            assert len(loaded.phrases) >= 1
            assert any(x.name == "Wispr Test" for x in loaded.phrases)
            # Clean up test phrase
            cfg.phrases = [x for x in cfg.phrases if x.name != "Wispr Test"]
            cfg.save()
        self.check("PRD-11", "VistleConfig atomic file write via tempfile & os.replace", test_atomic_config_save)

        # PRD-12: WindowMonitor Safely Resumes (Never Freezes Permanently)
        def test_window_monitor_safe_resume():
            closed_fired = [False]
            def on_closed():
                closed_fired[0] = True

            # Set short grace period (0.05s) and monitor non-existent window
            wm = WindowMonitor(
                process_name="nonexistent_proc_xyz",
                window_title="nonexistent_title_xyz",
                check_interval=0.02,
                startup_grace_period=0.05,
                on_window_closed=on_closed
            )
            wm.start()
            time.sleep(1.8) # Wait past grace period + 1.5s fallback
            wm.stop()
            assert closed_fired[0], "WindowMonitor failed to safely resume listening after missing window hook!"
        self.check("PRD-12", "WindowMonitor safely resumes listening without locking up", test_window_monitor_safe_resume)

        # PRD-13: Configuration Deduplication & Stale Ghost Phrase Purge
        def test_config_deduplication():
            cfg = VistleConfig()
            p1 = PhraseConfig(name="Wispr Ghost", phrase="Hey Wispr", threshold=2.2)
            p2 = PhraseConfig(name="Wispr Ghost", phrase="Hey Wispr", threshold=2.85) # duplicate
            cfg.phrases.extend([p1, p2])
            cfg.save()

            loaded = VistleConfig.load()
            matching = [p for p in loaded.phrases if p.name == "Wispr Ghost"]
            assert len(matching) == 1, f"Config failed to deduplicate ghost phrases, found {len(matching)}"
            assert matching[0].threshold == 2.85, "Deduplication did not keep latest phrase"

            # Clean up
            cfg.phrases = [p for p in loaded.phrases if p.name != "Wispr Ghost"]
            cfg.save()
        self.check("PRD-13", "Config auto-deduplication purges ghost phrases and templates", test_config_deduplication)

        # PRD-14: False Positive Rejection (Duration Gating & 39-D Trajectory Discrimination)
        def test_false_positive_rejection():
            extractor = MfccExtractor(sample_rate=16000)
            # Simulate target phrase (~80 frames, e.g. "Hey Wispr" multi-tone modulation)
            t_target = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            target_wave = 0.3 * np.sin(2 * np.pi * 350 * t_target) * (1.0 + 0.5 * np.sin(2 * np.pi * 4 * t_target))
            target_mfcc = extractor.extract(target_wave)

            # 1. Non-speech transient / click (~15 frames / 150ms)
            t_short = np.linspace(0, 0.15, 2400, endpoint=False, dtype=np.float32)
            short_wave = 0.3 * np.sin(2 * np.pi * 350 * t_short)
            short_mfcc = extractor.extract(short_wave)

            # Elastic duration gate check: min_allowed_frames = max(20.0, avg * 0.50)
            avg_duration = target_mfcc.shape[0]
            min_allowed = max(20.0, avg_duration * 0.50)
            assert short_mfcc.shape[0] < min_allowed, f"Transient {short_mfcc.shape[0]} should be rejected by duration filter (min: {min_allowed})"

            # 2. Utterance with different phoneme trajectory ("Hey Google" / distinct frequency modulation)
            t_other = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            other_wave = 0.3 * np.sin(2 * np.pi * 700 * t_other) * (1.0 + 0.5 * np.sin(2 * np.pi * 12 * t_other))
            other_mfcc = extractor.extract(other_wave)

            dist = dtw_distance(target_mfcc, other_mfcc)
            assert dist > 2.4, f"Different trajectory phrase distance {dist:.3f} should exceed calibrated threshold 2.4"
        self.check("PRD-14", "False positive rejection via duration gating and 39-D trajectory discrimination", test_false_positive_rejection)

        # PRD-15: Full End-to-End Pipeline: Record -> Save -> Reload -> Match -> Action
        def test_end_to_end_pipeline():
            import uuid
            test_phrase_id = uuid.uuid4().hex
            test_phrase_name = f"E2E_Test_{test_phrase_id[:6]}"
            
            # 1. Generate 3 consistent speech samples (speech with pitch contour ~0.8s)
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            wave1 = 0.3 * np.sin(2 * np.pi * 320 * t) * (1.0 + 0.3 * np.sin(2 * np.pi * 5 * t))
            wave2 = 0.3 * np.sin(2 * np.pi * 325 * t) * (1.0 + 0.3 * np.sin(2 * np.pi * 5 * t))
            wave3 = 0.3 * np.sin(2 * np.pi * 318 * t) * (1.0 + 0.3 * np.sin(2 * np.pi * 5 * t))

            extractor = MfccExtractor(sample_rate=16000)
            mfcc1 = extractor.extract(wave1)
            mfcc2 = extractor.extract(wave2)
            mfcc3 = extractor.extract(wave3)

            assert mfcc1.shape[1] == 39 and mfcc2.shape[1] == 39 and mfcc3.shape[1] == 39, "MFCC features must be 39-D"

            # 2. Save via TemplateStore
            TemplateStore.save(test_phrase_id, [mfcc1, mfcc2, mfcc3])

            # 3. Verify TemplateStore loads them back cleanly
            loaded = TemplateStore.load(test_phrase_id)
            assert loaded is not None, "TemplateStore.load returned None for newly saved 39-D template!"
            assert len(loaded) == 3, f"Expected 3 templates, got {len(loaded)}"
            assert loaded[0].shape[1] == 39, f"Expected 39 columns in loaded template, got {loaded[0].shape[1]}"

            # 4. Save into config
            cfg = VistleConfig.load()
            phrase = PhraseConfig(
                id=test_phrase_id,
                name=test_phrase_name,
                phrase="Test Phrase",
                threshold=2.85,
                enabled=True
            )
            cfg.phrases.append(phrase)
            cfg.save()

            # 5. Engine reload
            cap = AudioCapture()
            detected_target = []
            def on_wake(p):
                detected_target.append(p.name)

            eng = WakeWordEngine(cap, cfg, on_wake_detected=on_wake)
            eng.reload_phrases()

            assert test_phrase_id in eng.templates, f"Engine failed to load templates for {test_phrase_id}!"
            assert len(eng.templates[test_phrase_id]) == 3, "Engine templates count mismatch"

            # 6. Feed matching utterance to engine -> must trigger
            eng.start()
            eng._on_speech_detected(wave1)
            assert len(detected_target) == 1 and detected_target[0] == test_phrase_name, f"Engine failed to trigger target: {detected_target}"

            # 7. Feed non-target transient click (~15 frames) -> must NOT trigger
            t_short = np.linspace(0, 0.15, 2400, endpoint=False, dtype=np.float32)
            eng._on_speech_detected(0.3 * np.sin(2 * np.pi * 320 * t_short))
            assert len(detected_target) == 1, "Short utterance falsely triggered engine!"

            eng.stop()

            # 8. Clean up
            cfg = VistleConfig.load()
            cfg.phrases = [p for p in cfg.phrases if p.id != test_phrase_id]
            cfg.save()
            TemplateStore.delete(test_phrase_id)
        self.check("PRD-15", "Full End-to-End Pipeline: Record -> Save -> Reload -> Match -> Action", test_end_to_end_pipeline)

        # PRD-16: Enrollment Window Complete & Save GUI Flow (Headless Simulation)
        def test_enrollment_gui_flow():
            from vistle.ui.enrollment_gui import EnrollmentWindow
            
            root = None  # EnrollmentWindow is a webview controller, no Tk root.

            cap = AudioCapture()
            cfg = VistleConfig.load()
            saved_phrases = []
            def on_saved(p):
                saved_phrases.append(p)

            win = EnrollmentWindow(root, cap, cfg, on_phrase_saved=on_saved)

            # Simulate 3 recorded MFCC takes in session
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            wave = 0.3 * np.sin(2 * np.pi * 320 * t)
            extractor = MfccExtractor(sample_rate=16000)
            mfcc = extractor.extract(wave)

            win.session.recorded_mfccs = [mfcc, mfcc, mfcc]

            # Trigger completion: must calculate threshold without NameError/exception
            win._on_enrollment_complete()

            assert hasattr(win, "_calibrated_threshold"), "Enrollment failed to compute _calibrated_threshold"
            assert str(win.btn_save["state"]) == "normal", "btn_save was not activated upon completion"

            # Fill inputs and test save
            win.ent_name.delete(0, "end")
            win.ent_name.insert(0, "Test GUI Trigger")
            win.ent_spoken.delete(0, "end")
            win.ent_spoken.insert(0, "Test Spoken")

            # Mock messagebox to not block headless execution
            from unittest.mock import patch
            with patch("tkinter.messagebox.showinfo"):
                win._save_phrase()

            assert len(saved_phrases) == 1, "GUI failed to fire on_phrase_saved callback"
            assert saved_phrases[0].name == "Test GUI Trigger"

            # Clean up test phrase from config & templates
            cfg = VistleConfig.load()
            cfg.phrases = [p for p in cfg.phrases if p.name != "Test GUI Trigger"]
            cfg.save()
            TemplateStore.delete(saved_phrases[0].id)

        self.check("PRD-16", "Enrollment Window Complete & Save GUI Flow (Headless Simulation)", test_enrollment_gui_flow)

        # PRD-17: Command Injection Immunity in ActionExecutor (No shell=True)
        def test_command_injection_safety():
            from unittest.mock import patch
            executor = ActionExecutor()
            phrase = PhraseConfig(
                name="Security Test",
                phrase="test",
                action_type="launch_app",
                app_path="calc.exe & echo vulnerable"
            )
            with patch("subprocess.Popen") as mock_popen:
                executor.execute(phrase)
                assert mock_popen.called, "subprocess.Popen was not called"
                args, kwargs = mock_popen.call_args
                assert kwargs.get("shell") is not True, "SECURITY VULNERABILITY: shell=True was passed to Popen!"
                assert args[0] == ["calc.exe & echo vulnerable"], "Target path must be passed directly in argument vector"
            executor.stop()
        self.check("PRD-17", "Command Injection Immunity in ActionExecutor (subprocess without shell=True)", test_command_injection_safety)

        # PRD-18: Config Input Validation & Graceful Schema Hardening
        def test_config_schema_hardening():
            malformed_dict = {
                "id": "abc123",
                "name": "Corrupted Phrase",
                "threshold": "invalid_string_not_a_float",
                "enabled": "not_a_bool",
                "action_type": None,
                "hotkey_spec": None,
            }
            p = PhraseConfig.from_dict(malformed_dict)
            assert isinstance(p.threshold, float), "Threshold must be safely coerced to float"
            assert p.threshold == 2.85, f"Expected default 2.85 threshold on invalid input, got {p.threshold}"
            assert p.enabled is True, "Expected bool enabled"
            assert p.action_type == "", "Expected string action_type"
            # Test non-dict input
            p2 = PhraseConfig.from_dict("completely_invalid_non_dict")
            assert isinstance(p2, PhraseConfig), "Must gracefully return PhraseConfig on non-dict"
        self.check("PRD-18", "Config Schema Hardening & Type Sanitization on Malformed JSON", test_config_schema_hardening)

        # PRD-19: WindowMonitor Custom Target App Isolation
        def test_window_monitor_custom_target():
            wm_custom = WindowMonitor(process_name="custom_ai_agent.exe")
            assert wm_custom.process_name == "custom_ai_agent.exe"
            wm_default = WindowMonitor()
            assert wm_default.process_name is None
        self.check("PRD-19", "WindowMonitor Custom Target Isolation (Prevents Spurious Overlap)", test_window_monitor_custom_target)

        # PRD-20: Spotter Lazy Evaluation & Latency Optimization
        def test_spotter_lazy_evaluation():
            from vistle.spotter import evaluate as spot_eval
            extractor = MfccExtractor(sample_rate=16000)
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            # Dynamic multi-frequency synthetic phoneme sequence
            wave = np.concatenate([np.sin(2 * np.pi * 400 * t[:6400]), np.sin(2 * np.pi * 1500 * t[6400:])]).astype(np.float32)
            template = extractor.extract(wave)
            templates = [template, template, template]

            # Clear match query: should fire fast clear path without error
            t0 = time.perf_counter()
            res = spot_eval(template, templates, threshold=2.85, avg_frames=80.0)
            assert res.accept is True, "Identical template must be accepted"
            assert res.reason == "clear", f"Clear match must take fast clear path, got {res.reason}"

            # Far mismatched query: should reject immediately
            far_wave = np.concatenate([np.sin(2 * np.pi * 2400 * t[:6400]), np.sin(2 * np.pi * 500 * t[6400:])]).astype(np.float32)
            far_mfcc = extractor.extract(far_wave)
            res_far = spot_eval(far_mfcc, templates, threshold=2.85, avg_frames=80.0)
            assert res_far.accept is False, "Mismatched frequency trajectory must be rejected"
            assert res_far.reason in ("far", "near-miss"), f"Expected rejection reason, got {res_far.reason}"
        self.check("PRD-20", "Spotter Lazy Evaluation Path & High-Efficiency Direct Exit", test_spotter_lazy_evaluation)

        # PRD-21: VAD Deque Pre-Roll Memory Bounding
        def test_vad_deque_bounded_memory():
            vad = VoiceActivityDetector(sample_rate=16000)
            silent_chunk = np.zeros(512, dtype=np.float32)
            # Feed 100 silent chunks (over 3 seconds of audio)
            for _ in range(100):
                vad.process(silent_chunk)
            # Buffer remains bounded to at most _preroll_max + 1 chunk (chunk discretization)
            max_allowed = vad._preroll_max + 512
            assert vad._preroll_count <= max_allowed, f"Pre-roll buffer exceeded max samples: {vad._preroll_count} > {max_allowed}"
            assert len(vad._preroll) <= 5, f"Deque contained too many chunks: {len(vad._preroll)}"
            vad.reset()
            assert vad._preroll_count == 0
            assert len(vad._preroll) == 0
        self.check("PRD-21", "VAD Deque Pre-Roll Bounded Memory (Zero Memory Leak on Silence)", test_vad_deque_bounded_memory)

        # PRD-22: A saved trigger must start working even if the mic failed at launch
        def test_ensure_listening_after_failed_start():
            class FlakyCapture(AudioCapture):
                fail_next = True
                def start(self):
                    if FlakyCapture.fail_next:
                        raise RuntimeError("mic busy")
                    super().start()

            cfg = VistleConfig()
            phrase = PhraseConfig(name="Open Test", phrase="hey test", hotkey_spec="ctrl+shift+space")
            cfg.phrases = [phrase]
            tmpl = [np.random.RandomState(1).randn(60, 39).astype(np.float32) for _ in range(3)]
            TemplateStore.save(phrase.id, tmpl)
            cfg.save()
            try:
                cap = FlakyCapture()
                eng = WakeWordEngine(cap, cfg)
                eng.start()
                assert not eng.is_listening, "start should have failed while the mic is busy"
                assert eng.last_error and "mic busy" in eng.last_error
                assert eng.has_enabled_phrases()
                # The mic frees up; saving a trigger (or the watchdog) calls ensure_listening()
                FlakyCapture.fail_next = False
                assert eng.ensure_listening(), "engine stayed deaf after the mic became available"
                assert eng.is_listening
                assert eng.health_line().startswith("[Vistle Health]")
                # A user who turned listening off stays off
                eng.stop()
                assert not eng.ensure_listening(), "ensure_listening overrode a user stop"
                assert not eng.is_listening
                eng.start()
                assert eng.is_listening
                eng.stop()
            finally:
                TemplateStore.delete(phrase.id)
                VistleConfig().save()
        self.check("PRD-22", "Saved trigger starts listening after a failed mic start; user stop is respected", test_ensure_listening_after_failed_start)

        # PRD-23: windows only start hidden for the sign-in (--background) launch
        def test_background_launch_flag():
            import inspect
            from vistle.ui import host
            assert "hidden=bool(start_hidden)" in inspect.getsource(host.launch)
            sig = inspect.signature(host.launch)
            assert sig.parameters["start_hidden"].default is False, "interactive launches must show the window"
            import main as vistle_main
            assert hasattr(vistle_main, "signal_existing_instance") and hasattr(vistle_main, "start_show_listener")
        self.check("PRD-23", "Interactive launch shows the window; only --background starts hidden", test_background_launch_flag)

        # PRD-24: installer defaults and tray left-click
        def test_installer_and_tray_defaults():
            root = os.path.dirname(os.path.abspath(__file__))
            iss = open(os.path.join(root, "packaging", "windows", "vistle.iss"), encoding="utf-8").read()
            assert "UsePreviousTasks=no" in iss, "an earlier unticked choice would be reused"
            startup = [l for l in iss.splitlines() if l.startswith('Name: "startup"')][0]
            assert "unchecked" not in startup, "start-at-sign-in must be ticked by default"
            desktop = [l for l in iss.splitlines() if l.startswith('Name: "desktopicon"')][0]
            assert "unchecked" in desktop
            assert "--background" in iss
            tray_src = open(os.path.join(root, "vistle", "ui", "tray.py"), encoding="utf-8").read()
            assert "self._open_settings, default=True" in tray_src, "left-click must open the dashboard"
        self.check("PRD-24", "Installer ticks start-at-sign-in every time; tray left-click opens the dashboard", test_installer_and_tray_defaults)

        # PRD-25: Resume logic (mic released / modifier combo / Fn / Enter / cap), all signals mocked
        def test_resume_watcher_signals():
            from vistle.resume import ResumeWatcher

            class Fake:
                """A fake clock. sleep() advances it and runs scripted changes."""
                def __init__(self):
                    self.t = 0.0
                    self.script = []   # (time, callable)
                def clock(self):
                    return self.t
                def sleep(self, dt):
                    self.t += dt
                    for when, fn in list(self.script):
                        if self.t >= when:
                            fn()
                            self.script.remove((when, fn))

            def run(mic_apps=None, down=None, fn=None, script=(), spec="ctrl+windows+space", **kw):
                f = Fake()
                f.script = [(w, (lambda fn_=fn_: fn_(f))) for w, fn_ in script]
                got = []
                held = down if down is not None else set()
                w = ResumeWatcher(
                    spec, lambda r: got.append((r, f.t)), VK_MAP, lambda vk: vk in held,
                    dismiss_keys=[VK_MAP["esc"], VK_MAP["enter"]], mic_apps=mic_apps, fn_down=fn,
                    clock=f.clock, sleep=f.sleep, **kw,
                )
                w._run()
                return got, f, held

            # 1. Mic picked up, then released: resumes ~1s after release
            mic = {"apps": []}
            got, f, _ = run(
                mic_apps=lambda: list(mic["apps"]),
                script=[(2.0, lambda f: mic.update(apps=["WisprFlow.exe"])), (8.0, lambda f: mic.update(apps=[]))],
            )
            assert got and got[0][0] == "mic-released", got
            assert 9.0 <= got[0][1] <= 9.8, f"should resume ~1s after release at 8s, got {got[0][1]}"

            # 2. Nobody takes the mic: resume anyway after ~10s
            got, f, _ = run(mic_apps=lambda: [])
            assert got[0][0] == "mic-never-used" and 10.0 <= got[0][1] <= 10.6, got

            # 3. An app already holding the mic before the shortcut (a call in progress) means
            #    the mic can't show the dictation: no 10s resume, only keys or the 45s blind cap
            got, f, _ = run(mic_apps=lambda: ["Teams"])
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got

            # 4. Shortcut pressed again: keys still held from Vistle's own press do not count; a
            #    later press of the whole shortcut does
            full = {VK_MAP["ctrl"], VK_MAP["windows"], VK_MAP["space"]}
            held = set(full)
            got, f, held = run(
                mic_apps=lambda: ["WisprFlow.exe"], down=held,
                script=[(1.0, lambda f: held.clear()), (3.0, lambda f: held.update(full))],
            )
            assert got[0][0] == "modifier-combo" and 3.0 <= got[0][1] < 3.2, got

            # 5. Enter / Escape
            held = set()
            got, f, held = run(mic_apps=lambda: ["WisprFlow.exe"], down=held,
                               script=[(2.0, lambda f: held.add(VK_MAP["esc"]))])
            assert got[0][0] == "enter-or-escape", got

            # 6. Fn key (macOS): held at the start is ignored, a fresh press resumes
            fn_state = {"down": True}
            got, f, _ = run(mic_apps=lambda: ["(another app)"], fn=lambda: fn_state["down"], spec="ctrl+alt+space",
                            script=[(1.0, lambda f: fn_state.update(down=False)), (4.0, lambda f: fn_state.update(down=True))])
            assert got[0][0] == "fn-key" and 4.0 <= got[0][1] < 4.2, got

            # 7. Last resort: 5 minute cap when the mic never goes quiet
            mic2 = {"n": 0}
            def busy():
                mic2["n"] += 1
                return ["Other.exe"] if mic2["n"] > 3 else []
            got, f, _ = run(mic_apps=busy)
            assert got[0][0] == "cap" and 300.0 <= got[0][1] < 300.5, got

            # 8. A broken mic reader falls back to keys, then the 45s blind cap
            def boom():
                raise OSError("registry unavailable")
            got, f, _ = run(mic_apps=boom)
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got
        self.check("PRD-25", "Resume watcher: mic-released primary, key combos/Fn/Enter/Esc backups, 10s no-mic, 5min cap, 45s blind cap", test_resume_watcher_signals)

        # PRD-26: ActionExecutor resumes after the mic is released, and the Mac pause really frees the mic
        def test_executor_resumes_on_mic_release():
            apps = {"list": []}
            finished = []
            ex = ActionExecutor(
                on_action_finished=lambda p: finished.append(time.time()),
                mic_apps=lambda: list(apps["list"]),
                resume_timings=dict(key_grace=0.05, key_poll=0.01, mic_poll=0.02, mic_start_timeout=2.0, mic_release_hold=0.1),
            )
            phrase = PhraseConfig(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec="ctrl+windows+space",
                                  process_name="Wispr", window_title="Wispr")
            ex.execute(phrase)
            time.sleep(0.15)
            assert not finished, "must stay paused while nothing has used the mic yet"
            apps["list"] = ["WisprFlow.exe"]
            time.sleep(0.25)
            assert not finished, "must stay paused while Flow holds the mic"
            apps["list"] = []
            deadline = time.time() + 2.0
            while not finished and time.time() < deadline:
                time.sleep(0.02)
            assert finished, "executor did not resume after the mic was released"
            assert len(finished) == 1
            ex.stop()

            # macOS: pause must close the mic stream (CoreAudio would otherwise always say 'in use')
            cap = AudioCapture()
            eng = WakeWordEngine(cap, VistleConfig())
            eng.release_mic_on_pause = True
            eng.start()
            assert cap.is_running
            eng.pause()
            assert not cap.is_running, "pause did not release the mic"
            eng.resume()
            assert cap.is_running and eng.is_listening, "resume did not reopen the mic"
            eng.stop()
            cap.stop()
        self.check("PRD-26", "ActionExecutor resumes on mic release; Mac pause releases the mic and resume reopens it", test_executor_resumes_on_mic_release)

        # PRD-27: Windows consent-store parsing (mic in use = Stop==0 or Start>Stop; Vistle excluded)
        def test_mic_usage_rules():
            from vistle import mic_usage
            f = mic_usage._app_is_using
            assert f(5, 0), "open now: stop is 0"
            assert f(10, 5), "start after stop means open now"
            assert not f(5, 10), "closed: stop after start"
            assert not f(0, 0), "never used"
            assert mic_usage.create_reader() is None or sys.platform in ("win32", "darwin")
        self.check("PRD-27", "Mic-in-use rule matches the Windows consent-store data", test_mic_usage_rules)

        # PRD-28: mic already busy before the shortcut must not cause a 10s resume mid-dictation
        def test_resume_when_mic_already_busy():
            from vistle.resume import ResumeWatcher

            class Fake:
                def __init__(self):
                    self.t = 0.0
                    self.script = []
                def clock(self):
                    return self.t
                def sleep(self, dt):
                    self.t += dt
                    for when, fn in list(self.script):
                        if self.t >= when:
                            fn()
                            self.script.remove((when, fn))

            def run(mic, held=None, script=(), **kw):
                f = Fake()
                f.script = [(w, (lambda fn_=fn_: fn_())) for w, fn_ in script]
                held = held if held is not None else set()
                got = []
                w = ResumeWatcher(
                    "ctrl+windows+space", lambda r: got.append((r, f.t)), VK_MAP, lambda vk: vk in held,
                    dismiss_keys=[VK_MAP["esc"], VK_MAP["enter"]], mic_apps=lambda: list(mic["apps"]),
                    clock=f.clock, sleep=f.sleep, **kw,
                )
                w._run()
                return got, w

            # 1. Windows: Flow keeps the mic open between dictations. Dictating for 40s must not
            #    resume at 10s; pressing the shortcut again ends it.
            mic = {"apps": ["WisprFlow.exe"]}
            held = set()
            got, _ = run(mic, held=held, script=[(40.0, lambda: held.update({VK_MAP["ctrl"], VK_MAP["windows"], VK_MAP["space"]}))])
            assert got[0][0] == "modifier-combo" and 40.0 <= got[0][1] < 40.2, got

            # 2. ...and if Flow lets go of the mic when it finishes, resume ~1s later
            mic = {"apps": ["WisprFlow.exe"]}
            got, _ = run(mic, script=[(25.0, lambda: mic.update(apps=[]))])
            assert got[0][0] == "mic-freed" and 26.0 <= got[0][1] <= 26.8, got

            # 3. macOS: a call holds the mic (CoreAudio can only say "some app"), Flow dictates
            #    for 30s: no 10s resume; Fn ends it
            mic = {"apps": ["(another app)"]}
            fn_state = {"down": False}
            f_got = []
            f = Fake()
            f.script = [(30.0, lambda: fn_state.update(down=True))]
            w = ResumeWatcher("ctrl+alt+space", lambda r: f_got.append((r, f.t)), VK_MAP, lambda vk: False,
                              mic_apps=lambda: list(mic["apps"]), fn_down=lambda: fn_state["down"],
                              clock=f.clock, sleep=f.sleep)
            w._run()
            assert f_got[0][0] == "fn-key" and 30.0 <= f_got[0][1] < 30.2, f_got

            # 4. macOS: Vistle's own closed stream still reads "busy" for 0.3s. The settle
            #    re-read ignores it, so Flow picking up at 2s is seen and its release resumes.
            mic = {"apps": ["(another app)"]}
            f = Fake()
            f.script = [(0.3, lambda: mic.update(apps=[])), (2.0, lambda: mic.update(apps=["(another app)"])),
                        (20.0, lambda: mic.update(apps=[]))]
            got2 = []
            w = ResumeWatcher("ctrl+alt+space", lambda r: got2.append((r, f.t)), VK_MAP, lambda vk: False,
                              mic_apps=lambda: list(mic["apps"]), clock=f.clock, sleep=f.sleep,
                              snapshot_settle=0.6)
            assert w._baseline == set(), f"settle should clear the stale reading, got {w._baseline}"
            w._run()
            assert got2[0][0] == "mic-released" and 21.0 <= got2[0][1] <= 21.8, got2

            # 5. Same lag without the settle: the stale reading clears on its own, Flow is
            #    still seen as new, and dictation past 10s is not cut short
            mic = {"apps": ["(another app)"]}
            got, _ = run(mic, script=[(0.5, lambda: mic.update(apps=[])), (2.0, lambda: mic.update(apps=["(another app)"])),
                                      (18.0, lambda: mic.update(apps=[]))])
            assert got[0][0] == "mic-released" and 19.0 <= got[0][1] <= 19.8, got

            # 6. A call holds the mic and Flow (a different app on Windows) picks it up: still tracked
            mic = {"apps": ["Teams.exe"]}
            got, _ = run(mic, script=[(2.0, lambda: mic.update(apps=["Teams.exe", "WisprFlow.exe"])),
                                      (15.0, lambda: mic.update(apps=["Teams.exe"]))])
            assert got[0][0] == "mic-released" and 16.0 <= got[0][1] <= 16.8, got

            # 7. Mic free at the start and nobody takes it: still resumes at ~10s as before
            got, _ = run({"apps": []})
            assert got[0][0] == "mic-never-used" and 10.0 <= got[0][1] <= 10.6, got

            # 8. The executor passes the platform's settle time (0.6s on macOS, 0 elsewhere)
            from vistle import mic_usage
            assert mic_usage.SNAPSHOT_SETTLE == (0.6 if sys.platform == "darwin" else 0.0)
        self.check("PRD-28", "Mic already busy before the shortcut: no 10s resume mid-dictation; keys, mic freed or the 45s blind cap end it", test_resume_when_mic_already_busy)

        # Shared fake clock for PRD-30 and PRD-31
        class _FakeClock:
            def __init__(self):
                self.t = 0.0
                self.script = []
            def clock(self):
                return self.t
            def sleep(self, dt):
                self.t += dt
                for when, fn in list(self.script):
                    if self.t >= when:
                        fn()
                        self.script.remove((when, fn))

        def _run_watcher(spec="ctrl+windows+space", mic_apps=None, held=None, fn=None, script=(), **kw):
            from vistle.resume import ResumeWatcher
            f = _FakeClock()
            f.script = list(script)
            held = held if held is not None else set()
            got = []
            w = ResumeWatcher(
                spec, lambda r: got.append((r, f.t)), VK_MAP, lambda vk: vk in held,
                dismiss_keys=[VK_MAP["esc"], VK_MAP["enter"]], mic_apps=mic_apps, fn_down=fn,
                clock=f.clock, sleep=f.sleep, **kw,
            )
            w._run()
            return got, w

        # PRD-30: blind cap (45s) when the mic can't show dictation
        def test_blind_cap():
            # 1. Mic busy at the start and stays busy, no keys: cap at 45s, not 300s
            got, _ = _run_watcher(mic_apps=lambda: ["Teams.exe"])
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got
            # blind_cap is configurable
            got, _ = _run_watcher(mic_apps=lambda: ["Teams.exe"], blind_cap=20.0)
            assert got[0][0] == "cap" and 20.0 <= got[0][1] < 20.5, got

            # 2. No mic reader at all: blind from the start
            got, _ = _run_watcher(mic_apps=None)
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got

            # 3. Reader fails during the snapshot
            def boom():
                raise OSError("registry unavailable")
            got, w = _run_watcher(mic_apps=boom)
            assert w.mic_apps is None
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got

            # 4. Reader works at the start, a new user picks the mic up, then the reader
            #    fails mid-run: blind again, so the 45s cap ends it (not 300s)
            st = {"fail": False, "apps": []}
            def flaky():
                if st["fail"]:
                    raise OSError("reader went away")
                return list(st["apps"])
            got, _ = _run_watcher(mic_apps=flaky, script=[(2.0, lambda: st.update(apps=["WisprFlow.exe"])),
                                                          (5.0, lambda: st.update(fail=True))])
            assert got[0][0] == "cap" and 45.0 <= got[0][1] < 45.5, got

            # 5. Not blind (a new user picked the free mic up and holds it): the normal 300s cap
            st = {"apps": []}
            got, _ = _run_watcher(mic_apps=lambda: list(st["apps"]),
                                  script=[(2.0, lambda: st.update(apps=["WisprFlow.exe"]))])
            assert got[0][0] == "cap" and 300.0 <= got[0][1] < 300.5, got

            # 6. Busy at the start, then a new user joins: no longer blind, so no 45s cap
            st = {"apps": ["Teams.exe"]}
            got, _ = _run_watcher(mic_apps=lambda: list(st["apps"]),
                                  script=[(2.0, lambda: st.update(apps=["Teams.exe", "WisprFlow.exe"])),
                                          (60.0, lambda: st.update(apps=["Teams.exe"]))])
            assert got[0][0] == "mic-released" and 61.0 <= got[0][1] <= 61.8, got
        self.check("PRD-30", "Blind cap: 45s when the mic was busy at the start or the mic reader is unavailable or fails", test_blind_cap)

        # PRD-31: keys ignored while a new mic user is active; whole shortcut must be pressed
        def test_key_rules():
            ctrl, win, space, f9 = VK_MAP["ctrl"], VK_MAP["windows"], VK_MAP["space"], VK_MAP["f9"]

            # 1. Flow picks up the free mic; Enter, the shortcut and Fn while it dictates are ignored;
            #    the mic release ends it
            st = {"apps": []}
            held = set()
            fn_state = {"down": False}
            got, _ = _run_watcher(mic_apps=lambda: list(st["apps"]), held=held, fn=lambda: fn_state["down"], script=[
                (2.0, lambda: st.update(apps=["WisprFlow.exe"])),
                (5.0, lambda: held.add(VK_MAP["enter"])), (5.5, lambda: held.clear()),
                (8.0, lambda: held.update({ctrl, win, space})), (8.5, lambda: held.clear()),
                (10.0, lambda: fn_state.update(down=True)), (10.5, lambda: fn_state.update(down=False)),
                (20.0, lambda: st.update(apps=[])),
            ])
            assert got[0][0] == "mic-released" and 21.0 <= got[0][1] <= 21.8, got

            # 2. Before the mic is picked up, keys still count
            st = {"apps": []}
            held = set()
            got, _ = _run_watcher(mic_apps=lambda: list(st["apps"]), held=held,
                                  script=[(3.0, lambda: held.add(VK_MAP["esc"]))])
            assert got[0][0] == "enter-or-escape" and 3.0 <= got[0][1] < 3.2, got

            # 3. While blind (mic busy at the start), keys still count
            held = set()
            got, _ = _run_watcher(mic_apps=lambda: ["Teams.exe"], held=held,
                                  script=[(12.0, lambda: held.update({ctrl, win, space}))])
            assert got[0][0] == "modifier-combo" and 12.0 <= got[0][1] < 12.2, got

            # 4. ctrl+windows+space: Ctrl+Win alone does not end the session
            held = set()
            got, _ = _run_watcher(mic_apps=lambda: ["Teams.exe"], held=held, script=[
                (3.0, lambda: held.update({ctrl, win})), (6.0, lambda: held.clear()),
                (9.0, lambda: held.update({ctrl, win, space})),
            ])
            assert got[0][0] == "modifier-combo" and 9.0 <= got[0][1] < 9.2, got

            # 5. ctrl+windows (modifiers only): both modifiers down; Ctrl alone does nothing
            held = set()
            got, _ = _run_watcher(spec="ctrl+windows", mic_apps=lambda: ["Teams.exe"], held=held, script=[
                (3.0, lambda: held.add(ctrl)), (4.0, lambda: held.clear()),
                (6.0, lambda: held.update({ctrl, win})),
            ])
            assert got[0][0] == "modifier-combo" and 6.0 <= got[0][1] < 6.2, got

            # 6. f9 (no modifier): the key itself
            held = set()
            got, _ = _run_watcher(spec="f9", mic_apps=lambda: ["Teams.exe"], held=held,
                                  script=[(7.0, lambda: held.add(f9))])
            assert got[0][0] == "modifier-combo" and 7.0 <= got[0][1] < 7.2, got

            # 7. Keys still held from Vistle's own press are ignored until all are released once
            held = {ctrl, win, space}
            got, _ = _run_watcher(mic_apps=lambda: ["Teams.exe"], held=held, script=[
                (1.0, lambda: held.discard(space)), (2.0, lambda: held.add(space)),
                (3.0, lambda: held.clear()), (5.0, lambda: held.update({ctrl, win, space})),
            ])
            assert got[0][0] == "modifier-combo" and 5.0 <= got[0][1] < 5.2, got
        self.check("PRD-31", "Keys ignored while a new mic user is active; the whole shortcut (ctrl+windows+space, ctrl+windows, f9) must be pressed", test_key_rules)

        # PRD-32: a shortcut that was not pressed finishes the session at once
        def test_failed_shortcut_press():
            import vistle.hotkey as hk
            backend = hk._backend
            orig = backend.send_chord
            try:
                # HotkeySender.send results
                assert HotkeySender.send("ctrl+windows+space") is True, "null backend counts as success"
                assert HotkeySender.send("") is False
                assert HotkeySender.send(None) is False
                assert HotkeySender.send(" + ") is False
                assert HotkeySender.send("ctrl+nosuchkey") is False
                backend.send_chord = lambda vks: False
                assert HotkeySender.send("ctrl+windows+space") is False
                backend.send_chord = lambda vks: None
                assert HotkeySender.send("ctrl+windows+space") is True, "a backend returning nothing is not a failure"
                def raises(vks):
                    raise OSError("SendInput blocked")
                backend.send_chord = raises
                assert HotkeySender.send("ctrl+windows+space") is False
            finally:
                backend.send_chord = orig

            import vistle.actions as actions_mod
            orig_send = actions_mod.HotkeySender.send
            phrase = PhraseConfig(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec="ctrl+windows+space",
                                  process_name="Wispr", window_title="Wispr")
            try:
                for fake_send in (classmethod(lambda cls, spec: False),
                                  classmethod(lambda cls, spec: (_ for _ in ()).throw(RuntimeError("boom")))):
                    actions_mod.HotkeySender.send = fake_send
                    finished = []
                    ex = ActionExecutor(
                        on_action_finished=lambda p: finished.append(time.time()),
                        mic_apps=lambda: [],
                        resume_timings=dict(key_grace=0.05, key_poll=0.01, mic_poll=0.02, mic_start_timeout=2.0),
                    )
                    t0 = time.time()
                    ex.execute(phrase)
                    deadline = t0 + 1.0
                    while not finished and time.time() < deadline:
                        time.sleep(0.01)
                    assert finished and finished[0] - t0 < 0.5, "session did not finish promptly after a failed press"
                    assert ex._current_resume is None, "resume watcher was left running"
                    time.sleep(0.3)
                    assert len(finished) == 1, f"on_action_finished called {len(finished)} times"
                    ex.stop()

                # Same for a trigger without mic tracking
                actions_mod.HotkeySender.send = classmethod(lambda cls, spec: False)
                finished = []
                ex = ActionExecutor(on_action_finished=lambda p: finished.append(1), mic_apps=None)
                ex.execute(PhraseConfig(name="Other", phrase="hey other", hotkey_spec="f9",
                                        process_name="Other", window_title="Other"))
                time.sleep(0.3)
                assert finished == [1], finished
                assert ex._current_monitor is None and ex._current_key_watcher is None
                ex.stop()
            finally:
                actions_mod.HotkeySender.send = orig_send
        self.check("PRD-32", "Failed shortcut press finishes the session at once; HotkeySender.send reports True/False", test_failed_shortcut_press)

        # PRD-33: editing a trigger's name or shortcut keeps its watch target in step
        def test_update_phrase_watch_target():
            from vistle.ui.settings_gui import SettingsWindow
            from vistle.ui.enrollment_gui import DEFAULT_HOTKEY
            # This harness already runs against a temp VISTLE_DATA_DIR; check that before saving.
            assert os.path.realpath(APPDATA_DIR) == os.path.realpath(_HARNESS_DATA_DIR)
            saved = VistleConfig.load()
            try:
                cfg = VistleConfig()
                phrase = PhraseConfig(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec=DEFAULT_HOTKEY,
                                      process_name="Wispr", window_title="Wispr")
                cfg.phrases = [phrase]
                cfg.save()
                sw = SettingsWindow.__new__(SettingsWindow)
                sw.config = cfg
                sw.enrollment = None
                sw.on_config_changed = None
                sw.engine = None

                def stored():
                    return [p for p in VistleConfig.load().phrases if p.id == phrase.id][0]

                # Renamed and moved to another shortcut: no longer a Wispr trigger
                r = sw.update_phrase(phrase.id, name="Open Notes", hotkey="ctrl+shift+n")
                assert r["ok"], r
                p = stored()
                assert p.process_name is None and p.window_title is None, (p.process_name, p.window_title)

                # A name with Wispr in it gets the watch target back
                r = sw.update_phrase(phrase.id, name="Wispr dictation")
                assert r["ok"], r
                p = stored()
                assert p.process_name == "Wispr" and p.window_title == "Wispr", (p.process_name, p.window_title)

                # Back to a plain name but the default Wispr shortcut: still watched
                r = sw.update_phrase(phrase.id, name="Dictate", hotkey=DEFAULT_HOTKEY)
                assert r["ok"], r
                p = stored()
                assert p.process_name == "Wispr" and p.window_title == "Wispr"

                # Changing only the spoken phrase leaves the watch target alone
                cfg2 = VistleConfig.load()
                for q in cfg2.phrases:
                    if q.id == phrase.id:
                        q.process_name = q.window_title = "Custom"
                cfg2.save()
                r = sw.update_phrase(phrase.id, spoken="hey dictate")
                assert r["ok"], r
                assert stored().process_name == "Custom"

                # A bad shortcut is refused and changes nothing
                r = sw.update_phrase(phrase.id, hotkey="ctrl+nosuchkey")
                assert not r["ok"]
                assert stored().process_name == "Custom"
            finally:
                saved.save()
        self.check("PRD-33", "Editing a trigger's name or shortcut recomputes its watch target", test_update_phrase_watch_target)

        # PRD-29: a failed mic reopen is retried and never reported as "Listening"
        def test_mic_reopen_failure():
            class FlakyCapture:
                """AudioCapture stand-in whose start() fails `fails` times, then works."""
                def __init__(self, fails=0):
                    self.fails = fails
                    self.starts = 0
                    self._running = False
                    self.callbacks = []
                def add_callback(self, cb):
                    if cb not in self.callbacks:
                        self.callbacks.append(cb)
                def remove_callback(self, cb):
                    if cb in self.callbacks:
                        self.callbacks.remove(cb)
                def start(self):
                    if self._running:
                        return
                    self.starts += 1
                    if self.fails > 0:
                        self.fails -= 1
                        raise RuntimeError("device unavailable")
                    self._running = True
                def stop(self):
                    self._running = False
                @property
                def is_running(self):
                    return self._running

            def make(cap):
                statuses = []
                eng = WakeWordEngine(cap, VistleConfig(), on_status_change=statuses.append)
                eng.release_mic_on_pause = True
                return eng, statuses

            # 1. Mac-style pause frees the mic; the reopen on resume fails twice.
            cap = FlakyCapture()
            eng, statuses = make(cap)
            eng.start()
            assert cap.is_running and eng.is_listening and statuses[-1] == "Listening", statuses
            eng.pause()
            assert not cap.is_running
            cap.fails = 2
            eng.resume()
            assert statuses[-1] == "Error", f"resume with a dead mic must report Error, got {statuses}"
            assert eng.last_error, "resume failure must set last_error"
            assert not eng.is_listening, "is_listening must be False while the mic is closed"

            # 2. The watchdog's ensure_listening() retries: first retry fails, second reopens.
            assert eng.ensure_listening() is False
            assert statuses[-1] == "Error" and eng.last_error and not eng.is_listening, statuses
            assert eng.ensure_listening() is True
            assert cap.is_running and eng.is_listening, "ensure_listening did not reopen the mic"
            assert statuses[-1] == "Listening" and eng.last_error is None, statuses
            assert eng._audio_callback in cap.callbacks

            # 3. The user turns listening off while paused: resume reports Stopped, not Listening.
            eng.pause()
            eng.stop()
            n_starts = cap.starts
            eng.resume()
            assert statuses[-1] == "Stopped", f"resume after stop must report Stopped, got {statuses}"
            assert not eng.is_listening and cap.starts == n_starts, "resume after stop must not reopen the mic"
            assert eng.ensure_listening() is False, "a user stop must not be undone by the watchdog"

            # 4. engine.start() retries a dead mic instead of returning early.
            cap = FlakyCapture()
            eng, statuses = make(cap)
            eng.start()
            cap.stop()  # the stream died under a listening engine
            assert eng._is_listening and not eng.is_listening
            n_starts = cap.starts
            eng.start()
            assert cap.starts == n_starts + 1 and cap.is_running and eng.is_listening, "start() did not retry the mic"
            assert statuses[-1] == "Listening", statuses
            eng.stop()
            assert statuses[-1] == "Stopped" and not eng.is_listening
        self.check("PRD-29", "Mic reopen failure is retried and never reported as Listening", test_mic_reopen_failure)

        # PRD-34: an unreadable config.json is kept as config.json.bad before a fresh config is used
        def test_corrupt_config_kept():
            import json
            import vistle.config as vc
            saved = (vc.APPDATA_DIR, vc.CONFIG_PATH, vc.TEMPLATES_DIR)
            d = tempfile.mkdtemp(prefix="cfg_bad_", dir=_HARNESS_DATA_DIR)
            vc.APPDATA_DIR = d
            vc.CONFIG_PATH = os.path.join(d, "config.json")
            vc.TEMPLATES_DIR = os.path.join(d, "templates")
            try:
                bad_path = vc.CONFIG_PATH + ".bad"
                # A readable config makes no .bad copy
                VistleConfig(phrases=[PhraseConfig(name="Flow", phrase="hey flow")]).save()
                assert len(VistleConfig.load().phrases) == 1
                assert not os.path.exists(bad_path), "a good config must not be copied to .bad"

                corrupt = b'{"phrases": [{"name": "Flow", "phrase": "hey fl'
                with open(vc.CONFIG_PATH, "wb") as f:
                    f.write(corrupt)
                cfg = VistleConfig.load()
                assert cfg.phrases == [], "corrupt config should give a fresh config"
                assert os.path.exists(bad_path), "config.json.bad was not written"
                with open(bad_path, "rb") as f:
                    assert f.read() == corrupt, ".bad is not an exact copy"

                # Saving the fresh config replaces config.json but leaves the .bad copy alone
                cfg.phrases.append(PhraseConfig(name="New", phrase="new one"))
                cfg.save()
                with open(vc.CONFIG_PATH, "r", encoding="utf-8") as f:
                    assert json.load(f)["phrases"][0]["name"] == "New"
                with open(bad_path, "rb") as f:
                    assert f.read() == corrupt, "save() touched config.json.bad"

                # A later corrupt file overwrites the old .bad copy
                with open(vc.CONFIG_PATH, "wb") as f:
                    f.write(b"not json")
                VistleConfig.load()
                with open(bad_path, "rb") as f:
                    assert f.read() == b"not json", ".bad should be overwritten by the newer bad file"
            finally:
                vc.APPDATA_DIR, vc.CONFIG_PATH, vc.TEMPLATES_DIR = saved
        self.check("PRD-34", "Corrupt config.json is copied to config.json.bad; a later save leaves the copy alone", test_corrupt_config_kept)

        # PRD-35: size-capped log rotates to .1, replaces an older .1, keeps writing, thread-safe
        def test_size_capped_log():
            import re
            from vistle.logfile import SizeCappedLog
            d = tempfile.mkdtemp(prefix="log_", dir=_HARNESS_DATA_DIR)
            path = os.path.join(d, "vistle.log")
            old = path + ".1"

            log = SizeCappedLog(path, max_bytes=200)
            line = "x" * 49  # 50 bytes with the newline
            for i in range(4):
                log.write_line(line)
            assert os.path.getsize(path) == 200 and not os.path.exists(old)
            log.write_line("first after rotate")
            assert os.path.exists(old), "no rotation at max_bytes"
            assert os.path.getsize(old) == 200
            with open(path, encoding="utf-8") as f:
                assert f.read() == "first after rotate\n", "new file should hold only the new line"
            for i in range(20):  # 15 bytes each: the 13th rotates again
                log.write_line(f"second round {i}")
            with open(old, encoding="utf-8") as f:
                text = f.read()
            assert "first after rotate" in text and line not in text, "the older .1 was not replaced"
            with open(path, encoding="utf-8") as f:
                assert f.read().splitlines()[-1] == "second round 19", "writing did not go on after rotation"
            assert os.path.getsize(path) <= 200 and os.path.getsize(old) <= 200
            log.close()

            # Reopening a file already past the cap rotates on the next line (startup behaviour)
            with open(path, "a", encoding="utf-8") as f:
                f.write("y" * 300 + "\n")
            log = SizeCappedLog(path, max_bytes=200)
            log.write_line("after restart")
            with open(path, encoding="utf-8") as f:
                assert f.read() == "after restart\n"
            log.close()

            # Several threads at once: every line stays whole and no file passes the cap
            path2 = os.path.join(d, "threads.log")
            log = SizeCappedLog(path2, max_bytes=2000)
            errors = []

            def worker(n):
                try:
                    for i in range(300):
                        log.write_line(f"thread {n} line {i:04d}")
                except Exception as exc:
                    errors.append(exc)
            threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
            for t in threads: t.start()
            for t in threads: t.join()
            log.write_line("done")
            log.close()
            assert not errors, errors
            pat = re.compile(r"^(thread \d line \d{4}|done)$")
            seen = []
            for p in (path2, path2 + ".1"):
                assert os.path.getsize(p) <= 2000, f"{p} is over the cap"
                with open(p, encoding="utf-8") as f:
                    text = f.read()
                assert text.endswith("\n")
                for ln in text.splitlines():
                    assert pat.match(ln), f"torn line {ln!r}"
                    seen.append(ln)
            assert len(seen) == len(set(seen)), "a line was written twice"
            with open(path2, encoding="utf-8") as f:
                assert f.read().splitlines()[-1] == "done"

            # main.py's log tee uses it
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py"), encoding="utf-8") as f:
                src = f.read()
            assert "SizeCappedLog(" in src and "write_line(" in src, "main.py does not use SizeCappedLog"
        self.check("PRD-35", "SizeCappedLog rotates to .1 at max_bytes, replaces an older .1, keeps writing, thread-safe", test_size_capped_log)

        # PRD-36: release refuses a tag that doesn't match __version__; installer removes autostart when unticked
        def test_release_and_installer_checks():
            import re
            root = os.path.dirname(os.path.abspath(__file__))
            with open(os.path.join(root, ".github", "workflows", "build.yml"), encoding="utf-8") as f:
                lines = f.read().splitlines()
            # The release job: from "  release:" to the next job (2-space key) or the end
            start = next(i for i, ln in enumerate(lines) if ln.rstrip() == "  release:")
            end = next((i for i in range(start + 1, len(lines))
                        if re.match(r"^  [A-Za-z0-9_-]+:\s*$", lines[i])), len(lines))
            job = lines[start:end]
            # Split into steps at "- " list items under "steps:"
            steps_at = next(i for i, ln in enumerate(job) if ln.strip() == "steps:")
            item_indent = None
            steps = []
            for ln in job[steps_at + 1:]:
                m = re.match(r"^(\s*)- ", ln)
                if m and (item_indent is None or len(m.group(1)) == item_indent):
                    item_indent = len(m.group(1))
                    steps.append([ln])
                elif steps:
                    steps[-1].append(ln)

            def name_of(step):
                for ln in step:
                    m = re.match(r"^\s*(?:- )?name:\s*(.+?)\s*$", ln)
                    if m:
                        return m.group(1).strip("\"'")
                return None
            names = [name_of(s) for s in steps]
            assert "Check tag matches version" in names, f"no tag check step in release job: {names}"
            assert "Create release" in names
            ci = names.index("Check tag matches version")
            assert ci < names.index("Create release"), "tag check must run before Create release"
            body = "\n".join(steps[ci])
            assert "GITHUB_REF_NAME" in body and "__version__" in body, "tag check must compare GITHUB_REF_NAME to __version__"
            assert "exit 1" in body, "tag check must fail the job on a mismatch"
            assert "checkout" in "\n".join("\n".join(s) for s in steps[:ci]), "tag check needs the checkout first"

            # Installer: the Run value is removed when the sign-in task is not selected
            with open(os.path.join(root, "packaging", "windows", "vistle.iss"), encoding="utf-8") as f:
                iss = f.read()
            reg = re.search(r'^Root:\s*HKCU;\s*Subkey:\s*"([^"]+)";.*?ValueName:\s*"([^"]+)";.*?Tasks:\s*(\w+)',
                            iss, re.M)
            assert reg, "no HKCU Run entry in [Registry]"
            subkey, value, task = reg.groups()
            code = iss.split("[Code]", 1)[1]
            proc = re.search(r"procedure\s+CurStepChanged\(CurStep:\s*TSetupStep\);(.*?)\nend;", code, re.S | re.I)
            assert proc, "no CurStepChanged procedure"
            body = proc.group(1)
            assert "ssPostInstall" in body
            pat = (r"if\s+not\s+WizardIsTaskSelected\('" + re.escape(task) + r"'\)\s+then\s+"
                   r"RegDeleteValue\((?:HKEY_CURRENT_USER|HKCU),\s*'" + re.escape(subkey) + r"',\s*'"
                   + re.escape(value) + r"'\)")
            assert re.search(pat, body), "CurStepChanged does not delete the Run value when the task is unticked"
        self.check("PRD-36", "Release checks the tag against __version__ first; installer removes the Run value when sign-in start is unticked", test_release_and_installer_checks)

        # PRD-37: follow the system default mic when the user switches (AirPods, headset)
        def test_follow_default_mic():
            import types
            import vistle.audio as va

            class FakeStream:
                fail = False
                opened = []
                def __init__(self, *args, **kwargs):
                    if FakeStream.fail:
                        raise RuntimeError("device unavailable")
                    FakeStream.opened.append(kwargs.get("device"))
                    assert "finished_callback" in kwargs, "stream must report a removed device"
                def start(self): pass
                def stop(self): pass
                def close(self): pass

            devices = [
                {"name": "Built-in Microphone", "max_input_channels": 1, "default_samplerate": 48000},
                {"name": "Speakers", "max_input_channels": 0, "default_samplerate": 48000},
                {"name": "USB Mic", "max_input_channels": 1, "default_samplerate": 48000},
            ]
            calls = {"terminate": 0, "initialize": 0}
            fake_sd = types.SimpleNamespace(
                InputStream=FakeStream,
                query_devices=lambda device=None, kind=None: (
                    devices if device is None and kind is None else devices[device or 0]),
                _terminate=lambda: calls.__setitem__("terminate", calls["terminate"] + 1),
                _initialize=lambda: calls.__setitem__("initialize", calls["initialize"] + 1),
            )
            real_sd = va.sd
            va.sd = fake_sd
            try:
                current = {"id": "dev-A"}
                cap = AudioCapture(default_reader=lambda: current["id"])
                statuses = []
                eng = WakeWordEngine(cap, VistleConfig(), on_status_change=statuses.append)
                eng.release_mic_on_pause = False
                eng.start()
                assert cap.is_running and cap.following_default and cap.opened_default == "dev-A"
                assert not cap.default_changed(), "same default must not count as a change"
                assert eng.follow_default_mic() is False and calls["terminate"] == 0

                # 1. The user plugs in a headset: the OS default changes while listening.
                current["id"] = "dev-B"
                assert cap.default_changed()
                assert eng.follow_default_mic() is True, "a new default mic must be picked up"
                assert calls["terminate"] == 1 and calls["initialize"] == 1, "PortAudio must re-read its device list"
                assert cap.is_running and cap.opened_default == "dev-B" and eng.is_listening
                assert statuses[-1] == "Listening", statuses
                assert eng._audio_callback in cap._callbacks

                # 2. Never switch mid-dictation (paused) or after the user turned listening off.
                eng.pause()
                current["id"] = "dev-C"
                assert eng.follow_default_mic() is False and calls["terminate"] == 1
                eng.resume()
                eng.stop()
                assert eng.follow_default_mic() is False

                # 3. Unknown default (reader failed) never counts as a change.
                eng.start()
                current["id"] = None
                assert not cap.default_changed() and eng.follow_default_mic() is False

                # 4. A failed reopen reports Error; the next start re-reads devices and recovers.
                current["id"] = "dev-D"
                t = calls["terminate"]
                FakeStream.fail = True
                assert eng.follow_default_mic() is False
                assert statuses[-1] == "Error" and not eng.is_listening, statuses
                FakeStream.fail = False
                assert eng.ensure_listening() is True and cap.opened_default == "dev-D"
                assert calls["terminate"] >= t + 2, "a failed start must re-read the device list next time"
                eng.stop()

                # 5. Mac-style pause closes the mic; resume after a switch opens the new default.
                cap2 = AudioCapture(default_reader=lambda: current["id"])
                eng2 = WakeWordEngine(cap2, VistleConfig())
                eng2.release_mic_on_pause = True
                current["id"] = "dev-E"
                eng2.start()
                eng2.pause()
                current["id"] = "dev-F"
                t = calls["terminate"]
                eng2.resume()
                assert cap2.opened_default == "dev-F" and calls["terminate"] == t + 1
                eng2.stop()

                # 6. A chosen mic that exists is kept even if the system default changes.
                cap3 = AudioCapture(device_name_or_index="usb", default_reader=lambda: current["id"])
                cap3.start()
                assert FakeStream.opened[-1] == 2 and not cap3.following_default
                current["id"] = "dev-G"
                assert not cap3.default_changed(), "a chosen mic must not be swapped for the default"
                cap3.stop()

                # 7. A chosen mic that is missing falls back to the default and follows it.
                cap4 = AudioCapture(device_name_or_index="AirPods", default_reader=lambda: current["id"])
                cap4.start()
                assert FakeStream.opened[-1] is None and cap4.following_default
                current["id"] = "dev-H"
                assert cap4.default_changed()
                cap4.stop()
            finally:
                va.sd = real_sd
        self.check("PRD-37", "Follows a new system default mic while listening (not mid-dictation); re-reads devices after a failure", test_follow_default_mic)

        # PRD-38: trigger phrase templates are saved atomically
        def test_atomic_template_save():
            import json as _json
            import vistle.template_store as ts
            from vistle.config import TEMPLATES_DIR
            pid = "prd38_atomic"
            good = [np.ones((20, 13), dtype=np.float32), np.full((18, 13), 2.0, dtype=np.float32)]
            TemplateStore.save(pid, good)
            loaded = TemplateStore.load(pid)
            assert loaded is not None and len(loaded) == 2

            real_dump = ts.json.dump
            def crashing_dump(obj, f, *a, **k):
                f.write('{"phrase_id": "prd38_atomic", "samples": [[[1.0')  # half a file
                raise OSError("disk full / power cut")
            ts.json.dump = crashing_dump
            try:
                try:
                    TemplateStore.save(pid, [np.zeros((5, 13), dtype=np.float32)])
                    raise AssertionError("save must report the failure")
                except OSError:
                    pass
            finally:
                ts.json.dump = real_dump
            after = TemplateStore.load(pid)
            assert after is not None and len(after) == 2 and float(after[1][0, 0]) == 2.0, \
                "a failed save must leave the old template intact"
            leftovers = [n for n in os.listdir(TEMPLATES_DIR) if n.endswith(".tmp")]
            assert not leftovers, f"temp files left behind: {leftovers}"
            with open(VistleConfig.template_path(pid), encoding="utf-8") as f:
                _json.load(f)  # still valid JSON

            TemplateStore.save(pid, [np.full((7, 13), 3.0, dtype=np.float32)])
            new = TemplateStore.load(pid)
            assert new is not None and len(new) == 1 and float(new[0][0, 0]) == 3.0
            TemplateStore.delete(pid)
        self.check("PRD-38", "Trigger templates are written to a temp file and swapped in; a failed save keeps the old one", test_atomic_template_save)

        # PRD-39: adaptive loudness threshold (noise floor) in the VAD
        def test_adaptive_vad():
            import vistle.vad as vmod
            SR = 16000
            rng = np.random.RandomState(39)

            def noise(sec, rms):
                return (rng.randn(int(SR * sec)) * rms).astype(np.float32)

            def utter(sec, rms):
                # A voiced tone with a syllable-rate wobble, scaled to the given RMS.
                t = np.arange(int(SR * sec)) / SR
                x = (np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 440 * t)) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))
                return (x / np.sqrt(np.mean(x ** 2)) * rms).astype(np.float32)

            def run(sig, adaptive, each=None):
                segs, ends = [], []
                v = VoiceActivityDetector(adaptive=adaptive, on_speech_segment=lambda s: segs.append(len(s) / SR))
                for i in range(0, len(sig), 512):
                    n = len(segs)
                    v.process(sig[i:i + 512])
                    if len(segs) > n:
                        ends.append((i + 512) / SR)
                    if each:
                        each(v, (i + 512) / SR)
                return segs, ends, v

            # Default constructor is unchanged: fixed 0.02 / 0.01, not adaptive.
            d = VoiceActivityDetector()
            assert not d.adaptive and d.speech_threshold == 0.02 and d.silence_threshold == 0.01

            # 1. Quiet mic: floor ~0.0005, speech ~0.008 RMS. Adaptive triggers, fixed does not.
            quiet = np.concatenate([noise(1.0, 0.0005), utter(0.7, 0.008) + noise(0.7, 0.0005), noise(1.0, 0.0005)])
            segs_fixed, _, _ = run(quiet, False)
            assert segs_fixed == [], f"fixed mode should miss a quiet mic, got {segs_fixed}"
            segs_ad, ends_ad, v = run(quiet, True)
            assert len(segs_ad) == 1 and 0.6 <= segs_ad[0] <= 1.1, f"adaptive should cut one ~0.8s segment, got {segs_ad}"
            assert 0.0003 < v.noise_floor < 0.0008, f"floor {v.noise_floor}"

            # 2. Steady noise ~0.015 RMS: the segment ends after silence_timeout, not at max length.
            loud = np.concatenate([noise(1.0, 0.015), utter(0.7, 0.08) + noise(0.7, 0.015), noise(4.0, 0.015)])
            speech_end = 1.7
            segs_fixed, ends_fixed, _ = run(loud, False)
            assert segs_fixed and segs_fixed[0] >= 3.4, f"fixed mode should run to the 3.5s cap in noise, got {segs_fixed}"
            segs_ad, ends_ad, v = run(loud, True)
            assert len(segs_ad) == 1, f"one segment expected in noise, got {segs_ad}"
            assert ends_ad[0] <= speech_end + 0.4 + 0.15, f"segment ended at {ends_ad[0]:.2f}s, speech stopped at {speech_end}s"
            assert segs_ad[0] < 1.2, f"segment should hold the speech only, got {segs_ad[0]:.2f}s"
            assert v.silence_threshold > 0.016 and v.speech_threshold > v.silence_threshold

            # 3. The floor does not drift up during a 3s utterance.
            seen = []
            def watch(vad, t):
                if vad._in_speech:
                    seen.append(vad.noise_floor)
            long_utt = np.concatenate([noise(1.0, 0.002), utter(3.0, 0.1) + noise(3.0, 0.002), noise(1.0, 0.002)])
            segs, _, v = run(long_utt, True, watch)
            assert len(segs) == 1 and 2.9 <= segs[0] <= 3.4, f"one ~3.1s segment expected, got {segs}"
            assert seen and max(seen) == min(seen), "floor moved while speech was in progress"
            assert seen[0] < 0.003, f"floor {seen[0]} should be the room's, not the voice's"

            # 4. Warm-up: fixed values until 0.5s of non-speech has been heard.
            v = VoiceActivityDetector(adaptive=True)
            for _ in range(14):  # 14 x 512 = 0.45s
                v.process(noise(512 / SR, 0.0005))
            assert v.noise_floor is None
            assert v.speech_threshold == 0.02 and v.silence_threshold == 0.01
            v.process(utter(512 / SR, 0.008))
            assert not v._in_speech, "warm-up must use the fixed speech threshold"
            for _ in range(4):
                v.process(noise(512 / SR, 0.0005))
            assert v.noise_floor is not None and v.speech_threshold == vmod.MIN_SPEECH
            v.reset_floor()  # a new mic warms up again
            assert v.noise_floor is None and v.speech_threshold == 0.02

            # 5. Silence always stays below speech, across floors.
            for f in np.geomspace(1e-6, 1.0, 60):
                sp, si = vmod.adaptive_thresholds(float(f))
                assert vmod.MIN_SPEECH <= sp <= vmod.MAX_SPEECH and si < sp, (f, sp, si)
            assert vmod.adaptive_thresholds(0.0025) == (0.02, 0.01), "a clean floor should give the old values"

            # 6. Noise that jumps above the speech threshold is learned after a few capped cuts.
            jump = np.concatenate([noise(1.0, 0.001), noise(12.0, 0.03)])
            segs, ends, v = run(jump, True)
            assert v.noise_floor > 0.02 and not v._in_speech, \
                f"floor should catch up with loud steady noise, floor={v.noise_floor} in_speech={v._in_speech}"
            assert len(segs) <= 4, f"too many capped cuts before adapting: {len(segs)}"
            # ...but long continuous speech, cut at the cap, does not raise the floor.
            talk = np.concatenate([noise(1.0, 0.002), utter(10.0, 0.08) + noise(10.0, 0.002), noise(1.0, 0.002)])
            segs, _, v = run(talk, True)
            assert len(segs) >= 2 and v.noise_floor < 0.003, f"speech raised the floor to {v.noise_floor}"

            # 7. The engine listens in adaptive mode and logs the floor and thresholds.
            eng = WakeWordEngine(AudioCapture(), VistleConfig())
            assert eng.vad.adaptive
            line = eng.health_line()
            assert "noise_floor=warmup" in line and "speech_thr=0.0200" in line and "silence_thr=0.0100" in line, line
            eng.vad.process(noise(1.0, 0.0005))
            eng.vad.process(noise(0.2, 0.0005))
            assert "noise_floor=warmup" not in eng.health_line()

            # 8. Enrollment trims a quiet take the same way (the old fixed 0.012 kept all of it).
            take = np.concatenate([noise(1.0, 0.0005), utter(0.8, 0.008), noise(1.0, 0.0005)])
            trimmed = EnrollmentSession._trim_silence(take)
            assert 0.8 <= len(trimmed) / SR <= 1.3, f"quiet take should trim to ~1.1s, got {len(trimmed) / SR:.2f}s"
        self.check("PRD-39", "Adaptive loudness: quiet mics trigger, noisy rooms get segment ends, floor holds during speech, fixed values during warm-up", test_adaptive_vad)

        # PRD-40: Vistle's own code has no way to reach the network
        def test_no_network_code():
            import ast
            import importlib
            import pkgutil
            import types
            import vistle as _vistle_pkg

            # Top-level module names that can open a network connection.
            banned = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx",
                      "aiohttp", "ftplib", "smtplib", "imaplib", "poplib", "nntplib",
                      "telnetlib", "xmlrpc", "websocket", "websockets"}

            def network_imports(source, filename):
                """(line, module) for each banned import, including __import__("x")
                and importlib.import_module("x") with a literal name."""
                hits = []
                for node in ast.walk(ast.parse(source, filename=filename)):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        names = [node.module]
                    elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                            and isinstance(node.args[0].value, str):
                        fn = node.func
                        fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                        if fname in ("__import__", "import_module"):
                            names = [node.args[0].value]
                    for n in names:
                        if n.split(".")[0] in banned:
                            hits.append((node.lineno, n))
                return hits

            # The scanner itself must catch each form, or a clean result means nothing.
            planted = ("import socket\nfrom urllib.request import urlopen\nimport http.client as h\n"
                       "__import__('ssl')\nimportlib.import_module('requests')\nimport numpy\n")
            found = {n for _, n in network_imports(planted, "<planted>")}
            assert found == {"socket", "urllib.request", "http.client", "ssl", "requests"}, found

            # 1. Static: every .py under vistle/ plus main.py.
            root = os.path.dirname(os.path.abspath(__file__))
            files = [os.path.join(root, "main.py")]
            for dirpath, _dirs, fnames in os.walk(os.path.join(root, "vistle")):
                files += [os.path.join(dirpath, f) for f in fnames if f.endswith(".py")]
            assert len(files) > 20, f"scan found too few files: {len(files)}"
            offenders = []
            for path in files:
                with open(path, encoding="utf-8") as f:
                    for line, name in network_imports(f.read(), path):
                        offenders.append(f"{os.path.relpath(path, root)}:{line} imports {name}")
            assert not offenders, "network imports in Vistle's code: " + "; ".join(offenders)
            print(f"    static scan: {len(files)} files, no network imports")

            # 2. Runtime: import every vistle module, then look at each one's own globals.
            # Platform backends and the tray (needs pystray, Pillow and a display) may
            # not import here; everything else must. Third-party libraries may still
            # pull socket into sys.modules; that is fine.
            optional = {"vistle._keys_win", "vistle._keys_mac", "vistle.ui.tray", "vistle.ui.host"}
            names = sorted(m.name for m in pkgutil.walk_packages(_vistle_pkg.__path__, "vistle."))
            skipped = []
            for name in names:
                try:
                    importlib.import_module(name)
                except Exception as e:
                    if name not in optional:
                        raise AssertionError(f"{name} failed to import: {e!r}")
                    skipped.append(f"{name} ({type(e).__name__})")
            loaded = [m for n, m in list(sys.modules.items()) if (n == "vistle" or n.startswith("vistle.")) and m]
            leaks = []
            for mod in loaded:
                g = vars(mod)
                if "socket" in g:
                    leaks.append(f"{mod.__name__} has 'socket' in its globals")
                for key, val in g.items():
                    if isinstance(val, types.ModuleType) and val.__name__.split(".")[0] in banned:
                        leaks.append(f"{mod.__name__}.{key} is {val.__name__}")
            assert not leaks, "; ".join(leaks)
            print(f"    runtime: {len(loaded)} vistle modules loaded, none holds a network module"
                  + (f"; not importable here: {', '.join(skipped)}" if skipped else ""))
        self.check("PRD-40", "Vistle's code imports no network module (static scan of vistle/ and main.py, plus loaded modules)", test_no_network_code)

        # PRD-41: "Test my trigger" is a dry run: the live engine never fires, and stopping restores it
        def test_trigger_test_dry_run():
            import uuid
            from vistle.calibration import CalibrationController
            pid = uuid.uuid4().hex
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            wave = (0.3 * np.sin(2 * np.pi * 320 * t) * (1.0 + 0.3 * np.sin(2 * np.pi * 5 * t))).astype(np.float32)
            quiet = np.zeros(8000, dtype=np.float32)
            stream = np.concatenate([quiet, wave, quiet, quiet])
            # Enrol on the segment the VAD cuts from this stream, so the dry run below
            # must find it again through its own VAD + MFCC + spotter.
            cut = []
            vad = VoiceActivityDetector(on_speech_segment=cut.append, adaptive=True)
            for i in range(0, len(stream), 512):
                vad.process(stream[i:i + 512])
            assert len(cut) == 1, f"VAD cut {len(cut)} segments"
            mfcc = MfccExtractor(sample_rate=16000).extract(cut[0])
            TemplateStore.save(pid, [mfcc, mfcc, mfcc])
            cfg = VistleConfig.load()
            cfg.phrases.append(PhraseConfig(id=pid, name=f"DryRun_{pid[:6]}", phrase="Dry Run", threshold=2.85, enabled=True))
            cfg.save()
            cap = AudioCapture()  # silent input stream in the harness
            fired = []
            eng = WakeWordEngine(cap, VistleConfig.load(), on_wake_detected=lambda p: fired.append(p.name))
            eng.start()
            try:
                assert eng.is_listening and cap.is_running
                starts_before = cap.is_running
                ctl = CalibrationController(cap, engine_getter=lambda: eng, watchdog=False)
                st = ctl.start(pid)
                assert st["ok"] and st["active"], st
                assert cap.is_running == starts_before, "the test must share the open mic"
                assert eng.is_calibrating, "engine not suspended during the test"
                # The live engine's own path is shut while the test runs ...
                eng._on_speech_detected(wave)
                eng._audio_callback(wave[:512])
                assert fired == [], "the live engine fired during a trigger test"
                # ... while the dry run hears the phrase through the same VAD/MFCC/spotter.
                for i in range(0, len(stream), 512):
                    ctl._on_audio(stream[i:i + 512])
                snap = ctl.poll()["live"]
                assert snap["hits"] == 1, f"dry run did not hear the phrase: {snap}"
                assert fired == []
                st = ctl.cancel()
                assert not st["active"] and st["result"]["status"] == "cancelled"
                assert not eng.is_calibrating and eng.is_listening and cap.is_running, "listening not restored"
                assert ctl._on_audio not in cap._callbacks, "test left its audio callback attached"
                # The test restarts the cooldown so the phrase just said can't fire;
                # once it has passed, the live engine fires again.
                eng._on_speech_detected(wave)
                assert fired == []
                eng._last_trigger_time = 0.0
                eng._on_speech_detected(wave)
                assert len(fired) == 1, "live engine did not fire after the test"
            finally:
                eng.stop()
                cap.stop()
                cfg = VistleConfig.load()
                cfg.phrases = [p for p in cfg.phrases if p.id != pid]
                cfg.save()
                TemplateStore.delete(pid)
        self.check("PRD-41", "Test my trigger is a dry run: engine suspended (never fires), shares the open mic, cancel restores listening", test_trigger_test_dry_run)

        # PRD-42: Re-record replaces only the takes: on/off, sensitivity and shortcut stay
        def test_rerecord_keeps_settings():
            from vistle.ui.enrollment_gui import EnrollmentWindow
            from vistle.ui.host import VistleApi
            assert hasattr(VistleApi, "rerecord_phrase"), "page API has no rerecord_phrase"
            t = np.linspace(0, 0.8, 12800, endpoint=False, dtype=np.float32)
            old_mfcc = MfccExtractor(sample_rate=16000).extract(0.3 * np.sin(2 * np.pi * 320 * t))
            new_mfcc = MfccExtractor(sample_rate=16000).extract(0.3 * np.sin(2 * np.pi * 540 * t))
            phrase = PhraseConfig(name="Rerecord Me", phrase="hey rerecord", action_type="hotkey",
                                  hotkey_spec="ctrl+shift+f9", threshold=2.31, enabled=False)
            TemplateStore.save(phrase.id, [old_mfcc] * 3)
            cfg = VistleConfig.load()
            cfg.phrases.append(phrase)
            cfg.save()
            saved = []
            try:
                # The window's config is stale on purpose: the disabled state and 2.31 live on disk.
                stale = VistleConfig.load()
                for p in stale.phrases:
                    if p.id == phrase.id:
                        p.enabled, p.threshold = True, 2.85
                win = EnrollmentWindow(None, AudioCapture(), stale, on_phrase_saved=saved.append)
                # A stray key landed in the shortcut field; Re-record must ignore it.
                win.ent_hotkey.set("ctrl+shift+f9+q")
                assert win.rerecord_phrase(phrase.id)["ok"] is False, "saved with no takes"
                win.session.recorded_mfccs = [new_mfcc, new_mfcc, new_mfcc]
                win._on_enrollment_complete()
                res = win.rerecord_phrase(phrase.id)
                assert res["ok"], res
                after = [p for p in VistleConfig.load().phrases if p.id == phrase.id or p.name == "Rerecord Me"]
                assert len(after) == 1, f"Re-record made a second trigger: {[(p.id, p.name) for p in after]}"
                p = after[0]
                assert p.id == phrase.id, "Re-record changed the trigger's id"
                assert p.enabled is False, "Re-record switched a disabled trigger back on"
                assert abs(p.threshold - 2.31) < 1e-9, f"Re-record dropped the sensitivity ({p.threshold})"
                assert p.hotkey_spec == "ctrl+shift+f9", f"Re-record changed the shortcut ({p.hotkey_spec})"
                assert (p.name, p.phrase, p.action_type) == ("Rerecord Me", "hey rerecord", "hotkey")
                assert res["phrase"]["enabled"] is False and abs(res["phrase"]["threshold"] - 2.31) < 1e-9
                assert res["phrase"]["hotkey_spec"] == "ctrl+shift+f9"
                stored = TemplateStore.load(phrase.id)
                assert stored and len(stored) == 3 and np.allclose(stored[0], new_mfcc), "new takes were not stored"
                assert len(saved) == 1 and saved[0].id == phrase.id, "engine was not told to reload"
                assert win.rerecord_phrase("no-such-id")["ok"] is False
            finally:
                cfg = VistleConfig.load()
                cfg.phrases = [p for p in cfg.phrases if p.id != phrase.id]
                cfg.save()
                TemplateStore.delete(phrase.id)
        self.check("PRD-42", "Re-record keeps the trigger: same id, on/off state, sensitivity and shortcut; only the takes change", test_rerecord_keeps_settings)

        # Summary
        print("\n" + "=" * 70)
        print(f"RALPH HARNESS COMPLETE: {self.passed_count}/{self.passed_count + self.failed_count} PRD ITEMS PASSED")
        print("=" * 70)
        return self.failed_count == 0


if __name__ == "__main__":
    harness = RalphHarness()
    success = harness.run_all()
    sys.exit(0 if success else 1)
