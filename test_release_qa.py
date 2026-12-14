"""
Independent QA checks for the Vistle release fixes (SPEC items A1-A4, B1-B5, C1-C4).

Black-box tests written from the spec only. Standalone: no pytest. Each case prints
PASS / FAIL (or SKIP when a check cannot run here); the script exits 1 on any FAIL.

Like test_harness.py, it runs against a throwaway data folder: VISTLE_DATA_DIR is set
before any vistle module is imported, so the real user folders are never touched.

Run: PATH=/tmp/v312/bin:$PATH xvfb-run -a python test_release_qa.py
"""

import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# Must be set before importing vistle.config, which resolves the path at import.
_QA_DATA_DIR = tempfile.mkdtemp(prefix="vistle_qa_")
os.environ["VISTLE_DATA_DIR"] = _QA_DATA_DIR
os.environ.pop("WHISTLE_DATA_DIR", None)


# ---------------------------------------------------------------- output capture
class _Capture:
    """Pass-through stdout that also records what was printed, so log lines can be checked."""

    def __init__(self, other):
        self._other = other
        self._lock = threading.Lock()
        self.chunks = []

    def write(self, text):
        with self._lock:
            self.chunks.append(text)
        try:
            self._other.write(text)
        except Exception:
            pass
        return len(text or "")

    def flush(self):
        try:
            self._other.flush()
        except Exception:
            pass

    def isatty(self):
        return False

    def mark(self):
        with self._lock:
            return len(self.chunks)

    def since(self, mark):
        with self._lock:
            return "".join(self.chunks[mark:])


OUT = _Capture(sys.stdout)
sys.stdout = OUT

import numpy as np  # noqa: E402

import vistle  # noqa: E402
import vistle.config as vconfig  # noqa: E402
from vistle.config import VistleConfig, PhraseConfig  # noqa: E402
from vistle.template_store import TemplateStore  # noqa: E402
from vistle.engine import WakeWordEngine  # noqa: E402
from vistle.resume import ResumeWatcher  # noqa: E402
from vistle.hotkey import HotkeySender, VK_MAP  # noqa: E402
import vistle.hotkey as vhotkey  # noqa: E402
# These tests assume the no-op CI keyboard even on the developer's Mac.
import vistle.actions as _actions
vhotkey._backend.send_chord = lambda keys: True
_actions.is_key_down = vhotkey._backend.is_key_down = lambda key: False
_actions.is_fn_down = lambda: False
from vistle.actions import ActionExecutor  # noqa: E402

assert os.path.realpath(vconfig.APPDATA_DIR) == os.path.realpath(_QA_DATA_DIR), \
    f"refusing to run: data dir is {vconfig.APPDATA_DIR}, not the temp dir"


# ---------------------------------------------------------------- tiny runner
CASES = []


class Skip(Exception):
    pass


def case(cid, desc):
    def deco(fn):
        CASES.append((cid, desc, fn))
        return fn
    return deco


# ---------------------------------------------------------------- fakes / helpers
class FakeCapture:
    """Stand-in for AudioCapture: start/stop/is_running/add_callback/remove_callback."""

    def __init__(self, running=False):
        self._running = running
        self.fail_start = None   # message: start() raises RuntimeError(message)
        self.start_calls = 0
        self.stop_calls = 0
        self.callbacks = []

    def start(self):
        self.start_calls += 1
        if self.fail_start:
            raise RuntimeError(self.fail_start)
        self._running = True

    def stop(self):
        self.stop_calls += 1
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

    def die(self):
        """The device went away / the stream died without Vistle stopping it."""
        self._running = False


def _phrase_env():
    """A saved, enabled trigger with templates, so the engine has something to listen for."""
    cfg = VistleConfig()
    ph = PhraseConfig(name="QA Trigger", phrase="hey qa", hotkey_spec="ctrl+shift+space")
    cfg.phrases = [ph]
    TemplateStore.save(ph.id, [np.random.RandomState(i).randn(60, 39).astype(np.float32) for i in range(3)])
    cfg.save()
    return cfg, ph


def _cleanup_phrase(ph):
    try:
        TemplateStore.delete(ph.id)
    except Exception:
        pass
    VistleConfig().save()


class _EngineCtx:
    def __init__(self, running=False):
        self.cfg, self.ph = _phrase_env()
        self.cap = FakeCapture(running=running)
        self.statuses = []
        self.eng = WakeWordEngine(self.cap, self.cfg, on_status_change=self.statuses.append)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        _cleanup_phrase(self.ph)
        return False


class FakeClock:
    """A fake clock. sleep() advances it and runs scripted changes (as in test_harness.py)."""

    def __init__(self):
        self.t = 0.0
        self.script = []

    def clock(self):
        return self.t

    def sleep(self, dt):
        self.t += dt
        if self.t > 2000:
            raise RuntimeError("runaway watcher loop (fake time > 2000s)")
        for when, fn in list(self.script):
            if self.t >= when:
                fn()
                self.script.remove((when, fn))


def run_watcher(spec="ctrl+windows+space", mic=None, held=None, fn=None, script=(), **kw):
    """Run a ResumeWatcher to completion on a fake clock.

    mic: dict {"apps": [...]} read by the fake reader, a callable, or None for no reader.
    held: set of VKs currently down. script: [(time, callable)].
    Returns (got, watcher) with got = [(reason, time)].
    """
    f = FakeClock()
    f.script = list(script)
    held = held if held is not None else set()
    got = []
    if isinstance(mic, dict):
        mic_apps = (lambda: list(mic["apps"]))
    else:
        mic_apps = mic
    w = ResumeWatcher(
        spec, lambda r: got.append((r, f.t)), VK_MAP, lambda vk: vk in held,
        dismiss_keys=[VK_MAP["esc"], VK_MAP["enter"]], mic_apps=mic_apps, fn_down=fn,
        clock=f.clock, sleep=f.sleep, **kw,
    )
    w._run()
    return got, w


def vks(*names):
    return {VK_MAP[n] for n in names}


def expect(got, reason, lo=None, hi=None):
    assert got, "watcher never resumed"
    r, t = got[0]
    assert r == reason, f"expected reason {reason!r}, got {got}"
    if lo is not None:
        assert t >= lo, f"{reason} fired too early at {t:.2f}s (expected >= {lo})"
    if hi is not None:
        assert t <= hi, f"{reason} fired too late at {t:.2f}s (expected <= {hi})"
    assert len(got) == 1, f"on_resume called more than once: {got}"


