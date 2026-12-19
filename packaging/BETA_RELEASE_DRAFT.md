# Vistle Beta (0.2.1 Beta 1) — Draft Release Notes

> **Draft only — not published.** Do not tag or publish until Windows installer signing/CI build, native macOS builds, and remaining manual hardware checks are reviewed.

Vistle turns a short phrase you teach it into a keyboard shortcut. Matching runs locally on your computer and raw microphone audio is discarded after processing. Wispr Flow is separate software and must be installed and configured separately.

## What's new in 0.2.1 Beta 1

- **Clearer status & About view:** Distinct listening, paused, testing (no keys pressed), mic unavailable, and permission denied states in the desktop window, plus an in-app **About → Build details** view.
- **Mac Wispr Flow guidance:** Explains how to map Flow's Hands-free shortcut to `Control + Option + Space` because `Fn + Space` cannot be sent reliably.
- **Soundalike feedback & test coverage:** Adds the Windows beta issue template, paired soundalike retest steps, and the `CAL-BATCH` regression check. Sensitivity is unchanged.
- **Friendly artifact naming:** Targets `Vistle-Setup-0.2.1.exe`, `Vistle-0.2.1-Mac-Apple-Silicon.dmg`, and `Vistle-0.2.1-Mac-Intel.dmg` while preserving existing AppId, bundle ID, and data folders.

## Signing status

- **Windows (`Vistle-Setup-0.2.1.exe`):** Pending CI Inno Setup build & Authenticode signing (unsigned unless `WIN_CERT_PFX` is configured).
- **Mac Apple Silicon (`Vistle-0.2.1-Mac-Apple-Silicon.dmg`):** Pending native `arm64` macOS runner build & Developer ID notarization.
- **Mac Intel (`Vistle-0.2.1-Mac-Intel.dmg`):** Pending native `x86_64` macOS runner build & Developer ID notarization.

Current Windows testers can continue using the published preview [`phrase-check-2-preview`](https://github.com/m-sannan/vistle/releases/tag/phrase-check-2-preview) (`VistleSetup-0.2.0-phrase-check-2.exe`, unsigned, SHA-256 `b059c406e4814fca747ec07273064b515b697cef364db0102ca286132e9d973a`).

## Remaining checks before public launch

1. Run GitHub Actions `Build installers` on `beta/public-launch` (artifact-only, no `v*` tag) with Python 3.12, Inno Setup, Playwright, eSpeak NG, and native macOS runners.
2. Verify `--selftest`, clean install, upgrade persistence, restart, uninstall, microphone switching, and dictation pause/resume on Windows and physical Macs.
3. Complete hands-on paired real-voice retest for `"Hey Wispr"` vs `"Hey Sister"` / `"Hey Vista"` (before and after **Ignore soundalike**).
4. Generate `SHA256SUMS.txt` after signing/stapling, verify every asset URL as a signed-out visitor, and update `site/releases.json`.
