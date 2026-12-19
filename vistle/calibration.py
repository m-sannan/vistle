"""Test my trigger: a 30-second dry run of one trigger on the real pipeline.

The user says their phrase three times, then stays quiet or talks normally for
five seconds. Every chunk goes through the same adaptive VAD, MFCC features and
spotter (DTW) the live engine uses, with the trigger's saved templates and
threshold. The result says whether the trigger works and, when it does not,
why: a silent or very quiet mic, false triggers, or missed phrases. When a
safe threshold change would have fixed what was heard, it is offered.

Hard guarantee: this module never presses keys or starts apps. It does not
import vistle.hotkey or vistle.actions (test_calibration.py checks that), and
the live engine is suspended for the whole test (WakeWordEngine
.suspend_for_calibration), so nothing else fires either.

Privacy: audio is turned into MFCC numbers in memory and dropped, as in
enrollment. Nothing from a test is written to disk unless the user accepts a
sensitivity change, which saves one number (the threshold) in config.json.

Two layers:
- CalibrationSession: headless, deterministic. Time is counted in audio samples,
  so a test fed recorded or synthetic audio behaves the same on every machine.
- CalibrationController: owns the session's life on the shared AudioCapture,
  the engine suspend/restore, and mic failures. The window's page polls it.
"""

import math
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

import numpy as np

from vistle.config import PhraseConfig, VistleConfig
from vistle.mfcc import MfccExtractor
from vistle.spotter import evaluate as spot_phrase, resembles_ignored
from functools import partial
from vistle.template_store import TemplateStore
from vistle.vad import VoiceActivityDetector

SAMPLE_RATE = 16000
TARGET_HITS = 3
TARGET_WINDOW_S = 20.0     # time to say the phrase three times
QUIET_WINDOW_S = 5.0       # quiet / normal talk check
QUIET_GRACE_S = 1.5        # let a sentence that is still going end before scoring
CARRYOVER_S = 0.05         # a segment that began before the quiet step is not a false trigger

# Thresholds a sensitivity change may set. VistleConfig.load() resets anything
# outside 1.8-3.2 to 2.85, and enrollment calibrates 2.5-3.0.
MIN_THRESHOLD = 2.20
MAX_THRESHOLD = 3.20
MAX_NUDGE = 0.70   # above ~2.6 the spotter caps make the threshold nearly inert, so 0.7 is ~0.4 effective
NUDGE_STEP = 0.05

# Mic level rules (RMS of float samples, full scale 1.0).
DEAD_PEAK_RMS = 0.0001     # under this the mic sends digital silence: muted, dead or blocked
SILENT_PEAK_RMS = 0.002    # under this nothing louder than a quiet room reached the mic
VOICE_OVER_FLOOR = 3.0     # a peak this many times the room's floor means a voice reached the mic
QUIET_PEAK_RMS = 0.008     # speech this low barely clears the quietest speech gate (0.004)
NOISY_FLOOR_RMS = 0.008    # a room noise floor above this is loud

# Level meter scale for the page (dBFS).
METER_MIN_DB = -60.0
METER_MAX_DB = -10.0
LEVEL_SMOOTHING = 0.35     # weight of the newest chunk in the smoothed level

PHASE_TARGET = "target"
PHASE_QUIET = "quiet"
PHASE_DONE = "done"

STATUS_PASS = "pass"
STATUS_NO_AUDIO = "no_audio"
STATUS_QUIET = "quiet"
STATUS_FALSE_TRIGGERS = "false_triggers"
STATUS_MISSED = "missed"
STATUS_CANCELLED = "cancelled"
STATUS_ERROR = "error"


def meter(rms: Optional[float]) -> float:
    """0..1 position of an RMS value on the page's level meter (log scale)."""
    if rms is None or not math.isfinite(rms) or rms <= 0:
        return 0.0
    db = 20.0 * math.log10(max(rms, 1e-9))
    return float(min(1.0, max(0.0, (db - METER_MIN_DB) / (METER_MAX_DB - METER_MIN_DB))))


def clamp_threshold(value: float) -> float:
    return round(min(MAX_THRESHOLD, max(MIN_THRESHOLD, float(value))), 2)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


