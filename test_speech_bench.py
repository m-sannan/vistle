"""CI version of tools/speech_bench.py: recognition with synthetic speech.

Skips with exit 0 when espeak-ng is not installed. The floors below are what
the code met when they were set (fix8), minus a margin. Raise them when
recognition gets better; never lower them to make a change pass.

    python test_speech_bench.py
"""

import os
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)

# Measured at fix8 (8 takes per condition): clean, voices, speeds, pitches,
# -10 dB and +6 dB gain, and 20 dB SNR noise were all 100%.
FLOORS = {
    ("clean", None): 0.85,
    ("voice", None): 0.85,
    ("speed", None): 0.85,
    ("pitch", None): 0.85,
    ("gain", "gain -10 dB"): 0.85,
    ("gain", "gain +6 dB"): 0.85,
    ("noise", "white noise 20 dB SNR"): 0.75,
    ("noise", "pink noise 20 dB SNR"): 0.75,
    # With the adaptive loudness gate (PRD-39) these went from 0% to 100%.
    ("gain", "gain -20 dB"): 0.75,
    ("noise", "white noise 10 dB SNR"): 0.75,
    ("noise", "pink noise 10 dB SNR"): 0.75,
}
# Not floored: 5 dB SNR noise (white 0%, pink 90% at fix8).
SENTENCE_FALSE_ACCEPTS_MAX = 0
# 0 triggers in 90 s at fix8. One trigger in 90 s is 40 per hour.
CONTINUOUS_TRIGGERS_MAX = 1
# Not a guard yet: at fix8 every near miss ("hey sister", "pay wiser", "hey
# Siri", "hey whiskers", "hey vista") is accepted. Lower this as the spotter
# learns to refuse them.
NEAR_MISS_FALSE_ACCEPTS_MAX = 20

TAKES = 8
SPEECH_SECONDS = 90


def main():
    if shutil.which("espeak-ng") is None:
        print("SKIP: espeak-ng is not installed (apt install espeak-ng).")
        return 0

    import speech_bench as bench

    res = bench.run_bench(quick=False, n_per=TAKES, speech_seconds=SPEECH_SECONDS)
    bench.print_table(res)
    print("")

    failures, passed = [], 0

    def check(ok, msg):
        nonlocal passed
        if ok:
            passed += 1
            print(f"PASS {msg}")
        else:
            failures.append(msg)
            print(f"FAIL {msg}")

    for (group, label), floor in FLOORS.items():
        d = bench.detection(res, group, label)
        name = label or f"{group} (all)"
        check(d == d and d >= floor, f"detection {name}: {100 * d:.0f}% >= {100 * floor:.0f}%")

    check(len(res["positives"]) >= 18, f"positive conditions run: {len(res['positives'])} >= 18")
    check(res["homophone"]["accepted"] >= 1,
          "\"hey whisper\" (same sounds as the phrase) is accepted, so the pipeline reacts at all")
    se = res["sentences"]
    check(se["clips"] >= 40 and se["accepted"] <= SENTENCE_FALSE_ACCEPTS_MAX,
          f"ordinary sentences: {se['accepted']}/{se['clips']} false accepts <= {SENTENCE_FALSE_ACCEPTS_MAX}")
    co = res["continuous"]
    check(co["seconds"] >= 60 and co["triggers"] <= CONTINUOUS_TRIGGERS_MAX,
          f"continuous speech: {co['triggers']} triggers in {co['seconds']:.0f} s <= {CONTINUOUS_TRIGGERS_MAX}")
    nm = res["near_miss"]
    check(nm["accepted"] <= NEAR_MISS_FALSE_ACCEPTS_MAX,
          f"near misses: {nm['accepted']}/{nm['clips']} false accepts <= {NEAR_MISS_FALSE_ACCEPTS_MAX}")

    # Both tests enroll "Hey Wispr". Run the CLI in a fresh process so
    # speech_bench creates its own temporary profile for the second enrollment.
    rc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "measure_my_voice.py"), "--selftest"]
    ).returncode
    check(rc == 0, "measure_my_voice.py --selftest runs end to end")

    print("")
    print(f"SPEECH BENCH: {passed} passed, {len(failures)} failed, {passed + len(failures)} total")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