def _wait(pred, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def _settings_window(cfg, engine=None):
    from vistle.ui.settings_gui import SettingsWindow
    sw = SettingsWindow(None, FakeCapture(), cfg, enrollment=types.SimpleNamespace(config=cfg))
    sw.engine = engine
    return sw


def _import_tray():
    """Import vistle.ui.tray; stub PIL / pystray only when they are not installed here."""
    import importlib.util
    if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
        pil = types.ModuleType("PIL")
        pil.Image = types.SimpleNamespace(new=lambda *a, **k: None, open=lambda *a, **k: None, Image=object)
        pil.ImageDraw = types.SimpleNamespace(Draw=lambda *a, **k: None)
        sys.modules["PIL"] = pil
    if "pystray" not in sys.modules and importlib.util.find_spec("pystray") is None:
        ps = types.ModuleType("pystray")
        ps.MenuItem = lambda *a, **k: None
        ps.Menu = lambda *a, **k: None
        ps.Menu.SEPARATOR = None
        ps.Icon = lambda *a, **k: None
        sys.modules["pystray"] = ps
    import vistle.ui.tray as tray_mod
    return tray_mod


def _bare_tray(tray_mod, engine, capture):
    app = object.__new__(tray_mod.TrayApp)
    app.engine = engine
    app.audio_capture = capture
    app._quitting = False
    app._icon = None
    app._ui_ready = False
    app.background = True
    app.config = engine.config
    return app


# =================================================================== A. engine
@case("A1-1", "resume(): mic was released while paused and reopen raises -> status Error, last_error set, not Listening")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = True
        c.eng.start()
        assert c.cap.is_running and c.statuses[-1] == "Listening"
        c.eng.pause()
        assert not c.cap.is_running
        c.cap.fail_start = "device unplugged"
        mark = len(c.statuses)
        c.eng.resume()
        after = c.statuses[mark:]
        assert "Listening" not in after, f"resume claimed Listening with a dead mic: {after}"
        assert after and after[-1] == "Error", f"expected final status Error, got {after}"
        assert c.eng.last_error and "device unplugged" in c.eng.last_error, c.eng.last_error
        assert not c.eng.is_listening


@case("A1-2", "resume() after the user stopped while paused -> reports Stopped, never Listening, mic not reopened")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = True
        c.eng.start()
        c.eng.pause()
        c.eng.stop()
        starts = c.cap.start_calls
        mark = len(c.statuses)
        c.eng.resume()
        after = c.statuses[mark:]
        assert "Listening" not in after, f"resume after a user stop reported {after}"
        assert "Stopped" in after, f"resume should report Stopped, got {after}"
        assert c.cap.start_calls == starts, "resume reopened the mic although the user stopped"
        assert not c.eng.is_listening
        assert not c.eng.ensure_listening(), "ensure_listening overrode the user stop"
        assert c.cap.start_calls == starts


@case("A1-3", "resume() with the mic released (macOS) and reopen OK -> Listening, mic running")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = True
        c.eng.start()
        c.eng.pause()
        c.eng.resume()
        assert c.cap.is_running and c.eng.is_listening
        assert c.statuses[-1] == "Listening", c.statuses


@case("A1-4", "resume() with the mic still open (Windows) -> Listening, no extra start()")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = False
        c.eng.start()
        c.eng.pause()
        assert c.cap.is_running
        starts = c.cap.start_calls
        c.eng.resume()
        assert c.cap.start_calls == starts, "resume restarted an already running mic"
        assert c.eng.is_listening and c.statuses[-1] == "Listening"


@case("A1-5", "after a failed resume, the next ensure_listening() reopens the mic (no stuck Error)")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = True
        c.eng.start()
        c.eng.pause()
        c.cap.fail_start = "busy"
        c.eng.resume()
        c.cap.fail_start = None
        assert c.eng.ensure_listening() is True, "ensure_listening did not reopen the mic after a failed resume"
        assert c.cap.is_running and c.eng.is_listening
        assert c.statuses[-1] == "Listening", c.statuses
        assert c.eng.last_error is None, f"last_error not cleared after reopen: {c.eng.last_error}"


@case("A2-1", "ensure_listening(): listening but mic died -> start() retried, True, Listening, last_error cleared, 'Mic reopened' logged")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        c.eng.last_error = "old error"
        mark = OUT.mark()
        n = len(c.statuses)
        assert c.eng.ensure_listening() is True, "ensure_listening did not reopen a dead mic"
        assert c.cap.is_running
        assert c.eng.last_error is None
        assert "Listening" in c.statuses[n:], c.statuses[n:]
        assert "[Vistle Engine] Mic reopened" in OUT.since(mark)


@case("A2-2", "ensure_listening(): mic died and reopen raises -> returns False, last_error set, no Listening status")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        c.cap.fail_start = "still gone"
        n = len(c.statuses)
        r = c.eng.ensure_listening()
        assert r is False, f"expected False, got {r!r}"
        assert c.eng.last_error, "last_error should be set after a failed reopen"
        assert "Listening" not in c.statuses[n:], c.statuses[n:]
        assert not c.eng.is_listening


@case("A2-3/A3", "failed reopen is retried on the next call; a third call is a no-op (no extra start, no second log)")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        c.cap.fail_start = "busy"
        assert not c.eng.ensure_listening(), "failing reopen should return False"
        assert not c.eng.ensure_listening(), "second failing tick should also return False"
        c.cap.fail_start = None
        assert c.eng.ensure_listening() is True, "watchdog retry did not reopen the mic"
        starts = c.cap.start_calls
        mark = OUT.mark()
        assert c.eng.ensure_listening() is True
        assert c.cap.start_calls == starts, "ensure_listening restarted a running mic"
        assert "Mic reopened" not in OUT.since(mark)


@case("A2-4", "ensure_listening() while paused with the mic released (dictation in progress) must NOT reopen the mic")
def _():
    with _EngineCtx() as c:
        c.eng.release_mic_on_pause = True
        c.eng.start()
        c.eng.pause()
        starts = c.cap.start_calls
        r = c.eng.ensure_listening()
        assert c.cap.start_calls == starts, "ensure_listening grabbed the mic during a paused session"
        assert not c.cap.is_running
        assert not r


@case("A2-5", "ensure_listening() after a user stop with a dead mic -> no start(), returns False")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        c.eng.stop()
        starts = c.cap.start_calls
        assert not c.eng.ensure_listening()
        assert c.cap.start_calls == starts


@case("A2-6", "not-listening path unchanged: failed first start, then ensure_listening() starts once the mic is free")
def _():
    with _EngineCtx() as c:
        c.cap.fail_start = "busy at launch"
        c.eng.start()
        assert not c.eng.is_listening
        c.cap.fail_start = None
        assert c.eng.ensure_listening() is True
        assert c.eng.is_listening and c.cap.is_running


@case("A3-1", "tray watchdog: a stale-stream reopen that raises does not leave Vistle deaf; next tick reopens")
def _():
    try:
        tray_mod = _import_tray()
    except Exception as e:
        raise Skip(f"vistle.ui.tray not importable here: {e}")
    with _EngineCtx() as c:
        c.eng.start()
        c.eng.last_frame_at = time.monotonic() - 60.0   # no audio frames for a minute: stale
        app = _bare_tray(tray_mod, c.eng, c.cap)
        ticks = {"n": 0}

        def fake_sleep(_dt):
            ticks["n"] += 1
            if ticks["n"] == 1:
                c.cap.fail_start = "reopen failed"   # the stale-stream reopen in tick 1 raises
            elif ticks["n"] == 2:
                c.cap.fail_start = None
            elif ticks["n"] >= 3:
                app._quitting = True

        real_time = tray_mod.time
        tray_mod.time = types.SimpleNamespace(sleep=fake_sleep, monotonic=time.monotonic,
                                              time=time.time, strftime=time.strftime)
        try:
            th = threading.Thread(target=app._watchdog, daemon=True)
            th.start()
            th.join(5.0)
            if th.is_alive():
                app._quitting = True
                raise AssertionError("watchdog did not advance with tray time.sleep patched (does it wait another way?)")
        finally:
            tray_mod.time = real_time
        assert ticks["n"] >= 3
        assert c.cap.is_running, "mic still closed after the next watchdog tick"
        assert c.eng.is_listening
        assert c.statuses[-1] == "Listening", c.statuses


@case("A4-1", "is_listening is False while the mic is not running, True again once it is")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        assert c.eng.is_listening
        c.cap.die()
        assert c.eng.is_listening is False, "is_listening still True with a dead mic"
        c.eng.ensure_listening()
        assert c.eng.is_listening is True


@case("A4-2", "SettingsWindow.get_status does not say 'listening' with a dead mic; says it after recovery")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        sw = _settings_window(c.cfg, c.eng)
        assert sw.get_status()["state"] == "listening"
        c.cap.die()
        st = sw.get_status()["state"]
        assert st != "listening", f"get_status claims {st!r} with a dead mic"
        c.cap.fail_start = "gone"
        c.eng.ensure_listening()
        st = sw.get_status()["state"]
        assert st not in ("listening",), st
        c.cap.fail_start = None
        c.eng.ensure_listening()
        assert sw.get_status()["state"] == "listening"


@case("A4-3", "engine.start() with a dead mic retries the mic instead of returning early")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        starts = c.cap.start_calls
        n = len(c.statuses)
        c.eng.start()
        assert c.cap.start_calls == starts + 1, "start() returned early without reopening the mic"
        assert c.eng.is_listening and c.cap.is_running
        assert "Listening" in c.statuses[n:]


@case("A4-4", "engine.stop() still works with a dead mic: Stopped reported, ensure_listening does not reopen")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.cap.die()
        n = len(c.statuses)
        c.eng.stop()
        assert "Stopped" in c.statuses[n:], c.statuses[n:]
        starts = c.cap.start_calls
        assert not c.eng.ensure_listening()
        assert c.cap.start_calls == starts
        assert not c.eng.is_listening


@case("A4-5", "SettingsWindow.set_listening(True) with a dead mic reopens it; with a failing mic reports error")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        sw = _settings_window(c.cfg, c.eng)
        c.cap.die()
        st = sw.set_listening(True)
        assert c.cap.is_running and st["state"] == "listening", st
        c.cap.die()
        c.cap.fail_start = "no device"
        st = sw.set_listening(True)
        assert st["state"] != "listening", st
        assert st["state"] == "error" and st.get("error"), st


@case("A4-6", "tray 'Listening' toggle with a dead mic reopens the mic (does not stop); toggle when live stops")
def _():
    try:
        tray_mod = _import_tray()
    except Exception as e:
        raise Skip(f"vistle.ui.tray not importable here: {e}")
    with _EngineCtx() as c:
        c.eng.start()
        app = _bare_tray(tray_mod, c.eng, c.cap)
        c.cap.die()
        app._toggle_listening(None, None)
        assert c.cap.is_running and c.eng.is_listening, "toggle on a dead mic did not reopen it"
        assert c.statuses[-1] == "Listening", c.statuses
        app._toggle_listening(None, None)
        assert not c.eng.is_listening and c.statuses[-1] == "Stopped", c.statuses


@case("A4-7", "is_listening stays False while paused (unchanged)")
def _():
    with _EngineCtx() as c:
        c.eng.start()
        c.eng.pause()
        assert c.eng.is_listening is False
        c.eng.resume()
        assert c.eng.is_listening is True


# =================================================================== B. resume / actions
@case("B1-1", "blind (mic busy at snapshot, no new user) -> resumes with reason 'cap' at the 45s blind cap")
def _():
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]})
    expect(got, "cap", 45.0, 45.5)