@dataclass
class Attempt:
    """One utterance the VAD cut during the test."""
    phase: str            # target, quiet, or carryover (said before the quiet step began)
    start_s: float
    end_s: float
    frames: int
    accepted: bool
    distance: float
    reason: str

    def to_dict(self):
        d = asdict(self)
        d["distance"] = None if not math.isfinite(self.distance) else round(self.distance, 3)
        return d


@dataclass
class CalibrationResult:
    status: str
    title: str
    detail: str
    summary: str
    hits: int = 0
    target_hits: int = TARGET_HITS
    false_triggers: int = 0
    utterances: int = 0
    peak_rms: float = 0.0
    noise_floor: Optional[float] = None
    speech_threshold: Optional[float] = None
    noisy_room: bool = False
    threshold: float = 2.85
    recommendation: Optional[str] = None      # looser, tighter, re-record, move-closer, check-mic
    recommended_threshold: Optional[float] = None
    match_distances: List[float] = field(default_factory=list)
    miss_distances: List[float] = field(default_factory=list)
    attempts: List[dict] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == STATUS_PASS

    def to_dict(self):
        d = asdict(self)
        d["passed"] = self.passed
        return d


def error_result(message: str, threshold: float = 2.85, title: str = "The microphone stopped") -> CalibrationResult:
    return CalibrationResult(
        status=STATUS_ERROR, title=title, detail=message, summary="Test stopped",
        threshold=threshold, recommendation="check-mic",
    )


