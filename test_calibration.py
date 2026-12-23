"""Tests for "Test my trigger" (vistle/calibration.py and its UI wiring).

    python test_calibration.py            (Linux CI: xvfb-run -a python test_calibration.py)

Everything runs on synthetic voiced audio through Vistle's real VAD, MFCC and
spotter, on a fake microphone, in a throwaway data folder. Nothing here opens a
real mic or presses a key. The UI checks drive app.html in headless Chromium
through Playwright, bridged to the real Python API; they are skipped (not failed)
when Playwright or Chromium is not installed, unless VISTLE_REQUIRE_UI=1 is set
(Linux CI sets it), in which case a missing or broken Playwright/Chromium fails them.
"""

import ast
import os
import sys
import tempfile
import threading
import time
import traceback

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ["VISTLE_DATA_DIR"] = tempfile.mkdtemp(prefix="vistle_calib_test_")

import numpy as np  # noqa: E402

from vistle import calibration as cal  # noqa: E402
from vistle.calibration import CalibrationController, CalibrationSession  # noqa: E402
from vistle.config import PhraseConfig, VistleConfig  # noqa: E402
from vistle.engine import WakeWordEngine  # noqa: E402
from vistle.mfcc import MfccExtractor  # noqa: E402
from vistle.spotter import SpotResult  # noqa: E402
from vistle.template_store import TemplateStore  # noqa: E402

SR = 16000
CHUNK = 512


# ---------------------------------------------------------------- helpers

class FakeCapture:
    """Same surface as AudioCapture. feed() delivers chunks synchronously."""

    def __init__(self, fail_start=None):
        self._callbacks = []
        self._lock = threading.RLock()
        self.is_running = False
        self.fail_start = fail_start
        self.starts = 0
        self.stops = 0

    def add_callback(self, cb):
        with self._lock:
            if cb not in self._callbacks:
                self._callbacks.append(cb)

    def remove_callback(self, cb):
        with self._lock:
            if cb in self._callbacks:
                self._callbacks.remove(cb)

    @property
    def callbacks(self):
        with self._lock:
            return list(self._callbacks)

    def start(self):
        if self.fail_start is not None:
            raise self.fail_start
        if not self.is_running:
            self.starts += 1
        self.is_running = True

    def stop(self):
        if self.is_running:
            self.stops += 1
        self.is_running = False

    def request_device_refresh(self):
        pass

    def default_changed(self):
        return False

    def feed(self, audio, chunk=CHUNK, realtime=0.0):
        audio = np.asarray(audio, dtype=np.float32)
        for i in range(0, len(audio), chunk):
            if not self.is_running:
                return
            part = audio[i:i + chunk]
            for cb in self.callbacks:
                cb(part)
            if realtime:
                time.sleep(len(part) / SR * realtime)


def vowel(f1, f2, dur, f0, gain):
    n = int(dur * SR)
    t = np.arange(n) / SR
    ph = 2 * np.pi * np.cumsum(f0 * (1 + 0.03 * np.sin(2 * np.pi * 3 * t))) / SR
    x = np.zeros(n)
    for k in range(1, 40):
        fk = k * f0
        if fk > 7000:
            break
        a = np.exp(-((fk - f1) / 120) ** 2) + 0.7 * np.exp(-((fk - f2) / 180) ** 2) + 0.02
        x += a * np.sin(k * ph)
    env = np.minimum(1, np.minimum(t / 0.03, (dur - t) / 0.03))
    x = x * env
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * gain


# A three-vowel "phrase", a near variant of it (formants shifted 18%), and
# unrelated talk. Streamed through the real VAD + spotter against noisy,
# trimmed templates: phrase ~0.9, variant ~1.93 (refused at threshold 2.20,
# accepted from 2.30 up), talk ~2.4 (refused).
PHRASE = [(700, 1200, 0.18), (300, 2300, 0.16), (500, 900, 0.22)]
VARIANT = [(f1 * 1.18, f2 / 1.18, d) for f1, f2, d in PHRASE]
TALK = [(300, 800, 0.15), (650, 1700, 0.12), (400, 2000, 0.18), (550, 1000, 0.14),
        (350, 2500, 0.16), (600, 1400, 0.2)]


def say(vowels, rng, gain=0.1, speed=1.0, f0=140):
    out = []
    for f1, f2, d in vowels:
        out.append(vowel(f1, f2, d * speed * rng.uniform(0.95, 1.05), f0 * rng.uniform(0.97, 1.03), gain))
        out.append(np.zeros(int(0.04 * SR)))
    return np.concatenate(out).astype(np.float32)


def room(seconds, rng, rms=0.0008):
    return (rng.standard_normal(int(seconds * SR)) * rms).astype(np.float32)


def mix(base, clip, at_s):
    out = base.copy()
    i = int(at_s * SR)
    out[i:i + len(clip)] += clip[:len(out) - i]
    return out


def test_stream(takes, quiet_clips=(), rng=None, lead=1.0, gap=1.2, quiet_s=7.0, noise=0.0008):
    """Room noise, the takes with gaps, then a quiet stretch with optional talk in it."""
    rng = rng or np.random.default_rng(5)
    parts = [room(lead, rng, noise)]
    for take in takes:
        parts.append(take + room(len(take) / SR, rng, noise))
        parts.append(room(gap, rng, noise))
    quiet = room(quiet_s, rng, noise)
    at = 1.0
    for clip in quiet_clips:
        quiet = mix(quiet, clip, at)
        at += len(clip) / SR + 0.8
    parts.append(quiet)
    return np.concatenate(parts).astype(np.float32)


def make_templates(rng, n=3):
    """Like enrollment: a take with room noise around it, trimmed, then MFCCs."""
    from vistle.enrollment import EnrollmentSession
    ex = MfccExtractor()
    out = []
    for _ in range(n):
        a = np.concatenate([room(0.5, rng), say(PHRASE, rng), room(0.5, rng)])
        a = a + room(len(a) / SR, rng)
        out.append(ex.extract(EnrollmentSession._trim_silence(a)))
    return out


def add_trigger(threshold=2.85, name="Open Wispr Flow", spoken="Hey Wispr", rng=None):
    """Save a trigger straight to config + templates with a chosen threshold."""
    rng = rng or np.random.default_rng(11)
    phrase = PhraseConfig(name=name, phrase=spoken, hotkey_spec="ctrl+shift+space",
                          threshold=threshold, enabled=True)
    TemplateStore.save(phrase.id, make_templates(rng))
    cfg = VistleConfig.load()
    cfg.phrases = [p for p in cfg.phrases if p.name != name]
    cfg.phrases.append(phrase)
    cfg.save()
    return phrase


