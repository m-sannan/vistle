Vistle turns a phrase you teach it into a keyboard shortcut. Matching happens on your computer. Try it with dictation, a launcher or another shortcut that's safe to run accidentally.

### Windows 10 and 11

Exit Vistle from the tray before installing over a previous version. Run `VistleSetup-0.2.0-phrase-check-2.exe`. The installer is unsigned. Check its SHA-256 against the attached checksum before running it. If About already shows `phrase-check-2`, you have this build.

### What's changed

Vistle now checks individual parts of your phrase and lets you teach it sounds to ignore. The installer and app share the new whistle icon.

### What to test

1. Open **Test** on your saved shortcut. No keys are pressed during the test. Say "Hey Wispr" (or your own phrase) normally, quickly and quietly. Note which attempts register. If needed, keep going until you see three matches.
2. In the last five seconds, say "Hey Sister" once, pause, then say "Hey Vista" once. Note the total false triggers shown. Zero is a useful result too.
3. If either triggered, choose **Ignore soundalike** only if the sounds came from those phrases. Repeat the same test with the same mic, distance and sensitivity. If Vistle says the sounds are too close, note that and try one phrase per test.
4. Check your saved shortcuts after restarting Windows if you use automatic startup.

Please [report results](https://github.com/m-sannan/vistle/issues/new?template=windows-beta.md) with your build from About, Windows version, mic type, background noise and results before and after training. Leave out recordings, template files, logs and private details.
