# Vistle 0.2.0 manual release test

Run this by hand on a real Windows 10/11 PC and a real Mac (Apple Silicon, and Intel if you have one) before tagging v0.2.0. It covers only what the automated tests on GitHub can't check: real microphones, real key presses, real Wispr Flow, installers, permissions and sign-in.

Tick each box as you go. If a step fails, keep going and fill in section 6 at the end.

---

## 1. Before you start

### 1.1 Get the right build

- [ ] **1.** On GitHub, open the repo, then **Actions**, then the **Build installers** workflow. Pick the newest green run on the `release-installers` branch whose log line says `build fix10`.
  Expected: the run has these artifacts at the bottom of the page: `windows`, `macos-arm64`, `macos-intel` (ignore the ones starting with `screens-`).
- [ ] **2.** Download the artifacts you need and unzip each one.
  Expected:
  - `windows` contains `VistleSetup-0.2.0.exe` and `Vistle-0.2.0-windows-portable.zip`
  - `macos-arm64` contains `Vistle-0.2.0-mac-arm64-beta-unsigned.dmg`
  - `macos-intel` contains `Vistle-0.2.0-mac-intel-beta-unsigned.dmg`

### 1.2 Where the log is

Vistle writes everything it does to a text file called `vistle.log`. You will look at it after almost every step.

| | Folder | How to watch it live |
|---|---|---|
| Windows | `%LOCALAPPDATA%\Vistle` (press Win + R, paste that, press Enter) | In PowerShell: `Get-Content "$env:LOCALAPPDATA\Vistle\vistle.log" -Wait -Tail 30` |
| Mac | `~/Library/Application Support/Vistle` (Finder, Go menu, Go to Folder) | In Terminal: `tail -f ~/Library/Application\ Support/Vistle/vistle.log` |

When the log passes about 1 MB, Vistle renames it to `vistle.log.1` at the next start and begins a new one.

### 1.3 Check the build tag

- [ ] **3.** After installing (section 2 or 3), open the log and find the newest line that starts with `---- Vistle`.
  Expected: it reads `---- Vistle 0.2.0 build fix10 starting (...)`. If it does not say `fix10`, you have an old build: stop and get the right one.
- [ ] **4.** Optional: click the Vistle icon (tray or menu bar), then **About Vistle**.
  Expected: if a notification appears, it shows `Vistle v0.2.0 (fix10)`.

### 1.4 How to read the "signal=" lines

After a trigger fires, Vistle pauses its own listening so it does not hear your dictation. When it decides dictation is over, it writes one line like this:

```
[Vistle Resume] Resuming listening: signal=mic-released after 7.3s.
```

The word after `signal=` says why it started listening again:

| Signal | What it means |
|---|---|
| `mic-released` | Wispr Flow (or another app) had the mic and let go of it for about 1 second. This is the normal, best case. |
| `mic-never-used` | Nothing picked up the mic within about 10 seconds, so nothing is dictating. |
| `mic-freed` | The mic was already busy when the shortcut was pressed (for example a call), and every app has now let go of it. Only happens at least 10 seconds after the trigger. |
| `modifier-combo` | You pressed the trigger's whole shortcut again (Ctrl + Win + Space on Windows, Control + Option + Space on Mac). Only counts while Vistle can't see the dictation app holding the mic. |
| `fn-key` | You pressed the Fn key (Mac only). |
| `enter-or-escape` | You pressed Enter (Return) or Esc. |
| `cap` | No other signal: 45 seconds when the mic was busy at the start or can't be read, otherwise 5 minutes. Last resort. |

