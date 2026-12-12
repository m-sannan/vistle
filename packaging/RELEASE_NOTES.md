**Say "Hey Wispr" and Flow opens. No keypress, no cloud.**

Vistle listens on your computer for a short phrase you teach it, then presses the keyboard shortcut you picked: Wispr Flow, ChatGPT voice, a screenshot, a launcher, or any shortcut. You record the phrase three times. The audio is turned into numbers in memory and never saved or sent anywhere.

## What's new in 0.2.0

- **Test my trigger.** Right after you record a phrase (or any time from a trigger's menu), a 30-second dry run checks it: say it three times, then stay quiet. Vistle shows your mic level and room noise, presses no keys during the test, and tells you what to fix: a quiet or muted mic, false triggers, or missed takes. When a small sensitivity change would fix it, one click applies it and tests again.
  - No stray trigger after stopping a test: if you stop or skip a test mid-phrase, the rest of that phrase no longer presses your shortcut.
  - Clearer results: staying silent in a quiet room says "Heard 0 of 3" instead of blaming your mic, the result counts only what was really heard, and the test tells you when the trigger or listening is switched off.
  - Add Trigger stops a running test first, so the test result never lands on the new trigger's sheet.
  - Re-record keeps your settings: the trigger stays on or off as you left it, with the same sensitivity and shortcut. Only the recordings change.
- **Resumes when you finish dictating.** After a Wispr Flow trigger, Vistle starts listening again about a second after Flow lets go of the mic, on Windows and Mac.
- **No early resume during a call.** If the mic was already in use when the shortcut was pressed, Vistle no longer resumes after 10 seconds. It waits for the whole shortcut, Fn (Mac), Enter or Esc, the mic to be free, or 45 seconds.
- **Mac pauses properly.** Vistle closes its own mic while paused.
- **Never deaf while showing Listening.** If the mic can't be reopened, Vistle retries and shows Error instead of Listening.
- **No resume mid-dictation from typing.** Enter, Esc and shortcuts are ignored while the dictation app holds the mic.
- **Fails fast.** If the shortcut can't be pressed, Vistle listens again straight away instead of waiting.
- **Adapts to your mic's loudness.** Vistle learns your mic's background noise, so a quiet mic still triggers and a noisy room no longer stretches each cut to 3.5 seconds.
- **Follows your mic.** Connect AirPods or a headset and Vistle switches to the new default mic within a few seconds; unplug it and Vistle goes back.
- **Safer settings.** A damaged settings file is kept as `config.json.bad` instead of being lost. Recorded triggers are saved safely too, so a crash mid-save can't corrupt them.
- **Log file.** `vistle.log` in the Vistle data folder records each resume and why it happened, plus the build tag. It is capped at about 1 MB.
- **Installer.** Unticking "Start with Windows" on an upgrade now removes the old autostart entry.

## Downloads

| | File |
|---|---|
| Windows 10/11 installer | `VistleSetup-0.2.0.exe` |
| Windows portable (no install) | `Vistle-0.2.0-windows-portable.zip` |
| Mac with Apple Silicon (M1, M2, M3, M4), **unsigned beta** | `Vistle-0.2.0-mac-arm64-beta-unsigned.dmg` |
| Mac with Intel chip (2020 and older), **unsigned beta** | `Vistle-0.2.0-mac-intel-beta-unsigned.dmg` |

**Check your download is genuine:** compare it with `SHA256SUMS.txt` (attached below) using `certutil -hashfile <file> SHA256` on Windows or `shasum -a 256 <file>` on Mac, or run `gh attestation verify <file> --repo m-sannan/vistle`.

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
- **Very loud rooms.** Vistle now adapts to your mic's background noise, so quiet mics and moderately noisy rooms should now work (checked with synthetic signals only). Steady noise close to speech level (a loud fan right by the mic, music) can still make it slower to react.
- **Sound-alike phrases can trigger.** In tests with synthetic voices, a "Hey Wispr" trigger also fired on "hey Siri", "hey sister" and similar phrases. Ordinary sentences and continuous talk did not trigger it.
- **Tested with synthetic voices, not people.** `tools/measure_my_voice.py` measures your own voice; please send its result line.
- **Unsigned builds**, hence the SmartScreen and Gatekeeper steps above.
- **If Vistle doesn't start listening again**, press the whole shortcut again (Ctrl+Win+Space on Windows), Enter or Esc, or Fn on Mac. On Mac any other app using the mic, such as a call, makes Vistle wait for one of these keys, the mic to be free, or 45 seconds. The log, `vistle.log` in the folder below, says what Vistle was waiting for.

Privacy and permissions, in plain words: [PRIVACY.md](https://github.com/m-sannan/vistle/blob/main/PRIVACY.md). In short: audio is never saved or sent, and Vistle works offline.

Vistle is open source under the MIT license.

Your triggers are stored in `%LOCALAPPDATA%\Vistle` (Windows) or `~/Library/Application Support/Vistle` (Mac). Uninstalling keeps them.
