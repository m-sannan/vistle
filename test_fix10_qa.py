"""
Independent QA checks for the fix10 findings (SPEC10 items E1-E7 and U3).

Black-box: every check drives the real pipeline (adaptive VAD, MFCC, spotter,
WakeWordEngine, CalibrationController, EnrollmentWindow) on the fake microphone
and synthetic voice from test_calibration.py, in a throwaway data folder, and
checks the behaviour each finding asks for. Messages are matched on meaning
keywords, not exact wording. Standalone: no pytest. Each case prints PASS / FAIL
(or SKIP when it cannot run here); the script exits 1 on any FAIL.

Run: PATH=/tmp/v312/bin:$PATH xvfb-run -a python test_fix10_qa.py
"""

import contextlib
import inspect
import io
import os
import re
import sys
import tempfile
import time
import traceback

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# test_calibration sets its own throwaway VISTLE_DATA_DIR on import; set ours first
# anyway so nothing here could ever reach a real user folder.
os.environ["VISTLE_DATA_DIR"] = tempfile.mkdtemp(prefix="vistle_fix10_qa_")
os.environ.pop("WHISTLE_DATA_DIR", None)

import numpy as np  # noqa: E402

import test_calibration as T  # noqa: E402  (fake mic, synthetic voice, Rig)
from vistle import calibration as cal  # noqa: E402
from vistle.config import VistleConfig  # noqa: E402
from vistle.template_store import TemplateStore  # noqa: E402

SR = T.SR
VERBOSE = "-v" in sys.argv


class Skip(Exception):
    pass


CASES = []


def case(cid, desc):
    def deco(fn):
        CASES.append((cid, desc, fn))
        return fn
    return deco


@contextlib.contextmanager
def quiet():
    """Hide the pipeline's log lines unless -v."""
    if VERBOSE:
        yield
        return
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def text_of(result: dict) -> str:
    return " ".join(str(result.get(k) or "") for k in ("title", "detail", "summary")).lower()


def fresh_trigger(threshold=2.85):
    with quiet():
        T.clear_triggers()
        return T.add_trigger(threshold=threshold)


# ================================================================ E1
# The user is part-way through the phrase when the test ends. The rest of that
# phrase must not reach the live engine and fire the real hotkey. A new phrase
# said a little later must still fire (listening really is back).

CUTS = (0.05, 0.12, 0.30)   # seconds of the phrase said before the test ended


def _end_test(rig, how):
    if how == "stop":                       # Stop test / Skip / Done: the page calls cancel_calibration
        rig.ctl.cancel()
    elif how == "close":                    # window closed or minimised: host hook
        import vistle.ui.host as host
        holder = type("S", (), {})()
        holder.calibration = rig.ctl
        old = host._state.get("settings")
        host._state["settings"] = holder
        try:
            host._cancel_calibration()
        finally:
            host._state["settings"] = old
    elif how == "mic-error":                # frames stop for a moment: the test fails on a stall
        rig.clock.t += cal.CalibrationController.STALL_S + 1.0
        rig.ctl.poll()
    else:
        raise ValueError(how)
    assert not rig.ctl.active and not rig.engine.is_calibrating, f"{how}: test did not end"


def _mid_phrase_scenario(how, cut, seed=9):
    """Returns (fired by the rest of the interrupted phrase, fired by a new phrase ~1.2 s later)."""
    rng = np.random.default_rng(seed)
    with quiet():
        rig = T.Rig(listening=True)
        rig.cap.feed(T.room(2.0, rng))          # the engine learns its noise floor first
        st = rig.ctl.start(PHRASE_ID[0])
        assert st["ok"], st
        rig.clock.t += 1.0
        rig.cap.feed(T.room(2.0, rng))
        rig.ctl.poll()
        take = T.say(T.PHRASE, rng)
        take = take + T.room(len(take) / SR, rng)
        n = int(cut * SR)
        rig.cap.feed(take[:n])
        _end_test(rig, how)
        rig.cap.feed(np.concatenate([take[n:], T.room(1.0, rng)]), realtime=1.0)
        first = [p.name for p in rig.fired]
        rig.cap.feed(T.room(0.3, rng), realtime=1.0)
        new = T.say(T.PHRASE, rng)
        new = new + T.room(len(new) / SR, rng)
        rig.cap.feed(np.concatenate([new, T.room(1.0, rng)]), realtime=1.0)
        later = [p.name for p in rig.fired][len(first):]
    return first, later


