# Hosting Vistle on Cloudflare Pages

The production website under `site/` is completely self-contained static HTML, CSS, vanilla JS, local fonts, and images — zero npm, zero build step, zero server-side rendering, zero tracking.

## Cloudflare Pages configuration

1. In the Cloudflare dashboard, open **Workers & Pages → Create → Pages → Connect to Git**.
2. Select repository **`m-sannan/vistle`**.
3. Use these exact settings:

| Setting | Value |
| --- | --- |
| Project name | `vistle` *(if taken, try `vistle-app` or `vistle-desktop`)* |
| Production branch | `main` |
| Framework preset | `None` |
| Root directory | `/` *(repository root)* |
| Build command | `exit 0` |
| Build output directory | `site` |

## What Cloudflare Pages picks up automatically

- **`site/index.html`** — main page
- **`site/404.html`** — custom styled 404 page (no SPA catch-all redirects)
- **`site/_headers`** — security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy: microphone=()`, CSP) and caching (`releases.json` revalidates every 60 s; fonts cached 1 year immutable)
- **`site/privacy.html` & `site/terms.html`** — legal pages
- **`site/robots.txt` & `site/sitemap.xml`** — crawler config
- **Installers** remain hosted on GitHub Releases (`v0.2.1`) and are **not** uploaded to Cloudflare Pages.

## One-time updates once your public URL is live

Because no domain or `*.pages.dev` URL has been confirmed yet, **no guessed domain** is committed in production metadata. Once Cloudflare assigns your live HTTPS URL (for example `https://vistle.pages.dev` or a custom domain):

1. In **`site/index.html`**, add `<link rel="canonical" href="https://<your-domain>/" />` and change `og:image` / `twitter:image` to `https://<your-domain>/assets/og-final-1200x630.png` (WhatsApp, LinkedIn, X, Reddit, and Discord prefer absolute HTTPS image URLs).
2. In **`site/sitemap.xml`**, replace the relative `<loc>` paths with absolute `https://<your-domain>/...` URLs.
3. Optional: add **`SUPPORT_URL`** in **`site/app.js`** once an approved Razorpay Payment Page URL exists (keeping it empty hides the entire support button and helper text with zero layout gap).