def clear_triggers():
    cfg = VistleConfig.load()
    for p in cfg.phrases:
        TemplateStore.delete(p.id)
    cfg.phrases = []
    cfg.save()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Rig:
    """Live engine + controller on one fake mic, as TrayApp + SettingsWindow wire them."""

    def __init__(self, listening=True, clock=None, fail_start=None):
        self.cap = FakeCapture(fail_start=fail_start)
        self.fired = []
        self.engine = WakeWordEngine(self.cap, VistleConfig.load(), on_wake_detected=self.fired.append)
        if listening:
            self.engine.start()
        self.reloads = 0
        self.clock = clock or Clock()
        self.ctl = CalibrationController(self.cap, engine_getter=lambda: self.engine,
                                         on_config_changed=self._reload, clock=self.clock, watchdog=False)

    def _reload(self):
        self.reloads += 1
        self.engine.reload_phrases()

    def run(self, phrase_id, audio, step_s=0.5):
        """Start a test, feed audio while polling like the page does, return the final status."""
        st = self.ctl.start(phrase_id)
        assert st["ok"], st
        step = int(step_s * SR)
        for i in range(0, len(audio), step):
            self.clock.t += step_s
            self.cap.feed(audio[i:i + step])
            st = self.ctl.poll()
            if not st["active"]:
                return st
        return self.ctl.poll()


class Skip(Exception):
    pass


# Linux CI sets VISTLE_REQUIRE_UI=1 so the headless UI checks can't quietly skip there.
REQUIRE_UI = os.environ.get("VISTLE_REQUIRE_UI", "").strip().lower() in ("1", "true", "yes")


RESULTS = []


def case(cid, desc):
    def deco(fn):
        RESULTS.append((cid, desc, fn))
        return fn
    return deco


# ---------------------------------------------------------------- cases

