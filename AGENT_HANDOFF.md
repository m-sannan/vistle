# AGENT HANDOFF & ARCHITECTURAL SPECIFICATION — VISTLE

> **Target Audience:** Principal AI Engineer / Code Reviewer Agent / Systems Auditor  
> **Current build** 0.2.0, phrase-check-2 (published Windows preview)
> **Repository:** Vistle (formerly Whistle)

---

## Start here for the Windows beta

- **Branch `beta/public-launch`** (branched from `main` at `10f1c36`): integrates the `feedback.patch` commit (`a50d664`), bumps package metadata to **0.2.1 Beta 1** (`__version__ = "0.2.1"`, `__build__ = "beta-1"`, `__display_version__ = "0.2.1 Beta 1"`), adds in-app **About → Build details**, distinct state styling (`listening`, `paused`, `testing`, `mic unavailable`, `permission denied`), and explicit Mac `Fn+Space` → `Control + Option + Space` guidance for Wispr Flow.
- **Packaging contract** updated in `packaging/windows/vistle.iss` (`Vistle-Setup-0.2.1.exe`, preserving `AppId={{A42D4366-8535-4A92-B184-425D9CA51947}`), `packaging/macos/build_mac.sh` (`Vistle-0.2.1-Mac-Apple-Silicon.dmg` / `Vistle-0.2.1-Mac-Intel.dmg`, preserving `com.msannan.vistle`), and `.github/workflows/build.yml`. No `v*` tag was pushed and no release was published.
- **Standalone product page** built under `site/` (`index.html`, `styles.css`, `app.js`, `releases.json`, local `Inter` font, `assets/vistle-mark.svg`, `assets/og-card.png`, `assets/launch-square.png`). Downloads are manifest-driven: unpublished `0.2.1 Beta 1` artifacts show **Coming soon**; the existing published Windows preview (`phrase-check-2-preview`, `VistleSetup-0.2.0-phrase-check-2.exe`, SHA-256 `b059c406e4814fca747ec07273064b515b697cef364db0102ca286132e9d973a`, unsigned) stays accessible separately for current testers.
- On December 19, 2026, main was 10f1c36 (PR #3, macOS ARM64 verification). Build installers run 45 passed. The only change from the Windows preview tag at 977cd10 was in CI. Prioritize real beta feedback and keep sensitivity unchanged. The older sections below are historical design notes.
- The [published Windows preview](https://github.com/m-sannan/vistle/releases/tag/phrase-check-2-preview) includes unsigned VistleSetup-0.2.0-phrase-check-2.exe. GitHub's SHA256 matches the tested installer b059c406e4814fca747ec07273064b515b697cef364db0102ca286132e9d973a. The packaged app passed --selftest. A main push runs CI. A v-prefixed tag triggers automatic release publication.
- No open GitHub issues at this check. In three simulated saved tests (eSpeak NG en-us, pitch 47/53/50), all nine intended takes matched and none of six Sister/Vista attempts fired. Ignore was therefore unavailable. CAL-BATCH separately exercises two synthetic vowel variants that do trigger. Do not infer real-voice accuracy from either check. See packaging/WINDOWS_BETA.md for the paired retest.
- Owner installed this build. Normal, fast and quiet “Hey Wispr” each worked. “Hey Sister” and “Hey Vista” still activated it. Previous build also confused Winter, Mister and Whisperer. Retest these on real voices. Upgrade persistence and startup after reboot worked in earlier testing. Mac needs hands-on verification.
- The spotter now checks short sections in both directions after either whole-phrase match, using 40 aligned frames of static features. It checks local similarity drops and timing drift. It does not read the phrase text. A text blacklist cannot fix acoustic confusion.
- Saved Test collects false matches in the last five seconds after three hits. Ignore soundalike confirms the batch. CalibrationController.update_soundalikes rejects ambiguous batches and keeps the last 12 ignored MFCC examples per trigger. TemplateStore.load_bank supports old saves. Engine and calibration share the veto in spotter.resembles_ignored (similarity at least 0.65 and more than 0.08 above the closest positive). Forget soundalikes or re-record to clear. No passive learning.
- Synthetic checks kept 144/152 positives, including all previous successes. The eight 5 dB white noise cases still missed. In a separate local six-take synthetic check, false accepts fell from 6 to 1 for Whisperer and 3 to 2 for Winter. Mister stayed at 1. These are development checks, not estimates of real-world accuracy.
- Next test the two reported confusions together before and after Ignore, then repeat positive tests. Collect counts and conditions, without audio. If recurring across testers, evaluate an optional offline word verifier on candidate matches only. Compare misses, latency and package size before adopting it. Avoid global threshold changes without real-voice evidence.
- Approved option A uses a white whistle with external sound marks on black. Keep assets/brand/vistle-mark.svg, packaged icons, tray and UI in sync. The header uses the app icon.
- Run all seven test_*.py scripts with Python 3.12, Edge and eSpeak NG on Windows. Check the matching GitHub Actions run before publishing. See packaging/WINDOWS_BETA.md for tester notes.

## 1. Executive Summary & Product Thesis

**Vistle** is a local desktop voice trigger utility. It enables users to activate desktop productivity tools hands-free using custom spoken wake phrases.

- **Primary Flagship Integration:** Wispr Flow (`Ctrl + Win + Space` or custom key chord).
- **Secondary Multi-App Targets:** ChatGPT Desktop Voice Mode (`Ctrl + Shift + V`), PowerToys Run (`Alt + Space`), Windows Snipping Tool (`Win + Shift + S`), and custom global shell macros.
- **Privacy Constraints (Non-Negotiable):**
  1. No audio waveforms are ever written to disk or transmitted across network interfaces.
  2. Audio data exists solely as transient floating-point buffers in volatile RAM during sliding window inspection.
  3. Enrolled voice templates are stored purely as numerical Mel-Frequency Cepstral Coefficient (MFCC) matrices.

---

## 2. Component Architecture & Dataflow

```
                    ┌─────────────────────────┐
                    │  WASAPI Audio Driver    │ (16 kHz, Mono, 32-bit Float)
                    └────────────┬────────────┘
                                 │ Real-time Stream Callback
                                 ▼
                    ┌─────────────────────────┐
                    │      AudioCapture       │ (queue.Queue Thread Decoupling)
                    └────────────┬────────────┘
                                 │ 512-sample chunks (~32ms)
                                 ▼
                    ┌─────────────────────────┐
                    │  VoiceActivityDetector  │ (DC Bias Subtraction + Energy Threshold)
                    └────────────┬────────────┘
                                 │ Continuous Speech Segment (numpy 1D array)
                                 ▼
                    ┌─────────────────────────┐
                    │      MfccExtractor      │ (39-D Features: 13 Static + 13 Δ + 13 ΔΔ)
                    └────────────┬────────────┘
                                 │ (Frames, 39) Feature Matrix
                                 ▼
                    ┌─────────────────────────┐
                    │     WakeWordEngine      │ (natural tempo; clicks still rejected)
                    └────────────┬────────────┘
                                 │ Sakoe-Chiba Dynamic Time Warping
                                 ▼
       ┌────────────────────────────────────────────────────────┐
       │               ActionExecutor & Mic Guard                │
       └──────────────┬──────────────────────────┬──────────────┘
                      │                          │
                      ▼                          ▼
        ┌───────────────────────────┐ ┌───────────────────────────┐
        │       HotkeySender        │ │  WindowMonitor / Watcher  │
        │    (Win32 SendInput)      │ │   (DPI & EnumWindows)     │
        └───────────────────────────┘ └───────────────────────────┘
```

---

## 3. Mathematical Foundations & Algorithms

### A. 39-Dimensional Dynamic MFCCs (`vistle/mfcc.py`)
Standard 13 static MFCCs only describe the instantaneous spectral envelope (vowels), making distinct words with similar vowel formants susceptible to false positives (e.g., *"open"* vs *"hey Wispr"*).
Vistle computes a 39-dimensional feature representation:
1. **Static MFCCs ($c_1 \dots c_{13}$):** Pre-emphasis filter ($\alpha = 0.97$), Hamming windowing (400 samples / 25ms, hop 160 samples / 10ms), 512-point FFT, 26 triangular Mel filterbanks, Log Energy, DCT-II, followed by Cepstral Mean and Variance Normalization (CMVN).
2. **Delta Coefficients ($\Delta$ / Velocity):**
   $$d_t = \frac{\sum_{n=1}^N n (c_{t+n} - c_{t-n})}{2 \sum_{n=1}^N n^2} \quad (N=2)$$
3. **Delta-Delta Coefficients ($\Delta\Delta$ / Acceleration):**
   Second-order derivative computed by applying the delta operator on the velocity matrix.

### B. Sakoe-Chiba Constrained Dynamic Time Warping (`vistle/dtw.py`)
Computes normalized dynamic distance between query sequence $Q \in \mathbb{R}^{N \times 39}$ and template $T \in \mathbb{R}^{M \times 39}$:
- **Local Distance:** Euclidean vector distance $\|\mathbf{q}_i - \mathbf{t}_j\|_2$.
- **Window Constraint:** Sakoe-Chiba band width $w = \max(|N - M|, \;\lfloor\max(N, M) \cdot 0.25\rfloor)$.
- **Global Path Normalization:** Distance is normalized by $(N + M)$.
- **Boundary Guards:** Non-2D inputs, NaN/Inf elements, or frame mismatches return $\infty$ gracefully.

---

## 4. Key Engineering Safeguards Solved

| Hazard Encountered | Root Cause | Solution Implemented |
| :--- | :--- | :--- |
| **WASAPI Audio Dropout** | Running DSP directly inside the sound card's WASAPI driver callback thread. | Decoupled audio stream via an unbounded worker `queue.Queue` with separate dispatch thread. |
| **AudioRingBuffer Deadlock** | `read_last()` called `self.count` and `self.read_all` under standard `threading.Lock`. | Upgraded to re-entrant `threading.RLock()`. |
| **Current Thread Self-Join Crash** | `WindowMonitor` and `StopKeyWatcher` called completion handler which called `.join()` on their own running thread. | Added `if threading.current_thread() != self._thread:` guard before calling `.join()`. |
| **Config File Corruption** | Interrupted write during system power-off or crash. | Implemented atomic file swap via `tempfile.mkstemp` + `os.replace`. |
| **Multi-Monitor Coordinate Truncation** | Windows secondary displays with negative virtual screen coordinates (e.g. `rect.left = -1920`) rejected by naive `> 0` window checks. | Relaxed coordinate guard to `rect.left > -4000` to support multi-monitor setups. |
| **Premature Mic Un-mute** | `WindowMonitor` assumed dictation finished if the target popup was not spotted within 6s, prematurely sending a second hotkey and closing Wispr Flow. | If popup was never detected (`saw_popup == False`), `WindowMonitor` hands off mic safety to `StopKeyWatcher` or 180s safety fallback ceiling. |

---

## 5. Ralph Autonomous Verification Suite (`test_harness.py`)

The codebase contains an automated, non-interactive verification harness (`test_harness.py`) enforcing 42 distinct PRD requirements (PRD-22 onward: packaging, resume and release fixes; see sections 9 to 12):

```bash
python test_harness.py
```

- **PRD-01 to PRD-05:** Thread safety, queue decoupling, MFCC numerical clamping, DTW edge bounds, VAD DC bias subtraction.
- **PRD-06 to PRD-10:** Energy-based silence trimming, engine pause recovery, self-join thread safety, DPI-safe geometry, action isolation.
- **PRD-11 to PRD-14:** Atomic file replacement, window monitor dictation guard, config deduplication, 39-D false positive rejection.
- **PRD-15 to PRD-16:** Full End-to-End lifecycle simulation (Recording $\rightarrow$ Matching $\rightarrow$ Action Dispatch) and Headless GUI enrollment.
- **PRD-17 to PRD-21:** Command injection immunity (subprocess without shell=True), Config schema hardening against corrupted JSON, WindowMonitor custom process isolation, Spotter lazy evaluation latency optimization (< 15ms), and VAD deque pre-roll bounded memory.
- **PRD-41 to PRD-42:** Test my trigger is a dry run (engine suspended, never fires, cancel restores listening), and Re-record keeps the trigger's id, on/off state, sensitivity and shortcut.

*Rule for Incoming Agents:* Any proposed architectural change must pass `python test_harness.py` (42/42), `python test_core.py`, `python test_release_qa.py` (76/76), `python test_speech_bench.py` (17/17) and `python test_calibration.py` (see its output; the headless UI checks CAL-12 to CAL-14 skip without Playwright and Chromium, and fail instead when `VISTLE_REQUIRE_UI=1`, as on Linux CI) cleanly before being considered valid. On Linux use `xvfb-run -a` for the harness, release QA and calibration suites.

---

## 6. Honest Technical Frontiers (Recommendations for Next Agent)

1. **GUI (Edge WebView2, already in place):**
   - The tray opens one native window (`vistle/ui/host.py` + `vistle/ui/assets/app.html`). On Windows it uses Edge Chromium via `pywebview`. Closing the window hides it; Exit destroys it.
   - The page calls `start_enrollment`, `stop_sample`, `save_phrase`, `list_phrases`, `toggle_phrase`, `delete_phrase`.
   - `EnrollmentWindow` still exposes `_on_enrollment_complete`, `_save_phrase`, `btn_save`, `ent_name`, and `ent_spoken` so PRD-16 can run headless without opening WebView. Do not make `EnrollmentWindow.__init__` start the webview loop.

2. **Cadence (do not put the 0.50× length gate back):**
   - People enroll slowly. Refusing anything under half that length is why the phrase only hit when spoken slowly.
   - `vistle/spotter.py` keeps the saved templates and the saved threshold. Fast and slow takes are compared on the enrollment clock, so the same phrase matches at either speed. Similar phrases can still match. See current safeguards above.
   - Do not replace this with openWakeWord for custom phrases. That trainer writes audio and needs a fixed vocabulary. DTW stays the few-shot path.

3. **macOS Target Porting:**
   - *Audio Capture:* `sounddevice` supports macOS CoreAudio out of the box.
   - *DSP Math:* NumPy linked against Apple's `Accelerate.framework` (vDSP) executes FFT and DTW at ~0% CPU.
   - *Action Dispatch:* Port `vistle/hotkey.py` to use macOS Quartz Event Services (`CGEventCreateKeyboardEvent` / `CGEventPost`) via `pyobjc-framework-Quartz`.
   - *Mic / Window Guard:* Port `window_monitor.py` to `CGWindowListCopyWindowInfo` to detect Wispr Flow's floating pill on macOS.

## 7. UI redesign notes (ui-apple-flow-redesign)

- `vistle/ui/assets/app.html` is one self-contained page. Inter is bundled at `assets/fonts/` (OFL) so Windows renders the same type as the screenshots.
- New page calls: `get_status()` and `set_listening(on)`. They go through `SettingsWindow.engine`, which `TrayApp.run()` sets. The black pill at the top shows the real engine state and pauses or resumes on click.
- New trigger is two steps: pick a preset tile (or Custom), then three takes. The page calls the same `reset_enrollment` / `start_enrollment` / `stop_sample` / `save_phrase` as before.
- `save_phrase` and `update_phrase` now refuse key names that `VK_MAP` cannot press.
- Only triggers for Wispr Flow (name contains "wispr" or the default `ctrl+windows+space`) wait for a Wispr window. Other triggers resume after the short fallback.
- `test_harness.py` now runs in a temp `VISTLE_DATA_DIR`. Before this it overwrote the real `%LOCALAPPDATA%\Vistle\config.json` and left it empty.

## 8. Installers and macOS beta (release-installers)

- Key backends: `vistle/_keys_win.py` (the original Win32 code), `vistle/_keys_mac.py` (Quartz CGEvent, needs Accessibility), and `vistle/_keys_null.py` (Linux CI). `vistle/hotkey.py` picks one and keeps the same `HotkeySender` / `StopKeyWatcher` / `VK_MAP` API.
- `window_monitor.py` only does Win32 window detection on Windows. Elsewhere it never sees the target, so it resumes after the grace period plus 1.5s.
- macOS main thread: pywebview's Cocoa loop owns it. pystray uses `run_detached()` on the same NSApplication, and icon updates go through `PyObjCTools.AppHelper.callAfter`.
- Single instance: a named mutex on Windows (unchanged), `fcntl.flock` on `<data dir>/vistle.lock` elsewhere.
- `main.py --selftest <file>` imports the full bundle and checks assets. CI runs it on the built exe and app.
- CI is `.github/workflows/build.yml`. Pushing a `v*` tag publishes the release, using `packaging/RELEASE_NOTES.md`.

## 9. Resume after dictation (fix3, fix4, fix6)

- `vistle/resume.py` decides when Vistle listens again after pressing a dictation shortcut. `vistle/mic_usage.py` reads which apps have the mic (Windows consent-store registry, macOS CoreAudio "running somewhere").
- fix4: if the mic was already busy when the shortcut was pressed (a call, or Flow keeping the mic open), the mic can't show the dictation, so there is no 10s `mic-never-used` resume. Vistle waits for the shortcut, Fn, Enter/Esc, the mic going fully free (`mic-freed`) or the 5 min cap. Apps that let go of the mic leave the baseline, so if they pick it up again it counts as new use.
- macOS re-reads the snapshot for up to 0.6s (`mic_usage.SNAPSHOT_SETTLE`) so Vistle's own just-closed stream isn't mistaken for another app.
- fix6: while "blind" (no mic reader, or the mic was busy at start and no new user showed up) the cap is 45s (`blind_cap`), not 300s. Key signals are ignored while a new mic user is active. `modifier-combo` needs the whole trigger spec down, and arms only after every key in it was released. `HotkeySender.send` returns a bool; a failed send ends the session at once.
- fix6 engine: `is_listening` also requires a running mic; `resume()`, `start()` and the watchdog retry the mic and set Error if it stays dead. Corrupt `config.json` is copied to `config.json.bad`. The log is size-capped (`vistle/logfile.py`). The release job checks the tag matches `vistle.__version__`.
- fix7: `vistle/audio_default.py` reads the OS default input (Windows MMDevice COM, macOS CoreAudio; None on error). `AudioCapture` remembers the default it opened; the tray watchdog calls `engine.follow_default_mic()` every 5s and reopens on a new default, only while listening and not paused. `start()` restarts PortAudio (`sd._terminate/_initialize`) after a failure, a stale stream or a default change, because PortAudio caches the device list. `TemplateStore.save` writes a temp file, fsyncs and `os.replace`s it. Covered by PRD-37 and PRD-38; the COM and CoreAudio readers only run on real Windows and macOS.
- Harness PRD-25 to PRD-36 cover these with mocked readers and keys; `test_release_qa.py` is an independent black-box check of the same fixes. The real registry and CoreAudio readers only run on Windows and macOS.

## 10. fix8: recognition and trust

- `vistle/vad.py` adaptive mode (on in the engine): the noise floor is the 20th percentile of non-speech chunk RMS over 2 s. Speech threshold = clamp(floor x 8, 0.004, 0.04), silence = clamp(floor x 4, 0.002, 0.025). Fixed values are used during a 0.5 s warm-up. PRD-39.
- `tools/speech_bench.py` (espeak-ng voices through the real pipeline) and `tools/measure_my_voice.py` (the user's own mic). The CI version is `test_speech_bench.py`.
- Known weakness: the speech bench shows sound-alike phrases ("hey Siri", "hey sister") accepted for "hey wispr". Next step for the spotter.
- Trust: SHA256SUMS.txt and build provenance attestation on releases, `PRIVACY.md`, and signing steps in CI that run only when the signing secrets exist (`packaging/SIGNING.md`). PRD-40 proves Vistle's own code imports no network module.

## 11. fix9: Test my trigger

- `vistle/calibration.py`: a 30-second dry run of one trigger. `CalibrationSession` is headless and counts time in audio samples, so synthetic audio gives the same result everywhere: three takes of the phrase, then 5 s of quiet or normal talk, through the real adaptive VAD, MFCC and spotter with the trigger's saved templates and threshold. The result is pass, missed takes, false triggers, quiet mic or no audio, with a safe threshold nudge when one would fix what was heard. `CalibrationController` shares the open `AudioCapture` (or opens and closes it when listening was off), suspends the live engine for the whole test (`WakeWordEngine.suspend_for_calibration`) and restores it on every exit (Done, Skip, close, Esc, window hidden, mic error, watchdog). It never imports `vistle.hotkey` or `vistle.actions`.
- UI: onboarding step 3 and the tile menu's **Test trigger** in `vistle/ui/assets/app.html`; the page polls `poll_calibration` through `vistle/ui/host.py` (`VistleApi`) and `vistle/ui/settings_gui.py`. fix9-q added a permission-prompt grace for the first audio frame, engine restore if start fails midway, and ignores a late start after Skip or close.
- Tests: `test_calibration.py` (CAL-01 to CAL-14; CAL-12 to CAL-14 drive app.html in headless Chromium through Playwright, bridged to the real Python API) and harness PRD-41. CI runs it on Linux, Windows and macOS.

## 12. fix10: Test my trigger review fixes

- Engine/calibration (`vistle/engine.py`, `vistle/calibration.py`, `vistle/ui/tray.py`): after a test ends, the live engine ignores the rest of a phrase that started during the test, so no stray shortcut fires; take timing, the "Heard 0 of 3" result for a silent user in a quiet room (the "can't hear your microphone" result is kept for dead or digitally silent input), the pass message's count, a note when the trigger or listening is off, the shorter first-frame check when sharing an already-open mic, and the tray state after a test reopens a deaf mic. See `test_calibration.py` output for the cases that cover them.
- UI (`app.html`): `openSheet()` (Add Trigger button and the tray's **Add Trigger...** via `vistleShow('enroll')`) cancels a running test first; `pollTest` drops replies from a cancelled run and `handleTestStatus` ignores anything when the sheet is not on the test stage, so a late result can't paint the new sheet.
- Re-record: the page calls `VistleApi.rerecord_phrase(id)` (`EnrollmentWindow.rerecord_phrase`), which reads config fresh from disk and replaces only the takes. The trigger keeps its id, label, on/off state, sensitivity, shortcut and action; the shortcut field is ignored. Harness PRD-42 proves it at the data layer; CAL-11 checks the page wiring.
- Independent black-box checks: `test_fix10_qa.py` (F10-1 to F10-13, about 50 s), run in the Linux CI job; 11 of 13 fail on fix9 (9cd5f31) and all pass on fix10.
- CI: the Linux job pins `playwright==1.66.0` and sets `VISTLE_REQUIRE_UI=1`, so CAL-12 to CAL-14 fail rather than skip if Playwright or Chromium is missing or can't launch. Windows and macOS still skip them.
