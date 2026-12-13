# Vistle

Teach Vistle a short phrase and choose a keyboard shortcut. Say “Hey Wispr” to start dictation in Wispr Flow, or use a phrase of your own to open a launcher or take a screenshot.

**[Download Vistle v0.2.0](https://github.com/m-sannan/vistle/releases/tag/v0.2.0)** · [All builds, including previews](https://github.com/m-sannan/vistle/releases)

## Pick a download

| Platform | File |
| --- | --- |
| Windows 10 or 11 | `VistleSetup-0.2.0.exe` |
| Windows portable | `Vistle-0.2.0-windows-portable.zip` |
| macOS 14 Sonoma or later, Apple Silicon | `Vistle-0.2.0-mac-arm64-beta-unsigned.dmg` |
| macOS 14 Sonoma or later, Intel | `Vistle-0.2.0-mac-intel-beta-unsigned.dmg` |

The Mac builds are unsigned betas. Check your chip in **About This Mac** and read the release notes for installation and permissions. Preview builds may have the same filenames as the published release. Check the tag on the download page.

## Set up your first phrase

1. Allow microphone access. On Mac, also grant Accessibility permission so Vistle can press your shortcut.
2. Choose a shortcut that already works in your target app. Record your phrase three times and save it.
3. Try the phrase with the app open. If similar words trigger the shortcut, try a more distinctive phrase. For dictation, use the shortcut specified in the release notes for your platform.

## How it works

Vistle turns the three recordings into patterns of numbers and compares incoming sounds with them on your computer. When a pattern matches, Vistle presses the configured keys. Vistle itself doesn’t save raw microphone audio or send it to a server. If you trigger another app, its own audio and privacy settings apply.

Sound-alike phrases can fire the same shortcut. Room noise and microphone changes can affect recognition. Use a shortcut you can safely trigger by accident.

## Run the Windows source on main

The default branch and the published installers differ. For the exact source and MIT license shipped with v0.2.0, see the [release tree](https://github.com/m-sannan/vistle/tree/v0.2.0) and [its license](https://github.com/m-sannan/vistle/blob/v0.2.0/LICENSE). For ongoing installer and Mac work, see [PR #2](https://github.com/m-sannan/vistle/pull/2).

```bash
git clone https://github.com/m-sannan/vistle.git
cd vistle
python -m pip install -r requirements.txt
python main.py
```

Run `python test_core.py` and `python test_harness.py` to check the source. Use `build_exe.bat` to build the Windows executable.

## Project structure

```
Vistle/
├── vistle/
│   ├── audio.py            # 16kHz WASAPI capture with thread-decoupled Queue
│   ├── mfcc.py             # 39-D feature extractor (13 static + 13 delta + 13 delta-delta)
│   ├── dtw.py              # Sakoe-Chiba band Dynamic Time Warping distance
│   ├── vad.py              # DC bias-subtracted energy Voice Activity Detector
│   ├── config.py           # Configuration management with atomic file writes
│   ├── template_store.py   # Numerical 39-D float template persistence
│   ├── enrollment.py       # 3-sample interactive calibration session
│   ├── engine.py           # Continuous spotting engine with elastic timing
│   ├── hotkey.py           # Native Win32 SendInput dispatch & keyboard watchers
│   ├── window_monitor.py   # Multi-monitor Win32 EnumWindows overlay detector
│   ├── actions.py          # Session-tagged lifecycle coordinator
│   └── ui/
│       ├── theme.py        # Wispr Flow warm light design tokens
│       ├── tray.py         # System tray application (pystray)
│       ├── enrollment_gui.py # Calibration logic the page and the harness share
│       ├── settings_gui.py   # List, toggle, delete, and edit triggers
│       ├── host.py           # Edge WebView2 window
│       └── assets/app.html   # Warm-light hub and calibration
├── vistle_light_preview.html # Modern Wispr Flow warm light UI design reference
├── test_harness.py         # Autonomous 21-item PRD verification harness
├── main.py                 # Single-instance application entry point
├── run.bat                 # One-click launcher
├── build_exe.bat           # Standalone executable compiler
└── AGENT_HANDOFF.md        # Technical architecture dossier for incoming agents
```