@case("CAL-01", "calibration.py can't press keys: no hotkey/actions/network imports, no sender names")
def _():
    src = open(os.path.join(ROOT, "vistle", "calibration.py"), encoding="utf-8").read()
    banned = {"vistle.hotkey", "vistle.actions", "vistle._keys_win", "vistle._keys_mac",
              "socket", "ssl", "http", "urllib", "requests", "subprocess", "ctypes", "pynput", "keyboard"}
    for node in ast.walk(ast.parse(src)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
        for n in names:
            assert not any(n == b or n.startswith(b + ".") for b in banned), f"calibration imports {n}"
        if isinstance(node, ast.Name):
            assert node.id not in ("HotkeySender", "ActionExecutor"), node.id
        if isinstance(node, ast.Attribute):
            assert node.attr not in ("send", "execute", "press", "SendInput"), node.attr


@case("CAL-02", "Real pipeline dry run: 3/3 heard, 0 false triggers; live engine and hotkeys never fire")
def _():
    from unittest.mock import patch
    import vistle.hotkey as hk
    import vistle.actions as acts
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(21)
    audio = test_stream([say(PHRASE, rng, speed=s) for s in (1.0, 0.9, 1.1)],
                        quiet_clips=[say(TALK, rng)], rng=rng)

    # Control: the same stream fires the live engine when no test is running,
    # so "nothing fired" below means the suspension worked.
    ctrl = Rig()
    ctrl.cap.feed(audio)
    assert len(ctrl.fired) >= 1, "control run: the engine should fire on this audio"

    rig = Rig()
    sent = []
    with patch.object(hk.HotkeySender, "send", side_effect=lambda *a, **k: sent.append(a)), \
            patch.object(acts.ActionExecutor, "execute", side_effect=lambda *a, **k: sent.append(a)):
        st = rig.run(phrase.id, audio)
    r = st["result"]
    assert r and r["status"] == "pass", r
    assert r["hits"] == 3 and r["false_triggers"] == 0, r
    assert r["summary"] == "3/3 heard, 0 false triggers", r["summary"]
    assert r["recommended_threshold"] is None
    assert len(r["match_distances"]) == 3 and all(d < 2.05 for d in r["match_distances"]), r["match_distances"]
    assert any(a["phase"] == "quiet" and not a["accepted"] for a in r["attempts"]), "talk was not heard/scored"
    assert rig.fired == [] and sent == [], f"something fired during the test: {rig.fired} {sent}"
    assert not rig.engine.is_calibrating and rig.engine.is_listening, "engine not restored"
    assert rig.ctl._on_audio not in rig.cap.callbacks


@case("CAL-03", "Silent mic is 'no_audio'; very quiet mic is 'quiet' with move-closer advice")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(3)
    rig = Rig()
    st = rig.run(phrase.id, np.zeros(int(27 * SR), dtype=np.float32))
    r = st["result"]
    assert r["status"] == "no_audio" and r["recommendation"] == "check-mic", r
    assert "muted" in r["detail"]

    rig = Rig()
    takes = [say(PHRASE, rng, gain=0.0025) for _ in range(3)]
    audio = test_stream(takes, rng=rng, noise=0.0002, quiet_s=27)
    st = rig.run(phrase.id, audio)
    r = st["result"]
    assert r["status"] == "quiet", r
    assert cal.SILENT_PEAK_RMS <= r["peak_rms"] < cal.QUIET_PEAK_RMS, r["peak_rms"]
    assert r["recommendation"] == "move-closer" and "closer" in r["detail"]
    assert rig.fired == []


@case("CAL-04", "False trigger in the quiet check: diagnosed, safe tighter threshold found, saved, retest passes")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(4)
    takes = [say(PHRASE, rng) for _ in range(3)]
    audio = test_stream(takes, quiet_clips=[say(VARIANT, rng)], rng=rng)
    rig = Rig()
    st = rig.run(phrase.id, audio)
    r = st["result"]
    assert r["status"] == "false_triggers", r
    assert r["false_triggers"] >= 1 and r["hits"] == 3, r
    rec = r["recommended_threshold"]
    assert r["recommendation"] == "tighter" and rec is not None, r
    assert cal.MIN_THRESHOLD <= rec < 2.85 and 2.85 - rec <= cal.MAX_NUDGE + 1e-9, rec
    assert rig.fired == []

    res = rig.ctl.apply_recommendation()
    assert res["ok"] and abs(res["threshold"] - rec) < 1e-9, res
    saved = next(p for p in VistleConfig.load().phrases if p.id == phrase.id)
    assert abs(saved.threshold - rec) < 1e-9, "threshold not persisted (or reset by the loader)"
    assert rig.reloads == 1, "engine was not reloaded after the change"
    st = rig.run(phrase.id, audio)
    assert st["result"]["status"] == "pass", st["result"]


@case("CAL-SOUND", "Explicit soundalike training protects the three target takes and can be undone")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(4)
    takes = [say(PHRASE, rng) for _ in range(3)]
    audio = test_stream(takes, quiet_clips=[say(VARIANT, rng)], rng=rng)
    rig = Rig()
    result = rig.run(phrase.id, audio)["result"]
    assert result["hits"] == 3 and result["false_triggers"] == 1
    assert not TemplateStore.load_bank(phrase.id)[1]
    assert not rig.ctl.update_soundalikes("missing")["ok"]
    assert rig.ctl.update_soundalikes(phrase.id)["count"] == 1
    assert len(rig.engine.ignored[phrase.id]) == 1
    result = rig.run(phrase.id, audio)["result"]
    assert result["hits"] == 3 and result["false_triggers"] == 0, result
    assert result["ignored_count"] == 1 and result["threshold"] == 2.85
    assert rig.ctl.update_soundalikes(phrase.id, reset=True)["count"] == 0
    assert rig.run(phrase.id, audio)["result"]["false_triggers"] == 1
    assert not rig.fired


@case("CAL-BATCH", "Two distinct soundalikes can be confirmed together and retested with fresh takes")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(4)
    other = [(f1 / 1.18, f2 * 1.18, d) for f1, f2, d in PHRASE]
    rig = Rig()

    def run():
        takes = [say(PHRASE, rng) for _ in range(3)]
        clips = [say(VARIANT, rng), say(other, rng)]
        return rig.run(phrase.id, test_stream(takes, quiet_clips=clips, rng=rng))["result"]

    before = run()
    assert (before["hits"], before["false_triggers"]) == (3, 2), before
    assert not TemplateStore.load_bank(phrase.id)[1]
    assert rig.ctl.update_soundalikes(phrase.id) == {"ok": True, "count": 2}
    assert len(TemplateStore.load_bank(phrase.id)[1]) == 2
    after = run()
    assert (after["hits"], after["false_triggers"]) == (3, 0), after
    assert after["threshold"] == before["threshold"] == 2.85
    assert not rig.fired


@case("CAL-05", "Missed takes: diagnosed, looser threshold recommended, saved, retest on the same audio passes")
def _():
    clear_triggers()
    phrase = add_trigger(2.20)
    rng = np.random.default_rng(6)
    takes = [say(VARIANT, rng) for _ in range(3)]
    audio = test_stream(takes, rng=rng, quiet_s=26)
    rig = Rig()
    st = rig.run(phrase.id, audio)
    r = st["result"]
    assert r["status"] == "missed" and r["hits"] < 3, r
    assert r["title"].startswith("Heard ")
    rec = r["recommended_threshold"]
    assert r["recommendation"] == "looser" and rec is not None and 2.2 < rec <= 2.5, r
    assert len(r["miss_distances"]) >= 1
    res = rig.ctl.apply_recommendation()
    assert res["ok"], res
    st = rig.run(phrase.id, audio)
    assert st["result"]["status"] == "pass", st["result"]
    # No recommendation pending after a pass: applying again is refused.
    assert not rig.ctl.apply_recommendation()["ok"]


@case("CAL-06", "Nudge maths: closest safe step, bounded to 2.20-3.20 and 0.70, refuses changes that lose hits")
def _():
    # Stub spotter: accepts a query when its 'distance' is under threshold - 1.
    def spot(q, templates, threshold, avg):
        d = float(q[0, 0])
        return SpotResult(d < threshold - 1.0, d, "stub")

    def session_with(threshold, target, quiet):
        s = CalibrationSession([np.zeros((50, 39), np.float32)], threshold, spot=spot)
        for d in target:
            s._queries.append(("target", np.full((50, 39), d, np.float32)))
        for d in quiet:
            s._queries.append(("quiet", np.full((50, 39), d, np.float32)))
        s.hits, _ = s.counts_at(threshold)
        s.false_triggers = s.counts_at(threshold)[1]
        return s

    # (Stub distances sit off the 0.05 grid so float32 rounding can't decide a case.)
    s = session_with(2.85, [0.5, 0.6, 1.2], [1.72])        # false at 1.72: refused from 2.70 down
    assert (s.hits, s.false_triggers) == (3, 1)
    assert s.recommend_threshold() == 2.70, s.recommend_threshold()
    s = session_with(2.85, [0.5, 0.6, 1.66], [1.72])       # 1.66 needs > 2.66: 2.70 keeps it
    assert s.recommend_threshold() == 2.70
    s = session_with(2.85, [0.5, 0.6, 1.75], [1.72])       # the false one is closer than a real take
    assert s.recommend_threshold() is None
    s = session_with(3.00, [0.5], [1.2])                   # 1.2 needs <= 2.2: 0.80 away, over MAX_NUDGE
    assert s.recommend_threshold() is None
    s = session_with(2.20, [1.32, 1.52], [])               # missed: both caught from 2.55
    assert (s.hits, s.false_triggers) == (0, 0)
    assert s.recommend_threshold() == 2.55, s.recommend_threshold()
    s = session_with(2.20, [1.32, 3.0], [])                # 3.0 is out of range; 1.32 still caught at 2.35
    assert s.recommend_threshold() == 2.35, s.recommend_threshold()
    s = session_with(3.10, [2.5], [])                      # never above MAX_THRESHOLD
    assert s.recommend_threshold() is None
    s = session_with(2.20, [1.1, 1.15, 1.62], [1.58])      # catching 1.62 would also catch the false 1.58
    assert s.recommend_threshold() is None
    for s in (session_with(2.85, [0.5, 0.6, 1.2], [1.72]), session_with(2.2, [1.32, 1.52], [])):
        rec = s.recommend_threshold()
        assert cal.MIN_THRESHOLD <= rec <= cal.MAX_THRESHOLD and abs(rec - s.threshold) <= cal.MAX_NUDGE + 1e-9
    assert cal.clamp_threshold(9) == cal.MAX_THRESHOLD and cal.clamp_threshold(0) == cal.MIN_THRESHOLD
    # apply_threshold clamps before saving and survives a reload
    clear_triggers()
    p = add_trigger(2.85)
    cal.apply_threshold(p.id, 1.0)
    assert next(x for x in VistleConfig.load().phrases if x.id == p.id).threshold == cal.MIN_THRESHOLD
    assert cal.apply_threshold("missing", 2.5) is None


@case("CAL-07", "Lifecycle: shares an open mic, opens/closes it when listening was off, every exit restores state")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(7)
    # (a) listening: share the open mic, engine suspended, 'testing' status, cancel restores
    from vistle.ui.settings_gui import SettingsWindow
    rig = Rig(listening=True)
    starts = rig.cap.starts
    sw = SettingsWindow(None, rig.cap, VistleConfig.load(), enrollment=object.__new__(type("E", (), {})))
    sw.engine = rig.engine
    sw.calibration = rig.ctl
    st = sw.start_calibration(phrase.id)
    assert st["ok"] and st["active"], st
    assert rig.cap.starts == starts, "PortAudio opened twice"
    assert rig.engine.is_calibrating and sw.get_status()["state"] == "testing"
    rig.cap.feed(say(PHRASE, rng))
    assert rig.fired == []
    # Generate speech before cancellation. A slow synth or a blocking system
    # Accessibility query must not consume the actual 400 ms cooldown.
    immediate = say(PHRASE, rng)
    st = sw.cancel_calibration()
    rig.engine._on_speech_detected(immediate)
    assert rig.fired == [], "fired on the test phrase right after the test"
    assert not st["active"] and st["result"]["status"] == "cancelled"
    assert not rig.engine.is_calibrating and rig.engine.is_listening and rig.cap.is_running
    assert rig.ctl._on_audio not in rig.cap.callbacks
    assert sw.get_status()["state"] == "listening"

    # (b) listening off: the test opens the mic and closes it again
    rig = Rig(listening=False)
    assert not rig.cap.is_running
    assert rig.ctl.start(phrase.id)["ok"]
    assert rig.cap.is_running and rig.cap.starts == 1
    rig.ctl.cancel()
    assert not rig.cap.is_running and not rig.engine._is_listening and not rig.engine.is_calibrating

    # (c) page stops polling (window gone): auto-cancel restores
    rig = Rig()
    rig.ctl.start(phrase.id)
    for _ in range(20):
        rig.clock.t += 0.5
        rig.cap.feed(room(0.5, rng))
        rig.ctl.tick()
    assert not rig.ctl.active and not rig.engine.is_calibrating
    assert rig.ctl.poll()["result"]["status"] == "cancelled"

    # (d) window closed (host hook) mid-test
    import vistle.ui.host as host
    rig = Rig()
    rig.ctl.start(phrase.id)
    holder = type("S", (), {})()
    holder.calibration = rig.ctl
    old = host._state.get("settings")
    host._state["settings"] = holder
    try:
        host._cancel_calibration()
    finally:
        host._state["settings"] = old
    assert not rig.ctl.active and not rig.engine.is_calibrating and rig.engine.is_listening

    # (e) engine paused for the user's app: refuse, change nothing
    rig = Rig()
    rig.engine._is_paused = True
    st = rig.ctl.start(phrase.id)
    assert not st["ok"] and "paused" in st["error"].lower()
    assert not rig.engine.is_calibrating and rig.ctl._on_audio not in rig.cap.callbacks
    rig.engine._is_paused = False

    # (f) start while a test runs: the first one is torn down, one callback only
    rig = Rig()
    rig.ctl.start(phrase.id)
    rig.ctl.start(phrase.id)
    assert rig.cap.callbacks.count(rig.ctl._on_audio) == 1
    rig.ctl.cancel()
    assert not rig.engine.is_calibrating

    # (g) a finished test restores by itself; cancel afterwards is a no-op
    rig = Rig()
    st = rig.run(phrase.id, test_stream([say(PHRASE, rng) for _ in range(3)], rng=rng))
    assert st["result"]["status"] == "pass" and not st["active"]
    assert rig.ctl.cancel()["result"]["status"] == "pass"
    assert rig.engine.is_listening and not rig.engine.is_calibrating

    # (h) unknown trigger / no templates
    rig = Rig()
    assert not rig.ctl.start("nope")["ok"]
    TemplateStore.delete(phrase.id)
    st = rig.ctl.start(phrase.id)
    assert not st["ok"] and st["result"]["recommendation"] == "re-record", st
    assert not rig.engine.is_calibrating


@case("CAL-08", "Dead mic: permission error at start, unplug mid-test and a silent stall end cleanly, no crash")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(8)
    rig = Rig(listening=False, fail_start=OSError("Error querying device -9986: permission denied"))
    st = rig.ctl.start(phrase.id)
    assert not st["ok"] and not st["active"], st
    assert "allowed" in st["error"] and st["result"]["status"] == "error"
    assert rig.ctl._on_audio not in rig.cap.callbacks and not rig.engine.is_calibrating

    rig = Rig(listening=False, fail_start=RuntimeError("Audio system unavailable: no PortAudio"))
    assert "No audio system" in rig.ctl.start(phrase.id)["error"]

    rig = Rig()                      # unplugged mid-test
    rig.ctl.start(phrase.id)
    rig.cap.feed(room(1.0, rng))
    rig.cap.is_running = False
    st = rig.ctl.poll()
    assert not st["active"] and st["result"]["status"] == "error" and "stopped" in st["result"]["detail"]
    assert not rig.engine.is_calibrating

    rig = Rig(listening=False)       # the test opened the mic but no frames arrive
    rig.ctl.start(phrase.id)
    rig.clock.t += cal.CalibrationController.STALL_S + 0.5   # still inside the permission-prompt grace
    assert rig.ctl.poll()["active"]
    rig.clock.t += cal.CalibrationController.FIRST_FRAME_S
    st = rig.ctl.poll()
    assert st["result"]["status"] == "error" and "No sound" in st["result"]["detail"], st
    assert not rig.engine.is_calibrating and not rig.cap.is_running

    rig = Rig()                      # frames flowed, then stopped arriving
    rig.ctl.start(phrase.id)
    rig.cap.feed(room(0.5, rng))
    rig.clock.t += cal.CalibrationController.STALL_S + 0.5
    st = rig.ctl.poll()
    assert st["result"]["status"] == "error" and "No sound" in st["result"]["detail"], st
    assert not rig.engine.is_calibrating and rig.engine._is_listening


@case("CAL-09", "Thread safety: audio thread feeding while the page polls; real watchdog thread finishes alone")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(9)
    audio = test_stream([say(PHRASE, rng) for _ in range(3)], rng=rng)
    cap = FakeCapture()
    eng = WakeWordEngine(cap, VistleConfig.load(), on_wake_detected=lambda p: None)
    eng.start()
    ctl = CalibrationController(cap, engine_getter=lambda: eng)   # real clock + watchdog thread
    assert ctl.start(phrase.id)["ok"]
    errors = []

    def poller():
        try:
            while ctl.active:
                ctl.poll()
                time.sleep(0.005)
        except Exception as e:
            errors.append(e)

    th = threading.Thread(target=poller)
    th.start()
    feeder = threading.Thread(target=cap.feed, args=(audio,), kwargs={"realtime": 0.02})
    feeder.start()
    feeder.join(30)
    deadline = time.time() + 5
    while ctl.active and time.time() < deadline:
        time.sleep(0.05)
    th.join(5)
    assert not errors, errors
    st = ctl.poll()
    assert not st["active"] and st["result"]["status"] == "pass", st["result"]
    assert not eng.is_calibrating


@case("CAL-10", "Enrollment to test: three takes through EnrollmentWindow, save, then the test passes")
def _():
    from vistle.ui.enrollment_gui import EnrollmentWindow
    clear_triggers()
    rng = np.random.default_rng(10)
    rig = Rig(listening=False)
    win = EnrollmentWindow(None, rig.cap, VistleConfig.load())
    for _ in range(3):
        assert win.start_enrollment()["ok"]
        rig.cap.feed(np.concatenate([room(0.5, rng), say(PHRASE, rng), room(0.5, rng)]))
        assert win.stop_sample()["ok"]
    res = win.save_phrase("Open Wispr Flow", "Hey Wispr", "ctrl+shift+space")
    assert res["ok"], res
    rig.cap.stop()     # enrollment leaves the mic open; the app's engine would own it
    st = rig.run(res["phrase"]["id"], test_stream([say(PHRASE, rng, speed=s) for s in (1, 0.9, 1.1)],
                                                  quiet_clips=[say(TALK, rng)], rng=rng))
    assert st["result"]["status"] == "pass", st["result"]
    assert 2.5 <= st["phrase"]["threshold"] <= 3.0


@case("CAL-11", "Page wiring: app.html calls only APIs that exist and has the test step, buttons and Settings entry")
def _():
    import re
    from vistle.ui.host import VistleApi
    html = open(os.path.join(ROOT, "vistle", "ui", "assets", "app.html"), encoding="utf-8").read()
    assert 'src="app.js"' in html
    script = open(os.path.join(ROOT, "vistle", "ui", "assets", "app.js"), encoding="utf-8").read()
    called = set(re.findall(r"api\.([a-z_]+)\(", script))
    missing = sorted(n for n in called if not hasattr(VistleApi, n))
    assert not missing, f"page calls APIs that don't exist: {missing}"
    for name in ("start_calibration", "start_draft_test", "poll_calibration", "cancel_calibration", "apply_calibration_nudge"):
        assert name in called, f"page never calls {name}"
    for el in ("stageTest", "btnSkipTest", "btnDone", "btnRetry", "btnNudge",
               "btnRerecord", "meterFill", "resultCard", 'data-act="test"'):
        assert el in script, f"missing {el}"
    # A new shortcut must cancel a test before clearing the training session.
    open_sheet = script.split("async function openSheet()")[1].split("async function reset()")[0]
    assert open_sheet.index("cancelTest()") < open_sheet.index("reset()")
    assert "api.rerecord_phrase(redo.id)" in script
    # The script must parse (node --check) when node is available.
    import shutil
    import subprocess
    node = shutil.which("node")
    if node:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(script)
        out = subprocess.run([node, "--check", f.name], capture_output=True, text=True)
        os.remove(f.name)
        assert out.returncode == 0, out.stderr


def _ui_rig():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception as e:
        raise Skip(f"playwright not installed ({type(e).__name__})")
    from vistle.ui.enrollment_gui import EnrollmentWindow
    from vistle.ui.host import VistleApi
    from vistle.ui.settings_gui import SettingsWindow
    clear_triggers()
    rig = Rig(listening=False)
    rig.cap.start()
    enrollment = EnrollmentWindow(None, rig.cap, VistleConfig.load(), on_config_changed=rig._reload)
    enrollment.on_phrase_saved = lambda p: rig._reload()
    settings = SettingsWindow(None, rig.cap, VistleConfig.load(), on_config_changed=rig._reload,
                              enrollment=enrollment)
    settings.engine = rig.engine
    rig.engine.start()
    settings.calibration = CalibrationController(rig.cap, engine_getter=lambda: rig.engine,
                                                 on_config_changed=settings._calibration_config_changed)
    return rig, VistleApi(enrollment, settings), settings


def _open_page(p, api, delay_start_ms=0):
    import json
    browser = None
    browser_path = os.environ.get("VISTLE_TEST_BROWSER")
    for kw in ([{"executable_path": browser_path}] if browser_path else [{"channel": "chrome"}, {}]):
        try:
            browser = p.chromium.launch(headless=True, **kw)
            break
        except Exception as e:
            last = e
    if browser is None:
        raise Skip(f"no Chromium for Playwright ({type(last).__name__})")
    page = browser.new_page(viewport={"width": 1100, "height": 760})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def bridge(name, args):
        if name == "request_accessibility":
            return {"ok": True, "accessibility": True}
        if name == "get_status":
            from unittest.mock import patch
            with patch("vistle.hotkey.accessibility_trusted", return_value=True):
                return api.get_status()
        out = getattr(api, name)(*args)
        return json.loads(json.dumps(out))
    page.expose_function("__vistle_py", bridge)
    names = [n for n in dir(api) if not n.startswith("_")]
    page.add_init_script(
        "window.pywebview = { api: {" + ",".join(
            f"{n}: (...a) => window.__vistle_py('{n}', a)" for n in names) + "} };"
        + (f"{{ const o = window.pywebview.api.start_calibration;"
           f" window.pywebview.api.start_calibration = (...a) => new Promise(r => setTimeout(r, {int(delay_start_ms)})).then(() => o(...a)); }}"
           if delay_start_ms else "") +
        "window.addEventListener('load', () => setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 50));")
    url = "file://" + os.path.join(ROOT, "vistle", "ui", "assets", "app.html").replace("\\", "/")
    page.goto(url)
    page.wait_for_timeout(400)
    # The desktop bridge declares these names at the top level on each JS reply.
    page.evaluate("var keys, value;")
    return browser, page, errors


def _feed_when_test_starts(rig, settings, audio):
    def run():
        deadline = time.time() + 20
        while not settings.calibration.active and time.time() < deadline:
            time.sleep(0.02)
        rig.cap.feed(audio, realtime=0.05)
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th


@case("CAL-12", "UI (headless Chromium): onboarding permissions and takes, draft test before save with live meter, pass card, Done")
def _():
    rig, api, settings = _ui_rig()          # raises Skip when Playwright is missing
    from playwright.sync_api import sync_playwright
    rng = np.random.default_rng(12)
    with sync_playwright() as p:
        browser, page, errors = _open_page(p, api)
        try:
            rig.engine.stop()
            page.click("#begin")
            page.click("#btnNext")
            page.click("#allow0")
            page.click("#train")
            for _ in range(3):
                page.click("#btnRecord")
                page.wait_for_function("document.querySelector('#micWrap').classList.contains('rec')")
                rig.cap.feed(np.concatenate([room(0.4, rng), say(PHRASE, rng), room(0.4, rng)]))
                page.click("#btnRecord")
                page.wait_for_function("!document.querySelector('#micWrap').classList.contains('rec')")
            page.click("#try")
            assert not VistleConfig.load().phrases, "a shortcut was activated before save"
            assert page.is_visible("#btnSkipTest")
            assert page.is_visible("#btnStart")
            audio = test_stream([say(PHRASE, rng)], quiet_clips=[say(TALK, rng)], rng=rng)
            th = _feed_when_test_starts(rig, settings, audio)
            page.click("#btnStart")
            page.wait_for_selector("#stageTest.active", timeout=5000)
            assert page.is_visible("#btnSkipTest"), "Skip must be offered during onboarding"
            page.wait_for_function("parseFloat(document.querySelector('#meterFill').style.width) > 0", timeout=8000)
            page.wait_for_selector("#resultCard:not([hidden])", timeout=20000)
            th.join(5)
            title = page.inner_text("#resultTitle")
            assert "matched" in title, title
            assert "1/1 heard" in page.inner_text("#resultStats")
            assert page.is_visible("#btnSave") and page.is_visible("#btnRetry") and page.is_visible("#btnRerecord")
            assert not page.is_visible("#btnNudge"), "no nudge on a pass"
            assert rig.fired == [], "a key would have been pressed during the test"
            assert not VistleConfig.load().phrases
            page.click("#btnSave")
            page.click("#btnDone")
            assert len(VistleConfig.load().phrases) == 1
            page.click(".pause")  # user pause before setup stays in force until explicitly resumed
            page.wait_for_function("document.querySelector('#state').textContent==='Listening'")
            page.wait_for_selector(".tile")
            assert page.locator(".tile").count() == 1
            assert not errors, errors
        finally:
            browser.close()
    assert not settings.calibration.active and not rig.engine.is_calibrating and rig.engine.is_listening


@case("CAL-13", "UI (headless Chromium): Settings 'Test trigger', close mid-test restores; missed -> nudge & retest; Skip")
def _():
    rig, api, settings = _ui_rig()          # raises Skip when Playwright is missing
    from playwright.sync_api import sync_playwright
    phrase = add_trigger(2.20)
    rig._reload()
    rng = np.random.default_rng(13)
    with sync_playwright() as p:
        browser, page, errors = _open_page(p, api)
        try:
            page.wait_for_selector(".tile")
            # Test from Settings, then close the sheet (X) mid-test
            page.hover(".tile")
            page.click(".tile [data-act=test]")
            page.wait_for_selector("#stageTest.active")
            page.wait_for_function("document.querySelector('#testInstr').textContent.includes('0 of 3')")
            assert settings.calibration.active and rig.engine.is_calibrating
            page.click("#btnX")
            page.wait_for_selector(".tile")
            deadline = time.time() + 3
            while settings.calibration.active and time.time() < deadline:
                time.sleep(0.05)
            assert not settings.calibration.active and not rig.engine.is_calibrating, "close did not stop the test"

            # Missed takes -> "Adjust sensitivity & retest" -> pass
            audio = test_stream([say(VARIANT, rng) for _ in range(3)], rng=rng, quiet_s=26)
            th = _feed_when_test_starts(rig, settings, audio)
            page.hover(".tile")
            page.click(".tile [data-act=test]")
            page.wait_for_selector("#resultCard:not([hidden])", timeout=40000)
            th.join(5)
            assert "Heard" in page.inner_text("#resultTitle")
            assert page.is_visible("#btnNudge")
            th = _feed_when_test_starts(rig, settings, audio)
            page.click("#btnNudge")
            page.wait_for_function("document.querySelector('#resultCard').hidden", timeout=5000)
            page.wait_for_selector("#resultCard:not([hidden])", timeout=40000)
            th.join(5)
            assert "works" in page.inner_text("#resultTitle"), page.inner_text("#resultTitle")
            saved = next(x for x in VistleConfig.load().phrases if x.id == phrase.id)
            assert saved.threshold > 2.2, saved.threshold

            # Re-record goes back to the takes for this trigger
            page.click("#btnRerecord")
            page.wait_for_selector("#stageTeach.active")
            assert "Hey Wispr" in page.inner_text("#teachPhrase")
            page.click("#btnCancel")
            page.wait_for_selector(".tile")

            # Skip during a running test restores immediately
            page.hover(".tile")
            page.click(".tile [data-act=test]")
            page.wait_for_selector("#stageTest.active")
            page.wait_for_function("document.querySelector('#testInstr').textContent.includes('0 of 3')")
            page.click("#btnSkipTest")
            page.wait_for_selector(".tile")
            time.sleep(0.2)
            assert not settings.calibration.active and not rig.engine.is_calibrating
            assert rig.fired == []
            assert not errors, errors
        finally:
            browser.close()


@case("CAL-14", "Hardening: add_callback failure at start restores the engine; Skip/close while start is still in flight does not leave a test running")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rig = Rig()
    def boom(cb):
        raise RuntimeError("callback list broke")
    rig.cap.add_callback = boom
    st = rig.ctl.start(phrase.id)
    assert not st["ok"] and not st["active"] and st["result"]["status"] == "error", st
    assert not rig.engine.is_calibrating and rig.engine._is_listening and not rig.ctl.active

    rig, api, settings = _ui_rig()          # raises Skip when Playwright is missing
    from playwright.sync_api import sync_playwright
    add_trigger(2.85)
    rig._reload()
    with sync_playwright() as p:
        browser, page, errors = _open_page(p, api, delay_start_ms=700)
        try:
            page.wait_for_selector(".tile")
            for how in ("skip", "x", "esc"):
                page.hover(".tile")
                page.click(".tile [data-act=test]")
                page.wait_for_selector("#stageTest.active")
                if how == "skip":
                    page.click("#btnSkipTest")
                elif how == "x":
                    page.click("#btnX")
                else:
                    page.keyboard.press("Escape")
                page.wait_for_selector(".tile")
                page.wait_for_timeout(1600)   # the delayed start call lands now
                assert not settings.calibration.active and not rig.engine.is_calibrating, how
                assert not page.is_visible("#stageTest"), how
            assert rig.engine.is_listening and rig.fired == []
            assert not errors, errors
        finally:
            browser.close()


def _cancel_mid_take(phrase, cut, rng, realtime=0.0):
    """Start a test, cancel it `cut` seconds into a take, then feed the rest of the take."""
    rig = Rig(listening=True)
    rig.cap.feed(room(2.0, rng))            # the engine learns its floor before the test
    rig.ctl.start(phrase.id)
    rig.cap.feed(room(2.0, rng))
    take = say(PHRASE, rng)
    take = take + room(len(take) / SR, rng)
    n = int(cut * SR)
    rig.cap.feed(take[:n])
    rig.ctl.cancel()                        # Stop test / Skip / minimise while speaking
    if not realtime:
        rig.engine._last_trigger_time = 0.0  # no help from the cooldown: the guard alone must hold
    rig.cap.feed(np.concatenate([take[n:], room(1.0, rng)]), realtime=realtime)
    return rig


@case("CAL-15", "No stray trigger after a test: the rest of a phrase said across Stop/Skip never fires; a fresh phrase does")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    for cut in (0.0, 0.05, 0.12, 0.3):
        rig = _cancel_mid_take(phrase, cut, np.random.default_rng(9))
        assert rig.fired == [], f"cancel {cut}s into a take fired {[f.name for f in rig.fired]}"
        assert not rig.engine.is_calibrating and rig.engine.is_listening
    # Real time, as the reviewer's repro: the tail ends after the 400 ms cooldown.
    rig = _cancel_mid_take(phrase, 0.05, np.random.default_rng(9), realtime=1.0)
    assert rig.fired == [], f"tail fired in real time: {[f.name for f in rig.fired]}"
    # The same engine still triggers on a fresh phrase said after the test.
    rng = np.random.default_rng(10)
    rig.engine._last_trigger_time = 0.0
    rig.cap.feed(np.concatenate([room(0.8, rng), say(PHRASE, rng), room(1.0, rng)]))
    assert [f.id for f in rig.fired] == [phrase.id], f"fresh phrase after the test: {rig.fired}"
    # And when the test ends between phrases (nothing being said), the next phrase works.
    rig = Rig(listening=True)
    rig.cap.feed(room(2.0, rng))
    rig.ctl.start(phrase.id)
    rig.cap.feed(room(1.0, rng))
    rig.ctl.cancel()
    rig.engine._last_trigger_time = 0.0
    rig.cap.feed(np.concatenate([room(0.5, rng), say(PHRASE, rng), room(1.0, rng)]))
    assert [f.id for f in rig.fired] == [phrase.id], rig.fired


@case("CAL-16", "A take still being said when the 20 s window ends counts as a take, not a false trigger")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    for offset in (0.3, 0.6, 1.0):
        rng = np.random.default_rng(7)
        s = CalibrationSession(TemplateStore.load(phrase.id), 2.85, "Hey Wispr")
        audio = room(28, rng)
        audio = mix(audio, say(PHRASE, rng), 2.0)
        audio = mix(audio, say(PHRASE, rng), 5.0)
        audio = mix(audio, say(PHRASE, rng), cal.TARGET_WINDOW_S - offset)
        for i in range(0, len(audio), CHUNK):
            s.feed(audio[i:i + CHUNK])
        r = s.result()
        assert r.status == "pass" and r.hits == 3 and r.false_triggers == 0, (offset, r.status, r.attempts)
        last = r.attempts[-1]
        assert abs(last["start_s"] - (cal.TARGET_WINDOW_S - offset)) < 0.1, (offset, last)


@case("CAL-17", "Silent user in a quiet room is 'Heard 0 of 3', not 'can't hear your microphone'; digital silence still is")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    for noise in (0.0005, 0.002, 0.004):
        rig = Rig()
        st = rig.run(phrase.id, room(27, np.random.default_rng(17), rms=noise))
        r = st["result"]
        assert r["status"] == "missed" and r["title"] == "Heard 0 of 3", (noise, r["status"], r["title"])
        assert "can't hear" not in r["title"] and "microphone" in r["detail"], r["detail"]
        assert r["recommendation"] == "check-mic"
    for silence in (np.zeros(int(27 * SR), dtype=np.float32), room(27, np.random.default_rng(1), rms=0.00002)):
        rig = Rig()
        r = rig.run(phrase.id, silence)["result"]
        assert r["status"] == "no_audio" and "can't hear" in r["title"], r
    s = CalibrationSession(TemplateStore.load(phrase.id), 2.85)
    assert s.finish().status == "no_audio", "no frames at all must still say the mic can't be heard"


@case("CAL-18", "A pass with a missed take says how many were heard, not 'every time'")
def _():
    clear_triggers()
    phrase = add_trigger(2.20)
    rng = np.random.default_rng(3)
    takes = [say(VARIANT, rng), say(PHRASE, rng), say(PHRASE, rng), say(PHRASE, rng)]
    r = Rig().run(phrase.id, test_stream(takes, rng=rng))["result"]
    assert r["status"] == "pass", r
    assert "every time" not in r["detail"] and "3 of 4" in r["detail"], r["detail"]
    r = Rig().run(phrase.id, test_stream([say(PHRASE, rng) for _ in range(3)], rng=rng))["result"]
    assert r["status"] == "pass" and "every time" in r["detail"], r["detail"]


@case("CAL-19", "A switched-off trigger or Listening off is said plainly, never just 'Your trigger works'")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(19)
    audio = test_stream([say(PHRASE, rng) for _ in range(3)], rng=rng)
    cfg = VistleConfig.load()
    cfg.phrases[0].enabled = False
    cfg.save()
    r = Rig(listening=True).run(phrase.id, audio)["result"]
    assert r["status"] == "pass" and r["title"] != "Your trigger works", r["title"]
    assert "switched off" in r["title"] and "turn it on" in r["detail"], r
    cfg = VistleConfig.load()
    cfg.phrases[0].enabled = True
    cfg.save()
    rig = Rig(listening=False)
    r = rig.run(phrase.id, audio)["result"]
    assert r["status"] == "pass" and "listening is off" in r["title"].lower(), r["title"]
    assert "Listening is off" in r["detail"] and not rig.cap.is_running
    r = Rig(listening=True).run(phrase.id, audio)["result"]
    assert r["title"] == "Your trigger works" and "off" not in r["detail"], r


@case("CAL-20", "No-frames check: 3 s on an already-open mic, the long permission grace only when the test opened it")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rig = Rig(listening=True)                # sharing the open mic: no permission prompt pending
    rig.ctl.start(phrase.id)
    rig.clock.t += cal.CalibrationController.STALL_S + 0.5
    st = rig.ctl.poll()
    assert not st["active"] and st["result"]["status"] == "error" and "No sound" in st["result"]["detail"], st
    assert not rig.engine.is_calibrating and rig.engine.is_listening
    rig = Rig(listening=False)               # the test opened the mic: the OS may be asking
    rig.ctl.start(phrase.id)
    rig.clock.t += cal.CalibrationController.STALL_S + 0.5
    assert rig.ctl.poll()["active"]
    rig.ctl.cancel()


@case("CAL-21", "Tray state: a test that reopens a deaf mic tells the tray 'Listening' again; a normal test sends nothing")
def _():
    clear_triggers()
    phrase = add_trigger(2.85)
    rng = np.random.default_rng(21)
    audio = test_stream([say(PHRASE, rng) for _ in range(3)], rng=rng)
    statuses = []
    rig = Rig(listening=True)
    rig.engine.on_status_change = statuses.append
    rig.cap.stop()                           # stream died; listening is still wanted
    rig.engine.last_error = "stream died"
    rig.engine.on_status_change("Error")
    st = rig.run(phrase.id, audio)
    assert st["result"]["status"] == "pass", st["result"]
    assert rig.cap.is_running and rig.engine.is_listening
    assert statuses == ["Error", "Listening"] and rig.engine.last_error is None, statuses
    statuses = []
    rig = Rig(listening=True)
    rig.engine.on_status_change = statuses.append
    rig.run(phrase.id, audio)
    assert statuses == [], statuses


@case("CAL-22", "Onboarding resume, saved users, filters, pause, edit and confirmed delete")
def _():
    rig, api, settings = _ui_rig()
    from playwright.sync_api import sync_playwright
    api.setup_draft(dict(key="custom", name="Search", spoken="Look here", hotkey="ctrl+space"))
    with sync_playwright() as p:
        browser, page, errors = _open_page(p, api)
        try:
            page.set_viewport_size({"width": 860, "height": 590})
            assert page.input_value("#spoken") == "Look here"
            page.click("#back")
            page.wait_for_selector("#begin")
            assert not api.setup_draft()["draft"]
            phrase = add_trigger(name="Search", spoken="Find it")
            rig._reload()
            page.reload()
            page.wait_for_selector(".tile")
            assert not page.is_visible("#begin")
            page.click(".switch")
            page.wait_for_selector(".switch[aria-checked=false]")
            page.click("[data-filter=on]")
            assert page.locator(".tile").count() == 0
            page.click("[data-filter=off]")
            page.click(".edit")
            page.fill("#hotkey", "ctrl+shift+k")
            page.click("#saveKeys")
            page.wait_for_selector(".tile")
            assert VistleConfig.load().phrases[0].hotkey_spec == "ctrl+shift+k"
            page.click("[data-filter=all]")
            page.click(".switch")
            page.wait_for_selector(".switch[aria-checked=true]")
            page.click(".pause")
            page.wait_for_function("document.querySelector('#state').textContent==='Paused'")
            assert not rig.cap.is_running
            page.click(".edit")
            page.click("#delete")
            assert len(VistleConfig.load().phrases) == 1
            page.click("#delete")
            page.wait_for_selector("#btnAdd")
            assert not VistleConfig.load().phrases and not TemplateStore.exists(phrase.id)
            assert not errors, errors
        finally:
            browser.close()


# ---------------------------------------------------------------- runner

@case("CAL-23", "Record and confirm keys in setup and editing without firing voice triggers")
def _():
    rig, api, settings = _ui_rig()
    from playwright.sync_api import sync_playwright
    api.setup_draft(dict(key="custom", name="Search", spoken="Look here", hotkey="ctrl+space"))
    with sync_playwright() as pw:
        browser, page, errors = _open_page(pw, api)
        try:
            def start():
                page.click("#recordShortcut")
                page.wait_for_function("document.querySelector('#shortcutHint')?.textContent.includes('together')")
                assert rig.engine.is_calibrating
                assert not api.start_enrollment()["ok"]

            def stopped():
                page.wait_for_selector("#recordShortcut:enabled")
                assert not rig.engine.is_calibrating

            page.set_viewport_size({"width": 860, "height": 590})
            start()
            page.keyboard.press("Shift+p")
            assert page.input_value("#hotkey") == "ctrl+space"
            assert page.locator("#shortcutKeys kbd").count() == 2
            page.click("#retryShortcut")
            page.keyboard.press("Control+Shift+k")
            page.keyboard.press("Escape")
            stopped()
            assert page.input_value("#hotkey") == "ctrl+space"
            start()
            page.keyboard.press("Shift+p")
            page.click("#useShortcut")
            stopped()
            assert page.input_value("#hotkey") == "shift+p"
            assert page.locator("#keyPreview kbd").count() == 2
            start()
            page.evaluate("window.dispatchEvent(new Event('blur'))")
            stopped()
            page.click("#back")
            page.wait_for_selector("#begin")
            add_trigger(name="Search", spoken="Find it")
            rig._reload()
            page.reload()
            page.click(".edit")
            page.set_viewport_size({"width": 380, "height": 600})
            page.emulate_media(color_scheme="dark")
            start()
            page.keyboard.press("Control+Shift+Space")
            assert page.locator("dialog").evaluate("d => d.scrollWidth <= d.clientWidth")
            page.click("#useShortcut")
            stopped()
            assert page.input_value("#hotkey") == "ctrl+shift+space"
            page.fill("#hotkey", "alt+k")
            page.click("#saveKeys")
            page.wait_for_selector(".tile")
            assert VistleConfig.load().phrases[0].hotkey_spec == "alt+k"
            assert not errors, errors
            token = api.begin_shortcut()["token"]
            api.end_shortcut(token - 1)
            assert rig.engine.is_calibrating
            api._hide()
            assert not rig.engine.is_calibrating
        finally:
            browser.close()
            rig.engine.stop()


def main():
    passed = failed = skipped = 0
    print("=" * 70)
    print("VISTLE - TEST MY TRIGGER (calibration) SUITE")
    print("=" * 70)
    for cid, desc, fn in RESULTS:
        print(f"\n[{cid}] {desc}...")
        t0 = time.time()
        try:
            fn()
            passed += 1
            print(f"  --> PASSED ({time.time() - t0:.1f}s)")
        except Skip as e:
            if REQUIRE_UI:
                failed += 1
                print(f"  --> FAILED (VISTLE_REQUIRE_UI=1, so this can't be skipped): {e}")
            else:
                skipped += 1
                print(f"  --> SKIPPED: {e}")
        except Exception as e:
            failed += 1
            print(f"  --> FAILED: {e!r}")
            traceback.print_exc()
    total = passed + failed + skipped
    print("\n" + "=" * 70)
    print(f"Calibration suite: {passed}/{total} passed, {failed} failed, {skipped} skipped")
    print("=" * 70)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
