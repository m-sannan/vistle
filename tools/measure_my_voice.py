"""Measure how well Vistle hears YOUR voice on YOUR mic.

Run it from a source checkout, with Vistle itself closed (tray icon, Exit), so
saying the phrase 20 times does not open your dictation app 20 times:

    python tools/measure_my_voice.py
    python tools/measure_my_voice.py --mic "USB" --phrase "hey wispr"

It walks you through four parts (about 6 minutes):
  1. say the phrase 3 times, to enrol it, as in the app;
  2. say it 20 times, once per prompt;
  3. talk normally, or play a podcast near the mic, for 3 minutes;
  4. stay quiet and type for 1 minute.

The audio stays in memory and goes through the same pipeline as the app
(16 kHz, 512-sample chunks, loudness gate, MFCC, DTW). It is not saved unless
you pass --save DIR. Nothing is sent anywhere. At the end it prints one line
to send back, with the miss rate and false triggers per hour.

    python tools/measure_my_voice.py --save my_takes   # also keep WAVs
    python tools/measure_my_voice.py --from my_takes   # re-run on saved WAVs
"""

import argparse
import json
import os
import sys
import tempfile
import threading
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speech_bench as sb  # noqa: E402  (sets a temp data folder before vistle loads)

import vistle  # noqa: E402

SR = sb.SR
TAKE_SECONDS = 3.0
REPEATS = 20
PROMPT_EVERY = 3.5
TALK_SECONDS = 180.0
QUIET_SECONDS = 60.0


# ------------------------------------------------------------------ recording
class Recorder:
    """Records from the mic with Vistle's own AudioCapture, into memory only."""

    def __init__(self, mic=None):
        from vistle.audio import AudioCapture
        self.cap = AudioCapture(device_name_or_index=mic)
        self._chunks = []
        self._lock = threading.Lock()
        self.cap.add_callback(self._on_audio)

    def _on_audio(self, samples):
        with self._lock:
            self._chunks.append(samples.copy())

    def samples_so_far(self) -> int:
        with self._lock:
            return sum(len(c) for c in self._chunks)

    def record(self, seconds, every=None, on_tick=None) -> np.ndarray:
        """Record for `seconds`. Calls on_tick(i, sample position) every `every` s."""
        with self._lock:
            self._chunks = []
        self.cap.start()
        try:
            t0 = time.monotonic()
            next_tick, i = 0.0, 0
            while True:
                el = time.monotonic() - t0
                if el >= seconds:
                    break
                if every and on_tick and el >= next_tick:
                    on_tick(i, self.samples_so_far())
                    i += 1
                    next_tick += every
                time.sleep(0.02)
        finally:
            self.cap.stop()
        with self._lock:
            audio = np.concatenate(self._chunks) if self._chunks else np.zeros(0, np.float32)
            self._chunks = []
        return audio.astype(np.float32)


def _wait_enter(msg):
    try:
        input(msg)
    except EOFError:
        pass


def record_session(args):
    """Guided recording. Returns the session dict used by evaluate()."""
    rec = Recorder(args.mic)
    phrase = args.phrase
    print(f"\nVistle {vistle.__version__} voice check. Phrase: \"{phrase}\".")
    print("Close Vistle first if it is running. Audio stays in memory"
          + (f" and is saved to {args.save}." if args.save else " and is not saved."))

    print("\nPart 1 of 4: enrolment. Say the phrase once per take, as you would in the app.")
    takes = []
    for k in range(3):
        _wait_enter(f"  Take {k + 1} of 3: press Enter, then say \"{phrase}\". ")
        takes.append(rec.record(TAKE_SECONDS))
        print(f"  Got it (loudest moment {float(np.max(np.abs(takes[-1])) if len(takes[-1]) else 0):.3f}).")

    print(f"\nPart 2 of 4: say \"{phrase}\" {REPEATS} times, once each time you see Now.")
    print("  Say it the way you normally would, not carefully.")
    _wait_enter("  Press Enter to start. ")
    prompts = []

    def prompt(i, pos):
        if i < REPEATS:
            prompts.append(pos / SR)
            print(f"  Now ({i + 1}/{REPEATS})", flush=True)

    phrase_audio = rec.record(REPEATS * PROMPT_EVERY + 1.0, PROMPT_EVERY, prompt)

    print(f"\nPart 3 of 4: talk normally for {args.talk_seconds / 60:.0f} minutes.")
    print("  Read something aloud, chat, or play a podcast or video near the mic.")
    print(f"  Do not say \"{phrase}\".")
    _wait_enter("  Press Enter to start. ")
    talk = rec.record(args.talk_seconds, 30.0,
                      lambda i, pos: print(f"  {args.talk_seconds - 30 * i:.0f} s to go", flush=True))

    print(f"\nPart 4 of 4: stay quiet and type for {args.quiet_seconds / 60:.0f} minute.")
    _wait_enter("  Press Enter to start. ")
    quiet = rec.record(args.quiet_seconds, 15.0,
                       lambda i, pos: print(f"  {args.quiet_seconds - 15 * i:.0f} s to go", flush=True))
    print("\nDone recording. Checking...")
    return {"phrase": phrase, "takes": takes, "phrase_audio": phrase_audio,
            "prompts": prompts, "talk": talk, "quiet": quiet}