PHRASE_ID = [None]


def _e1(how):
    PHRASE_ID[0] = fresh_trigger(2.85).id
    bad = {}
    for cut in CUTS:
        first, _ = _mid_phrase_scenario(how, cut)
        if first:
            bad[cut] = first
    assert not bad, (f"after '{how}' the rest of the phrase fired the real trigger "
                     f"(seconds said before the end -> fired): {bad}")


@case("F10-1", "E1: Stop/Skip mid-phrase: the rest of the phrase does not fire on_wake")
def _():
    _e1("stop")


@case("F10-2", "E1: window closed/minimised mid-phrase: the rest of the phrase does not fire on_wake")
def _():
    _e1("close")


@case("F10-3", "E1: mic error (stall) mid-phrase: the rest of the phrase does not fire on_wake")
def _():
    _e1("mic-error")


@case("F10-4", "E1: a new phrase said >= 1 s after the test ends still fires (engine not muted)")
def _():
    PHRASE_ID[0] = fresh_trigger(2.85).id
    # Control: the same audio with no test at all fires, so the check is meaningful.
    rng = np.random.default_rng(9)
    with quiet():
        ctrl = T.Rig(listening=True)
        ctrl.cap.feed(T.room(2.0, rng))
        p = T.say(T.PHRASE, rng)
        ctrl.cap.feed(np.concatenate([p + T.room(len(p) / SR, rng), T.room(1.0, rng)]), realtime=1.0)
    assert ctrl.fired, "control: the phrase does not fire the live engine at all"
    missing = []
    for how in ("stop", "close", "mic-error"):
        _, later = _mid_phrase_scenario(how, 0.12)
        if not later:
            missing.append(how)
    assert not missing, f"a fresh phrase ~1.2 s after the test did not fire after: {missing}"


# ================================================================ E2
# A take that starts just before the 20 s window ends is a real take: heard, not
# a false trigger in the quiet step.

def _late_take(offset):
    rng = np.random.default_rng(7)
    p = fresh_trigger(2.85)
    tm = TemplateStore.load(p.id)
    s = cal.CalibrationSession(tm, 2.85, "Hey Wispr")
    base = T.room(28, rng)
    base = T.mix(base, T.say(T.PHRASE, rng), 2.0)
    base = T.mix(base, T.say(T.PHRASE, rng), 5.0)
    base = T.mix(base, T.say(T.PHRASE, rng), cal.TARGET_WINDOW_S - offset)
    with quiet():
        for i in range(0, len(base), 512):
            s.feed(base[i:i + 512])
        s.finish()
    return s.result().to_dict()


@case("F10-5", "E2: take starting 0.3 s / 0.6 s before the window end counts as heard, not a false trigger")
def _():
    bad = {}
    for offset in (0.3, 0.6):
        r = _late_take(offset)
        quiet_accepts = [a for a in r["attempts"] if a["phase"] == cal.PHASE_QUIET and a["accepted"]]
        if r["false_triggers"] != 0 or quiet_accepts or r["hits"] != 3 or r["status"] != cal.STATUS_PASS:
            bad[offset] = (r["status"], f"hits={r['hits']}", f"false={r['false_triggers']}",
                           [(a["phase"], a["start_s"], a["accepted"]) for a in r["attempts"]])
    assert not bad, f"late take misscored: {bad}"


# ================================================================ E3
# A silent user in a quiet room: "heard 0" style, not "can't hear your microphone".
# Real dead input (digital zeros, no frames) keeps the mic message.

_CANT_HEAR = re.compile(r"can.?t hear (your )?(the )?mic")
_HEARD_NONE = re.compile(r"\b0 of 3\b|heard 0\b|heard none|didn.?t hear|did not hear|no phrase|"
                         r"nothing (was )?heard|heard nothing|not hear (you|it|your phrase)")


def _silent_user(noise_rms):
    p = fresh_trigger(2.85)
    rng = np.random.default_rng(13)
    with quiet():
        rig = T.Rig(listening=True)
        st = rig.run(p.id, T.room(cal.TARGET_WINDOW_S + cal.QUIET_WINDOW_S + 2.0, rng, rms=noise_rms))
    return st["result"]


