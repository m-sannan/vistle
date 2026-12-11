# Code signing

Today's builds are unsigned: Windows shows SmartScreen and macOS shows Gatekeeper warnings. The CI workflow (`.github/workflows/build.yml`) already has signing steps. They stay off until the secrets below exist, so forks and the current repo build exactly as before.

None of these steps has run yet. They were written without a certificate, so expect to fix small things on the first signed run.

## Mac: Developer ID and notarization

Needs a paid Apple Developer account.

1. In the Apple Developer site, create a **Developer ID Application** certificate. Export it from Keychain Access as a `.p12` file with a password.
2. Create an app-specific password for your Apple ID at appleid.apple.com.
3. Add these repository secrets (Settings, then Secrets and variables, then Actions):

| Secret | Value |
|---|---|
| `MACOS_CERT_P12` | the `.p12` file, base64 encoded: `base64 -i cert.p12 \| pbcopy` |
| `MACOS_CERT_PASSWORD` | the `.p12` password |
| `APPLE_ID` | your Apple ID email |
| `APPLE_TEAM_ID` | your 10-character team ID |
| `APPLE_APP_PASSWORD` | the app-specific password |

The Mac steps run only when both `MACOS_CERT_P12` and `APPLE_APP_PASSWORD` are set. Then CI:

- imports the certificate into a temporary keychain;
- runs `packaging/macos/build_mac.sh` with `VISTLE_CODESIGN_IDENTITY` set, which signs every binary in `Vistle.app` with the hardened runtime and a timestamp, using `packaging/macos/entitlements.plist` (microphone access, plus two entitlements Python apps usually need);
- signs the dmg, sends it to Apple with `xcrun notarytool`, staples the ticket and checks it with `spctl`;
- names the file `Vistle-<version>-mac-<arch>-beta.dmg` (no `-unsigned`).

Without the secrets, `build_mac.sh` keeps the ad-hoc signature, as before.

## Windows: Authenticode

1. Buy an OV or EV code signing certificate from a certificate authority.
2. Add these repository secrets:

| Secret | Value |
|---|---|
| `WIN_CERT_PFX` | the `.pfx` file, base64 encoded: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx"))` |
| `WIN_CERT_PASSWORD` | the `.pfx` password |

When `WIN_CERT_PFX` is set, CI imports the certificate into the runner's user store, signs `Vistle.exe` with signtool (SHA-256, timestamped) before the portable zip is made, and has Inno Setup sign `VistleSetup-<version>.exe` and its uninstaller. Each signature is checked with `signtool verify`.

Note: most certificate authorities no longer hand out code signing keys as `.pfx` files. The key now usually lives on a hardware token or in a cloud signing service. If yours does, the import and signtool steps need to change to that service's tool. The rest of the workflow stays the same.

The timestamp server is DigiCert's public one (`http://timestamp.digicert.com`). Change it in `build.yml` if your certificate authority asks you to use theirs.

## What changes for users

- **Mac:** the app opens with a normal double-click. No right-click Open, and no "Open Anyway" in Privacy & Security. The Microphone and Accessibility prompts still appear, because macOS asks for those for every app.
- **Windows:** the installer shows your name as the verified publisher. SmartScreen may still warn for a while on a new certificate until the certificate builds a reputation.
- After the first signed release, update the install steps in `README.md` and `packaging/RELEASE_NOTES.md`: remove the "unsigned" warnings and the `-unsigned` Mac file names.
- Download checks do not change: `SHA256SUMS.txt` and the build provenance attestation work the same with or without signing.
