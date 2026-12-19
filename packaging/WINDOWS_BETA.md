Vistle turns a phrase you teach it into a keyboard shortcut. Matching happens on your computer. Try it with dictation, a launcher or another shortcut that's safe to run accidentally.

### Windows 10 and 11

Exit Vistle from the tray before installing over a previous version. Run `VistleSetup-0.2.0-phrase-check-2.exe`. The installer is unsigned. Check its SHA-256 against the attached checksum before running it. If About already shows `phrase-check-2`, you have this build.

### What's changed

Vistle now checks individual parts of your phrase and lets you teach it sounds to ignore. The installer and app share the new whistle icon.

### What to test

1. Try your saved phrase normally, quickly and quietly. Count how often each works.
2. Try similar phrases. “Hey Sister” and “Hey Vista” can still activate “Hey Wispr”.
3. Open **Test** on the saved shortcut. Say the correct phrase three times. In the final five seconds, say the confusing phrases with a pause between them. If they trigger, select **Ignore soundalike**. Repeat both checks and compare.
4. Check your saved shortcuts after restarting Windows if you use automatic startup.

Please [report results](https://github.com/m-sannan/vistle/issues) with the build, microphone type and counts before and after training. Leave out recordings, template files and private details.