@case("B1-2", "blind_cap and cap are constructor arguments (blind_cap=20 honoured)")
def _():
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, blind_cap=20.0, cap=300.0)
    expect(got, "cap", 20.0, 20.5)


@case("B1-3", "no mic reader (mic_apps=None) counts as blind: 45s cap; keys still work")
def _():
    got, _w = run_watcher(mic=None)
    expect(got, "cap", 45.0, 45.5)
    held = set()
    got, _w = run_watcher(mic=None, held=held, script=[(3.0, lambda: held.add(VK_MAP["esc"]))])
    expect(got, "enter-or-escape", 3.0, 3.2)


@case("B1-4", "mic reader raising at the snapshot counts as blind: 45s cap")
def _():
    def boom():
        raise OSError("registry unavailable")
    got, _w = run_watcher(mic=boom)
    expect(got, "cap", 45.0, 45.5)


@case("B1-5", "mic reader works at the snapshot (free) but fails at 3s -> blind -> 45s cap, not 300s")
def _():
    f_state = {"fail": False}

    def reader():
        if f_state["fail"]:
            raise OSError("reader broke")
        return []
    got, _w = run_watcher(mic=reader, script=[(3.0, lambda: f_state.update(fail=True))])
    expect(got, "cap", 45.0, 45.5)


@case("B1-6", "not blind: mic free at start, Flow picks it up at 2s and never lets go -> 300s cap, not 45s")
def _():
    mic = {"apps": []}
    got, _w = run_watcher(mic=mic, script=[(2.0, lambda: mic.update(apps=["WisprFlow.exe"]))])
    expect(got, "cap", 300.0, 300.5)


@case("B1-7", "busy at start but a NEW app picks up the mic at 2s -> not blind: no 45s cap, resumes on release at 120s")
def _():
    mic = {"apps": ["Teams.exe"]}
    got, _w = run_watcher(mic=mic, script=[(2.0, lambda: mic.update(apps=["Teams.exe", "WisprFlow.exe"])),
                                           (120.0, lambda: mic.update(apps=["Teams.exe"]))])
    expect(got, "mic-released", 121.0, 121.8)


@case("B1-8", "baseline empties partway (5s) and Flow picks up at 5.5s -> un-blind: no 45s cap, mic-released after 80s")
def _():
    mic = {"apps": ["Teams.exe"]}
    got, _w = run_watcher(mic=mic, script=[(5.0, lambda: mic.update(apps=[])),
                                           (5.5, lambda: mic.update(apps=["WisprFlow.exe"])),
                                           (80.0, lambda: mic.update(apps=[]))])
    expect(got, "mic-released", 81.0, 81.8)


@case("B1-9", "baseline empties at 30s and nobody takes the mic -> mic-freed ~1s later (not cap)")
def _():
    mic = {"apps": ["Teams.exe"]}
    got, _w = run_watcher(mic=mic, script=[(30.0, lambda: mic.update(apps=[]))])
    expect(got, "mic-freed", 31.0, 31.8)


@case("B1-10", "mic free at start and nobody uses it -> mic-never-used at ~10s (unchanged)")
def _():
    got, _w = run_watcher(mic={"apps": []})
    expect(got, "mic-never-used", 10.0, 10.6)


@case("B2-1", "after a new mic user appears, the full shortcut and Esc are ignored; resume comes from mic release")
def _():
    mic = {"apps": []}
    held = set()
    got, _w = run_watcher(mic=mic, held=held, script=[
        (2.0, lambda: mic.update(apps=["WisprFlow.exe"])),
        (5.0, lambda: held.update(vks("ctrl", "windows", "space"))),
        (5.5, lambda: held.clear()),
        (6.0, lambda: held.add(VK_MAP["esc"])),
        (6.5, lambda: held.clear()),
        (7.0, lambda: held.add(VK_MAP["enter"])),
        (7.5, lambda: held.clear()),
        (20.0, lambda: mic.update(apps=[])),
    ])
    expect(got, "mic-released", 21.0, 21.8)


