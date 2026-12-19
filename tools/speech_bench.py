"""Speech benchmark for Vistle, built on espeak-ng.

Enrols "hey wispr" from three synthetic takes the way the app does, then pushes
positives and negatives through the real pipeline: 512-sample chunks at 16 kHz
into a WakeWordEngine (its own VoiceActivityDetector, MFCC and spotter), and
counts on_wake_detected.

    python tools/speech_bench.py            # full run, prints a table, exits 0
    python tools/speech_bench.py --quick    # fewer takes, 60 s of speech

Synthetic voices are far more alike than people are, so treat the numbers as an
upper bound on detection and a sanity check on false triggers, not as a promise.

Everything runs in a temp data folder that is deleted at exit. No audio is
saved. espeak-ng writes each clip to a temp WAV, which is read and removed.
"""

import argparse
import atexit
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import types
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Never touch the user's real triggers. vistle.config reads this at import.
if "vistle.config" not in sys.modules:
    _DATA_DIR = tempfile.mkdtemp(prefix="vistle_bench_")
    os.environ["VISTLE_DATA_DIR"] = _DATA_DIR
    atexit.register(shutil.rmtree, _DATA_DIR, True)

import vistle.engine as engine_mod  # noqa: E402
from vistle.config import APPDATA_DIR, VistleConfig  # noqa: E402
from vistle.engine import WakeWordEngine  # noqa: E402
from vistle.ui.enrollment_gui import EnrollmentWindow  # noqa: E402

if not os.path.abspath(APPDATA_DIR).startswith(os.path.abspath(tempfile.gettempdir())):
    raise RuntimeError(f"speech_bench must run in a temp data folder, not {APPDATA_DIR}")

SR = 16000
CHUNK = 512
PHRASE = "hey wispr"
# Speech level of a normal mic, as the RMS of the voiced part. -20 dB is a quiet mic.
REF_LEVEL = 0.05
# A real mic is never digitally silent.
MIC_FLOOR = 0.0005
ESPEAK_WPM = 175

NEAR_MISSES = ["hey sister", "pay wiser", "hey Siri", "hey whiskers", "hey vista",
               "wispr", "okay wispr", "sister", "hey wiser"]
# espeak-ng says "wispr" and "whisper" with the same phonemes (w'Isp3), and so do
# most people. It is reported on its own line and not counted as a near miss.
HOMOPHONES = ["hey whisper"]

SENTENCES = [
    "Can you send me the report before lunch tomorrow?",
    "The meeting moved to three o'clock in the small room.",
    "I think the build failed because of a missing file.",
    "Let's grab a coffee after this call.",
    "Hey, did you see the game last night?",
    "My train was late again this morning.",
    "Please remember to water the plants on Friday.",
    "We should update the slides with the new numbers.",
    "The weather is supposed to be nice this weekend.",
    "I'll be working from home on Thursday.",
    "Could you share your screen for a second?",
    "That restaurant on the corner has great noodles.",
    "Hey team, quick update on the launch plan.",
    "The printer on the second floor is out of paper.",
    "She said the package should arrive on Monday.",
    "We need two more people for the football match.",
    "Turn left at the lights and park behind the bank.",
    "I'm going to mute myself while I type this up.",
    "The kids want pizza for dinner again.",
    "Whisper it quietly so nobody else can hear.",
    "Is this the right link for the design review?",
    "Wise words from someone who has done this before.",
    "Let me check my calendar and get back to you.",
    "The new version fixed the crash on startup.",
]

# Voices for positives. A female mbrola voice is tried and skipped if missing.
VOICES = [
    ("en-us (enrolled voice)", "en-us"),
    ("en-gb", "en-gb"),
    ("en-us female (+f3)", "en-us+f3"),
    ("en-gb-x-rp", "en-gb-x-rp"),
    ("en-us female mbrola", "mb-us1"),
]