@case("F10-6", "E3: silent user in a quiet room (noise RMS 0.0015, 0.004) gets 'heard 0', not 'can't hear your mic'")
def _():
    bad = {}
    for rms in (0.0015, 0.004):
        r = _silent_user(rms)
        t = text_of(r)
        if r["status"] == cal.STATUS_NO_AUDIO or _CANT_HEAR.search(t) or not _HEARD_NONE.search(t):
            bad[rms] = (r["status"], r["title"], r["detail"][:90])
    assert not bad, f"quiet-room silence misreported: {bad}"


@case("F10-7", "E3 control: digital silence and no frames at all still say the microphone can't be heard")
def _():
    p = fresh_trigger(2.85)
    with quiet():
        rig = T.Rig(listening=True)
        st = rig.run(p.id, np.zeros(int(28 * SR), dtype=np.float32))
    r = st["result"]
    t = text_of(r)
    assert r["status"] in (cal.STATUS_NO_AUDIO, cal.STATUS_ERROR) and "mic" in t, (r["status"], r["title"])
    assert not re.search(r"\b0 of 3\b|heard 0\b", r["title"].lower()), f"zeros reported as heard-0: {r['title']}"
    # Stream open but no frames ever arrive (listening off: the test opened the mic).
    with quiet():
        rig = T.Rig(listening=False)
        st = rig.ctl.start(p.id)
        assert st["ok"], st
        for _ in range(40):
            rig.clock.t += 0.5
            st = rig.ctl.poll()
            if not st["active"]:
                break
    assert not st["active"], "no-frames test never ended"
    r = st["result"]
    t = text_of(r)
    assert r["status"] in (cal.STATUS_NO_AUDIO, cal.STATUS_ERROR) and "mic" in t, (r["status"], r["title"])


# ================================================================ E4

@case("F10-8", "E4: miss, hit, hit, hit: the result does not claim 'every time' and reflects the miss")
def _():
    p = fresh_trigger(2.20)
    rng = np.random.default_rng(3)
    takes = [T.say(T.VARIANT, rng), T.say(T.PHRASE, rng), T.say(T.PHRASE, rng), T.say(T.PHRASE, rng)]
    with quiet():
        rig = T.Rig(listening=True)
        st = rig.run(p.id, T.test_stream(takes, rng=rng))
    r = st["result"]
    target = [a for a in r["attempts"] if a["phase"] == cal.PHASE_TARGET]
    assert len(target) >= 4 and not target[0]["accepted"] and r["hits"] == 3, \
        f"setup: expected a missed first take then 3 hits, got {[(a['phase'], a['accepted']) for a in r['attempts']]}"
    t = text_of(r)
    assert "every time" not in t, f"claims every time despite a miss: {r['title']} | {r['detail']}"
    assert re.search(r"\b3 of 4\b|\bmiss|\b1 of 4\b|one (take|try|time)|once\b|first (take|try)", t), \
        f"no mention of the missed take: {r['title']} | {r['detail']}"
    assert rig.fired == []


# ================================================================ E5
_OFF = re.compile(r"\b(switched off|turned off|is off|are off|disabled|not (switched |turned )?on|off\b)")


@case("F10-9", "E5: a switched-off trigger is not reported as working; the result says it is off")
def _():
    p = fresh_trigger(2.85)
    cfg = VistleConfig.load()
    for x in cfg.phrases:
        if x.id == p.id:
            x.enabled = False
    cfg.save()
    rng = np.random.default_rng(3)
    with quiet():
        rig = T.Rig(listening=True)
        st = rig.run(p.id, T.test_stream([T.say(T.PHRASE, rng) for _ in range(3)], rng=rng))
    r = st["result"]
    assert r is not None, st
    title, t = r["title"].lower(), text_of(r)
    assert not ("works" in title and not _OFF.search(title)), f"title claims it works: {r['title']}"
    assert _OFF.search(t), f"result does not say the trigger is off: {r['title']} | {r['detail']}"
    assert rig.fired == []