@case("B2-2", "after a new mic user appears, a fresh Fn press is ignored")
def _():
    mic = {"apps": []}
    fn_state = {"down": False}
    got, _w = run_watcher(mic=mic, fn=lambda: fn_state["down"], spec="ctrl+alt+space", script=[
        (2.0, lambda: mic.update(apps=["(another app)"])),
        (5.0, lambda: fn_state.update(down=True)),
        (5.5, lambda: fn_state.update(down=False)),
        (20.0, lambda: mic.update(apps=[])),
    ])
    expect(got, "mic-released", 21.0, 21.8)


@case("B2-3", "keys pressed BEFORE the mic is picked up still count (Esc at 1s, mic free)")
def _():
    mic = {"apps": []}
    held = set()
    got, _w = run_watcher(mic=mic, held=held, script=[(1.0, lambda: held.add(VK_MAP["esc"])),
                                                      (3.0, lambda: mic.update(apps=["WisprFlow.exe"]))])
    expect(got, "enter-or-escape", 1.0, 1.2)


@case("B2-4", "full shortcut pressed before any mic pickup still counts as modifier-combo")
def _():
    mic = {"apps": []}
    held = set()
    got, _w = run_watcher(mic=mic, held=held, script=[(3.0, lambda: held.update(vks("ctrl", "windows", "space")))])
    expect(got, "modifier-combo", 3.0, 3.2)


@case("B2-5", "while blind, Esc and Fn count as before")
def _():
    held = set()
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held, script=[(20.0, lambda: held.add(VK_MAP["esc"]))])
    expect(got, "enter-or-escape", 20.0, 20.2)
    fn_state = {"down": False}
    got, _w = run_watcher(mic={"apps": ["(another app)"]}, fn=lambda: fn_state["down"], spec="ctrl+alt+space",
                          script=[(30.0, lambda: fn_state.update(down=True))])
    expect(got, "fn-key", 30.0, 30.2)


@case("B2-6", "busy at start + new user picks up: keys ignored even though baseline is non-empty")
def _():
    mic = {"apps": ["Teams.exe"]}
    held = set()
    got, _w = run_watcher(mic=mic, held=held, script=[
        (2.0, lambda: mic.update(apps=["Teams.exe", "WisprFlow.exe"])),
        (5.0, lambda: held.add(VK_MAP["esc"])),
        (5.5, lambda: held.clear()),
        (8.0, lambda: held.update(vks("ctrl", "windows", "space"))),
        (8.5, lambda: held.clear()),
        (30.0, lambda: mic.update(apps=["Teams.exe"])),
    ])
    expect(got, "mic-released", 31.0, 31.8)


@case("B3-1", "spec ctrl+windows+space: Ctrl+Win alone (no Space) is NOT the shortcut")
def _():
    held = set()
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows")))])
    expect(got, "cap", 45.0, 45.5)


@case("B3-2", "spec ctrl+windows+space: Ctrl+Win+Left (desktop switch) is NOT the shortcut")
def _():
    held = set()
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows", "left"))),
                                  (5.3, lambda: held.clear())])
    expect(got, "cap", 45.0, 45.5)


@case("B3-3", "spec ctrl+windows+space: Space alone or Ctrl+Space are NOT the shortcut")
def _():
    held = set()
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.add(VK_MAP["space"])), (5.3, lambda: held.clear()),
                                  (8.0, lambda: held.update(vks("ctrl", "space"))), (8.3, lambda: held.clear())])
    expect(got, "cap", 45.0, 45.5)


@case("B3-4", "spec ctrl+windows+space: all three down together -> modifier-combo")
def _():
    held = set()
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows", "space")))])
    expect(got, "modifier-combo", 5.0, 5.2)


@case("B3-5", "spec with odd case/spacing/aliases 'Control + Win + SPACE' behaves the same")
def _():
    held = set()
    got, _w = run_watcher(spec=" Control + Win + SPACE ", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows")))])
    expect(got, "cap", 45.0, 45.5)
    held = set()
    got, _w = run_watcher(spec=" Control + Win + SPACE ", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows", "space")))])
    expect(got, "modifier-combo", 5.0, 5.2)


@case("B3-6", "modifiers-only spec ctrl+windows: both down -> modifier-combo; Ctrl alone -> nothing")
def _():
    held = set()
    got, _w = run_watcher(spec="ctrl+windows", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.update(vks("ctrl", "windows")))])
    expect(got, "modifier-combo", 5.0, 5.2)
    held = set()
    got, _w = run_watcher(spec="ctrl+windows", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.add(VK_MAP["ctrl"]))])
    expect(got, "cap", 45.0, 45.5)


@case("B3-7", "no-modifier spec f9: F9 down -> modifier-combo; another key (F8) -> nothing")
def _():
    held = set()
    got, _w = run_watcher(spec="f9", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.add(VK_MAP["f9"]))])
    expect(got, "modifier-combo", 5.0, 5.2)
    held = set()
    got, _w = run_watcher(spec="f9", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(5.0, lambda: held.add(VK_MAP["f8"]))])
    expect(got, "cap", 45.0, 45.5)


@case("B3-8", "keys still held from Vistle's own press never count until released (held the whole time -> cap)")
def _():
    held = vks("ctrl", "windows", "space")
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held)
    expect(got, "cap", 45.0, 45.5)
    held = {VK_MAP["f9"]}
    got, _w = run_watcher(spec="f9", mic={"apps": ["Teams.exe"]}, held=held)
    expect(got, "cap", 45.0, 45.5)


@case("B3-9", "own-press keys released, then pressed again -> modifier-combo (full spec and f9 spec)")
def _():
    held = vks("ctrl", "windows", "space")
    got, _w = run_watcher(mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(1.0, lambda: held.clear()),
                                  (3.0, lambda: held.update(vks("ctrl", "windows", "space")))])
    expect(got, "modifier-combo", 3.0, 3.2)
    held = {VK_MAP["f9"]}
    got, _w = run_watcher(spec="f9", mic={"apps": ["Teams.exe"]}, held=held,
                          script=[(1.0, lambda: held.clear()), (3.0, lambda: held.add(VK_MAP["f9"]))])
    expect(got, "modifier-combo", 3.0, 3.2)


def _patch_backend_send_chord(fn):
    """Replace the key backend's send_chord (and any copy bound in vistle.hotkey). Returns an undo."""
    undo = []
    be = getattr(vhotkey, "_backend", None)
    if be is not None and hasattr(be, "send_chord"):
        orig = be.send_chord
        be.send_chord = fn
        undo.append(lambda: setattr(be, "send_chord", orig))
    if hasattr(vhotkey, "send_chord"):
        orig2 = vhotkey.send_chord
        vhotkey.send_chord = fn
        undo.append(lambda: setattr(vhotkey, "send_chord", orig2))
    assert undo, "could not find the key backend's send_chord to patch"

    def restore():
        for u in reversed(undo):
            u()
    return restore


@case("B4-1", "HotkeySender.send returns False for empty/blank/None/'+' specs and unknown keys")
def _():
    for spec in ("", None, "   ", "+", " + ", "ctrl+notakey", "notakey"):
        r = HotkeySender.send(spec)
        assert r is False, f"send({spec!r}) returned {r!r}, expected False"