class CalibrationSession:
    """Dry run of one trigger. Feed it 16 kHz float audio; it never fires anything.

    Thread-safe: feed() runs on the audio thread, snapshot()/result() on the UI's.
    """

    def __init__(
        self,
        templates,
        threshold: float,
        phrase_name: str = "",
        sample_rate: int = SAMPLE_RATE,
        target_hits: int = TARGET_HITS,
        target_window_s: float = TARGET_WINDOW_S,
        quiet_window_s: float = QUIET_WINDOW_S,
        spot: Callable = spot_phrase,
    ):
        bank = [np.asarray(t, dtype=np.float32) for t in (templates or [])]
        bank = [t for t in bank if t.ndim == 2 and t.shape[0] > 0]
        if not bank:
            raise ValueError("This trigger has no saved recording to test against.")
        self.templates = bank
        self.avg_frames = float(np.mean([t.shape[0] for t in bank]))
        self.threshold = float(threshold)
        self.phrase_name = phrase_name or "your phrase"
        self.sample_rate = int(sample_rate)
        self.target_hits = int(target_hits)
        self.target_window_s = float(target_window_s)
        self.quiet_window_s = float(quiet_window_s)
        self._spot = spot

        self._lock = threading.RLock()  # feed -> vad -> _on_segment re-enters on one thread
        self._mfcc = MfccExtractor(sample_rate=self.sample_rate)
        self.vad = VoiceActivityDetector(
            sample_rate=self.sample_rate, on_speech_segment=self._on_segment, adaptive=True
        )
        self._samples = 0
        self._phase_start = 0
        self._quiet_start_s: Optional[float] = None
        self.phase = PHASE_TARGET
        self.cancelled = False
        self.level = 0.0
        self.peak_rms = 0.0
        self.hits = 0
        self.false_triggers = 0
        self.attempts: List[Attempt] = []
        self._queries = []          # (phase, mfcc) for rescoring or explicit soundalike training
        self.last_event: Optional[str] = None
        self.last_distance: Optional[float] = None
        self._event_seq = 0
        self._result: Optional[CalibrationResult] = None

    # ---- audio ----

    def feed(self, samples) -> None:
        x = np.asarray(samples, dtype=np.float32).ravel()
        if x.size == 0:
            return
        with self._lock:
            if self.phase == PHASE_DONE:
                return
            centered = x - float(np.mean(x))
            rms = float(np.sqrt(np.mean(centered * centered)))
            if not math.isfinite(rms):
                rms = 0.0
            self.level = rms if self._samples == 0 else (
                LEVEL_SMOOTHING * rms + (1.0 - LEVEL_SMOOTHING) * self.level)
            self.peak_rms = max(self.peak_rms, rms)
            self._samples += x.size
            self.vad.process(x)
            self._advance()

    def _now_s(self) -> float:
        return self._samples / self.sample_rate

    def _phase_elapsed_s(self) -> float:
        return (self._samples - self._phase_start) / self.sample_rate

    def _on_segment(self, segment: np.ndarray) -> None:
        # Called by the VAD from inside feed(), with the lock held.
        if self.phase == PHASE_DONE:
            return
        end_s = self._now_s()
        # When the speech began: the VAD counts from its onset chunk, trailing silence
        # included. len(segment) has that silence cut, so it would read ~0.4 s late.
        onset = self.vad.samples_since_onset or len(segment)
        start_s = max(0.0, end_s - onset / self.sample_rate)
        mfcc = self._mfcc.extract(segment)
        frames = int(mfcc.shape[0]) if getattr(mfcc, "ndim", 0) == 2 else 0
        if frames < 5:
            return
        phase = self.phase
        if phase == PHASE_QUIET and self._quiet_start_s is not None \
                and start_s < self._quiet_start_s - CARRYOVER_S:
            # Began before the quiet step: a take still being said when the 20 s ran
            # out counts as a take, never as a false trigger.
            phase = PHASE_TARGET if self.hits < self.target_hits else "carryover"
        res = self._spot(mfcc, self.templates, self.threshold, self.avg_frames)
        accepted = bool(res.accept)
        distance = float(res.distance)
        self.attempts.append(Attempt(phase, round(start_s, 2), round(end_s, 2), frames,
                                     accepted, distance, str(res.reason)))
        self._queries.append((phase, mfcc))
        self.last_distance = distance if math.isfinite(distance) else None
        self._event_seq += 1
        if phase == PHASE_TARGET:
            if accepted:
                self.hits += 1
                self.last_event = "heard"
                if self.hits >= self.target_hits and self.phase == PHASE_TARGET:
                    self._enter_quiet()
            else:
                self.last_event = "near-miss" if res.reason in ("near-miss", "checked") else "not-matched"
        elif phase == PHASE_QUIET:
            if accepted:
                self.false_triggers += 1
                self.last_event = "false-trigger"
            else:
                self.last_event = "ignored"
        print(f"[Vistle Test] {phase} utterance {frames}f: {res.reason} distance {distance:.3f} "
              f"(thresh {self.threshold:.2f}) hits={self.hits} false={self.false_triggers}")

    def _enter_quiet(self) -> None:
        self.phase = PHASE_QUIET
        self._phase_start = self._samples
        self._quiet_start_s = self._now_s()

    def _advance(self) -> None:
        if self.phase == PHASE_TARGET and self._phase_elapsed_s() >= self.target_window_s:
            self._enter_quiet()
        elif self.phase == PHASE_QUIET:
            elapsed = self._phase_elapsed_s()
            if elapsed >= self.quiet_window_s:
                if self.vad.in_speech and elapsed < self.quiet_window_s + QUIET_GRACE_S:
                    return  # a sentence is still going; score it before finishing
                self._finish_locked()

    # ---- control ----

    def finish(self) -> CalibrationResult:
        with self._lock:
            return self._finish_locked()

    def cancel(self) -> CalibrationResult:
        with self._lock:
            if self.phase != PHASE_DONE:
                self.cancelled = True
            return self._finish_locked()

    def _finish_locked(self) -> CalibrationResult:
        if self._result is None:
            self.phase = PHASE_DONE
            self._result = self._diagnose()
        return self._result

    @property
    def done(self) -> bool:
        return self.phase == PHASE_DONE

    def result(self) -> Optional[CalibrationResult]:
        with self._lock:
            return self._result

    def snapshot(self) -> dict:
        with self._lock:
            floor = self.vad.noise_floor
            gate = float(self.vad.speech_threshold)
            if self.phase == PHASE_TARGET:
                remaining = max(0.0, self.target_window_s - self._phase_elapsed_s())
            elif self.phase == PHASE_QUIET:
                remaining = max(0.0, self.quiet_window_s - self._phase_elapsed_s())
            else:
                remaining = 0.0
            return {
                "phase": self.phase,
                "elapsed_s": round(self._now_s(), 2),
                "remaining_s": round(remaining, 1),
                "hits": self.hits,
                "target_hits": self.target_hits,
                "false_triggers": self.false_triggers,
                "utterances": len(self.attempts),
                "level": round(self.level, 5),
                "level_meter": round(meter(self.level), 3),
                "peak_rms": round(self.peak_rms, 5),
                "noise_floor": None if floor is None else round(floor, 5),
                "floor_meter": None if floor is None else round(meter(floor), 3),
                "speech_threshold": round(gate, 5),
                "gate_meter": round(meter(gate), 3),
                "in_speech": bool(self.vad.in_speech),
                "last_event": self.last_event,
                "last_distance": None if self.last_distance is None else round(self.last_distance, 3),
                "event_seq": self._event_seq,
            }

    # ---- scoring ----

    def counts_at(self, threshold: float):
        """(hits, false triggers) this test would have had at another threshold."""
        hits = false = 0
        for phase, q in self._queries:
            if phase not in (PHASE_TARGET, PHASE_QUIET):
                continue
            if self._spot(q, self.templates, float(threshold), self.avg_frames).accept:
                if phase == PHASE_TARGET:
                    hits += 1
                else:
                    false += 1
        return min(hits, self.target_hits), false

    def _candidates(self, direction: int):
        cur = self.threshold
        lo = max(MIN_THRESHOLD, cur - MAX_NUDGE)
        hi = min(MAX_THRESHOLD, cur + MAX_NUDGE)
        steps = int(round((MAX_THRESHOLD - MIN_THRESHOLD) / NUDGE_STEP))
        grid = [round(MIN_THRESHOLD + i * NUDGE_STEP, 2) for i in range(steps + 1)]
        grid = [t for t in grid if lo - 1e-9 <= t <= hi + 1e-9]
        if direction > 0:
            return [t for t in grid if t > cur + 1e-9]           # closest first
        return sorted((t for t in grid if t < cur - 1e-9), reverse=True)

    def recommend_threshold(self) -> Optional[float]:
        """The smallest safe threshold change that fixes what this test heard, or None.

        False triggers: the closest tighter threshold with no false trigger that still
        hears every phrase that was heard. Misses: the closest looser threshold that
        hears more of the phrases without adding a false trigger. Bounded to
        MIN_THRESHOLD..MAX_THRESHOLD and MAX_NUDGE from the current value.
        """
        if self.false_triggers > 0:
            for t in self._candidates(-1):
                h, f = self.counts_at(t)
                if f == 0 and h >= self.hits:
                    return t
            return None
        if self.hits < self.target_hits:
            best, best_hits = None, self.hits
            for t in self._candidates(+1):
                h, f = self.counts_at(t)
                if f == 0 and h > best_hits:
                    best, best_hits = t, h
                    if h >= self.target_hits:
                        break
            return best
        return None

    def _diagnose(self) -> CalibrationResult:
        name = self.phrase_name
        floor = self.vad.noise_floor
        noisy = floor is not None and floor >= NOISY_FLOOR_RMS
        target_attempts = [a for a in self.attempts if a.phase == PHASE_TARGET]
        base = dict(
            hits=self.hits, target_hits=self.target_hits, false_triggers=self.false_triggers,
            utterances=len(self.attempts), peak_rms=round(self.peak_rms, 5),
            noise_floor=None if floor is None else round(floor, 5),
            speech_threshold=round(float(self.vad.speech_threshold), 5), noisy_room=noisy,
            threshold=round(self.threshold, 2),
            match_distances=[round(a.distance, 3) for a in self.attempts if a.accepted and math.isfinite(a.distance)],
            miss_distances=[round(a.distance, 3) for a in target_attempts if not a.accepted and math.isfinite(a.distance)],
            attempts=[a.to_dict() for a in self.attempts],
        )
        summary = (f"{self.hits}/{self.target_hits} heard, "
                   f"{_plural(self.false_triggers, 'false trigger')}")
        noise_note = (" Your room is fairly noisy, which makes this harder."
                      if noisy else "")

        if self.cancelled:
            return CalibrationResult(STATUS_CANCELLED, "Test stopped",
                                     "Nothing was changed. You can test this trigger any time from its menu.",
                                     summary, **base)

        if self._samples == 0 or self.peak_rms < DEAD_PEAK_RMS:
            return CalibrationResult(
                STATUS_NO_AUDIO, "Vistle can't hear your microphone",
                "The mic sent almost pure silence. Check that it isn't muted, that the right "
                "microphone is picked in your sound settings, and that Vistle is allowed to use it.",
                summary, recommendation="check-mic", **base)

        # A quiet room on a working mic is not a dead mic: only call the voice quiet
        # when something clearly louder than the room was heard.
        voice_heard = bool(target_attempts) or (
            self.peak_rms >= SILENT_PEAK_RMS
            and (floor is None or self.peak_rms >= VOICE_OVER_FLOOR * floor))
        if self.hits == 0 and not voice_heard:
            return CalibrationResult(
                STATUS_MISSED, f"Heard 0 of {self.target_hits}",
                f"Vistle didn't hear you say “{name}”. If you said it, check that the right "
                "microphone is picked in your sound settings and isn't muted, then try again.",
                summary, recommendation="check-mic", **base)

        if self.hits < self.target_hits and self.peak_rms < QUIET_PEAK_RMS:
            return CalibrationResult(
                STATUS_QUIET, "Your microphone is very quiet",
                f"Vistle heard {self.hits} of {self.target_hits}. Your voice barely reached it. "
                "Move closer to the mic or raise its input volume, then try again.",
                summary, recommendation="move-closer", **base)

        rec = self.recommend_threshold()

        if self.false_triggers > 0:
            missed = self.target_hits - self.hits
            also = f" It also missed {_plural(missed, 'take')}." if missed > 0 else ""
            if rec is not None:
                detail = (f"It thought it heard “{name}” {_plural(self.false_triggers, 'time')} while you "
                          f"were quiet or talking.{also} A stricter setting ({rec:.2f}) would have ignored "
                          "that and still caught your phrase.")
                recommendation = "tighter"
            else:
                detail = (f"It thought it heard “{name}” {_plural(self.false_triggers, 'time')} while you "
                          f"were quiet or talking.{also} Re-record the phrase, or pick a longer, more "
                          "distinctive phrase, so everyday speech doesn't sound like it.")
                recommendation = "re-record"
            return CalibrationResult(STATUS_FALSE_TRIGGERS, "It fired on other sounds",
                                     detail + noise_note, summary, recommendation=recommendation,
                                     recommended_threshold=rec, **base)

        if self.hits < self.target_hits:
            if rec is not None:
                detail = (f"A slightly looser setting ({rec:.2f}) would have caught more of your takes "
                          "and still ignored the quiet check.")
                recommendation = "looser"
            elif not target_attempts:
                detail = ("Vistle didn't hear you say it. Speak at your normal volume, a little closer "
                          "to the mic.")
                recommendation = "move-closer"
            else:
                detail = ("The way you said it now is different from your three recordings. Re-record "
                          "the phrase the way you normally say it.")
                recommendation = "re-record"
            return CalibrationResult(STATUS_MISSED, f"Heard {self.hits} of {self.target_hits}",
                                     detail + noise_note, summary, recommendation=recommendation,
                                     recommended_threshold=rec, **base)

        missed = sum(1 for a in target_attempts if not a.accepted)
        if missed:
            detail = (f"Vistle heard “{name}” {self.hits} of {self.hits + missed} times and ignored "
                      f"everything else. If it misses you often, re-record the phrase the way you "
                      "normally say it.")
        else:
            detail = f"Vistle heard “{name}” every time and ignored everything else."
        return CalibrationResult(STATUS_PASS, "Your trigger works", detail + noise_note, summary, **base)


