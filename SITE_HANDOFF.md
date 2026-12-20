# Vistle Beta — Site & Release Handoff

> **Updated:** 2026-12-20  
> **Active PR branch:** `design/vistle-final-concept` (Concept 04 promoted into production `site/`, ready for review via Draft PR into `main`)  
> **Published release:** [`v0.2.1`](https://github.com/m-sannan/vistle/releases/tag/v0.2.1) (from `74cfd72`, CI Run `50533434754` — all 5 jobs passed)  
> **Hosting guide:** [HOSTING.md](HOSTING.md) (Cloudflare Pages, `site/` output directory, `exit 0` build command)

## Production `site/` directory (self-contained)

All runtime dependencies live directly inside `site/` — zero references to `../shared/`, `../../site/`, `site-concepts/`, or localhost URLs:

- `site/index.html` — approved Concept 04 website + personal Founder note (`Mohammed Sannan`, LinkedIn) + `SoftwareApplication` JSON-LD + Open Graph / Twitter metadata
- `site/styles.css` — warm ivory dot-grid design system, `#FF5500` orange accent (`#B83D00` accessible text/focus), `[hidden] { display: none !important; }`, full responsive rules
- `site/app.js` — interactive Hardware Console (`Capture this` miniature desktop with shutter flash + clipboard toast, `Mute me`, `Find something`, `Hey Wispr`), `Win`/`Mac` toggle, manifest-driven downloads routing hero CTA through `#download`, mobile copy/share controls, configurable `LINKEDIN_URL` and hidden `SUPPORT_URL`
- `site/releases.json` — verified `v0.2.1` release metadata (GitHub Releases URLs, byte sizes, SHA-256 hashes, unsigned beta status)
- `site/privacy.html` & `site/terms.html` — legal pages covering local matching, external GitHub/LinkedIn links, and zero tracking
- `site/404.html` — styled custom 404 matching Vistle's visual identity
- `site/_headers` — security headers (`Permissions-Policy: microphone=()`, CSP, frame/MIME protection) and cache rules (`releases.json` revalidates after 60 s)
- `site/robots.txt` & `site/sitemap.xml` — crawler config (update `<loc>` once public domain is confirmed)
- `site/assets/` — `vistle-mark.svg`, `favicon-32.png`, `favicon.ico`, `vistle-app-icon-1024.png`, `og-final-1200x630.png`, `launch-final-1080x1080.png`
- `site/fonts/` — local `Inter-var-latin.woff2` + `LICENSE-Inter.txt`

All earlier experimental concepts (`site-concepts/01-premium`, `02-playful`, `03-minimal`, `04-final`) remain preserved for reference.

## Configurable URLs

- **`LINKEDIN_URL`:** `https://www.linkedin.com/in/mohammedsannan/` (live in Founder section, footer LinkedIn link, and clickable author name)
- **`SUPPORT_URL`:** `""` (empty — Razorpay support button and helper text are completely hidden until configured)
- **Public domain (canonical + absolute OG URLs + sitemap):** Not yet assigned; see [HOSTING.md](HOSTING.md).

## Published `v0.2.1` assets (verified HTTP 200 signed-out + matching `SHA256SUMS.txt`)

| File | Size | SHA-256 | Signing |
| --- | --- | --- | --- |
| `Vistle-Setup-0.2.1.exe` | 41,642,170 B | `2780a668d91e32e11da95e7eba6e76af0e4d862aafaa660e49a30290c1e801ad` | Unsigned (`NotSigned`) |
| `Vistle-0.2.1-Mac-Apple-Silicon.dmg` | 41,563,176 B | `c13455930abc4e1afae5bc82f3c85701506bbb7184329a6e6d4c5cb93dd55eb9` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-Mac-Intel.dmg` | 46,988,325 B | `308c448fd8fc897a893f93af6dbb7a3c521752ec29748e4aaf67341962ae1646` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-windows-portable.zip` | 62,675,965 B | `93fef1c1ecf00ed4d5fa31aee0dc2a3b2aa89488796e2a21a6a9a9f89c68e49c` | Unsigned |
| `SHA256SUMS.txt` | 383 B | `25184c764eaa4ab9db423aa64cb15eb00cdecc4cb042dcdc450a0e103ace0326` | Verified |

## Remaining before public launch

1. Review and merge the draft PR from `design/vistle-final-concept` into `main`.
2. Connect `m-sannan/vistle` to Cloudflare Pages using [HOSTING.md](HOSTING.md).
3. Add the confirmed public HTTPS domain to canonical / `og:image` / `twitter:image` / `sitemap.xml`, then verify previews on WhatsApp, LinkedIn, Reddit, X, and Discord.
4. Optional: configure code-signing secrets, add `SUPPORT_URL` (Razorpay Payment Page), and record a 10–15 s launch demo video.
5. Complete physical hands-on Windows/Mac hardware checks and paired real-voice `"Hey Wispr"` vs `"Hey Sister"` / `"Hey Vista"` test.