@case("B4-2", "HotkeySender.send returns True on the null backend (Linux) for valid specs, any case/spacing")
def _():
    for spec in ("ctrl+shift+space", "Ctrl + Windows + Space", "f9", "ctrl+"):
        r = HotkeySender.send(spec)
        assert r is True, f"send({spec!r}) returned {r!r}, expected True"


@case("B4-3", "HotkeySender.send: backend raising -> False (no exception); returning False -> False; None -> True")
def _():
    def boom(_vks):
        raise OSError("SendInput failed")
    restore = _patch_backend_send_chord(boom)
    try:
        r = HotkeySender.send("ctrl+shift+space")
        assert r is False, f"backend exception gave {r!r}"
    finally:
        restore()
    restore = _patch_backend_send_chord(lambda _vks: False)
    try:
        r = HotkeySender.send("ctrl+shift+space")
        assert r is False, f"backend False gave {r!r}"
    finally:
        restore()
    restore = _patch_backend_send_chord(lambda _vks: None)
    try:
        r = HotkeySender.send("ctrl+shift+space")
        assert r is True, f"backend None gave {r!r}"
    finally:
        restore()


_WISPR = dict(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec="ctrl+windows+space",
              process_name="Wispr", window_title="Wispr")
_FAST = dict(key_grace=0.05, key_poll=0.01, mic_poll=0.02, mic_start_timeout=1.0, mic_release_hold=0.1)


def _patch_send(fn):
    orig = HotkeySender.__dict__["send"]
    HotkeySender.send = classmethod(lambda cls, spec: fn(spec))
    return lambda: setattr(HotkeySender, "send", orig)


def _executor_fail_case(send_fn, phrase_kw=None, mic_apps="list", patch=True):
    finished = []
    started = []
    apps = {"list": []}
    ex = ActionExecutor(
        on_action_started=lambda p: started.append(p),
        on_action_finished=lambda p: finished.append((time.time(), p)),
        mic_apps=(lambda: list(apps["list"])) if mic_apps == "list" else mic_apps,
        resume_timings=dict(_FAST),
    )
    phrase = PhraseConfig(**(phrase_kw or _WISPR))
    restore = _patch_send(send_fn) if patch else (lambda: None)
    mark = OUT.mark()
    try:
        t0 = time.time()
        ex.execute(phrase)
        assert time.time() - t0 < 0.5, "execute() blocked"
        assert _wait(lambda: finished, 0.5), "on_action_finished not called within 0.5s of a failed press"
        assert finished[0][1] is phrase
        time.sleep(1.5)   # past mic_start_timeout: a leftover watcher would fire again
        assert len(finished) == 1, f"on_action_finished called {len(finished)} times"
        assert len(started) == 1
        assert "[Vistle Actions] Shortcut was not pressed; resuming now." in OUT.since(mark), "log line missing"
    finally:
        restore()
        ex.stop()


@case("B4-4", "ActionExecutor: send() returns False -> session finishes once, within 0.5s, logged")
def _():
    _executor_fail_case(lambda spec: False)


@case("B4-5", "ActionExecutor: send() raises -> no exception out of execute, finishes once, within 0.5s, logged")
def _():
    def boom(spec):
        raise RuntimeError("backend exploded")
    _executor_fail_case(boom)


@case("B4-6", "ActionExecutor: unknown key in a saved spec (real HotkeySender) -> finishes once promptly")
def _():
    kw = dict(_WISPR, hotkey_spec="ctrl+notakey")
    _executor_fail_case(None, phrase_kw=kw, patch=False)


@case("B4-7", "ActionExecutor: failed press for a trigger without a watch target / without a mic reader -> once")
def _():
    kw = dict(_WISPR, name="Notes", process_name=None, window_title=None)
    _executor_fail_case(lambda spec: False, phrase_kw=kw)
    _executor_fail_case(lambda spec: False, mic_apps=None)


@case("B4-8", "ActionExecutor: a successful press still waits for the mic (no early finish), then finishes once")
def _():
    finished = []
    apps = {"list": []}
    ex = ActionExecutor(on_action_finished=lambda p: finished.append(time.time()),
                        mic_apps=lambda: list(apps["list"]), resume_timings=dict(_FAST))
    try:
        ex.execute(PhraseConfig(**_WISPR))
        time.sleep(0.4)
        assert not finished, "successful press finished early"
        assert _wait(lambda: finished, 2.5), "never finished (mic-never-used after 1s)"
        time.sleep(0.3)
        assert len(finished) == 1
    finally:
        ex.stop()


@case("B4-9", "ActionExecutor: after a failed press, the next trigger works normally (no stuck session)")
def _():
    finished = []
    apps = {"list": []}
    ex = ActionExecutor(on_action_finished=lambda p: finished.append(time.time()),
                        mic_apps=lambda: list(apps["list"]), resume_timings=dict(_FAST))
    restore = _patch_send(lambda spec: False)
    try:
        ex.execute(PhraseConfig(**_WISPR))
        assert _wait(lambda: len(finished) == 1, 0.5), "failed press did not finish within 0.5s"
    finally:
        restore()
    try:
        ex.execute(PhraseConfig(**_WISPR))
        time.sleep(0.2)
        assert len(finished) == 1, "second (successful) session finished immediately"
        apps["list"] = ["WisprFlow.exe"]
        time.sleep(0.2)
        apps["list"] = []
        assert _wait(lambda: len(finished) == 2, 2.0), "second session did not finish on mic release"
    finally:
        ex.stop()


def _saved(pid):
    for p in VistleConfig.load().phrases:
        if p.id == pid:
            return p
    raise AssertionError("phrase vanished from config")


def _b5_setup(*phrases):
    cfg = VistleConfig()
    cfg.phrases = list(phrases)
    cfg.save()
    return cfg, _settings_window(cfg)


@case("B5-1", "update_phrase: Wispr trigger renamed + rebound to a non-Wispr shortcut -> watch target recomputed (cleared)")
def _():
    from vistle.ui.enrollment_gui import _watch_target, DEFAULT_HOTKEY
    p = PhraseConfig(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec=DEFAULT_HOTKEY,
                     process_name="Wispr", window_title="Wispr")
    cfg, sw = _b5_setup(p)
    try:
        r = sw.update_phrase(p.id, name="Notes", hotkey="ctrl+shift+f9")
        assert r.get("ok"), r
        s = _saved(p.id)
        exp = _watch_target("Notes", "ctrl+shift+f9")
        assert exp is None
        assert s.process_name == exp and s.window_title == exp, (s.process_name, s.window_title)
    finally:
        VistleConfig().save()


@case("B5-2", "update_phrase: rename only, to a Wispr name -> watch target becomes 'Wispr'")
def _():
    from vistle.ui.enrollment_gui import _watch_target
    p = PhraseConfig(name="Notes", phrase="take a note", hotkey_spec="ctrl+shift+f9",
                     process_name=None, window_title=None)
    cfg, sw = _b5_setup(p)
    try:
        assert sw.update_phrase(p.id, name="Wispr quick note").get("ok")
        s = _saved(p.id)
        exp = _watch_target("Wispr quick note", "ctrl+shift+f9")
        assert exp == "Wispr"
        assert s.process_name == exp and s.window_title == exp, (s.process_name, s.window_title)
    finally:
        VistleConfig().save()


