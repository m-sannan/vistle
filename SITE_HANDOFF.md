# Vistle Beta — Site & Release Handoff

> **Updated:** 2026-12-20  
> **Active design branch:** `design/vistle-final-concept` (Concept 04 at `site-concepts/04-final/`, preserving `01-premium`, `02-playful`, `03-minimal`, and production `site/`)  
> **Published release:** [`v0.2.1`](https://github.com/m-sannan/vistle/releases/tag/v0.2.1) (from `74cfd72`, CI Run `50533434754` — all 5 jobs passed)  
> **Local previews:**
> - Concept selector (all 4 versions): `http://127.0.0.1:4180/site-concepts/`
> - **Concept 04 Final Direction:** `http://127.0.0.1:4180/site-concepts/04-final/index.html`
> - Existing production site (untouched): `http://127.0.0.1:4173/`

## Concept 04 (`site-concepts/04-final/`) — Final Design Direction

Blends **60% Concept B** (warm ivory dot-grid identity, signal orange `#FF5500`, tactile hardware feel), **30% Concept A** (integrated waveform + sculpted 3D keyboard + live outcome console), and **10% Concept C** (restrained editorial philosophy & concise structure).

- **Hero:** `Some shortcuts are easier said than done.` with interactive orange `said` pulse, OS-aware Download CTA (`Copy desktop link` on mobile), and the original **Vistle Hardware Console** (Win/Mac shortcut switch, integrated whistle trigger button, sculpted 3D keys, miniature outcome screen, 4-pad selector — `2×2` on mobile, defaulting to `“Capture this”`).
- **Sections:** Philosophy (`It does one thing.`), How it works (3 steps + genuine app screenshot `assets/vistle-app-test.png`), Privacy (`Your voice stays with you.`), Downloads (`v0.2.1` manifest-driven, honest unsigned notice before download, checksums in expandable drawer), personal Beta feedback (`— Mohammed Sannan`, local copy with no audio requested), and 7-item FAQ.
- **Social assets:** `assets/og-final-1200x630.png` (`1200×630`) and `assets/launch-final-1080x1080.png` (`1080×1080`).
- **Not yet merged or deployed:** Ready for owner review on `design/vistle-final-concept`.

## Yes — everything for the site is stored in this repo

All 15 files of the standalone product page live under `site/` and are committed and pushed to `origin/main`:

- `site/index.html` — page structure (header, parallax hero, pinned 4-stage SVG signal path, dark privacy manifesto, interactive playground + screenshot toggle, focused Downloads, FAQ, local Copy feedback form, footer)
- `site/styles.css` — Scrolltide-inspired house style (warm stone `#F2EEE6`, tinted ink `#12110F`, orange `#E67435` live accent, green `#227453` match state, `28px` cards, pill CTAs, `overflow-x: clip`, `svh` stage heights, `scroll-margin-top: 72px`)
- `site/scroll-engine.js` — single `requestAnimationFrame` scroll loop (`clamp`, `lerp`, `range`, `smoothstep`, `easeOutCubic`, `pinProgress`, `drive`, `watchReveals`) with zero external dependencies
- `site/app.js` — hero parallax, self-drawing SVG pipeline + moving rider dot + MFCC counter + apron lift, interactive phrase/keycap playground, screenshot switcher, manifest-driven downloads, mobile copy-link, local Copy feedback formatter
- `site/releases.json` — single source of truth for `v0.2.1` published URLs, byte sizes, SHA-256 hashes, signing status, and the preserved `phrase-check-2-preview` link for existing Windows testers
- `site/fonts/` — local `Inter-var-latin.woff2` + `LICENSE-Inter.txt`
- `site/assets/` — `vistle-mark.svg`, `vistle-app-icon-1024.png`, `favicon-32.png`, `favicon.ico`, `sound-pass.png`, `sound-test.png`, `og-card.png` (1200×630), `launch-square.png` (1080×1080)

**Not in the repo (local-only / ignored):** `dist/`, `build/`, `__pycache__/`, and scratch files (cloned `scrolltide/ai-studio-skill`, extracted `VistleLaunchKit.zip`, downloaded `Vistle-Setup-0.2.1.exe` verification copy). None of those are needed to edit or deploy `site/`.

## Published `v0.2.1` assets (verified HTTP 200 signed-out + matching `SHA256SUMS.txt`)

| File | Size | SHA-256 | Signing |
| --- | --- | --- | --- |
| `Vistle-Setup-0.2.1.exe` | 41,642,170 B | `2780a668d91e32e11da95e7eba6e76af0e4d862aafaa660e49a30290c1e801ad` | Unsigned (`NotSigned`) |
| `Vistle-0.2.1-Mac-Apple-Silicon.dmg` | 41,563,176 B | `c13455930abc4e1afae5bc82f3c85701506bbb7184329a6e6d4c5cb93dd55eb9` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-Mac-Intel.dmg` | 46,988,325 B | `308c448fd8fc897a893f93af6dbb7a3c521752ec29748e4aaf67341962ae1646` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-windows-portable.zip` | 62,675,965 B | `93fef1c1ecf00ed4d5fa31aee0dc2a3b2aa89488796e2a21a6a9a9f89c68e49c` | Unsigned |
| `SHA256SUMS.txt` | 383 B | `25184c764eaa4ab9db423aa64cb15eb00cdecc4cb042dcdc450a0e103ace0326` | Verified |

## Site audit (current state)

**Working well**
- Zero external runtime requests, zero microphone access, zero telemetry, zero console errors, zero horizontal overflow.
- Scrolltide-style single rAF loop drives both the `#hero` parallax rise and the `#pipeline` 4-leg self-drawing SVG path + `#pathRider` dot + `0 → 39` MFCC counter + green keycaps + dark `#filmApron` transition.
- Downloads focus on **Windows** and **Mac · Apple Silicon** as the two primary cards, with **Intel Mac** tucked cleanly below as a secondary text link.
- `prefers-reduced-motion`, `js`-class reveal fallback (2.2 s), semantic headings, skip link, and `scroll-margin-top: 72px` are in place.

**Known items to polish when we resume**
1. **Tighten `#pipeline` + `#hero` pacing on short/narrow screens:** verify 375 px phone and 1440 px desktop viewports side by side after user visual comments (current browser audit was ~634 px wide).
2. **Real screenshots:** `sound-pass.png` / `sound-test.png` are older reference stills from `VistleLaunchKit`; swap for fresh `0.2.1 Beta 1` captures (including the hub/tray/dark mode if desired) and add a real 15-second demo clip if recorded.
3. **Typography polish:** italic accent word uses system Georgia fallback; optionally bundle a local serif webfont (e.g., Instrument Serif subset) if keeping the editorial serif contrast.
4. **Hosting not yet connected:** GitHub Pages returned `404` (not enabled) and no Vercel project is linked here. Add `.github/workflows/pages.yml` or connect Vercel/Cloudflare Pages pointing at `site/`.
5. **Physical hardware tests still pending:** interactive Windows install/upgrade preserving triggers, mic switching, dictation pause/resume, physical Apple Silicon/Intel Mac Gatekeeper + permissions checks, and paired real-voice `"Hey Wispr"` vs `"Hey Sister"` / `"Hey Vista"` test.
6. **Code signing (optional for wider public launch):** no signing secrets are currently configured on GitHub (`gh secret list` is empty).
