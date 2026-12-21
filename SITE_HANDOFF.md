# Vistle Beta — Master Handoff (Site, Release & Launch)

> **Updated:** 2026-12-21  
> **Live website:** https://vistle.pages.dev/ (Cloudflare Pages, **Free** plan, project `vistle`, auto-deploys from `main`)  
> **Repository:** https://github.com/m-sannan/vistle (`main` after PR #8, commit `b58bb3b`)  
> **Published release:** [`v0.2.1`](https://github.com/m-sannan/vistle/releases/tag/v0.2.1) (signed-out HTTP 200 verified)  
> **Hosting config:** [HOSTING.md](HOSTING.md)  
> **Desktop privacy spec:** [PRIVACY.md](PRIVACY.md)  
> **Analytics handoff:** [ANALYTICS_HANDOFF.md](ANALYTICS_HANDOFF.md)

Read this file at the start of any new chat to pick up with full context.

---

## 1. Current State (Done & Live)

- **Production site (`site/`):** Self-contained static HTML/CSS/vanilla JS — zero npm, zero build step, zero external requests, zero tracking, zero cookies.
- **Merged website PRs:**
  - [#5](https://github.com/m-sannan/vistle/pull/5) (`5912e89`) — Initial production `site/` + Cloudflare Pages prep
  - [#6](https://github.com/m-sannan/vistle/pull/6) (`a678f3d`) — Live production metadata (`canonical`, `og:url`, absolute `og:image` / `twitter:image`, JSON-LD, `sitemap.xml`, `robots.txt`)
  - [#7](https://github.com/m-sannan/vistle/pull/7) (`1805480`) — Promoted `06-editorial` design into `site/`, self-hosted 5 variable WOFF2 fonts, tightened CSP (`script-src 'self'`), added `Buy me a vistle ↗`, updated legal pages, pruned 4 unused legacy images
  - [#8](https://github.com/m-sannan/vistle/pull/8) (`b58bb3b`) — Moved `Mohammed Sannan` out of footer nav list into bottom attribution line across `index.html`, `privacy.html`, and `terms.html`
- **All old local preview servers stopped** (ports `4173`, `4180`, `4190` are closed; test directly on https://vistle.pages.dev/).
- **Installation guides & onboarding (`feature/installation-guides`):** Added `/install/`, `/install/mac/`, `/install/windows/`, 1-page printable PDFs (`/guides/Vistle-Mac-Setup.pdf`, `/guides/Vistle-Windows-Setup.pdf`), per-platform homepage help links, and a dismissible post-download assistance panel.
- **Desktop app & release binaries** were **not** modified by the website PRs.
- **Earlier design explorations** remain archived under `site-concepts/` (`01-premium` through `06-editorial`) for reference.

---

## 2. Locked-In Design, Positioning & Voice

- **Visual identity:** Warm cream `#ffffeb` + soft stone `#eae8dc` + deep spruce `#034f46` + tilted amber `#ffa946` (`Beta` badge). Bold local `Inter` hero (`800` weight), `EB Garamond` editorial headings, `Figtree` body, `JetBrains Mono` code (`tabular-nums slashed-zero`).
- **Hero headline:** *“Some shortcuts are easier **said** than done.”* (interactive `said` trigger).
- **Interactive demo (2 tabs max):** `“Hey Wispr”` (default) + `“Capture this”` (example), `Win` / `Mac` toggle auto-defaulting to visitor OS, large centered Mac modifier glyphs (`⌃`, `⌥`, `⌘`, `⇧`), GPU-composited `scaleY` waveform.
- **Positioning:** *“Simpler than an AI agent.”* — directly contrasts Vistle’s local CPU matching (no LLM, no cloud, no account, free/MIT) against computer-control agents like ChatGPT’s Skydive.
- **Voice & guardrails:** Plain-spoken, zero AI fluff, zero fake testimonials/reviews/download counts, no `"Ctrl + Alt + Speak."` leftover tagline, no `"donation"` wording.
- **OS detection:**
  - Windows visitors → `Download for Windows` + Windows card on top.
  - Mac visitors → `Download for Mac` + explicit **Apple Silicon (M1–M4)** and **Intel Mac** buttons side by side (never guesses Mac chip).
  - Mobile visitors → `Copy desktop link` + native Share where supported.
- **Footer:** `GitHub`, `Privacy`, `Terms`, `Release notes`, `Report a bug` on top; `Built by Mohammed Sannan · Independent open-source software. Not affiliated with Wispr Flow, Apple, or Microsoft.` below.

---

## 3. Links, Payments & Compliance

| Item | Value / Status |
|---|---|
| Live URL | `https://vistle.pages.dev/` |
| GitHub Repo | `https://github.com/m-sannan/vistle` |
| Bug Reports | `https://github.com/m-sannan/vistle/issues/new` |
| Founder LinkedIn | `https://www.linkedin.com/in/mohammedsannan/` |
| Voluntary Support | `Buy me a vistle ↗` → `https://razorpay.me/@sannan` (plain external link, no SDK/keys/checkout, never gates downloads, NOT a charitable donation) |
| Fonts | Self-hosted in `site/fonts/` (`Inter`, `EB Garamond` upright + italic, `Figtree`, `JetBrains Mono`) — SIL OFL 1.1 (`site/fonts/LICENSES.txt`) |
| CSP (`site/_headers`) | `default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'` |
| Legal pages | `site/privacy.html` & `site/terms.html` — Last updated Dec 21, 2026; India governing law; Cloudflare edge-log note; Windows `vistle.log` app-name note; uninstall/data deletion steps; Razorpay optional support & refund note |
| Social preview image | `https://vistle.pages.dev/assets/og-final-1200x630.png` (1200×630, HTTP 200 verified) |
| Square launch graphic | `site/assets/launch-final-1080x1080.png` |
| Reddit launch card | `site/assets/reddit-launch-card.png` |

---

## 4. Published `v0.2.1` Release Assets (Verified HTTP 200 Signed-Out)

| File | Size | SHA-256 | Signing |
|---|---|---|---|
| `Vistle-Setup-0.2.1.exe` | 41,642,170 B | `2780a668d91e32e11da95e7eba6e76af0e4d862aafaa660e49a30290c1e801ad` | Unsigned beta |
| `Vistle-0.2.1-Mac-Apple-Silicon.dmg` | 41,563,176 B | `c13455930abc4e1afae5bc82f3c85701506bbb7184329a6e6d4c5cb93dd55eb9` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-Mac-Intel.dmg` | 46,988,325 B | `308c448fd8fc897a893f93af6dbb7a3c521752ec29748e4aaf67341962ae1646` | Ad-hoc signed / not notarized |
| `Vistle-0.2.1-windows-portable.zip` | 62,675,965 B | `93fef1c1ecf00ed4d5fa31aee0dc2a3b2aa89488796e2a21a6a9a9f89c68e49c` | Unsigned beta |
| `SHA256SUMS.txt` | 383 B | `25184c764eaa4ab9db423aa64cb15eb00cdecc4cb042dcdc450a0e103ace0326` | Verified |

---

## 5. QA Already Verified

- **Desktop & live HTTP:** HTTP 200 on `/`, CSS, JS, `releases.json`, `privacy.html`, `terms.html`, `robots.txt`, `sitemap.xml`, `og-final-1200x630.png`, all 5 WOFF2 fonts; custom `404.html` returns HTTP 404.
- **Console / CSP / Privacy:** `0` console errors, `0` CSP violations, `0` broken images, `0` requests to `fonts.googleapis.com` / `fonts.gstatic.com`.
- **Mobile (emulated viewports):** **5/5 PASS** across `360×800`, `375×812`, and `390×844` (`0` horizontal overflow, single-line buttons, clean `360px` header & `Win`/`Mac` keycaps).
- **Not yet tested manually:** Real physical iPhone/Android native share sheet, actual rendered link preview cards inside WhatsApp/LinkedIn/Reddit/X/Discord, real-voice Mac/Windows hardware smoke test.

---

## 6. Next Phase — Marketing & Beta Launch Checklist

1. Confirm **`https://razorpay.me/@sannan`** is active and displays your preferred creator name/description.
2. Paste **`https://vistle.pages.dev/`** into WhatsApp, LinkedIn, and Discord to verify the live preview card.
3. Open on a real phone once (Safari/Chrome scrolling + share sheet).
4. Record a **10–15 s screen-capture demo video** showing `"Hey Wispr"` triggering Wispr Flow live (strongest asset for Reddit, X, LinkedIn, and WhatsApp).
5. Run a quick hands-on Windows/Mac beta check (including Wispr Flow Mac shortcut `Control + Option + Space` and soundalike test).
6. Draft and ship launch posts (Reddit, LinkedIn, WhatsApp communities, X) using `launch-final-1080x1080.png`, `reddit-launch-card.png`, and `og-final-1200x630.png`.
7. Later / only if traction warrants: code-signing certificates (Windows Authenticode + Apple Developer notarization), custom domain, or `v0.2.2` bug fixes from tester feedback.

---

## Starter Prompt for Your Next Chat

> Read `SITE_HANDOFF.md` in `m-sannan/vistle`. The site is live at `https://vistle.pages.dev/` and `v0.2.1` is published on GitHub. Let’s focus on launching and marketing Vistle to beta testers — start with our launch plan, post drafts (Reddit / LinkedIn / WhatsApp), and a 10–15 s demo video script.