@case("B5-3", "update_phrase: hotkey only, to the default Flow shortcut (odd case/spaces) -> invariant holds")
def _():
    from vistle.ui.enrollment_gui import _watch_target, DEFAULT_HOTKEY
    p = PhraseConfig(name="Dictate", phrase="start dictation", hotkey_spec="ctrl+shift+f9")
    cfg, sw = _b5_setup(p)
    try:
        assert sw.update_phrase(p.id, hotkey="  " + DEFAULT_HOTKEY.upper() + " ").get("ok")
        s = _saved(p.id)
        exp = _watch_target(s.name, s.hotkey_spec)
        assert exp == "Wispr", f"_watch_target gave {exp!r} for {s.hotkey_spec!r}"
        assert s.process_name == exp and s.window_title == exp, (s.process_name, s.window_title)
    finally:
        VistleConfig().save()


@case("B5-4", "update_phrase: rejected (unknown key) update changes nothing on disk")
def _():
    p = PhraseConfig(name="Open Wispr Flow", phrase="hey wispr", hotkey_spec="ctrl+windows+space",
                     process_name="Wispr", window_title="Wispr")
    cfg, sw = _b5_setup(p)
    try:
        r = sw.update_phrase(p.id, name="Notes", hotkey="ctrl+notakey")
        assert not r.get("ok"), r
        s = _saved(p.id)
        assert s.name == "Open Wispr Flow" and s.hotkey_spec == "ctrl+windows+space"
        assert s.process_name == "Wispr" and s.window_title == "Wispr"
    finally:
        VistleConfig().save()


@case("B5-5", "update_phrase: launch_app actions keep their own watch target")
def _():
    p = PhraseConfig(name="Notepad", phrase="open notepad", action_type="launch_app", hotkey_spec=None,
                     app_path="notepad.exe", process_name="notepad.exe", window_title="Notepad")
    cfg, sw = _b5_setup(p)
    try:
        assert sw.update_phrase(p.id, name="Wispr notepad").get("ok")
        s = _saved(p.id)
        assert s.process_name == "notepad.exe" and s.window_title == "Notepad", (s.process_name, s.window_title)
    finally:
        VistleConfig().save()


@case("B5-6", "config load does not silently migrate a stale watch target (load + list_phrases leave it)")
def _():
    p = PhraseConfig(name="Notes", phrase="take a note", hotkey_spec="ctrl+shift+f9",
                     process_name="Wispr", window_title="Wispr")
    cfg, sw = _b5_setup(p)
    try:
        s = _saved(p.id)
        assert s.process_name == "Wispr" and s.window_title == "Wispr"
        sw.list_phrases()
        s = _saved(p.id)
        assert s.process_name == "Wispr" and s.window_title == "Wispr"
    finally:
        VistleConfig().save()


# =================================================================== C. config / log / CI / installer
_BAD_MSG = "[Vistle Config] config.json could not be read; saved a copy as config.json.bad"


def _corrupt_case(raw: bytes, config_path=None):
    path = config_path or vconfig.CONFIG_PATH
    bad = path + ".bad"
    if os.path.exists(bad):
        os.remove(bad)
    with open(path, "wb") as f:
        f.write(raw)
    mark = OUT.mark()
    cfg = VistleConfig.load()
    assert isinstance(cfg, VistleConfig)
    assert cfg.phrases == [], "corrupt config should give a fresh config"
    assert os.path.exists(bad), f"{bad} not written"
    with open(bad, "rb") as f:
        assert f.read() == raw, "config.json.bad is not a byte-for-byte copy"
    assert _BAD_MSG in OUT.since(mark), "log line missing"


@case("C1-1", "corrupt config.json (bad JSON) -> fresh config, byte copy at config.json.bad, logged")
def _():
    try:
        _corrupt_case(b'{"phrases": [ {"name": "x",')
    finally:
        VistleConfig().save()


@case("C1-2", "config.json.bad is overwritten by a later corrupt load")
def _():
    try:
        with open(vconfig.CONFIG_PATH + ".bad", "wb") as f:
            f.write(b"OLD BAD COPY")
        raw = b"NEW {garbage"
        with open(vconfig.CONFIG_PATH, "wb") as f:
            f.write(raw)
        VistleConfig.load()
        with open(vconfig.CONFIG_PATH + ".bad", "rb") as f:
            assert f.read() == raw, "old .bad was not overwritten"
    finally:
        VistleConfig().save()


@case("C1-3", "valid JSON with the wrong shape (a list; phrases not a list) counts as unreadable")
def _():
    try:
        _corrupt_case(b"[1, 2, 3]")
        _corrupt_case(b'{"phrases": 5}')
    finally:
        VistleConfig().save()


@case("C1-4", "empty file and non-UTF-8 bytes count as unreadable; copy is byte-identical")
def _():
    try:
        _corrupt_case(b"")
        _corrupt_case(b'\xff\xfe{"phrases": []}\x80')
    finally:
        VistleConfig().save()


@case("C1-5", "valid or missing config.json -> no .bad written")
def _():
    bad = vconfig.CONFIG_PATH + ".bad"
    if os.path.exists(bad):
        os.remove(bad)
    cfg = VistleConfig()
    cfg.phrases = [PhraseConfig(name="A", phrase="a")]
    cfg.save()
    assert len(VistleConfig.load().phrases) == 1
    assert not os.path.exists(bad)
    os.remove(vconfig.CONFIG_PATH)
    VistleConfig.load()
    assert not os.path.exists(bad)
    VistleConfig().save()


@case("C1-6", "with vistle.config.CONFIG_PATH patched to another folder, .bad lands next to that file")
def _():
    other = tempfile.mkdtemp(prefix="vistle_qa_cfg_")
    path = os.path.join(other, "config.json")
    orig = vconfig.CONFIG_PATH
    vconfig.CONFIG_PATH = path
    try:
        _corrupt_case(b"}}not json{{", config_path=path)
        assert not os.path.exists(orig + ".bad") or open(orig + ".bad", "rb").read() != b"}}not json{{", \
            ".bad written next to the default path instead of the patched one"
    finally:
        vconfig.CONFIG_PATH = orig
        VistleConfig().save()


def _logfile():
    try:
        from vistle.logfile import SizeCappedLog
    except ImportError as e:
        raise AssertionError(f"vistle.logfile.SizeCappedLog missing: {e}")
    return SizeCappedLog


def _read(p):
    with open(p, "rb") as f:
        return f.read()


@case("C2-1", "SizeCappedLog.write_line appends one line with a newline")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    log = SizeCappedLog(p, max_bytes=1000)
    log.write_line("hello")
    log.write_line("world")
    log.close()
    assert _read(p) == b"hello\nworld\n", _read(p)
    assert not os.path.exists(p + ".1")


@case("C2-2", "rotation boundary: reaching exactly max_bytes does not rotate; the next byte over does")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    log = SizeCappedLog(p, max_bytes=20)
    log.write_line("A" * 10)   # 11 bytes
    log.write_line("B" * 8)    # 9 bytes -> exactly 20: allowed
    log.write_line("x")        # 2 more would be 22 > 20: rotate first
    log.close()
    assert _read(p + ".1") == b"A" * 10 + b"\n" + b"B" * 8 + b"\n", f".1 = {_read(p + '.1')!r}"
    assert _read(p) == b"x\n", f"log = {_read(p)!r}"


