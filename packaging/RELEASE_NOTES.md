**Say "Hey Wispr" and Flow opens. No keypress, no cloud.**

Vistle listens on your computer for a short phrase you teach it, then presses the keyboard shortcut you picked: Wispr Flow, ChatGPT voice, a screenshot, a launcher, or any shortcut. You record the phrase three times. The audio is turned into numbers in memory and never saved or sent anywhere.

## Downloads

| | File |
|---|---|
| Windows 10/11 installer | `VistleSetup-0.2.0.exe` |
| Windows portable (no install) | `Vistle-0.2.0-windows-portable.zip` |
| Mac with Apple Silicon (M1, M2, M3, M4), **unsigned beta** | `Vistle-0.2.0-mac-arm64-beta-unsigned.dmg` |
| Mac with Intel chip (2020 and older), **unsigned beta** | `Vistle-0.2.0-mac-intel-beta-unsigned.dmg` |

Both Mac builds need **macOS 14 Sonoma or later** (every Intel Mac from 2018 onward can run it).

Not sure which Mac you have? Apple menu → About This Mac. "Chip: Apple M…" means arm64. "Processor: … Intel …" means Intel.

## Install on Windows

1. Download `VistleSetup-0.2.0.exe` and open it.
2. The installer is not code-signed yet, so Windows SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**.
3. Pick "Start Vistle when I sign in" if you want it always on. Vistle opens on the Triggers screen and sits in the system tray.
4. Click **New trigger**, choose Wispr Flow (or another app), say the phrase three times, and save.

Portable: unzip `Vistle-0.2.0-windows-portable.zip` anywhere and run `Vistle\Vistle.exe`.

## Install on Mac (unsigned beta)

1. Download the `.dmg` for your chip (arm64 for Apple M-series, intel for Intel), open it and drag **Vistle** to **Applications**.
2. The app is not signed or notarized yet. The first time, macOS blocks it:
   - **Right-click (or Control-click) Vistle in Applications and choose Open**, then Open again.
   - On macOS 15 Sequoia and later that may not be offered. Try to open Vistle once, then go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to Vistle.
3. Allow the **Microphone** when asked.
4. Turn on **System Settings → Privacy & Security → Accessibility → Vistle**. macOS drops key presses from apps without this, so triggers will seem to do nothing until it is on.
5. Wispr Flow on Mac: Flow's default hands-free key is Fn + Space, which Vistle can't reliably press. In **Flow → Settings → Shortcuts**, set Hands-free to **Control + Option + Space**. That is what Vistle's Wispr preset presses.

## Known limits

- **Mac is untested on real hardware.** It builds and passes automated checks on GitHub's Mac machines, but nobody has said a phrase into it on a real Mac yet. Please report what happens.
- **False triggers and misses haven't been measured with real voices.** The matching thresholds were tuned by hand. If it fires when you didn't say the phrase, or misses you, re-record the trigger and tell us.
- **Fixed loudness threshold.** Very quiet microphones may never trigger, and loud rooms can make it slower to react.
- **The automated tests only use synthetic beeps**, not recorded speech.
- **Unsigned builds**, hence the SmartScreen and Gatekeeper steps above.
- On Mac, Vistle can't see the Wispr Flow window, so it starts listening again about 5 seconds after a trigger, or sooner if you press Esc, Return or the shortcut.

Vistle is open source under the MIT license.

Your triggers are stored in `%LOCALAPPDATA%\Vistle` (Windows) or `~/Library/Application Support/Vistle` (Mac). Uninstalling keeps them.
