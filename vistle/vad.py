import numpy as np
from collections import deque
from typing import Callable, Optional, Tuple

# Adaptive loudness. Thresholds follow the room's noise floor, so a quiet mic
# still triggers and a noisy room still gets segment ends.
# A floor of 0.0025 RMS gives the old fixed 0.02 / 0.01.
K_SPEECH = 8.0        # speech starts this many times above the floor
K_SILENCE = 4.0       # speech ends below this many times the floor
MIN_SPEECH = 0.004    # quiet mic (floor ~0.0005): speech peaks of 0.006+ trigger
MAX_SPEECH = 0.04     # noisy room: speech still has to be clearly louder than noise
MIN_SILENCE = 0.002
MAX_SILENCE = 0.025   # steady noise up to ~0.02 RMS still counts as silence
FLOOR_WINDOW_MS = 2000    # recent non-speech chunks the floor is taken from
FLOOR_PERCENTILE = 20     # a low percentile ignores short sounds that did not trigger
WARMUP_MS = 500           # until this much non-speech is heard, use the fixed values
STEADY_RATIO = 0.5        # a capped cut this even (quiet quarter vs median) is noise


def adaptive_thresholds(floor: float) -> Tuple[float, float]:
    """Speech and silence thresholds for a noise floor. Silence is always below speech."""
    speech = min(max(floor * K_SPEECH, MIN_SPEECH), MAX_SPEECH)
    silence = min(max(floor * K_SILENCE, MIN_SILENCE), MAX_SILENCE)
    return speech, min(silence, speech * 0.75)