# ------------------------------------------------------------------ files (opt-in)
def save_session(sess, d):
    os.makedirs(d, exist_ok=True)
    for k, t in enumerate(sess["takes"]):
        sb.write_wav(os.path.join(d, f"enroll_{k + 1}.wav"), t)
    sb.write_wav(os.path.join(d, "phrase.wav"), sess["phrase_audio"])
    sb.write_wav(os.path.join(d, "talk.wav"), sess["talk"])
    sb.write_wav(os.path.join(d, "quiet.wav"), sess["quiet"])
    with open(os.path.join(d, "session.json"), "w", encoding="utf-8") as f:
        json.dump({"phrase": sess["phrase"], "prompts": sess["prompts"]}, f, indent=2)


def load_session(d, phrase=None):
    meta = {}
    p = os.path.join(d, "session.json")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            meta = json.load(f)
    takes = [sb.read_wav(os.path.join(d, f"enroll_{k}.wav")) for k in (1, 2, 3)]
    phrase_audio = sb.read_wav(os.path.join(d, "phrase.wav"))
    prompts = meta.get("prompts") or [i * PROMPT_EVERY for i in range(REPEATS)]

    def opt(name):
        q = os.path.join(d, name)
        return sb.read_wav(q) if os.path.exists(q) else np.zeros(0, np.float32)

    return {"phrase": meta.get("phrase") or phrase or "hey wispr", "takes": takes,
            "phrase_audio": phrase_audio, "prompts": prompts, "talk": opt("talk.wav"),
            "quiet": opt("quiet.wav")}


# ------------------------------------------------------------------ scoring
def evaluate(sess, verbose=False):
    phrase, threshold = sb.enroll([np.asarray(t, np.float32) for t in sess["takes"]],
                                  spoken=sess["phrase"], verbose=verbose)
    run = sb.run_stream(sess["phrase_audio"], verbose)
    hits, extra = sb.score_windows(run, sess["prompts"], run.seconds)
    n = len(sess["prompts"])
    neg_seconds, neg_triggers, parts = 0.0, 0, {}
    for name in ("talk", "quiet"):
        audio = sess[name]
        if len(audio) < SR:
            continue
        r = sb.run_stream(audio, verbose)
        parts[name] = (len(r.triggers), r.seconds)
        neg_seconds += r.seconds
        neg_triggers += len(r.triggers)
    per_hour = neg_triggers / (neg_seconds / 3600.0) if neg_seconds else float("nan")
    return {"phrase": sess["phrase"], "threshold": threshold, "said": n, "hits": hits,
            "extra": extra, "neg_seconds": neg_seconds, "neg_triggers": neg_triggers,
            "per_hour": per_hour, "parts": parts}


def verdict(r) -> str:
    miss = 1.0 - r["hits"] / r["said"] if r["said"] else 1.0
    if miss <= 0.10 and r["neg_triggers"] == 0 and r["extra"] == 0:
        return "Good: it hears you and stayed quiet otherwise."
    if miss <= 0.25 and r["neg_triggers"] + r["extra"] <= 1:
        return "Usable: a few misses or one false trigger."
    if miss > 0.25:
        return "Poor: it misses you too often. Try enrolling closer to the mic."
    return "Poor: it fires when you did not say the phrase."