def apply_threshold(phrase_id: str, threshold: float) -> Optional[PhraseConfig]:
    """Save a new threshold for one trigger (atomic config save). Returns the
    updated phrase, or None if the trigger no longer exists."""
    value = clamp_threshold(threshold)
    cfg = VistleConfig.load()
    for phrase in cfg.phrases:
        if phrase.id == phrase_id:
            phrase.threshold = value
            cfg.save()
            print(f"[Vistle Test] Sensitivity for '{phrase.name}' set to {value:.2f}")
            return phrase
    return None


def mic_error_message(exc: BaseException) -> str:
    text = str(exc) or type(exc).__name__
    low = text.lower()
    if any(k in low for k in ("permission", "denied", "not authorized", "not permitted", "-9986", "unanticipated host")):
        return ("Vistle isn't allowed to use the microphone. Allow it in your system's privacy "
                "settings (Microphone), then try again.")
    if "audio system unavailable" in low:
        return "No audio system was found on this computer, so the microphone can't be opened."
    return (f"Vistle could not open the microphone ({text}). Check that it is plugged in and "
            "not held exclusively by another app.")


class CalibrationController:
    """Runs one test at a time on the app's shared AudioCapture.

    start():  suspends the live engine (no matching, no key presses), attaches to the
              mic stream that is already open, or opens it if listening was off.
    poll():   live meter and progress for the page; finishes, fails or times out the
              test as needed.
    cancel(): stops it. Done, Skip, closing the window, a dead mic and every error
              path end in _teardown_locked(), which restores what was there before:
              the engine's matching, and the mic closed again only if this test
              opened it and the engine does not need it.
    """

    STALL_S = 3.0          # audio was flowing and then stopped for this long: the mic died
    FIRST_FRAME_S = 12.0   # the first audio may wait on the OS microphone permission prompt
    POLL_TIMEOUT_S = 8.0   # the page stopped asking (window gone): cancel
    MAX_WALL_S = TARGET_WINDOW_S + QUIET_WINDOW_S + QUIET_GRACE_S + 15.0

    def __init__(
        self,
        audio_capture,
        engine_getter: Callable[[], object] = lambda: None,
        on_config_changed: Optional[Callable[[], None]] = None,
        clock: Callable[[], float] = time.monotonic,
        watchdog: bool = True,
        session_factory: Callable[..., CalibrationSession] = CalibrationSession,
    ):
        self.audio_capture = audio_capture
        self._engine_getter = engine_getter
        self.on_config_changed = on_config_changed
        self._clock = clock
        self._watchdog_enabled = watchdog
        self._session_factory = session_factory
        self._lock = threading.RLock()
        self._session: Optional[CalibrationSession] = None
        self._phrase: Optional[PhraseConfig] = None
        self._active = False
        self._opened_mic = False
        self._suspended_engine = None
        self._result: Optional[CalibrationResult] = None
        self._error: Optional[str] = None
        self._started_at = 0.0
        self._last_frame_at = 0.0
        self._last_poll_at = 0.0
        self._first_frame_s = self.FIRST_FRAME_S
        self._generation = 0

    @property
    def active(self) -> bool:
        return self._active

    def _engine(self):
        try:
            return self._engine_getter()
        except Exception:
            return None

    # ---- lifecycle ----

    def start(self, phrase_id: str, *, draft=None, templates=None) -> dict:
        with self._lock:
            if self._active:
                self._cancel_locked()
            self._result = None
            self._error = None
            self._phrase = None
            self._session = None
            self._draft = draft is not None
            phrase = draft if self._draft else next(
                (p for p in VistleConfig.load().phrases if p.id == phrase_id), None)
            if phrase is None:
                return self._fail_before_start("That trigger no longer exists.", "Trigger not found")
            self._phrase = phrase
            engine = self._engine()
            if engine is not None and getattr(engine, "_is_listening", False) and getattr(engine, "_is_paused", False):
                return self._fail_before_start(
                    "Vistle is paused while your app has the microphone. Finish dictating, then test again.",
                    "Paused for your app")
            try:
                bank, self._ignored = ((templates, []) if self._draft else TemplateStore.load_bank(phrase.id))
                session = self._session_factory(
                    bank or [],
                    phrase.threshold, phrase.phrase or phrase.name,
                    **({"spot": partial(spot_phrase, ignored=self._ignored)} if self._ignored else {}),
                    **({"target_hits": 1, "target_window_s": 10, "quiet_window_s": 1.5}
                       if self._draft else {}))
            except ValueError as e:
                return self._fail_before_start(f"{e} Re-record it.", "Nothing to test yet")

            self._session = session
            self._active = True
            self._generation += 1
            now = self._clock()
            self._started_at = self._last_poll_at = now
            self._last_frame_at = 0.0
            cap = self.audio_capture
            try:
                if engine is not None and hasattr(engine, "suspend_for_calibration"):
                    engine.suspend_for_calibration()
                    self._suspended_engine = engine
                cap.add_callback(self._on_audio)
                if not cap.is_running:
                    cap.start()
                    self._opened_mic = True
            except Exception as e:
                message = mic_error_message(e)
                print(f"[Vistle Test] Could not open the microphone: {e}")
                self._error = message
                self._result = error_result(message, phrase.threshold, "Can't open the microphone")
                self._teardown_locked()
                return self._status_locked(ok=False)
            # Opening the mic can block (first-run permission prompt), so the first
            # frame gets the long grace only when this test opened the mic. A mic that
            # was already open has no prompt pending: use the normal stall check.
            self._first_frame_s = self.FIRST_FRAME_S if self._opened_mic else self.STALL_S
            now = self._clock()
            self._started_at = self._last_poll_at = now
            print(f"[Vistle Test] Testing '{phrase.name}' (say “{phrase.phrase}”), threshold {phrase.threshold:.2f}"
                  f"{' - opened the mic for the test' if self._opened_mic else ' - sharing the open mic'}")
            if self._watchdog_enabled:
                gen = self._generation
                threading.Thread(target=self._watchdog_loop, args=(gen,), daemon=True,
                                 name="vistle-trigger-test").start()
            return self._status_locked()

    def _fail_before_start(self, message: str, title: str) -> dict:
        threshold = self._phrase.threshold if self._phrase is not None else 2.85
        self._error = message
        self._result = error_result(message, threshold, title)
        self._result.recommendation = "re-record" if title == "Nothing to test yet" else None
        return self._status_locked(ok=False)

    def _on_audio(self, samples) -> None:
        # Audio thread. The session has its own lock; don't take the controller's.
        session = self._session
        if session is None or not self._active:
            return
        self._last_frame_at = self._clock()
        session.feed(samples)

    def poll(self) -> dict:
        with self._lock:
            self._last_poll_at = self._clock()
            self._tick_locked()
            return self._status_locked()

    def tick(self) -> None:
        """One watchdog step (the thread calls this; tests call it directly)."""
        with self._lock:
            self._tick_locked()

    def _tick_locked(self) -> None:
        if not self._active or self._session is None:
            return
        session = self._session
        now = self._clock()
        if session.done:
            self._result = session.result()
            self._teardown_locked()
            return
        if not self.audio_capture.is_running:
            self._mic_failed("The microphone stopped during the test (unplugged or taken by another app).")
            return
        if self._last_frame_at:
            stalled = now - self._last_frame_at > self.STALL_S
        else:
            stalled = now - self._started_at > self._first_frame_s
        if stalled:
            self._mic_failed("No sound is coming from the microphone. It may be unplugged, muted in "
                             "hardware, or blocked in your privacy settings.")
            return
        if now - self._last_poll_at > self.POLL_TIMEOUT_S:
            print("[Vistle Test] The window stopped asking for progress; stopping the test.")
            self._cancel_locked()
            return
        if now - self._started_at > self.MAX_WALL_S:
            self._result = session.finish()
            self._teardown_locked()

    def _mic_failed(self, message: str) -> None:
        print(f"[Vistle Test] {message}")
        self._error = message
        if self._session is not None:
            self._session.cancel()
        threshold = self._phrase.threshold if self._phrase else 2.85
        self._result = error_result(message, threshold)
        self._teardown_locked()

    def cancel(self) -> dict:
        with self._lock:
            self._cancel_locked()
            return self._status_locked()

    def _cancel_locked(self) -> None:
        if not self._active:
            return
        if self._session is not None:
            self._result = self._session.cancel()
        self._teardown_locked()

    def _teardown_locked(self) -> None:
        """Restore the state from before start(). Safe to call more than once."""
        was_active = self._active
        self._active = False
        self._generation += 1
        cap = self.audio_capture
        try:
            cap.remove_callback(self._on_audio)
        except Exception:
            pass
        engine = self._suspended_engine
        listening_on = None if engine is None else bool(getattr(engine, "_is_listening", True))
        if self._opened_mic:
            wants = bool(engine.wants_mic()) if engine is not None and hasattr(engine, "wants_mic") else False
            if not wants:
                try:
                    cap.stop()
                except Exception as e:
                    print(f"[Vistle Test] Could not close the microphone: {e}")
            self._opened_mic = False
        if engine is not None:
            try:
                engine.resume_after_calibration()
            except Exception as e:
                print(f"[Vistle Test] Could not restore listening: {e}")
            self._suspended_engine = None
        if was_active:
            if not self._draft:
                self._note_state_locked(listening_on)
            r = self._result
            print(f"[Vistle Test] Finished: {r.status if r else 'stopped'}"
                  + (f" ({r.summary})" if r else ""))

    def _note_state_locked(self, listening_on: Optional[bool]) -> None:
        """A test result is about the phrase. Say plainly when the trigger still
        won't run: it is switched off, or Listening is off."""
        r = self._result
        if r is None or r.status in (STATUS_CANCELLED, STATUS_ERROR) or self._phrase is None:
            return
        enabled = bool(getattr(self._phrase, "enabled", True))
        notes = []
        if not enabled:
            notes.append("This trigger is switched off, so it won't run until you turn it on.")
        if listening_on is False:
            notes.append("Listening is off, so Vistle won't react to it until you turn listening on.")
        if not notes:
            return
        if r.status == STATUS_PASS:
            r.title = ("It works, but it's switched off" if not enabled
                       else "It works, but listening is off")
        r.detail = (r.detail + " " + " ".join(notes)).strip()

    def _watchdog_loop(self, generation: int) -> None:
        while True:
            time.sleep(0.25)
            with self._lock:
                if generation != self._generation or not self._active:
                    return
                try:
                    self._tick_locked()
                except Exception as e:
                    print(f"[Vistle Test] Watchdog error: {e}")
                    self._mic_failed(f"The test stopped unexpectedly ({e}).")
                    return

    # ---- results ----

    def update_soundalikes(self, phrase_id, reset=False):
        """Persist only the false matches from a completed, confirmed dry run."""
        with self._lock:
            session, result = self._session, self._result
            if (self._active or not session or not result or self._draft or
                    self._phrase.id != phrase_id or result.status in (STATUS_CANCELLED, STATUS_ERROR)):
                return {"ok": False, "error": "Test the saved trigger first."}
            bank, previous = TemplateStore.load_bank(phrase_id)
            if (not bank or len(bank) != len(session.templates) or
                    any(not np.array_equal(a, b) for a, b in zip(bank, session.templates))):
                return {"ok": False, "error": "The recordings changed. Test again."}
            examples = []
            if not reset:
                if not result.false_triggers or result.hits < result.target_hits:
                    return {"ok": False, "error": "Complete all three matches first."}
                targets = [q for phase, q in session._queries if phase == PHASE_TARGET]
                for (phase, q), attempt in zip(session._queries, session.attempts):
                    if phase == PHASE_QUIET and attempt.accepted:
                        if (not resembles_ignored(q, bank, [q]) or
                                any(resembles_ignored(t, bank, [q]) for t in targets)):
                            return {"ok": False, "error": "Too close to your wake phrase. Try a clearer example."}
                        examples.append(q)
                if not examples:
                    return {"ok": False, "error": "No soundalike heard."}
                examples = (previous + examples)[-12:]
            TemplateStore.save(phrase_id, bank, ignored=examples)
            self._result = None
        if self.on_config_changed:
            self.on_config_changed()
        return {"ok": True, "count": len(examples)}

    def apply_recommendation(self) -> dict:
        """Save the recommended threshold for the tested trigger and reload the engine."""
        with self._lock:
            r = self._result
            phrase = self._phrase
            if self._active:
                return {"ok": False, "error": "Wait for the test to finish."}
            if r is None or phrase is None or self._draft or r.recommended_threshold is None:
                return {"ok": False, "error": "No sensitivity change to apply."}
            updated = apply_threshold(phrase.id, r.recommended_threshold)
            if updated is None:
                return {"ok": False, "error": "That trigger no longer exists."}
            old = phrase.threshold
            self._phrase = updated
        if self.on_config_changed:
            try:
                self.on_config_changed()
            except Exception as e:
                print(f"[Vistle Test] Reload after sensitivity change failed: {e}")
        return {"ok": True, "phrase_id": updated.id, "threshold": updated.threshold, "previous": old}

    def _status_locked(self, ok: bool = True) -> dict:
        phrase = self._phrase
        out = {
            "ok": ok,
            "active": self._active,
            "phrase": None if phrase is None else {
                "id": phrase.id, "name": phrase.name, "phrase": phrase.phrase,
                "threshold": round(float(phrase.threshold), 2),
            },
            "live": self._session.snapshot() if self._session is not None else None,
            "result": self._result.to_dict() if self._result is not None else None,
            "error": self._error,
        }
        if out["result"] and not self._draft:
            out["result"]["ignored_count"] = len(getattr(self, "_ignored", ()))
        if not ok and self._error:
            out["error"] = self._error
        return out