Keys pressed in the first half second after the trigger are ignored on purpose (they are Vistle's own key press).

Other useful lines around a trigger:

- `TRIGGERED: '<your label>'` means Vistle heard your phrase.
- `[Vistle Hotkey] Sending: <keys>` means it pressed the shortcut.
- `[Vistle Engine] Paused listening` means it stopped listening.
- `[Vistle Resume] Mic picked up by <app> after <n>s.` means it saw an app start using the mic.
- `[Vistle Resume] Mic was already in use by <app>; waiting for ...` means the mic was busy before the shortcut, so it will not use the 10 second rule.
- `[Vistle Engine] Resumed listening` means it is listening again.

Ending dictation with the trigger shortcut itself gives `modifier-combo`, not `mic-released`, because Vistle sees the keys first. Both are a pass. To test `mic-released` on purpose, end dictation with the mouse on Flow's floating bar instead of the keyboard.

### 1.5 Optional self-check of the installed app

- [ ] **5.** Windows: in PowerShell run `& "$env:LOCALAPPDATA\Programs\Vistle\Vistle.exe" --selftest "$env:TEMP\vistle-selftest.txt"`, wait a few seconds, then open that text file. Mac: in Terminal run `/Applications/Vistle.app/Contents/MacOS/Vistle --selftest /tmp/vistle-selftest.txt; cat /tmp/vistle-selftest.txt`.
  Expected: the last line is `VISTLE SELFTEST OK`. This works even while Vistle is running and does not open the mic.

---

## 2. Windows 10/11

Windows version tested: ______  Microphone: ______  Wispr Flow version: ______

### 2.1 Install

- [ ] **1.** Optional, to see a true first run: if Vistle is already installed, click its tray icon, **Exit**, then rename the folder `%LOCALAPPDATA%\Vistle` to `Vistle-backup`.
  Expected: folder renamed. (Rename it back at the end to get your triggers back.)
- [ ] **2.** Open `VistleSetup-0.2.0.exe`.
  Expected: Windows SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**. No admin password is asked for (it installs just for your user).
- [ ] **3.** Go through the installer. On the options page, look at the two boxes under "Options:".
  Expected: "Start Vistle when I sign in to Windows" is ticked. "Create a desktop shortcut" is not ticked. Leave the first ticked for now.
- [ ] **4.** On the last page leave "Open Vistle now" ticked and finish.
  Expected: Vistle opens. With no triggers yet, its window shows the first-trigger setup (either "Teach Vistle your first phrase" or the **New trigger** sheet). The log shows `build fix10`.

### 2.2 Tray icon

- [ ] **5.** Find the Vistle icon in the system tray (you may need the up-arrow next to the clock).
  Expected: the icon has a small coloured dot in the bottom-right corner: green while listening, red while paused or not listening.
- [ ] **6.** Close Vistle's window with its close button.
  Expected: the window hides but the tray icon stays. Vistle keeps running.
- [ ] **7.** Left-click the tray icon.
  Expected: the window comes back (the Triggers screen).
- [ ] **8.** Right-click the tray icon.
  Expected: a menu with **Listening** (with a tick), **Add Trigger...**, **Dashboard...**, **About Vistle**, **Exit**.
- [ ] **9.** Click **Listening** to untick it, then hover over the tray icon. Then click **Listening** again.
  Expected: when unticked the dot turns red and the pill at the top of the window says "Not listening · click to start". When ticked again it goes back to green and "Listening".

### 2.3 Create a Wispr Flow trigger

Wispr Flow must be installed, signed in and running. Its hands-free shortcut must be Ctrl + Win + Space (what Vistle's Wispr Flow tile presses).

- [ ] **10.** In Vistle click **New trigger**, choose the **Wispr Flow** tile, keep the Label as "Open Wispr Flow" and You say as "Hey Wispr", click **Continue**.
  Expected: the next step shows "Hey Wispr" in large text and a mic button. Keys it presses showed `ctrl+windows+space`.
  Note: keep the word "Wispr" in the Label. Vistle only uses the mic-based resume for triggers whose label contains "Wispr" or that press exactly Ctrl + Win + Space.
- [ ] **11.** Tap the mic, say "Hey Wispr", tap again. Repeat until all three takes are done, then click **Save trigger**.
  Expected: the sheet moves on to **Test my trigger** (step 3 of 3). Click **Skip** for now (section 5 covers the test). The trigger appears as a tile on Triggers. The pill says "Listening · 1 phrase". If a take is refused, the message says it was too short or too quiet; just redo it.
- [ ] **12.** Say "Hey Wispr" at a normal speed from your normal seat.
  Expected: Flow starts dictation within about a second. The log shows `TRIGGERED: 'Open Wispr Flow'`, then `[Vistle Hotkey] Sending: ctrl+windows+space`, then `[Vistle Keys] Sent chord ... 6 of 6 events accepted`. The pill says "Paused · your app has the mic" and the tray dot turns red. A Windows notification about the trigger may appear.
  Note: on Windows the taskbar microphone icon stays on while Vistle is paused. That is expected: on Windows Vistle keeps its mic stream open and simply ignores it.

### 2.4 Resume scenarios

Before each scenario, make sure the pill says "Listening" and the tray dot is green.

**(a) Normal dictation, Flow lets go of the mic**

- [ ] **13.** Close any call apps. Say "Hey Wispr", dictate a sentence or two, then end dictation by clicking Flow's floating bar with the mouse (not the keyboard).
  Expected: the log shows `[Vistle Resume] Mic picked up by ...` (a name pointing to Wispr Flow) within a second or two of the trigger, then about 1 to 2 seconds after Flow stops, `signal=mic-released`, then `Resumed listening`. The dot goes back to green.
  If instead you see `Mic was already in use by ...` with no call running, write down the app name: it means that app keeps the mic open all the time.
- [ ] **14.** Repeat, but this time end dictation by pressing Ctrl + Win + Space again.
  Expected: `signal=mic-released` about a second after Flow stops. Keys are ignored while Flow holds the mic, so this is not `modifier-combo`.

**(b) Trigger fires but nobody dictates**

- [ ] **15.** Quit Wispr Flow completely (so nothing picks up the mic). Say "Hey Wispr" and then stay silent.
  Expected: Vistle pauses, nothing else happens, and about 10 seconds later the log shows `signal=mic-never-used after 10.x s` and Vistle is listening again. Start Wispr Flow again afterwards.

**(c) A call is already using the mic (the fix4 and fix6 case)**

Use a real Teams, Google Meet or Zoom call (a test meeting with only yourself is fine). Keep your call mic unmuted.

- [ ] **16.** Join the call. Say "Hey Wispr" and dictate continuously for at least 15 to 20 seconds.
  Expected: the log shows `Mic was already in use by <call app>; waiting for ...`. There must be NO `Resuming listening` line at the 10 second mark while you are still dictating. Vistle stays paused the whole time you talk.
- [ ] **17.** End that dictation with the mouse on Flow's floating bar (call still running).
  Expected: Windows tracks each app separately, so Vistle usually sees Flow pick up the mic (`Mic picked up by ...`) and then resumes with `signal=mic-released` about a second after Flow stops. If you never saw a `Mic picked up` line, it waits instead; then pressing Enter, Esc or Ctrl + Win must resume it (next steps).
- [ ] **18.** Still in the call: say "Hey Wispr", dictate a few words, then press Ctrl + Win + Space to stop.
  Expected: if the log showed `Mic picked up by ...`, `signal=mic-released` about a second later. If it didn't, `signal=modifier-combo` right away.
- [ ] **19.** Still in the call: quit Wispr Flow, say "Hey Wispr", stay silent for 15 seconds, then leave the call.
  Expected: no resume while the call is running (no `mic-never-used`). About 1 to 2 seconds after the call app lets go of the mic, `signal=mic-freed`. Start Wispr Flow again afterwards.
- [ ] **20.** In a call, with Flow quit, say "Hey Wispr" and touch nothing for 45 seconds.
  Expected: `signal=cap after 45.x s`.

**(d) Enter and Esc**

- [ ] **21.** Say "Hey Wispr", dictate a few words, press Esc.
  Expected: `signal=enter-or-escape` within about a second.
- [ ] **22.** Say "Hey Wispr", dictate a few words, press Enter.
  Expected: `signal=enter-or-escape` within about a second.

**(e) Switching mics while Vistle runs (fix7)**

Needs a headset, USB mic or Bluetooth earbuds. In Vistle's settings, leave the microphone on the system default.

- [ ] **22a.** With Vistle listening, connect the headset and make it the default input (Windows usually does this by itself).
  Expected: within about 5 seconds the log shows `Default microphone changed; switching to it.` and `Started capture ... from '<headset name>' (system default)`. Say "Hey Wispr" into the headset: it triggers.
- [ ] **22b.** Unplug or disconnect the headset.
  Expected: within about 10 seconds Vistle is back on the built-in mic (a `switching` or `went quiet; reopening` line, then `Started capture`). Say "Hey Wispr": it triggers. The tray never shows Listening while the log shows the mic closed.

### 2.5 Install, sign-in and single instance

- [ ] **23.** With Vistle running, open the Vistle shortcut from the Start menu again.
  Expected: no second tray icon. The existing Vistle window comes to the front. The log shows `[Vistle] Another launch asked for the window.`
- [ ] **24.** Sign out of Windows and sign back in (or restart the PC).
  Expected: the Vistle tray icon appears by itself, with no window opening. The newest `---- Vistle` log line shows `argv ['--background']`. Saying "Hey Wispr" works without opening anything.
- [ ] **25.** Run `VistleSetup-0.2.0.exe` again while Vistle is running (an upgrade over itself).
  Expected: no "file in use" error. The installer closes Vistle by itself. The "Start Vistle when I sign in to Windows" box is ticked again even if you unticked it last time. After finishing, Vistle opens and your trigger is still there.
- [ ] **26.** Run the installer again and untick "Start Vistle when I sign in to Windows". Sign out and back in.
  Expected: Vistle does not start by itself. Run the installer once more with the box ticked to put it back.
- [ ] **27.** Uninstall: Windows Settings, Apps, find **Vistle**, Uninstall.
  Expected: Vistle closes, it disappears from the Start menu and from the tray. Signing out and in does not start it. The folder `%LOCALAPPDATA%\Vistle` (triggers and log) is still there.
- [ ] **28.** Install again.
  Expected: your "Open Wispr Flow" trigger is back without re-recording, and it works.
- [ ] **29.** Portable build: Exit the installed Vistle, unzip `Vistle-0.2.0-windows-portable.zip`, run `Vistle\Vistle.exe`.
  Expected: it starts with the same triggers (it uses the same `%LOCALAPPDATA%\Vistle` folder). Exit it afterwards and start the installed one again.

---

## 3. Mac (Apple Silicon, then Intel)

Run this section once on each Mac you have. Both builds need macOS 14 Sonoma or later.

Mac model and chip: ______  macOS version: ______  Wispr Flow version: ______

### 3.1 Install and Gatekeeper

- [ ] **1.** Open the dmg for your chip (arm64 for Apple M-series, intel for Intel) and drag **Vistle** to **Applications**.
  Expected: Vistle appears in Applications.
- [ ] **2.** Open Vistle from Applications.
  Expected: macOS blocks it the first time (it is not signed or notarized). Right-click (or Control-click) Vistle in Applications, choose **Open**, then **Open** again. On macOS 15 Sequoia and later that may not be offered: try to open it once, then go to **System Settings, Privacy & Security**, scroll down and click **Open Anyway** next to Vistle.
- [ ] **3.** Once it opens, check the log for `build fix10`.
  Expected: present.

### 3.2 Permissions

- [ ] **4.** When macOS asks for Accessibility, do not grant it yet. Look at Vistle's window.
  Expected: a card titled "Two permissions on your Mac" is shown. The log has `Accessibility permission not granted yet. Key presses will be dropped.`
- [ ] **5.** When macOS asks to use the Microphone, allow it.
  Expected: allowed. If you missed it, turn Vistle on in System Settings, Privacy & Security, Microphone.
- [ ] **6.** Set up Wispr Flow: in **Flow, Settings, Shortcuts**, set Hands-free to **Control + Option + Space**.
  Expected: Flow starts hands-free dictation when you press Control + Option + Space yourself.
- [ ] **7.** Create the trigger: **New trigger**, **Wispr Flow** tile, **Continue**, three takes of "Hey Wispr", **Save trigger**, then **Skip** on the test step (section 5 covers it).
  Expected: Keys it presses showed `ctrl+alt+space`. The tile appears and the pill says "Listening · 1 phrase".
- [ ] **8.** With Accessibility still off, say "Hey Wispr".
  Expected: Flow does NOT start (macOS drops the key press). Vistle pauses, and about 10 seconds later the log shows `signal=mic-never-used` and it listens again. This shows that a missing permission does not leave Vistle stuck.
- [ ] **9.** Turn on **System Settings, Privacy & Security, Accessibility, Vistle**. Say "Hey Wispr" again.
  Expected: Flow starts. The "Two permissions" card can now be hidden with its close button and stays hidden. If Flow still does not start, Exit Vistle, open it again, retry, and note in your report that a restart was needed.

### 3.3 Menu bar icon

- [ ] **10.** Find the Vistle icon in the menu bar at the top right.
  Expected: a black or white Vistle mark that fits the menu bar in light and dark mode.
- [ ] **11.** Click it.
  Expected: a menu with **Listening**, **Add Trigger...**, **Dashboard...**, **About Vistle**, **Exit**. **Dashboard...** opens the window. Closing the window keeps the menu bar icon.

### 3.4 Resume scenarios

On Mac, Vistle can only tell "some app is using the mic", not which one. That is why it has to really let go of the mic while paused, and why the call case relies on keys or the mic going fully free.

**Mic indicator check**

- [ ] **12.** Quit Wispr Flow. Note the orange dot (mic in use) at the top right of the screen while Vistle is listening. Say "Hey Wispr" and watch the dot during the next 10 seconds.
  Expected: within about a second of the trigger, the orange dot goes away (Vistle has let go of the mic). After about 10 seconds the log shows `signal=mic-never-used`, Vistle listens again and the orange dot comes back. If Control Center lists apps using the microphone, Vistle should not be in that list while paused. Start Wispr Flow again afterwards.

**(a) Normal dictation**

- [ ] **13.** Close call apps. Say "Hey Wispr", dictate a sentence, end dictation by clicking Flow's floating bar with the mouse.
  Expected: `Mic picked up by (another app)` shortly after the trigger, then about 1 to 2 seconds after Flow stops, `signal=mic-released`. The log should show `Resumed listening` and no line saying `Failed to reopen the mic on resume`.
  If you see `Mic was already in use by (another app)` with no call running, write that down: it means some app keeps the mic open all the time (or macOS reported Vistle's own mic late), and the resume will come from keys or `mic-freed` instead.
- [ ] **14.** Repeat, ending with Control + Option + Space.
  Expected: `signal=mic-released` about a second after Flow stops (keys are ignored while Flow holds the mic).
- [ ] **15.** Repeat, ending by pressing Fn once.
  Expected: `signal=mic-released` about a second after Flow stops. (Check that Flow also stopped. If Flow keeps dictating, note it: Vistle would then be listening while you dictate.)

**(b) Trigger but no dictation**

- [ ] **16.** Already covered by step 12 (`mic-never-used` about 10 seconds after the trigger).

**(c) A call is already using the mic**

Use FaceTime, Zoom, Teams or a Google Meet tab, mic unmuted.

- [ ] **17.** Join the call. Say "Hey Wispr" and dictate continuously for 15 to 20 seconds.
  Expected: `Mic was already in use by (another app); waiting for ...`. NO resume at the 10 second mark. Vistle stays paused while you talk.
- [ ] **18.** Still in the call, finish that dictation by pressing Fn (or Control + Option + Space, or Esc).
  Expected: `signal=fn-key`, `signal=modifier-combo` or `signal=enter-or-escape` right away. Ending with the mouse only will not resume Vistle while the call is running; that is expected on Mac.
- [ ] **19.** Still in the call: quit Wispr Flow, say "Hey Wispr", stay silent 15 seconds, then leave the call.
  Expected: no resume during the call. About 1 to 2 seconds after the call app lets go of the mic, `signal=mic-freed`. Start Wispr Flow again afterwards.

**(d) Enter and Esc**

- [ ] **20.** Say "Hey Wispr", dictate a few words, press Esc.
  Expected: `signal=enter-or-escape` within about a second.
- [ ] **21.** Say "Hey Wispr", dictate a few words, press Return.
  Expected: `signal=enter-or-escape` within about a second.

**(e) Switching mics while Vistle runs (fix7)**

Needs AirPods or another headset. Leave Vistle's microphone setting on the system default.

- [ ] **21a.** With Vistle listening, connect the AirPods (macOS makes them the default input).
  Expected: within about 5 seconds, `Default microphone changed; switching to it.` and `Started capture ... from '<AirPods name>' (system default)`. Say "Hey Wispr" into the AirPods: it triggers.
- [ ] **21b.** Disconnect the AirPods.
  Expected: within about 10 seconds Vistle is back on the built-in mic and triggers again.

### 3.5 Single instance

- [ ] **22.** With Vistle running, open it again from Applications.
  Expected: still only one Vistle icon in the menu bar. macOS may simply bring Vistle forward, or a "Vistle Already Running" message appears.
- [ ] **23.** Optional: in Terminal run `open -n /Applications/Vistle.app`.
  Expected: a "Vistle Already Running" message, and still only one menu bar icon.
- [ ] **24.** **Exit** from the menu bar, open Vistle again.
  Expected: it starts normally with your trigger still there. (The Mac build has no start-at-login option; add it as a Login Item yourself if you want it.)

---

## 4. Regression quick pass (each OS)

- [ ] **1.** Do five triggers in a row (say "Hey Wispr", dictate, stop), with a few seconds between them.
  Expected: every time there is a `TRIGGERED` line, then a `signal=` line, then `Resumed listening`. The fifth trigger works as well as the first.
- [ ] **2.** Say a few other sentences that are not the phrase (normal talking near the mic for a minute).
  Expected: no `TRIGGERED` lines. Any false trigger is a finding: note what you said.
- [ ] **3.** Make a second trigger from another tile (Windows: **Snipping Tool**; Mac: **Screenshot**) and say its phrase.
  Expected: the screenshot tool opens. Vistle starts listening again within about a second (log: `Dictation session finished for '<label>'`), without waiting for the mic.
- [ ] **4.** On a trigger tile, use the switch to turn it off and say its phrase. Then turn it back on and say it again.
  Expected: off means nothing happens. On means it fires again.
- [ ] **5.** On a tile, open the menu (the three dots), **Change keys**, press a different shortcut, **Save**. Then **Exit** Vistle and open it again.
  Expected: the tile still shows the new keys after the restart. Change it back the same way.
- [ ] **6.** Make a throwaway trigger and use **Delete trigger** on it. Exit and reopen Vistle.
  Expected: it is gone and stays gone. The other triggers are unchanged.
- [ ] **7.** Leave Vistle listening and idle for 30 minutes (screen can stay on). Then say "Hey Wispr".
  Expected: Vistle is still running and the trigger fires. The log has a `[Vistle Health]` line about once a minute; the newest one shows `listening=True paused=False` and `mic_running=True`, and `last_frame_age` is under about 1 second. No `Fatal Error` or crash message.
- [ ] **8.** Click the pill at the top of the window to stop listening, then click it again to start.
  Expected: "Not listening · click to start", then "Listening" again, and the phrase still works.
- [ ] **9.** Measure recognition with your voice. This needs Python and a source checkout (see "Run from source" in the README). **Exit** Vistle first, so saying the phrase does not open Flow. Then run `python tools/measure_my_voice.py` and follow the prompts (about 6 minutes: 3 takes, the phrase 20 times, 3 minutes of talking or a podcast, 1 minute of quiet typing).
  Expected: it ends with one line that starts `VISTLE MEASURE`. Send that line back, with your mic (built-in, headset, AirPods) and the room (quiet, office, noisy). The recordings are not saved unless you add `--save DIR`.

---

## 5. Test my trigger (onboarding and Settings), each OS

A 30-second dry run: say the phrase three times, then stay quiet or talk normally for 5 seconds. Vistle presses **no keys** during the test, so Flow must not open. Do this on Windows, the Intel Mac and the Apple Silicon (M4) Mac.

- [ ] **1.** Make a new trigger (**New trigger**, any tile, three takes, **Save trigger**).
  Expected: the sheet goes straight to **Test my trigger** (step 3 of 3) with the phrase in large text, three empty circles, a level bar that moves when you speak, and a **Skip** button. The pill at the top says "Testing a trigger · no keys are pressed". Log: `Trigger test running: matching is off`.
- [ ] **2.** Say the phrase three times, pausing between each.
  Expected: a circle fills green for each one ("1 of 3 heard", …). Flow does **not** open and the log has no `TRIGGERED` line. After the third, it says "Now stay quiet or talk normally for 5 seconds…".
- [ ] **3.** Talk normally for 5 seconds (a sentence that is not the phrase).
  Expected: a result card. Normally "Your trigger works" with `3/3 heard, 0 false triggers`. Note any other result and its text. Log: `[Vistle Test] Finished: pass (3/3 heard, 0 false triggers)`.
- [ ] **4.** Click **Done**. Then say the phrase once.
  Expected: the sheet closes, the pill says "Listening", and the phrase fires Flow as usual (log `Trigger test finished`, then `TRIGGERED`).
- [ ] **5.** From Settings: on the tile, open the menu (three dots), **Test trigger**. Say nothing for the whole test, in a normal quiet room.
  Expected: after about 25 seconds, "Heard 0 of 3" with advice to say the phrase like your recordings (not "Vistle can't hear your microphone", which is only for a dead or muted mic, step 7). **Try again** restarts the test. **Re-record** opens the three takes for this trigger; **Cancel** there closes the sheet and leaves the trigger as it was.
- [ ] **5a.** Before re-recording, switch the trigger off on its tile and note its sensitivity in the sidebar. Then **Test trigger**, **Re-record**, record three takes and save.
  Expected: still one tile for this trigger, still switched off, with the same sensitivity and the same keys. The test runs again on the new takes.
- [ ] **5b.** Start **Test trigger**, and halfway through click **Add Trigger...** in the tray (Mac: menu bar) menu.
  Expected: the test stops at once and the **New trigger** sheet opens on step 1 with no result card or test buttons on it. The pill goes back to "Listening" and the phrase fires Flow as usual.
- [ ] **6.** Start **Test trigger** again and close the sheet with **X** halfway through. Then say the phrase.
  Expected: the sheet closes at once, the pill goes back to "Listening", and the phrase fires Flow. Repeat with **Stop test**, with **Esc**, and by closing the Vistle window: each time listening comes back.
- [ ] **7.** Mute the mic in hardware (or turn its input volume to 0) and run **Test trigger**, saying the phrase normally.
  Expected: "Vistle can't hear your microphone" or "Your microphone is very quiet", with advice. No crash; listening comes back after **Done**.
- [ ] **8.** Unplug a USB or Bluetooth mic during a test (skip if you only have a built-in mic).
  Expected: within about 3 seconds, "The microphone stopped" with advice. After **Done**, listening resumes on the default mic.
- [ ] **9.** Turn listening off (click the pill: "Not listening"), then run **Test trigger** and finish it.
  Expected: the test works (the mic opens for it). Afterwards the pill still says "Not listening" and the OS mic indicator turns off (Windows: taskbar mic icon; Mac: the orange dot).
- [ ] **10.** If a result offers **Adjust sensitivity (x.xx) & retest**, click it.
  Expected: a toast "Sensitivity set to x.xx", the test runs again. Exit and reopen Vistle and run the test once more: the sidebar shows the new sensitivity. Log: `Sensitivity for '<label>' set to x.xx`.
- [ ] **11.** Mac only: while Wispr Flow is dictating (Vistle paused), open **Test trigger**.
  Expected: "Paused for your app" message; nothing else changes. After Flow finishes, the test works.

## 6. What to send back if something fails

For each failure, send:

1. The step number (for example "Windows 2.4 step 16" or "Mac arm64 3.4 step 17").
2. What you did and what you expected, in one line each.
3. The build tag line from the log (the `---- Vistle 0.2.0 build fix10 starting ...` line).
4. Your OS version, Mac chip if it's a Mac, Wispr Flow version, and which call app you used if it was a call test.
5. The log lines from about 10 lines before the `TRIGGERED` line to about 10 lines after the `[Vistle Resume] Resuming listening` line (or to the end of the log if it never resumed). Make sure every `[Vistle Resume]` line from that attempt is included. For a **Test my trigger** problem, send every `[Vistle Test]` line instead.
6. Also include any line containing `Could not read mic usage`, `Mic usage reader failed`, `Failed to reopen the mic on resume`, `Fatal Error` or `SendInput delivered`, and the newest `[Vistle Health]` line.

The log contains only timings, key names, app names and match scores. It contains no audio.