@case("F10-10", "E5: with Listening turned off, a passing test says plainly that Listening is off")
def _():
    p = fresh_trigger(2.85)
    rng = np.random.default_rng(3)
    with quiet():
        rig = T.Rig(listening=True)
        rig.engine.stop()                      # the user turned Listening off
        st = rig.run(p.id, T.test_stream([T.say(T.PHRASE, rng) for _ in range(3)], rng=rng))
    r = st["result"]
    t = text_of(r)
    assert r["hits"] == 3 and r["false_triggers"] == 0, r["summary"]
    assert "listening" in t and re.search(r"\boff\b|stopped|not listening|paused|turn (it )?on|switch (it )?on", t), \
        f"does not tell the user Listening is off: {r['title']} | {r['detail']}"


# ================================================================ E6

@case("F10-11", "E6: an already-open shared mic that sends nothing is reported within ~4 s, not 12 s")
def _():
    p = fresh_trigger(2.85)
    with quiet():
        rig = T.Rig(listening=True)
        assert rig.cap.is_running
        st = rig.ctl.start(p.id)
        assert st["ok"], st
        rig.clock.t += 1.0
        early = rig.ctl.poll()
        rig.clock.t += 3.5                     # 4.5 s since start
        st = rig.ctl.poll()
    assert early["active"], "reported a dead mic after only 1 s"
    assert not st["active"], "shared open mic sent nothing for 4.5 s and the test is still running"
    r = st["result"]
    assert r and r["status"] in (cal.STATUS_ERROR, cal.STATUS_NO_AUDIO) and "mic" in text_of(r), r
    assert not rig.engine.is_calibrating


# ================================================================ E7

@case("F10-12", "E7: after a test reopens a deaf mic, the tray/engine state goes back to Listening")
def _():
    p = fresh_trigger(2.85)
    statuses = []
    rng = np.random.default_rng(3)
    with quiet():
        rig = T.Rig(listening=True)
        rig.engine.on_status_change = statuses.append
        rig.cap.stop()                         # stream died; listening is still wanted
        rig.engine.on_status_change("Error")   # what resume()/the watchdog report in this state
        st = rig.run(p.id, T.test_stream([T.say(T.PHRASE, rng) for _ in range(3)], rng=rng))
        rig.engine.ensure_listening()          # one tray watchdog tick
    assert st["result"]["status"] == cal.STATUS_PASS, st["result"]["status"]
    assert rig.cap.is_running and rig.engine.is_listening, "listening did not come back after the test"
    assert statuses and statuses[-1] == "Listening", f"tray state stays {statuses[-1] if statuses else None}: {statuses}"


# ================================================================ U3
_ID_PARAMS = ("phrase_id", "id", "replace_id", "rerecord_id", "existing_id", "trigger_id", "replace", "rerecord")


def _call_by_names(fn, phrase_id, name, spoken, hotkey):
    params = [q for q in inspect.signature(fn).parameters.values() if q.name != "self"]
    args, kwargs = [], {}
    for q in params:
        n = q.name.lower()
        if n in _ID_PARAMS or n.endswith("_id"):
            val = phrase_id
        elif n in ("name", "label"):
            val = name
        elif n in ("spoken", "phrase", "spoken_phrase"):
            val = spoken
        elif "hotkey" in n or "shortcut" in n:
            val = hotkey
        elif q.default is not inspect.Parameter.empty:
            continue
        else:
            raise Skip(f"can't fill parameter '{q.name}' of {fn.__qualname__}")
        if q.kind == q.KEYWORD_ONLY:
            kwargs[q.name] = val
        else:
            args.append(val)
    return fn(*args, **kwargs)


def _rerecord(api, enrollment, phrase_id, name, spoken, stray_hotkey, orig_hotkey):
    """Find how re-record saves. Returns (result, route)."""
    for obj in (api, enrollment):
        for attr in dir(type(obj)):
            low = attr.lower()
            if attr.startswith("_"):
                continue
            if "rerecord" in low or "re_record" in low or ("replace" in low and "phrase" in low):
                return _call_by_names(getattr(obj, attr), phrase_id, name, spoken, stray_hotkey), f"{type(obj).__name__}.{attr}"
    for obj in (api, enrollment):
        sig = inspect.signature(obj.save_phrase)
        extra = [q for q in sig.parameters if q.lower() in _ID_PARAMS or q.lower().endswith("_id")]
        if extra:
            return obj.save_phrase(name, spoken, stray_hotkey, **{extra[0]: phrase_id}), \
                f"{type(obj).__name__}.save_phrase({extra[0]}=...)"
    # No re-record entry point: what the page does today (save with the same name/phrase).
    return api.save_phrase(name, spoken, orig_hotkey), "save_phrase (no re-record API found)"


