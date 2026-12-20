# Hosting Vistle on Cloudflare Pages

The production website under `site/` is completely self-contained static HTML, CSS, vanilla JS, local fonts, and images — zero npm, zero build step, zero server-side rendering, zero tracking.

## Live production deployment

- **Public URL:** https://vistle.pages.dev/
- **Project name:** `vistle`
- **Plan:** Cloudflare Pages (Free)
- **Repository:** `m-sannan/vistle` (GitHub integration, automatic deploys from `main`)
- **Framework preset:** `None`
- **Root directory:** `/` *(repository root)*
- **Build command:** `exit 0`
- **Build output directory:** `site`
- **Initial merged PR:** [#5](https://github.com/m-sannan/vistle/pull/5) (`5912e89`)

## What Cloudflare Pages serves

- **`site/index.html`** — main page with canonical URL, absolute Open Graph / Twitter metadata, and `SoftwareApplication` JSON-LD
- **`site/404.html`** — custom styled 404 page (HTTP 404, no SPA catch-all redirects)
- **`site/_headers`** — security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy: microphone=()`, CSP) and caching (`releases.json` revalidates every 60 s; fonts cached 1 year immutable)
- **`site/privacy.html` & `site/terms.html`** — legal pages
- **`site/robots.txt` & `site/sitemap.xml`** — crawler config using `https://vistle.pages.dev/`
- **Installers** remain hosted on GitHub Releases (`v0.2.1`) and are **not** uploaded to Cloudflare Pages.

## Optional future updates

- **Razorpay support:** set `SUPPORT_URL` in `site/app.js` once an approved Razorpay Payment Page URL exists (leaving it empty keeps the entire support CTA and helper text hidden with zero layout gap).
- **Custom domain:** if you later attach a custom domain in Cloudflare Pages, update the canonical URL, `og:url`, `og:image`, `twitter:image`, JSON-LD `url`, `PUBLIC_URL` in `site/app.js`, `site/sitemap.xml`, and `site/robots.txt`.