def report(r):
    miss = 1.0 - r["hits"] / r["said"] if r["said"] else 1.0
    print("")
    print(f"Said the phrase:   {r['said']} times, heard {r['hits']} (missed {r['said'] - r['hits']}, "
          f"{100 * miss:.0f}%), {r['extra']} extra triggers")
    for name, (n, s) in r["parts"].items():
        print(f"{name.capitalize():18s} {n} false triggers in {s / 60:.1f} min")
    print(f"Calibrated threshold {r['threshold']:.2f}")
    print("")
    ph = r["per_hour"]
    ph_s = f"{ph:.0f} per hour" if ph == ph else "not measured"
    print(f"VISTLE MEASURE {vistle.__version__} {getattr(vistle, '__build__', '')}: "
          f"\"{r['phrase']}\" missed {r['said'] - r['hits']}/{r['said']} ({100 * miss:.0f}%), "
          f"false triggers {r['neg_triggers']} in {r['neg_seconds'] / 60:.1f} min ({ph_s}), "
          f"extra {r['extra']}. {verdict(r)}")


# ------------------------------------------------------------------ self-test
def make_fake_set(d, seed=3):
    """A small espeak set in the --save layout, to prove the tool runs here."""
    rng = np.random.default_rng(seed)

    def pad(x, before=0.6, after=0.9):
        y = np.concatenate([np.zeros(int(before * SR), np.float32), x, np.zeros(int(after * SR), np.float32)])
        return y + sb.background(len(y), rng)

    takes = [pad(sb.at_level(sb.synth(sb.PHRASE, "en-us", s, p))) for s, p in ((0.95, 46), (1.0, 50), (1.05, 54))]
    n = 6
    clips, prompts, pos = [], [], 0
    for i in range(n):
        x = sb.at_level(sb.synth(sb.PHRASE, "en-gb", rng.uniform(0.9, 1.15), int(rng.integers(44, 57))),
                        rng.uniform(-6, 3))
        lag = np.zeros(int(SR * rng.uniform(0.3, 0.8)), np.float32)
        seg = np.concatenate([lag, x])
        seg = np.concatenate([seg, np.zeros(int(PROMPT_EVERY * SR) - len(seg), np.float32)])
        prompts.append(pos / SR)
        clips.append(seg)
        pos += len(seg)
    phrase_audio = np.concatenate(clips + [np.zeros(SR, np.float32)])
    phrase_audio = phrase_audio + sb.background(len(phrase_audio), rng)
    talk = sb.continuous_speech(30.0, seed + 1)
    quiet = sb.key_clicks(15.0, rng)
    quiet = quiet + sb.background(len(quiet), rng)
    save_session({"phrase": sb.PHRASE, "takes": takes, "phrase_audio": phrase_audio,
                  "prompts": prompts, "talk": talk, "quiet": quiet}, d)


def selftest(verbose=False) -> int:
    if not sb.have_espeak():
        print("SKIP: espeak-ng is not installed.")
        return 0
    with tempfile.TemporaryDirectory(prefix="vistle_measure_selftest_") as d:
        make_fake_set(d)
        r = evaluate(load_session(d), verbose)
    report(r)
    ok = r["said"] == 6 and r["hits"] >= 5 and r["parts"].get("talk") and r["parts"].get("quiet")
    print("MEASURE SELFTEST " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Measure Vistle's misses and false triggers on your voice.")
    ap.add_argument("--phrase", default="hey wispr", help="the phrase to enrol (default: hey wispr)")
    ap.add_argument("--mic", default=None, help="part of the microphone's name (default: system default)")
    ap.add_argument("--save", metavar="DIR", default=None, help="also save the recordings as WAV files in DIR")
    ap.add_argument("--from", dest="from_dir", metavar="DIR", default=None,
                    help="re-run on WAVs saved earlier with --save")
    ap.add_argument("--talk-seconds", type=float, default=TALK_SECONDS, help=argparse.SUPPRESS)
    ap.add_argument("--quiet-seconds", type=float, default=QUIET_SECONDS, help=argparse.SUPPRESS)
    ap.add_argument("--verbose", action="store_true", help="show the engine's own log lines")
    ap.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest(args.verbose)
    if args.from_dir:
        sess = load_session(args.from_dir, args.phrase)
    else:
        sess = record_session(args)
        if args.save:
            save_session(sess, args.save)
            print(f"Saved the recordings to {args.save}")
    try:
        r = evaluate(sess, args.verbose)
    except RuntimeError as e:
        print(f"Could not enrol the phrase: {e}")
        print("VISTLE MEASURE: enrolment failed (takes too short or too quiet).")
        return 1
    report(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
