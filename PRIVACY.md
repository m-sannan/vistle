# Vistle privacy and permissions

Vistle runs only on your computer. There is no account, no cloud service, no analytics and no update check.

## What Vistle stores, and where

Everything is in one data folder:

| | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\Vistle` |
| Mac | `~/Library/Application Support/Vistle` |
| Run from source on Linux | `~/.vistle` |

You can move it by setting the `VISTLE_DATA_DIR` environment variable.

In that folder:

- **`config.json`**: your settings and triggers. For each trigger: its name, the phrase text you typed, the shortcut or app path, the app it watches, its match threshold and whether it is on. Also your chosen microphone's name and a few general settings.
- **`config.json.bad`**: only if `config.json` was ever damaged. It is a copy kept so your triggers are not lost.
- **`setup.json`** holds the preset, name, phrase text and keys after the first setup step so you can resume. It is removed when you save the first shortcut or go back to the welcome screen. No recordings or microphone permissions are stored in it.
- **`templates/<id>.json`**: one file per trigger. It holds the MFCC numbers from your three recordings and up to 12 soundalike examples if you choose **Ignore soundalike** after a saved trigger test. **Forget soundalikes** clears those examples. Recording the trigger again also replaces them. MFCCs describe how the sound's frequencies change over time. They are not a recording, and Vistle has no way to play them back.
- **`vistle.log`** (and `vistle.log.1`, the previous one): a text log, kept to about 1 MB each. It holds the Vistle version and where it is installed, start and stop lines, trigger names, how long each sound was and how closely it matched, why Vistle started listening again, errors, and on Windows the names of other apps that were using the microphone.
- **`vistle.lock`** (Mac and Linux): an empty file that stops two copies running at once.

The Windows installer can also add one registry value, `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Vistle`, if you tick "Start Vistle when I sign in". Uninstalling removes it.

## What is never stored or sent

- **Raw audio is never saved.** Sound from the mic is turned into numbers in memory and thrown away. Nothing writes audio to disk.
- **Nothing is sent anywhere.** Vistle's own code has no network code at all. An automated check (harness item PRD-40) scans every Vistle source file for network modules (`socket`, `http`, `urllib`, `requests` and others) and fails the build if one appears.
- There is no speech-to-text. Vistle never knows what words you said.

## Permissions and why

### Windows
- **Microphone.** To hear your phrase. If "Let desktop apps access your microphone" is off in Windows privacy settings, Vistle cannot hear anything.
- Nothing else is asked for. To press the shortcut, Vistle uses the normal Windows `SendInput` call, which needs no permission. To know when dictation ends, it reads the microphone usage records Windows keeps in the registry, and in some cases the titles of open windows to spot the dictation app. It does not log window titles.

### Mac
- **Microphone.** To hear your phrase.
- **Accessibility.** To press your shortcut. Without it, macOS silently drops the key presses.
- **Input Monitoring (possibly).** After a dictation trigger, Vistle checks whether a few keys are held down: your shortcut's keys, Enter, Esc and Fn. Pressing one tells Vistle you are done. Some macOS versions may ask for Input Monitoring for this. If you say no, those keys won't work as a signal, but Vistle still starts listening again when the mic is free or after its time limit. Vistle only checks whether those keys are up or down. It does not record what you type.

## How to remove everything

1. Quit Vistle (tray or menu bar icon, then Exit).
2. Uninstall:
   - **Windows:** Settings, then Apps, then Vistle, then Uninstall. The portable zip has no installer: just delete its folder.
   - **Mac:** drag Vistle from Applications to the Trash.
3. Delete the data folder listed above. Uninstalling keeps it on purpose, so a reinstall finds your triggers.
4. Optional, Mac: remove Vistle from System Settings, Privacy & Security, under Microphone, Accessibility and Input Monitoring.
