# Vistle Privacy-First Analytics & Insights — Architecture & Handoff

> **Branch:** `feature/privacy-first-analytics`  
> **Budget:** `$0/month` (Cloudflare Pages Free + Workers Free + D1 Free + Cloudflare Access Free)  
> **Desktop app:** Unchanged — zero network code, zero telemetry.

---

## 1. Architecture Overview

1. **Public Website (`site/` + `site/_routes.json`):**
   - `site/_routes.json` limits Pages Functions to `/api/*` so all static HTML/CSS/JS/fonts/images continue serving directly from Cloudflare Pages edge CDN.
   - `site/analytics.js` parses allowlisted attribution parameters (`ref`, `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`) and `document.referrer` hostname in page memory (zero cookies, zero `localStorage`, zero visitor IDs), respects `Sec-GPC` / `DNT`, and emits non-blocking `POST /api/event` beacons via `navigator.sendBeacon` / `fetch(..., { keepalive: true })`.
   - Download buttons keep direct GitHub Releases URLs in `href` and never delay downloads.
2. **Ingestion (`functions/api/event.js`):**
   - Validates `POST`, `Origin`, `Content-Type`, payload size (`<= 2048` B), bot/prefetch headers, `Sec-GPC` / `DNT`, and controlled taxonomy (`analytics/shared/taxonomy.js`).
   - Writes atomic `INSERT ... ON CONFLICT DO UPDATE` counters to Cloudflare D1 (`vistle-analytics` in production, `vistle-analytics-dev` in development).
   - Fails gracefully (`204`) if D1 is unavailable or quota-limited.
3. **Private Dashboard & GitHub Sync (`workers/vistle-insights/`):**
   - Separate Cloudflare Worker (`vistle-insights`) with `observability.enabled = false` and `preview_urls = false`.
   - Protected by **Cloudflare Access (Zero Trust Free)** + server-side RS256 JWKS JWT verification (`src/auth.js`) failing closed unless `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, and `OWNER_EMAIL` match.
   - Scheduled cron (`0 */6 * * *`) syncs GitHub release asset counts (`src/github-sync.js`) and runs 90-day / 24-month retention rollups.

---

## 2. D1 Schema & Retention

- Migrations: `analytics/migrations/0001_init.sql`, `analytics/migrations/0002_historical_references.sql`.
- Tables: `event_counts`, `event_daily_rollups`, `release_assets`, `github_asset_snapshots`, `campaign_definitions`, `sync_status`, `historical_references`.
- Retention: detailed hourly buckets kept for 90 days, rolled up into `event_daily_rollups` and kept up to 24 months.
- Timezones: all timestamps stored in UTC; dashboard defaults to `Asia/Kolkata` (IST, `UTC+05:30`) with a live `IST` / `UTC` toggle.

---

## 3. Campaign Taxonomy

- **Allowed `ref` values:** `linkedin`, `x`, `threads`, `whatsapp`, `whatsapp-status`, `aiweekends`, `reddit`, `reddit-wisprflow`, `reddit-chatgpt`, `reddit-claudecode`, `reddit-openai`, `reddit-windows11`, `reddit-macapps`, `reddit-sideproject`, `reddit-productivityapps`, `reddit-opensource`, `producthunt`, `hackernews`, `github`, `email`, `chatgpt`, `perplexity`, `google`, `bing`, `facebook`, `instagram`, `other`, `direct`.
- **Allowed `utm_campaign` values:** `hey-wispr`, `hey-chatgpt`, `voice-shortcuts`, `hands-free-coding`, `privacy`, `beta-launch`, `other`, `none`.
- **Adding new channels/campaigns:** add the slug to `ALLOWED_REFS` / `ALLOWED_CAMPAIGNS` in `analytics/shared/taxonomy.js` (and `CHANNEL_LABELS` / `CAMPAIGN_LABELS`), and optionally add a row to `campaign_definitions`.

---

## 4. Deployment & Cloudflare Binding Steps

1. Authenticate Wrangler (`npx wrangler login`) and enable **Cloudflare Access (Zero Trust Free)** in the Cloudflare Dashboard.
2. Create D1 databases:
   - `npx wrangler d1 create vistle-analytics`
   - `npx wrangler d1 create vistle-analytics-dev`
   Update `database_id` values in `workers/vistle-insights/wrangler.jsonc` and bind `DB` → `vistle-analytics` in Cloudflare Pages (`vistle` → Settings → Bindings).
3. Apply migrations:
   - `npx wrangler d1 migrations apply vistle-analytics --remote` (and `--local` / dev DB for testing).
4. Set Worker secrets for `vistle-insights`:
   - `ACCESS_TEAM_DOMAIN` (e.g. `https://<team>.cloudflareaccess.com`)
   - `ACCESS_AUD` (from the Cloudflare Access self-hosted application for `vistle-insights.<subdomain>.workers.dev`)
   - `OWNER_EMAIL` (your confirmed owner email)
5. Deploy `vistle-insights`:
   - `npx wrangler deploy --config workers/vistle-insights/wrangler.jsonc`
6. Run initial GitHub sync via the **Sync GitHub** button in the authenticated dashboard (or wait for the 6-hour cron).

---

## 5. Rollback & Free-Tier Monitoring

- **Rollback:** Revert `feature/privacy-first-analytics` or delete `site/_routes.json` + `functions/api/event.js` and remove `<script src="analytics.js" defer></script>` from `site/*.html`; static hosting and GitHub downloads remain unaffected.
- **Limitations:** GPC/DNT users and ad blockers are not counted; website download requests are button clicks, not confirmed installs; origin checks do not guarantee human-only traffic.
