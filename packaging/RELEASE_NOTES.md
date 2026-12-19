**Vistle Beta (0.2.1 Beta 1)** — Say a short phrase you teach it, and Vistle presses the keyboard shortcut you picked.

Voice matching runs locally on your computer. Raw microphone audio is discarded after processing. Wispr Flow is separate software and must be installed and configured separately.

## What's new in 0.2.1 Beta 1

- **Clearer states & About view:** Distinct listening, paused, testing (no keys pressed), mic unavailable, and permission denied indicators in the app, plus **About → Build details** for support.
- **Mac Wispr Flow guidance:** Explains how to map Flow's Hands-free shortcut to `Control + Option + Space` when `Fn + Space` cannot be sent reliably.
- **Soundalike feedback & test coverage:** Adds the Windows beta issue template, paired soundalike retest guidance, and the `CAL-BATCH` regression check. Matching sensitivity is unchanged.
- **Friendly installer names:** Uses `Vistle-Setup-0.2.1.exe`, `Vistle-0.2.1-Mac-Apple-Silicon.dmg`, and `Vistle-0.2.1-Mac-Intel.dmg` while preserving existing AppId, bundle ID, and data folders.
- **Packaging fix:** Guards optional SciPy `array_api_compat` hidden imports in `Vistle.spec` so builds succeed cleanly across SciPy versions.

## Downloads

| Platform | File | Status |
| --- | --- | --- |
| Windows 10/11 (x64) | `Vistle-Setup-0.2.1.exe` | Unsigned beta |
| Windows portable (x64) | `Vistle-0.2.1-windows-portable.zip` | Unsigned beta |
| Mac · Apple Silicon (M1–M4) | `Vistle-0.2.1-Mac-Apple-Silicon.dmg` | Unsigned / not notarized beta |
| Mac · Intel (`x86_64`) | `Vistle-0.2.1-Mac-Intel.dmg` | Unsigned / not notarized beta |

**Verify your download:** Compare your file's SHA-256 hash against `SHA256SUMS.txt` attached below:
- Windows: `certutil -hashfile <file> SHA256`
- Mac: `shasum -a 256 <file>`
- Or with GitHub CLI: `gh attestation verify <file> --repo m-sannan/vistle`

Both Mac builds require **macOS 14 Sonoma or later**. Not sure which Mac you have? Open the Apple menu → **About This Mac** and check **Chip** (Apple Silicon) or **Processor** (Intel).

## Known limits

- **Unsigned builds:** Windows and macOS will show standard unknown-publisher / Gatekeeper prompts until code-signing certificates are configured.
- **Mac hardware check pending:** Both Mac `.dmg` files build and pass automated checks on GitHub's native macOS runners, but need hands-on testing on physical Macs.
- **Soundalikes:** Testers have reported phrases like “Hey Sister” and “Hey Vista” occasionally waking “Hey Wispr”. Use **Test** and **Ignore soundalike** to save a local pattern after confirmation.
- **Data location:** Your shortcuts and templates live in `%LOCALAPPDATA%\Vistle` (Windows) or `~/Library/Application Support/Vistle` (Mac). Uninstalling keeps them.

Privacy & permissions: [PRIVACY.md](https://github.com/m-sannan/vistle/blob/main/PRIVACY.md) · Open source under the MIT License.