@case("F10-13", "U3: re-record keeps the trigger's enabled state, sensitivity and shortcut (one trigger, new takes)")
def _():
    from vistle.ui.enrollment_gui import EnrollmentWindow
    from vistle.ui.host import VistleApi
    from vistle.ui.settings_gui import SettingsWindow
    with quiet():
        T.clear_triggers()
    rng = np.random.default_rng(10)
    name, spoken, hotkey = "Open Wispr Flow", "Hey Wispr", "ctrl+alt+k"

    def make_window():
        rig = T.Rig(listening=False)
        enr = EnrollmentWindow(None, rig.cap, VistleConfig.load())
        settings = SettingsWindow(None, rig.cap, VistleConfig.load(), enrollment=enr)
        return rig, enr, VistleApi(enr, settings)

    def record(rig, enr):
        for _ in range(3):
            assert enr.start_enrollment()["ok"]
            rig.cap.feed(np.concatenate([T.room(0.5, rng), T.say(T.PHRASE, rng), T.room(0.5, rng)]))
            assert enr.stop_sample()["ok"]

    with quiet():
        rig, enr, api = make_window()
        record(rig, enr)
        res = api.save_phrase(name, spoken, hotkey)
    assert res["ok"], res
    pid = res["phrase"]["id"]
    # The user switches it off and adjusts the sensitivity.
    cfg = VistleConfig.load()
    for x in cfg.phrases:
        if x.id == pid:
            x.enabled = False
            x.threshold = 2.35
    cfg.save()
    old_templates = TemplateStore.load(pid)

    with quiet():
        rig, enr, api = make_window()
        record(rig, enr)
        res, route = _rerecord(api, enr, pid, name, spoken, "ctrl+shift+x", hotkey)
    assert res and res.get("ok"), (route, res)
    phrases = [x for x in VistleConfig.load().phrases if x.name == name or x.phrase == spoken]
    assert len(phrases) == 1, f"[{route}] {len(phrases)} triggers after re-record"
    p = phrases[0]
    new_templates = TemplateStore.load(p.id)
    assert new_templates, f"[{route}] re-recorded trigger has no templates"
    if p.id != pid:
        assert not TemplateStore.load(pid), f"[{route}] old recording left behind"
    else:
        assert not all(np.array_equal(a, b) for a, b in zip(old_templates, new_templates)), \
            f"[{route}] the new takes were not saved"
    problems = []
    if p.enabled:
        problems.append("re-enabled the switched-off trigger")
    if abs(p.threshold - 2.35) > 1e-6:
        problems.append(f"sensitivity {p.threshold} != 2.35")
    if (p.hotkey_spec or "").lower() != hotkey:
        problems.append(f"shortcut {p.hotkey_spec!r} != {hotkey!r}")
    assert not problems, f"[{route}] " + "; ".join(problems)


# ================================================================ main
def main():
    passed = failed = skipped = 0
    failures = []
    print("=" * 70)
    print("VISTLE - fix10 independent QA (E1-E7, U3)")
    print("=" * 70)
    for cid, desc, fn in CASES:
        t0 = time.time()
        try:
            fn()
        except Skip as s:
            skipped += 1
            print(f"SKIP {cid}: {desc} -- {s}")
            continue
        except BaseException as e:  # noqa: BLE001
            if isinstance(e, KeyboardInterrupt):
                raise
            failed += 1
            tb = traceback.extract_tb(e.__traceback__)
            where = f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}" if tb else "?"
            msg = f"{type(e).__name__}: {e}"
            failures.append(cid)
            print(f"FAIL {cid}: {desc} ({time.time() - t0:.1f}s)\n     -> {msg} [{where}]")
            continue
        passed += 1
        print(f"PASS {cid}: {desc} ({time.time() - t0:.1f}s)")
    total = len(CASES)
    print("=" * 70)
    print(f"fix10 QA: {passed}/{total} passed, {failed} failed, {skipped} skipped")
    if failures:
        print("Failed: " + ", ".join(failures))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
