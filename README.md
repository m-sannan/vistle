<p align="center">
  <img src="assets/brand/vistle-mark.svg" alt="Vistle" width="128">
</p>

# Vistle

Teach Vistle a short phrase and choose a keyboard shortcut. Say “Hey Wispr” to start dictation in Wispr Flow, or use a phrase of your own to open a launcher or take a screenshot.

**[Download Vistle v0.2.0](https://github.com/m-sannan/vistle/releases/tag/v0.2.0)** · [All builds, including previews](https://github.com/m-sannan/vistle/releases)

## Download

The table below describes builds from this branch. Check the release tag before installing. A preview may share filenames with an earlier stable build.

| | |
|---|---|
| Windows 10/11 | `VistleSetup-<version>.exe` (installer) or the portable `.zip` |
| Mac, Apple Silicon | `Vistle-<version>-mac-arm64-beta-unsigned.dmg`, **unsigned beta** |
| Mac, Intel | `Vistle-<version>-mac-intel-beta-unsigned.dmg`, **unsigned beta** |

Mac builds need macOS 14 Sonoma or later.

Privacy and permissions, in plain words: [PRIVACY.md](PRIVACY.md).

### Check your download is genuine
For releases that include a `SHA256SUMS.txt` file or a GitHub build attestation, use the corresponding verification method below.

- **With the GitHub CLI** (signed in with `gh auth login`):
  ```
  gh attestation verify <file> --repo m-sannan/vistle
  ```
- **Or compare the checksum** with the line for your file in `SHA256SUMS.txt`:
  - Windows (Command Prompt): `certutil -hashfile <file> SHA256`
  - Mac (Terminal): `shasum -a 256 <file>`

  The two values must match exactly (upper or lower case doesn't matter). If they don't, delete the file and download it again from the releases page.

### Install on Windows
1. Run `VistleSetup-<version>.exe`.
2. The build isn't code-signed yet. If SmartScreen says "Windows protected your PC", click **More info → Run anyway**.
3. Optionally tick "Start Vistle when I sign in". Vistle lives in the system tray.
4. Select **Set up my first shortcut** and follow the steps below.

### Install on Mac (unsigned beta)
1. Pick the `.dmg` for your chip (Apple menu → About This Mac: "Apple M…" = arm64, "Intel" = intel), open it and drag **Vistle** into **Applications**.
2. First launch is blocked because the app isn't signed or notarized:
   - Right-click (Control-click) Vistle → **Open** → **Open**, or
   - on macOS 15 and later: try to open it once, then **System Settings → Privacy & Security → Open Anyway**.
3. Allow the **Microphone** when asked.
4. Turn on **System Settings → Privacy & Security → Accessibility → Vistle**. Without it, macOS silently drops the key presses.
5. **Wispr Flow on Mac:** Flow's default hands-free key is Fn + Space, which Vistle can't reliably press. In **Flow → Settings → Shortcuts**, set Hands-free to **Control + Option + Space**. That's what Vistle's Wispr preset presses.

## Set up your first shortcut in this build

1. Choose an action and a short, distinctive phrase. Check that the displayed shortcut works in the target app. Choose **Custom** to name your own action.
2. Check the microphone and grant Accessibility on Mac. If you need to restart, Vistle remembers the preset and text. Recordings stay in memory until you save.
3. Press **Record**, speak, then **Stop**. Repeat for all three takes. Select a completed take to replace just that one.
4. Choose **Continue to test** and **Start test**. Say your phrase once, then pause. This checks recognition without sending keys. Save when ready, or go back and record again.
5. Open **Voice shortcuts** to pause listening, toggle individual phrases, edit keys or test again. Existing users go straight here. To use different words, create a new shortcut and remove the old one after testing.

### Try onboarding with a separate Mac profile

To try the welcome screen without changing existing shortcuts, quit Vistle first. Put `packaging/macos/Try Vistle onboarding.command` beside a local `Vistle.app` and run the launcher. It uses `~/Library/Application Support/Vistle Onboarding Trial` for settings and templates. Opening the app normally uses the standard profile again. The launcher does not isolate macOS permissions.

## How it works

Phrase matching runs locally. A separate app opened by a shortcut handles audio according to its own settings. Similar phrases may trigger the same action.

1. **Record:** you say the phrase three times. Each take is turned into a small grid of numbers (MFCC features, one grid per take) in memory. The audio itself is discarded.
2. **Listen:** a loudness gate, which adapts to your mic's background noise, cuts out each thing you say, and Vistle compares it with your three takes (dynamic time warping). There's no speech-to-text and no AI model.
3. **Test:** on a saved shortcut, **Test** starts a longer dry run that says whether the trigger works on your mic and in your room: three takes of the phrase, then 5 seconds of quiet or normal talk. It uses the same matching as live listening but presses no keys, and it explains a quiet mic, false triggers or misses, with a one-click sensitivity fix when one would help (`vistle/calibration.py`).
4. **Press:** on a match, Vistle presses your shortcut (Win32 `SendInput` on Windows, Quartz events on Mac). For a Wispr Flow trigger it then pauses while you dictate (see below). Other triggers start listening again right away.

Your triggers live in `%LOCALAPPDATA%\Vistle` (Windows) or `~/Library/Application Support/Vistle` (Mac).

### How Vistle knows you're done dictating
After it presses a dictation shortcut, Vistle pauses and watches the microphone. When the dictation app lets go of the mic for about a second, Vistle starts listening again.

- **Windows** reads the microphone privacy records Windows keeps for each app (the consent-store registry).
- **Mac** asks CoreAudio whether the mic is running anywhere. Vistle closes its own mic while paused so it doesn't count itself.

Other ways it resumes:
- **Nobody picked up the mic within 10 seconds:** Vistle assumes nothing is dictating and listens again.
- **The mic was already in use when the shortcut was pressed** (a call, or Flow keeping the mic open): the mic can't show when dictation ends, so Vistle does not resume at 10 seconds. It waits for one of these:
  - the whole shortcut pressed again (for example Ctrl+Win+Space)
  - Fn (Mac)
  - Enter or Esc
  - the mic becoming fully free
  - 45 seconds, as a last resort
- **Vistle can't read the mic at all:** the same keys work, and it gives up waiting after 45 seconds.
- **Otherwise:** 5 minutes is the last resort.

Once Vistle sees the dictation app pick up the mic, keys are ignored until that app lets go, so typing Enter or pressing shortcuts while you dictate doesn't make Vistle listen mid-dictation.

On Mac, any other app using the mic counts as "already in use", because macOS only says that some app has it.

If the shortcut can't be pressed at all (for example a permission is missing), Vistle logs `Shortcut was not pressed; resuming now.` and listens again straight away. If the mic can't be reopened, the tray shows Error instead of Listening.

### Troubleshooting: Vistle didn't start listening again
- Press the whole shortcut again (Ctrl+Win+Space for the Windows Wispr preset), or Enter or Esc. On Mac, press Fn. If none of these work, Vistle listens again on its own after 45 seconds while the mic was already busy, or 5 minutes otherwise.
- Check the log: `%LOCALAPPDATA%\Vistle\vistle.log` (Windows) or `~/Library/Application Support/Vistle/vistle.log` (Mac). Each resume writes a line like `Resuming listening: signal=mic-released after 4.2s`. If it says the mic was already in use, another app had the mic open when you triggered.
- Switched mics (AirPods, a headset)? Vistle follows the system default mic within a few seconds. If you chose a specific mic in settings, it stays on that one.
- The log's start line (`Vistle 0.2.0 build fix10`) and the tray's About box show which build is installed. Include it when you report a problem.

## If similar words activate a shortcut

Open **Test** on the saved shortcut. Say your wake phrase three times. In the last five seconds, try one or two troublesome phrases with a pause between them. If they trigger, choose **Ignore soundalike** and repeat the test. Vistle can learn several false matches together. If it says an example is too close, try one at a time. You can undo this with **Forget soundalikes** in test results or by re-recording the trigger.

Vistle compares sounds locally. An example can help with similar pronunciations, but it cannot rule out every similar word. For a quick alternative, choose a longer, distinctive phrase such as “Start my dictation”. Use a shortcut you can safely activate by accident.

## Known issues
- **Very loud rooms.** The loudness gate adapts to your mic's background noise, but steady noise close to speech level (a loud fan right by the mic, music) can still keep each cut open until its 3.5 second limit.
- **Similar speech can trigger a shortcut.** In Windows testing, “Hey Sister” and “Hey Vista” sometimes matched “Hey Wispr”. We don't yet have reliable error rates across speakers.
- **Mac is untested on real hardware.** It builds and passes the automated checks on GitHub's macOS runners only.
- **Unsigned builds.** Expect the SmartScreen and Gatekeeper steps above. Signing is ready in CI but off until a certificate is bought ([packaging/SIGNING.md](packaging/SIGNING.md)). Until then, check your download as shown above.
- **Sound-alike phrases trigger.** In the speech benchmark, a "Hey Wispr" trigger also fires on "hey sister", "pay wiser", "hey Siri", "hey whiskers" and "hey vista". Ordinary sentences did not trigger it.
- **Tests use synthetic speech** (espeak-ng voices) and beeps, not recorded human voices. `tools/measure_my_voice.py` measures your own voice.

## Measure recognition

Two tools check how well Vistle hears a phrase. Neither saves audio unless you ask.

- `python tools/speech_bench.py` runs synthetic voices (espeak-ng) through the real pipeline: other voices, speeds, pitches, quiet and loud mics, and background noise, plus sound-alike phrases, ordinary sentences and 3 minutes of continuous speech. It prints detection per condition, false accepts and false triggers per hour. `test_speech_bench.py` is the CI version with minimum scores.
- `python tools/measure_my_voice.py` measures your own voice on your own mic. Close Vistle first. It asks you to record the phrase 3 times, say it 20 times, talk for 3 minutes, then type quietly for 1 minute (about 6 minutes), and prints one `VISTLE MEASURE` line with the miss rate, false triggers per hour and a verdict. Add `--save DIR` to keep the recordings as WAV files, and `--from DIR` to check them again later. `--mic NAME` picks a microphone by part of its name.

Synthetic voices are much more alike than real people, so the benchmark's detection rates are a best case.

## Run from source

```bash
git clone https://github.com/m-sannan/vistle.git
cd vistle
python -m pip install -r requirements.txt
python main.py          # Windows: or run.bat
```

Python 3.10+ works. The release builds use Python 3.12.

## Tests

```bash
python test_onboarding_qa.py  # 17 simulated onboarding and shortcut failure checks
python test_release_qa.py  # 76 black-box release checks
python test_harness.py   # 42 checks, PRD-1 to PRD-42 ("Ralph" harness), runs in a temp data folder
python test_calibration.py  # "Test my trigger": pipeline, lifecycle, mic failures, UI (Playwright; skipped if missing)
python test_core.py
python test_speech_bench.py  # speech checks with espeak-ng; skips if it isn't installed
```

The harness swaps in a silent microphone so it runs on machines without one (CI). Set `VISTLE_HARNESS_REAL_AUDIO=1` to use the real mic.

## Building the installers

GitHub Actions (`.github/workflows/build.yml`) builds everything on every push, and pushing a `v*` tag publishes a GitHub Release:

- **Windows:** PyInstaller (`Vistle.spec`), then Inno Setup (`packaging/windows/vistle.iss`), giving `VistleSetup-<version>.exe` and a portable zip.
- **Mac:** PyInstaller → `Vistle.app` → `.dmg` (`packaging/macos/build_mac.sh`), built twice: arm64 on `macos-latest` and Intel on `macos-15-intel`. There's no universal2 build because numpy and scipy ship separate wheels per architecture.

Local Windows build: `build_exe.bat`. Local Mac build: `packaging/macos/build_mac.sh`.

## Project structure

```
main.py                    entry point, single-instance lock, --selftest
Vistle.spec                PyInstaller spec (Windows + macOS)
vistle/
  audio.py                 16 kHz mic capture, queue-decoupled from the driver
  vad.py                   loudness-based speech segmentation
  mfcc.py                  39-D MFCC features
  dtw.py                   Sakoe-Chiba DTW distance
  spotter.py               accept/reject a heard phrase
  engine.py                ties capture, VAD and spotting together
  calibration.py           "Test my trigger": dry run of one trigger, diagnosis, sensitivity fix
  actions.py               runs a trigger, then pauses listening
  resume.py                decides when to listen again after a dictation shortcut
  mic_usage.py             which other apps have the mic (Windows registry, macOS CoreAudio)
  hotkey.py                press a shortcut (backends: _keys_win, _keys_mac, _keys_null)
  window_monitor.py        Wispr Flow window watch (fallback where the mic can't be read)
  config.py                settings with atomic writes
  template_store.py        saved phrase features
  ui/                      tray/menu bar icon + pywebview window (assets/app.html, app.css, app.js)
assets/brand/              logo, app icon, social preview
packaging/                 icons, Inno Setup script, macOS build script, release notes, SIGNING.md
PRIVACY.md                 what is stored, what is never sent, permissions
test_harness.py            Ralph harness
tools/                     speech benchmark and measure_my_voice.py
```

## License
MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Mohammed Sannan. The bundled Inter font is under the SIL Open Font License (`vistle/ui/assets/fonts/LICENSE-Inter.txt`).
