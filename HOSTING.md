# Hosting Vistle on Cloudflare Pages

The production website under `site/` is completely self-contained static HTML, CSS, vanilla JS, self-hosted fonts, and images — zero npm, zero build step, zero server-side rendering, zero external requests, zero tracking.

## Live production deployment

- **Public URL:** https://vistle.pages.dev/
- **Project name:** `vistle`
- **Plan:** Cloudflare Pages (Free)
- **Repository:** `m-sannan/vistle` (GitHub integration, automatic deploys from `main`)
- **Framework preset:** `None`
- **Root directory:** `/` *(repository root)*
- **Build command:** `exit 0`
- **Build output directory:** `site`
- **Website PRs merged:** [#5](https://github.com/m-sannan/vistle/pull/5) (`5912e89`), [#6](https://github.com/m-sannan/vistle/pull/6) (`a678f3d`), [#7](https://github.com/m-sannan/vistle/pull/7) (`1805480`), [#8](https://github.com/m-sannan/vistle/pull/8) (`b58bb3b`)

## What Cloudflare Pages serves

- **`site/index.html`** — main page with canonical URL, absolute Open Graph / Twitter metadata, and `SoftwareApplication` JSON-LD
- **`site/404.html`** — custom styled 404 page (HTTP 404, no SPA catch-all redirects)
- **`site/_headers`** — security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy: microphone=()`, tightened CSP with `script-src 'self'` and `font-src 'self'`) and caching (`releases.json` 60 s; fonts 1 year immutable)
- **`site/fonts/`** — self-hosted variable WOFF2s (`Inter`, `EB Garamond` upright/italic, `Figtree`, `JetBrains Mono`) + `LICENSES.txt`
- **`site/privacy.html` & `site/terms.html`** — legal pages (updated Dec 21, 2026)
- **`site/robots.txt` & `site/sitemap.xml`** — crawler config using `https://vistle.pages.dev/`
- **Installers** remain hosted on GitHub Releases (`v0.2.1`) and are **not** uploaded to Cloudflare Pages.

## Optional future updates

- **Custom domain:** if you later attach a custom domain in Cloudflare Pages, update the canonical URL, `og:url`, `og:image`, `twitter:image`, JSON-LD `url`, `PUBLIC_URL` in `site/app.js`, `site/sitemap.xml`, and `site/robots.txt`.
- **Voluntary support URL:** currently live at `https://razorpay.me/@sannan` (`SUPPORT_URL` in `site/app.js`). Clear `SUPPORT_URL` to hide the `Buy me a vistle ↗` button cleanly if needed.
