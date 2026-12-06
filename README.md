<p align="center">
  <img src="assets/brand/vistle-mark.svg" alt="Vistle" width="128">
</p>

# Vistle

**Say "Hey Wispr" and Flow opens. No keypress, no cloud.**
Teach Vistle a short phrase, and it presses the shortcut for you: Wispr Flow, ChatGPT voice, a screenshot, a launcher, anything.
Runs on your computer. Audio is never saved or sent.

## Download

**[Get the latest release →](https://github.com/m-sannan/vistle/releases/latest)**

| | |
|---|---|
| Windows 10/11 | `VistleSetup-<version>.exe` (installer) or the portable `.zip` |
| Mac, Apple Silicon (M1–M4) | `Vistle-<version>-mac-arm64-beta-unsigned.dmg`, **unsigned beta** |
| Mac, Intel | `Vistle-<version>-mac-intel-beta-unsigned.dmg`, **unsigned beta** |

Mac builds need macOS 14 Sonoma or later.

### Install on Windows
1. Run `VistleSetup-<version>.exe`.
2. The build isn't code-signed yet. If SmartScreen says "Windows protected your PC", click **More info → Run anyway**.
3. Optionally tick "Start Vistle when I sign in". Vistle opens on the Triggers screen and lives in the system tray.
4. Click **New trigger**, pick an app, say the phrase three times, save.

### Install on Mac (unsigned beta)
1. Pick the `.dmg` for your chip (Apple menu → About This Mac: "Apple M…" = arm64, "Intel" = intel), open it and drag **Vistle** into **Applications**.
2. First launch is blocked because the app isn't signed or notarized:
   - Right-click (Control-click) Vistle → **Open** → **Open**, or
   - on macOS 15 and later: try to open it once, then **System Settings → Privacy & Security → Open Anyway**.
3. Allow the **Microphone** when asked.
4. Turn on **System Settings → Privacy & Security → Accessibility → Vistle**. Without it, macOS silently drops the key presses.
5. **Wispr Flow on Mac:** Flow's default hands-free key is Fn + Space, which Vistle can't reliably press. In **Flow → Settings → Shortcuts**, set Hands-free to **Control + Option + Space**. That's what Vistle's Wispr preset presses.

## How it works
1. **Record:** you say the phrase three times. Each take is turned into a small grid of numbers (MFCC features, about 2 KB) in memory. The audio itself is discarded.
2. **Listen:** a loudness gate cuts out each thing you say, and Vistle compares it with your three takes (dynamic time warping). There's no speech-to-text and no AI model.
3. **Press:** on a match, Vistle presses your shortcut (Win32 `SendInput` on Windows, Quartz events on Mac), then ignores the mic while your app is open. On Windows it watches for the Wispr Flow window to close. On Mac it resumes after a few seconds, or when you press Esc, Enter or the shortcut.

Your triggers live in `%LOCALAPPDATA%\Vistle` (Windows) or `~/Library/Application Support/Vistle` (Mac).

## Known issues
- **Fixed loudness threshold.** Very quiet mics may never trigger, and noisy rooms can slow it down.
- **False triggers and misses haven't been measured with real voices.** Thresholds are hand-tuned. Re-record a trigger if it misbehaves, and please open an issue.
- **Mac is untested on real hardware.** It builds and passes the automated checks on GitHub's macOS runners only.
- **Unsigned builds.** Expect the SmartScreen and Gatekeeper steps above.
- **Tests only use synthetic beeps**, not recorded speech.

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
python test_harness.py   # 21 checks ("Ralph" harness), runs in a temp data folder
python test_core.py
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
  actions.py               runs a trigger, then pauses listening
  hotkey.py                press a shortcut (backends: _keys_win, _keys_mac, _keys_null)
  window_monitor.py        Wispr Flow window watch (Windows only)
  config.py                settings with atomic writes
  template_store.py        saved phrase features
  ui/                      tray/menu bar icon + pywebview window (assets/app.html)
assets/brand/              logo, app icon, social preview
packaging/                 icons, Inno Setup script, macOS build script, release notes
test_harness.py            Ralph harness
```

## License
MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Mohammed Sannan. The bundled Inter font is under the SIL Open Font License (`vistle/ui/assets/fonts/LICENSE-Inter.txt`).