# ------------------------------------------------------------------ audio helpers
def have_espeak() -> bool:
    return shutil.which("espeak-ng") is not None


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return x.astype(np.float32)
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(sr, SR)
    return resample_poly(x, SR // g, sr // g).astype(np.float32)


def read_wav(path: str) -> np.ndarray:
    """Mono float32 at 16 kHz from a 16-bit or 32-bit PCM WAV."""
    with wave.open(path, "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"unsupported sample width {width} in {path}")
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return _resample(x, sr)


def write_wav(path: str, x: np.ndarray):
    """16-bit mono WAV at 16 kHz. Only for files the user asked for (--save) or test data."""
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


_SYNTH_CACHE = {}


def synth(text: str, voice: str = "en-us", speed: float = 1.0, pitch: int = 50):
    """espeak-ng speech at 16 kHz, or None if the voice is not installed."""
    key = (text, voice, round(speed, 3), int(pitch))
    if key in _SYNTH_CACHE:
        return _SYNTH_CACHE[key]
    with tempfile.TemporaryDirectory(prefix="vistle_tts_") as d:
        path = os.path.join(d, "x.wav")
        cmd = ["espeak-ng", "-v", voice, "-s", str(int(round(ESPEAK_WPM * speed))),
               "-p", str(int(pitch)), "-w", path, text]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) < 1000:
            _SYNTH_CACHE[key] = None
            return None
        x = read_wav(path)
    x = trim(x)
    _SYNTH_CACHE[key] = x
    return x


def trim(x: np.ndarray, rel: float = 0.02) -> np.ndarray:
    """Cut the TTS's own leading and trailing silence."""
    if len(x) == 0:
        return x
    thr = rel * float(np.max(np.abs(x)))
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    return x[max(0, idx[0] - 160): idx[-1] + 160]


def active_level(x: np.ndarray) -> float:
    """RMS of the voiced 20 ms frames, so pauses do not lower the level."""
    n = len(x) // 320
    if n == 0:
        return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    rms = np.sqrt(np.mean(x[: n * 320].reshape(n, 320) ** 2, axis=1))
    act = rms[rms > 0.1 * rms.max()]
    return float(np.sqrt(np.mean(act ** 2))) if len(act) else 0.0


def at_level(x: np.ndarray, gain_db: float = 0.0) -> np.ndarray:
    lvl = active_level(x)
    if lvl <= 0:
        return x.astype(np.float32)
    return (x * (REF_LEVEL * 10 ** (gain_db / 20.0) / lvl)).astype(np.float32)


def pink_noise(n: int, rng) -> np.ndarray:
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(len(spec), dtype=np.float64)
    f[0] = 1.0
    x = np.fft.irfft(spec / np.sqrt(f), n)
    return (x / (np.std(x) + 1e-12)).astype(np.float32)


def background(n: int, rng, kind: str = None, rms: float = 0.0) -> np.ndarray:
    """Mic self-noise, plus white or pink room noise at the given RMS."""
    out = rng.standard_normal(n).astype(np.float32) * MIC_FLOOR
    if kind == "white":
        out += rng.standard_normal(n).astype(np.float32) * rms
    elif kind == "pink":
        out += pink_noise(n, rng) * rms
    return out


def key_clicks(seconds: float, rng, rate_hz: float = 5.0, level: float = 0.08) -> np.ndarray:
    """Typing: short decaying noise bursts at random times."""
    n = int(seconds * SR)
    out = np.zeros(n, dtype=np.float32)
    t = 0.2
    while t < seconds - 0.1:
        start = int(t * SR)
        ln = int(SR * rng.uniform(0.008, 0.025))
        burst = rng.standard_normal(ln) * np.exp(-np.linspace(0, 6, ln)) * level * rng.uniform(0.5, 1.5)
        out[start:start + ln] += burst.astype(np.float32)
        t += rng.exponential(1.0 / rate_hz) + 0.04
    return out


def sequence(clips, gap_s: float = 1.5, lead_s: float = 2.0, tail_s: float = 1.5, rng=None):
    """Lay clips out with silence between. Returns (audio, start times in seconds)."""
    rng = rng or np.random.default_rng(0)
    parts = [np.zeros(int(lead_s * SR), dtype=np.float32)]
    starts = []
    pos = len(parts[0])
    for c in clips:
        starts.append(pos / SR)
        parts.append(c.astype(np.float32))
        pos += len(c)
        g = np.zeros(int(SR * (gap_s + rng.uniform(-0.2, 0.2))), dtype=np.float32)
        parts.append(g)
        pos += len(g)
    parts.append(np.zeros(int(tail_s * SR), dtype=np.float32))
    return np.concatenate(parts), starts


# ------------------------------------------------------------------ the real pipeline
class FakeCapture:
    """Stands in for AudioCapture. The bench pushes chunks to the callbacks."""

    def __init__(self):
        self.callbacks = []
        self._running = False

    def start(self):
        self._running = True

    def stop(self):
        self._running = False

    @property
    def is_running(self):
        return self._running

    def add_callback(self, cb):
        if cb not in self.callbacks:
            self.callbacks.append(cb)

    def remove_callback(self, cb):
        if cb in self.callbacks:
            self.callbacks.remove(cb)

    def feed(self, audio: np.ndarray, on_chunk=None):
        for i in range(0, len(audio) - CHUNK + 1, CHUNK):
            if on_chunk:
                on_chunk(i + CHUNK)
            chunk = audio[i:i + CHUNK].astype(np.float32)
            for cb in list(self.callbacks):
                cb(chunk)


@contextlib.contextmanager
def _quiet(verbose: bool):
    if verbose:
        yield
    else:
        with contextlib.redirect_stdout(io.StringIO()):
            yield


def enroll(takes, name="Open Wispr Flow", spoken="Hey Wispr", verbose=False):
    """Record three takes through the app's own enrolment window logic and save
    the trigger to the (temp) data folder, as the Save button does.

    Each take gets about half a second of mic noise either side, like a person
    pressing Record, speaking and pressing Stop. Returns (phrase, threshold)."""
    rng = np.random.default_rng(1234)
    cap = FakeCapture()
    cfg = VistleConfig()
    with _quiet(verbose):
        win = EnrollmentWindow(None, cap, cfg)
        for take in takes:
            win.start_enrollment()
            pad = int(0.5 * SR)
            audio = np.concatenate([np.zeros(pad, np.float32), take, np.zeros(pad, np.float32)])
            audio = audio + background(len(audio), rng)
            cap.feed(audio)
            res = win.stop_sample()
            if not res.get("ok"):
                raise RuntimeError(f"enrolment take refused: {res}")
        res = win.save_phrase(name=name, spoken=spoken)
    if not res or not res.get("ok"):
        raise RuntimeError(f"saving the trigger failed: {res}")
    phrase = VistleConfig.load().phrases[-1]
    return phrase, phrase.threshold


class Run:
    """One stream through a fresh WakeWordEngine on a simulated clock."""

    def __init__(self, triggers, segments, seconds):
        self.triggers = triggers      # trigger times in seconds
        self.segments = segments      # (end time, frames, reason, distance)
        self.seconds = seconds


def run_stream(audio: np.ndarray, verbose: bool = False) -> Run:
    """Feed audio in 512-sample chunks to a WakeWordEngine built from the saved
    config, as the app does, and record when on_wake_detected fires.

    The engine's cooldown reads time.time(); the clock here follows the audio,
    so the cooldown behaves as it would in real time."""
    clock = {"t": 1_000_000.0}
    triggers, segments = [], []
    fake_time = types.SimpleNamespace(time=lambda: clock["t"], monotonic=lambda: clock["t"])
    real_time, real_spot = engine_mod.time, engine_mod.spot_phrase

    def spy(query, templates, threshold, avg):
        r = real_spot(query, templates, threshold, avg)
        segments.append((clock["t"] - 1_000_000.0, int(query.shape[0]), r.reason, float(r.distance)))
        return r

    def on_wake(_phrase):
        triggers.append(clock["t"] - 1_000_000.0)

    def tick(samples_done):
        clock["t"] = 1_000_000.0 + samples_done / SR

    engine_mod.time = fake_time
    engine_mod.spot_phrase = spy
    try:
        with _quiet(verbose):
            cap = FakeCapture()
            eng = WakeWordEngine(cap, VistleConfig.load(), on_wake_detected=on_wake)
            eng.start()
            cap.feed(audio, on_chunk=tick)
            eng.stop()
    finally:
        engine_mod.time = real_time
        engine_mod.spot_phrase = real_spot
    return Run(triggers, segments, len(audio) / SR)


def score_windows(run: Run, starts, total_s: float):
    """A clip counts as detected when a trigger lands between its start and the
    next clip's start. Returns (hits, extra triggers)."""
    edges = list(starts) + [total_s + 10.0]
    hits, extra = 0, 0
    for i in range(len(starts)):
        n = sum(1 for t in run.triggers if edges[i] <= t < edges[i + 1])
        if n:
            hits += 1
            extra += n - 1
    extra += sum(1 for t in run.triggers if t < edges[0])
    return hits, extra


# ------------------------------------------------------------------ the benchmark
def enrol_hey_wispr(verbose=False):
    """Three takes in one voice with small speed and pitch changes."""
    takes = []
    for speed, pitch in ((0.95, 46), (1.0, 50), (1.05, 54)):
        x = synth(PHRASE, "en-us", speed, pitch)
        if x is None:
            raise RuntimeError("espeak-ng could not synthesise the enrolment takes")
        takes.append(at_level(x))
    return enroll(takes, verbose=verbose)


def conditions(quick: bool):
    """(group, label, voice, speed, pitch, gain dB, noise kind, SNR dB)."""
    out = [("clean", "en-us, as enrolled", "en-us", 1.0, 50, 0, None, None)]
    for label, v in VOICES[1:]:
        out.append(("voice", label, v, 1.0, 50, 0, None, None))
    for s in ((0.8, 1.25) if quick else (0.8, 0.9, 1.1, 1.25)):
        out.append(("speed", f"speed {s:g}x", "en-us", s, 50, 0, None, None))
    for p in (35, 65):
        out.append(("pitch", f"pitch {p}", "en-us", 1.0, p, 0, None, None))
    for g in ((-20, 6) if quick else (-20, -10, 6)):
        out.append(("gain", f"gain {g:+d} dB", "en-us", 1.0, 50, g, None, None))
    for kind in ("white", "pink"):
        for snr in ((20, 5) if quick else (20, 10, 5)):
            out.append(("noise", f"{kind} noise {snr} dB SNR", "en-us", 1.0, 50, 0, kind, snr))
    return out


def run_positive(cond, n: int, seed: int, verbose=False):
    group, label, voice, speed, pitch, gain, kind, snr = cond
    rng = np.random.default_rng(seed)
    clips = []
    for _ in range(n):
        x = synth(PHRASE, voice, speed * rng.uniform(0.97, 1.03), pitch + int(rng.integers(-4, 5)))
        if x is None:
            return None
        clips.append(at_level(x, gain))
    audio, starts = sequence(clips, rng=rng)
    noise_rms = REF_LEVEL * 10 ** (gain / 20.0) / 10 ** (snr / 20.0) if kind else 0.0
    audio = audio + background(len(audio), rng, kind, noise_rms)
    run = run_stream(audio, verbose)
    hits, extra = score_windows(run, starts, run.seconds)
    capped = sum(1 for s in run.segments if s[1] >= 340)
    return {"group": group, "label": label, "n": n, "hits": hits, "extra": extra,
            "long_segments": capped}


def run_clips(texts_voices, seed: int, verbose=False):
    """Each clip on its own with pauses. Returns per-clip trigger counts."""
    rng = np.random.default_rng(seed)
    clips, names = [], []
    for text, voice, speed in texts_voices:
        x = synth(text, voice, speed, 50)
        if x is None:
            continue
        clips.append(at_level(x))
        names.append(f"{text} [{voice} {speed:g}x]")
    audio, starts = sequence(clips, gap_s=1.6, rng=rng)
    audio = audio + background(len(audio), rng)
    run = run_stream(audio, verbose)
    edges = list(starts) + [run.seconds + 10.0]
    counts = [sum(1 for t in run.triggers if edges[i] <= t < edges[i + 1]) for i in range(len(starts))]
    return names, counts


def continuous_speech(seconds: float, seed: int) -> np.ndarray:
    """Sentences back to back with short natural pauses, several voices and speeds."""
    rng = np.random.default_rng(seed)
    voices = ["en-us", "en-gb", "en-us+f3", "en-gb-x-rp"]
    parts, total, i = [np.zeros(int(1.0 * SR), np.float32)], 0.0, 0
    while total < seconds:
        text = SENTENCES[i % len(SENTENCES)]
        voice = voices[(i // len(SENTENCES) + i) % len(voices)]
        x = synth(text, voice, float(rng.choice([0.9, 1.0, 1.1])), int(rng.integers(40, 61)))
        i += 1
        if x is None:
            continue
        x = at_level(x, float(rng.uniform(-4, 2)))
        parts.append(x)
        parts.append(np.zeros(int(SR * rng.uniform(0.1, 0.45)), np.float32))
        total += (len(x) + len(parts[-1])) / SR
    audio = np.concatenate(parts)
    return audio + background(len(audio), rng)


def run_bench(quick=False, n_per=None, speech_seconds=None, seed=7, verbose=False, log=print):
    """Run everything. Returns a dict of results (used by test_speech_bench.py)."""
    n_per = n_per or (5 if quick else 10)
    speech_seconds = speech_seconds or (60 if quick else 180)
    phrase, threshold = enrol_hey_wispr(verbose)
    log(f"Enrolled '{PHRASE}' from 3 en-us takes; calibrated threshold {threshold:.2f}")

    positives, skipped = [], []
    for k, cond in enumerate(conditions(quick)):
        r = run_positive(cond, n_per, seed + k, verbose)
        if r is None:
            skipped.append(cond[1])
            continue
        positives.append(r)

    near = [(t, v, s) for t in NEAR_MISSES for v in ("en-us", "en-gb") for s in (1.0, 1.1)]
    near_names, near_counts = run_clips(near, seed + 100, verbose)

    homo = [(t, v, 1.0) for t in HOMOPHONES for v in ("en-us", "en-gb")]
    _, homo_counts = run_clips(homo, seed + 150, verbose)

    sent = [(t, v, 1.0) for t in SENTENCES for v in ("en-us", "en-gb")]
    sent_names, sent_counts = run_clips(sent, seed + 200, verbose)

    stream = continuous_speech(speech_seconds, seed + 300)
    run = run_stream(stream, verbose)
    per_hour = len(run.triggers) / (run.seconds / 3600.0)

    return {
        "threshold": threshold,
        "positives": positives,
        "skipped": skipped,
        "near_miss": {"clips": len(near_counts), "accepted": sum(1 for c in near_counts if c),
                      "which": [n for n, c in zip(near_names, near_counts) if c]},
        "homophone": {"clips": len(homo_counts), "accepted": sum(1 for c in homo_counts if c)},
        "sentences": {"clips": len(sent_counts), "accepted": sum(1 for c in sent_counts if c),
                      "which": [n for n, c in zip(sent_names, sent_counts) if c]},
        "continuous": {"seconds": run.seconds, "triggers": len(run.triggers),
                       "per_hour": per_hour, "segments": len(run.segments),
                       "reasons": _reasons(run)},
    }


def _reasons(run: Run) -> dict:
    out = {}
    for seg in run.segments:
        out[seg[2]] = out.get(seg[2], 0) + 1
    return out


def detection(results, group=None, label=None) -> float:
    rows = [r for r in results["positives"]
            if (group is None or r["group"] == group) and (label is None or r["label"] == label)]
    n = sum(r["n"] for r in rows)
    return (sum(r["hits"] for r in rows) / n) if n else float("nan")


def print_table(res, out=print):
    out("")
    out(f"{'Positives (\"hey wispr\")':38s} {'detected':>10s} {'rate':>6s} {'extra':>6s} {'3.5s segs':>9s}")
    out("-" * 74)
    for r in res["positives"]:
        rate = 100.0 * r["hits"] / r["n"]
        out(f"{r['label']:38s} {r['hits']:>4d} / {r['n']:<3d} {rate:5.0f}% {r['extra']:>6d} {r['long_segments']:>9d}")
    for s in res["skipped"]:
        out(f"{s:38s} {'skipped (voice not installed)':>34s}")
    out("-" * 74)
    for g in ("clean", "voice", "speed", "pitch", "gain", "noise"):
        d = detection(res, g)
        if d == d:
            out(f"  {g:10s} detection {100 * d:5.1f}%")
    out(f"  {'all':10s} detection {100 * detection(res):5.1f}%")
    out("")
    nm, se, co = res["near_miss"], res["sentences"], res["continuous"]
    out("Negatives")
    out("-" * 74)
    out(f"Near-miss phrases           false accepts {nm['accepted']:>3d} / {nm['clips']}")
    for w in nm["which"]:
        out(f"    accepted: {w}")
    ho = res["homophone"]
    out(f"Homophone \"hey whisper\"    accepted     {ho['accepted']:>3d} / {ho['clips']}  (same sounds as the phrase)")
    out(f"Ordinary sentences          false accepts {se['accepted']:>3d} / {se['clips']}")
    for w in se["which"]:
        out(f"    accepted: {w}")
    out(f"Continuous speech {co['seconds']:5.0f} s   false triggers {co['triggers']:>3d}"
        f"  ({co['per_hour']:.0f} per hour)")
    why = ", ".join(f"{k} {v}" for k, v in sorted(co["reasons"].items(), key=lambda kv: -kv[1]))
    out(f"    {co['segments']} segments scored; spotter verdicts: {why}")
    out("")
    out(f"Threshold {res['threshold']:.2f}. Synthetic voices: read detection as an upper bound.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="fewer takes and 60 s of continuous speech")
    ap.add_argument("--takes", type=int, default=None, help="takes per positive condition")
    ap.add_argument("--speech-seconds", type=float, default=None, help="length of the continuous speech stream")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--verbose", action="store_true", help="show the engine's own log lines")
    args = ap.parse_args(argv)
    if not have_espeak():
        print("espeak-ng is not installed; nothing to measure. (apt install espeak-ng)")
        return 0
    res = run_bench(args.quick, args.takes, args.speech_seconds, args.seed, args.verbose)
    print_table(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