@case("C2-3", "second rotation replaces an old .1")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    with open(p + ".1", "wb") as f:
        f.write(b"ancient\n")
    log = SizeCappedLog(p, max_bytes=10)
    log.write_line("1234")   # 5
    log.write_line("5678")   # 10
    log.write_line("abcd")   # rotate: .1 = first two
    log.write_line("efgh")   # 10
    log.write_line("ijkl")   # rotate: .1 = abcd efgh
    log.close()
    assert _read(p + ".1") == b"abcd\nefgh\n", _read(p + ".1")
    assert _read(p) == b"ijkl\n", _read(p)


@case("C2-4", "an existing log file's size counts (append, then rotate when the old content + new line exceed)")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    with open(p, "wb") as f:
        f.write(b"x" * 14 + b"\n")   # 15 bytes from an earlier run
    log = SizeCappedLog(p, max_bytes=20)
    log.write_line("abcd")   # 15 + 5 = 20: fits
    log.write_line("e")      # 22 > 20: rotate
    log.close()
    assert _read(p + ".1") == b"x" * 14 + b"\n" + b"abcd\n", _read(p + ".1")
    assert _read(p) == b"e\n"


@case("C2-5", "a single line longer than max_bytes is still written whole (not truncated or lost)")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    log = SizeCappedLog(p, max_bytes=16)
    log.write_line("short")
    long_line = "L" * 50
    log.write_line(long_line)
    log.close()
    assert _read(p).endswith(long_line.encode() + b"\n"), _read(p)


@case("C2-6", "thread safety: 8 threads x 300 lines with small cap -> no errors, every surviving line intact, files <= cap")
def _():
    SizeCappedLog = _logfile()
    d = tempfile.mkdtemp(prefix="vistle_qa_log_")
    p = os.path.join(d, "vistle.log")
    cap = 3000
    log = SizeCappedLog(p, max_bytes=cap)
    errors = []

    def worker(n):
        try:
            for i in range(300):
                log.write_line(f"thread{n:02d}-line{i:04d}-" + "z" * 20)
        except Exception as e:   # noqa: BLE001
            errors.append(e)
    ths = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(30)
    log.close()
    assert not errors, errors
    pat = re.compile(r"^thread\d\d-line\d{4}-z{20}$")
    total = 0
    for fp in (p, p + ".1"):
        data = _read(fp)
        assert len(data) <= cap, f"{fp} is {len(data)} bytes > cap {cap}"
        assert data.endswith(b"\n")
        for line in data.decode().splitlines():
            assert pat.match(line), f"garbled line in {fp}: {line!r}"
            total += 1
    assert total > 0


@case("C2-7", "main.py's log tee uses SizeCappedLog and keeps the timestamp prefix (live check of _setup_logging)")
def _():
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    assert "SizeCappedLog" in src, "main.py does not use SizeCappedLog"
    import faulthandler
    import main as vistle_main
    log_path = os.path.join(vconfig.APPDATA_DIR, "vistle.log")
    saved_out, saved_err = sys.stdout, sys.stderr
    marker = f"QA-MARKER-{os.getpid()}"
    try:
        vistle_main._setup_logging()
        print(marker)
        try:
            sys.stdout.flush()
        except Exception:
            pass
    finally:
        sys.stdout, sys.stderr = saved_out, saved_err
        try:
            faulthandler.disable()
        except Exception:
            pass
    text = open(log_path, encoding="utf-8", errors="replace").read()
    assert re.search(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d .*" + marker, text, re.M), \
        f"no timestamped marker line in vistle.log; tail: {text[-300:]!r}"
    assert "starting (pid" in text, "startup line missing from vistle.log"


def _yaml_steps(text, job):
    """Minimal parser: return the list of step blocks (list of lines) of a job in build.yml."""
    lines = text.splitlines()
    start = None
    for i, l in enumerate(lines):
        if re.match(rf"^  {re.escape(job)}:\s*$", l):
            start = i
            break
    assert start is not None, f"job {job!r} not found"
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"^  \S", lines[j]):
            end = j
            break
    body = lines[start + 1:end]
    si = None
    for k, l in enumerate(body):
        if re.match(r"^\s+steps:\s*$", l):
            si = k
            break
    assert si is not None, "no steps in job"
    steps = []
    item_indent = None
    for l in body[si + 1:]:
        m = re.match(r"^(\s*)- ", l)
        if m and (item_indent is None or len(m.group(1)) == item_indent):
            item_indent = len(m.group(1))
            steps.append([l])
        elif steps:
            steps[-1].append(l)
    return steps


def _step_field(step, key):
    for l in step:
        m = re.match(rf"^\s*(?:- )?{key}:\s*(.*)$", l)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return None


def _step_run_script(step):
    for idx, l in enumerate(step):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", l)
        if not m:
            continue
        indent = len(m.group(1)) + (2 if l.lstrip().startswith("- ") else 0)
        rest = m.group(2).strip()
        if rest and rest[0] not in "|>":
            return rest
        out = []
        for l2 in step[idx + 1:]:
            if l2.strip() and len(l2) - len(l2.lstrip()) <= indent:
                break
            out.append(l2)
        nonblank = [x for x in out if x.strip()]
        dedent = min((len(x) - len(x.lstrip()) for x in nonblank), default=0)
        return "\n".join(x[dedent:] for x in out)
    return None


def _step_env(step):
    env = {}
    in_env = False
    env_indent = None
    for l in step:
        m = re.match(r"^(\s*)(?:- )?env:\s*$", l)
        if m:
            in_env = True
            env_indent = len(m.group(1))
            continue
        if in_env:
            if l.strip() and len(l) - len(l.lstrip()) <= env_indent:
                in_env = False
                continue
            m2 = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", l)
            if m2:
                env[m2.group(1)] = m2.group(2).strip().strip('"').strip("'")
    return env


def _release_steps():
    text = open(os.path.join(ROOT, ".github", "workflows", "build.yml"), encoding="utf-8").read()
    return _yaml_steps(text, "release")


def _find(steps, pred):
    for i, s in enumerate(steps):
        if pred(s):
            return i
    return None


@case("C3-1", "release job: 'Check tag matches version' step exists, after checkout and before 'Create release'")
def _():
    steps = _release_steps()
    i_chk = _find(steps, lambda s: _step_field(s, "name") == "Check tag matches version")
    i_co = _find(steps, lambda s: any("actions/checkout" in l for l in s))
    i_cr = _find(steps, lambda s: _step_field(s, "name") == "Create release")
    assert i_chk is not None, "step 'Check tag matches version' not in the release job"
    assert i_co is not None and i_cr is not None
    assert i_co < i_chk < i_cr, f"order wrong: checkout={i_co} check={i_chk} create={i_cr}"
    script = _step_run_script(steps[i_chk]) or ""
    assert "__version__" in script and ("GITHUB_REF_NAME" in script or "github.ref_name" in script
                                        or "GITHUB_REF_NAME" in str(_step_env(steps[i_chk]))
                                        or "github.ref_name" in str(_step_env(steps[i_chk]))), script