class VoiceActivityDetector:
    """
    Energy-based Voice Activity Detector (VAD).
    Identifies utterance boundaries and extracts speech segments.
    """
    def __init__(
        self,
        sample_rate: int = 16000,
        speech_threshold: float = 0.02,
        silence_threshold: float = 0.01,
        min_speech_duration_ms: int = 250,
        silence_timeout_ms: int = 400,
        max_speech_duration_ms: int = 3500,
        on_speech_segment: Optional[Callable[[np.ndarray], None]] = None,
        adaptive: bool = False
    ):
        self.sample_rate = sample_rate
        # The fixed values. Adaptive mode uses them during warm-up.
        self.fixed_speech_threshold = speech_threshold
        self.fixed_silence_threshold = silence_threshold
        self.speech_threshold = speech_threshold
        self.silence_threshold = silence_threshold
        self.adaptive = adaptive
        self.min_speech_samples = int(sample_rate * min_speech_duration_ms / 1000)
        self.silence_timeout_samples = int(sample_rate * silence_timeout_ms / 1000)
        self.max_speech_samples = int(sample_rate * max_speech_duration_ms / 1000)
        self.on_speech_segment = on_speech_segment

        # Keep the onset that sits just under the energy threshold. A fast
        # phrase loses its first consonant otherwise, and then only a slow
        # take still matches enrollment.
        self._preroll_max = int(sample_rate * 0.120)
        self._preroll = deque()
        self._preroll_count = 0

        self._in_speech = False
        self._speech_buffer = []
        self._speech_rms = []
        self._silent_samples_count = 0
        self._total_speech_samples = 0
        self._onset_preroll = 0   # pre-roll samples in front of the current segment

        # Noise floor state (adaptive mode only). Kept across reset(), which
        # only ends the current segment.
        self._floor_window_samples = int(sample_rate * FLOOR_WINDOW_MS / 1000)
        self._warmup_samples = int(sample_rate * WARMUP_MS / 1000)
        self.reset_floor()

    @property
    def in_speech(self) -> bool:
        """True while a segment is open (speech heard, end not reached yet)."""
        return self._in_speech

    @property
    def samples_since_onset(self) -> int:
        """Samples from the chunk that opened the current segment (pre-roll not
        counted) to now, trailing silence included. Valid inside on_speech_segment,
        so a caller can tell when the speech began."""
        return max(0, self._total_speech_samples - self._onset_preroll)

    @property
    def noise_floor(self) -> Optional[float]:
        """The current floor estimate, or None until warm-up is over."""
        return self._floor if self._floor_ready else None

    def reset_floor(self):
        """Forget the floor and warm up again, for example on a new mic."""
        self._floor_hist = deque()   # (rms, samples) of recent non-speech chunks
        self._floor_hist_count = 0
        self._nonspeech_seen = 0
        self._floor = 0.0
        self._floor_ready = False
        self.speech_threshold = self.fixed_speech_threshold
        self.silence_threshold = self.fixed_silence_threshold

    def _add_floor_samples(self, values):
        for rms, n in values:
            self._floor_hist.append((rms, n))
            self._floor_hist_count += n
            self._nonspeech_seen += n
        while self._floor_hist and (self._floor_hist_count - self._floor_hist[0][1]) >= self._floor_window_samples:
            self._floor_hist_count -= self._floor_hist.popleft()[1]
        if self._nonspeech_seen < self._warmup_samples:
            return
        self._floor = float(np.percentile([r for r, _ in self._floor_hist], FLOOR_PERCENTILE))
        self._floor_ready = True
        self.speech_threshold, self.silence_threshold = adaptive_thresholds(self._floor)

    def reset(self):
        self._in_speech = False
        self._speech_buffer.clear()
        self._speech_rms = []
        self._silent_samples_count = 0
        self._total_speech_samples = 0
        self._onset_preroll = 0
        self._preroll.clear()
        self._preroll_count = 0

    def _push_preroll(self, chunk: np.ndarray):
        self._preroll.append(chunk)
        self._preroll_count += len(chunk)
        while self._preroll and (self._preroll_count - len(self._preroll[0])) >= self._preroll_max:
            self._preroll_count -= len(self._preroll.popleft())

    def process(self, chunk: np.ndarray):
        """Process a chunk of float32 audio samples."""
        if len(chunk) == 0:
            return

        # Subtract DC bias offset before computing RMS
        centered = chunk - np.mean(chunk)
        rms = float(np.sqrt(np.mean(centered ** 2)))

        if not self._in_speech:
            if rms >= self.speech_threshold:
                if self.adaptive:
                    self._speech_rms = [(rms, len(chunk))]
                self._in_speech = True
                self._speech_buffer = list(self._preroll) + [chunk]
                self._onset_preroll = self._preroll_count
                self._total_speech_samples = sum(len(c) for c in self._speech_buffer)
                self._preroll.clear()
                self._preroll_count = 0
                self._silent_samples_count = 0
            else:
                self._push_preroll(chunk)
                # The floor only learns outside speech, so it cannot creep up
                # while someone talks.
                if self.adaptive:
                    self._add_floor_samples([(rms, len(chunk))])
        else:
            self._speech_buffer.append(chunk)
            self._total_speech_samples += len(chunk)
            if self.adaptive:
                self._speech_rms.append((rms, len(chunk)))

            if rms < self.silence_threshold:
                self._silent_samples_count += len(chunk)
            else:
                self._silent_samples_count = 0

            # Check if silence timeout reached or max speech duration exceeded
            if (self._silent_samples_count >= self.silence_timeout_samples or 
                self._total_speech_samples >= self.max_speech_samples):
                # Cut at the max length: the room may have got louder than the
                # floor we know (noise that never stops). If the segment was
                # steady, learn from its quietest quarter so the floor catches up.
                # Speech has deep dips between sounds, so it is not learned.
                if self.adaptive and self._silent_samples_count < self.silence_timeout_samples:
                    ordered = sorted(self._speech_rms)
                    quiet = ordered[:max(1, len(ordered) // 4)]
                    median = ordered[len(ordered) // 2][0]
                    if quiet[-1][0] >= STEADY_RATIO * median:
                        self._add_floor_samples(quiet)

                if self._total_speech_samples >= self.min_speech_samples:
                    speech_segment = np.concatenate(self._speech_buffer)
                    # Trim trailing silence
                    if self._silent_samples_count > 0:
                        keep_len = max(self.min_speech_samples, len(speech_segment) - self._silent_samples_count)
                        speech_segment = speech_segment[:keep_len]

                    if self.on_speech_segment:
                        try:
                            self.on_speech_segment(speech_segment)
                        except Exception as e:
                            print(f"[Vistle VAD] Callback error: {e}")

                self.reset()