@case("C3-2", "tag check script: passes for v<version>, fails for other version, missing 'v', and suffixed tags")
def _():
    steps = _release_steps()
    i_chk = _find(steps, lambda s: _step_field(s, "name") == "Check tag matches version")
    assert i_chk is not None, "step 'Check tag matches version' not in the release job"
    step = steps[i_chk]
    script = _step_run_script(step)
    assert script, "no run: script in the check step"
    shell = _step_field(step, "shell")
    if shell and shell not in ("bash", "sh"):
        raise Skip(f"step uses shell {shell!r}; cannot execute here")
    ver = vistle.__version__

    def run_with(tag):
        subs = {"github.ref_name": tag, "github.ref": "refs/tags/" + tag}
        env = dict(os.environ)
        env["GITHUB_REF_NAME"] = tag
        env["GITHUB_REF"] = "refs/tags/" + tag
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")

        def sub(s):
            return re.sub(r"\$\{\{\s*([\w.]+)\s*\}\}", lambda m: subs.get(m.group(1), m.group(0)), s)
        for k, v in _step_env(step).items():
            env[k] = sub(v)
        body = sub(script)
        if "${{" in body or any("${{" in v for v in env.values() if isinstance(v, str)):
            raise Skip("script uses GitHub expressions this harness cannot resolve")
        fd, path = tempfile.mkstemp(suffix=".sh")
        with os.fdopen(fd, "w") as f:
            f.write(body + "\n")
        try:
            sh = ["bash", "--noprofile", "--norc", "-eo", "pipefail", path] if shell != "sh" else ["sh", "-e", path]
            # python3 may not exist on PATH; provide a shim pointing to this interpreter.
            shim = tempfile.mkdtemp(prefix="vistle_qa_bin_")
            for name in ("python3", "python"):
                sp = os.path.join(shim, name)
                with open(sp, "w") as f:
                    f.write(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
                os.chmod(sp, 0o755)
            env["PATH"] = shim + os.pathsep + env["PATH"]
            r = subprocess.run(sh, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout + r.stderr
        finally:
            os.remove(path)

    rc, out = run_with(f"v{ver}")
    assert rc == 0, f"check failed for the matching tag v{ver}: {out}"
    parts = ver.split(".")
    bumped = ".".join(parts[:-1] + [str(int(parts[-1]) + 1)]) if parts[-1].isdigit() else ver + "9"
    for bad in (f"v{bumped}", ver, f"v{ver}-rc1", f"v{ver}.1", f"x{ver}"):
        rc, out = run_with(bad)
        assert rc != 0, f"check passed for a mismatched tag {bad!r} (version {ver})"


def _iss():
    return open(os.path.join(ROOT, "packaging", "windows", "vistle.iss"), encoding="utf-8").read()


def _iss_section(text, name):
    m = re.search(rf"^\[{re.escape(name)}\]\s*$(.*?)(?=^\[[A-Za-z]+\]\s*$|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def _iss_run_entry(text):
    tasks = re.findall(r'^Name:\s*"([^"]+)"', _iss_section(text, "Tasks"), re.M)
    reg = [l for l in _iss_section(text, "Registry").splitlines()
           if "CurrentVersion\\Run" in l and "--background" in l]
    assert reg, "[Registry] Run entry missing"
    subkey = re.search(r'Subkey:\s*"([^"]+)"', reg[0]).group(1)
    value = re.search(r'ValueName:\s*"([^"]+)"', reg[0]).group(1)
    task = re.search(r'Tasks:\s*([^;\s]+)', reg[0]).group(1)
    assert task in tasks, f"Run entry task {task!r} not in [Tasks] {tasks}"
    return subkey, value, task


@case("C4-1", "installer deletes the HKCU Run value when start-at-sign-in is NOT selected (real task/key/value names)")
def _():
    text = _iss()
    subkey, value, task = _iss_run_entry(text)
    # Route 1 (spec example): [Code] CurStepChanged + not WizardIsTaskSelected + RegDeleteValue.
    code = _iss_section(text, "Code")
    code_nc = re.sub(r"//[^\n]*", "", code)
    code_nc = re.sub(r"\{[^}]*\}", "", code_nc)   # { } comments (also strips '{app}'-style constants)
    m = re.search(r"not\s+WizardIsTaskSelected\s*\(\s*'([^']+)'\s*\)", code_nc, re.I)
    m2 = re.search(r"RegDeleteValue\s*\(\s*(HKCU|HKEY_CURRENT_USER)\s*,\s*'([^']+)'\s*,\s*'([^']+)'\s*\)", code_nc, re.I)
    if m or m2:
        assert re.search(r"procedure\s+CurStepChanged\s*\(\s*\w+\s*:\s*TSetupStep\s*\)", code_nc, re.I), \
            "no CurStepChanged(...: TSetupStep) procedure"
        assert re.search(r"\bssPostInstall\b|\bssInstall\b", code_nc), "no install-step check"
        assert m, "no 'not WizardIsTaskSelected(...)' check"
        assert m.group(1).lower() == task.lower(), f"task name {m.group(1)!r} != [Tasks]/[Registry] task {task!r}"
        assert m2, "no RegDeleteValue(HKCU, '<key>', '<value>') call"
        assert m2.group(2) == subkey, f"RegDeleteValue key {m2.group(2)!r} != [Registry] Subkey {subkey!r}"
        assert m2.group(3) == value, f"RegDeleteValue value {m2.group(3)!r} != [Registry] ValueName {value!r}"
        assert m.start() < m2.start(), "RegDeleteValue is not guarded by the task check"
        return
    # Route 2 (equivalent): a [Registry] deletevalue entry for the same value when the task is NOT selected.
    for l in _iss_section(text, "Registry").splitlines():
        if (re.search(r"Root:\s*HKCU\b", l) and f'Subkey: "{subkey}"' in l and f'ValueName: "{value}"' in l
                and re.search(r"Flags:[^;]*\bdeletevalue\b", l)
                and re.search(rf"Tasks:\s*not\s+{re.escape(task)}\b", l)):
            return
    raise AssertionError("no [Code] RegDeleteValue guarded by 'not WizardIsTaskSelected' and no "
                         "[Registry] deletevalue entry with 'Tasks: not <task>'")


@case("C4-2", "installer: at most one CurStepChanged; PRD-24 defaults and the Run entry are unchanged")
def _():
    text = _iss()
    code = re.sub(r"//[^\n]*", "", _iss_section(text, "Code"))
    n = len(re.findall(r"procedure\s+CurStepChanged\b", code, re.I))
    assert n <= 1, f"{n} CurStepChanged procedures (Inno allows one)"
    assert "UsePreviousTasks=no" in text
    startup = [l for l in text.splitlines() if l.startswith('Name: "startup"')][0]
    assert "unchecked" not in startup
    assert re.search(r'ValueName:\s*"Vistle".*--background.*Tasks:\s*startup', text), "Run entry changed"
    assert "uninsdeletevalue" in [l for l in text.splitlines() if "--background" in l][0], \
        "Run entry lost uninsdeletevalue"


# =================================================================== main
def main():
    passed = failed = skipped = 0
    failures = []
    print(f"[QA] data dir: {_QA_DATA_DIR}")
    for cid, desc, fn in CASES:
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
            failures.append((cid, msg))
            print(f"FAIL {cid}: {desc}\n     -> {msg} [{where}]")
            continue
        passed += 1
        print(f"PASS {cid}: {desc}")
    print("=" * 70)
    print(f"QA: {passed} passed, {failed} failed, {skipped} skipped, {len(CASES)} total")
    if failures:
        print("Failed: " + ", ".join(c for c, _ in failures))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
