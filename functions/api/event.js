import {
  ALLOWED_DEMO_EXAMPLES,
  ALLOWED_DEVICES,
  ALLOWED_EVENTS,
  ALLOWED_PLATFORMS,
  ALLOWED_ROUTES,
  normalizeCampaign,
  normalizeChannel,
  normalizeContentLabel,
  normalizeVersion,
} from '../../analytics/shared/taxonomy.js';

const MAX_BODY_BYTES = 2048;
const BOT_UA_RE = /bot|crawler|spider|slurp|bingpreview|facebookexternalhit|whatsapp|linkedinbot|twitterbot|slackbot|discordbot|telegrambot|headlesschrome|playwright|puppeteer|curl|wget|python-requests/i;

function isPrefetch(request) {
  const purpose = (request.headers.get('Purpose') || request.headers.get('Sec-Purpose') || request.headers.get('X-Moz') || '').toLowerCase();
  return purpose.includes('prefetch') || purpose.includes('preview');
}

function isAllowedOrigin(request, env) {
  const origin = request.headers.get('Origin');
  if (!origin) return false;
  const prodOrigin = env.ALLOWED_ORIGIN || 'https://vistle.pages.dev';
  if (origin === prodOrigin) return true;
  if (env.ENVIRONMENT === 'development') {
    return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin) || /^https:\/\/[a-z0-9-]+\.vistle\.pages\.dev$/.test(origin);
  }
  return false;
}

function getDeviceCategory(ua) {
  if (!ua) return 'unknown';
  if (/ipad|tablet|playbook|silk|(android(?!.*mobile))/i.test(ua)) return 'tablet';
  if (/mobi|iphone|ipod|android.*mobile|windows phone/i.test(ua)) return 'mobile';
  if (/windows|macintosh|linux|cros/i.test(ua)) return 'desktop';
  return 'unknown';
}

function utcHourBucket(date = new Date()) {
  return date.toISOString().slice(0, 13); // YYYY-MM-DDTHH
}

function noStoreResponse(status) {
  return new Response(null, {
    status,
    headers: {
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
    },
  });
}

export async function onRequest(context) {
  const { request, env } = context;

  if (request.method !== 'POST') {
    return noStoreResponse(405);
  }

  if (!isAllowedOrigin(request, env)) {
    return noStoreResponse(403);
  }

  // Respect Global Privacy Control and Do Not Track
  if (request.headers.get('Sec-GPC') === '1' || request.headers.get('DNT') === '1') {
    return noStoreResponse(204);
  }

  // Filter prefetches and obvious automated crawlers without storing UA
  if (isPrefetch(request)) {
    return noStoreResponse(204);
  }
  const ua = request.headers.get('User-Agent') || '';
  if (BOT_UA_RE.test(ua)) {
    return noStoreResponse(204);
  }

  const contentType = (request.headers.get('Content-Type') || '').toLowerCase();
  if (!contentType.startsWith('application/json') && !contentType.startsWith('text/plain')) {
    return noStoreResponse(415);
  }

  const contentLength = Number(request.headers.get('Content-Length') || 0);
  if (contentLength > MAX_BODY_BYTES) {
    return noStoreResponse(413);
  }

  let rawText = '';
  try {
    rawText = await request.text();
  } catch {
    return noStoreResponse(400);
  }
  if (!rawText || rawText.length > MAX_BODY_BYTES) {
    return noStoreResponse(413);
  }

  let payload;
  try {
    payload = JSON.parse(rawText);
  } catch {
    return noStoreResponse(400);
  }

  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return noStoreResponse(400);
  }

  const eventType = typeof payload.event === 'string' ? payload.event.trim() : '';
  if (!ALLOWED_EVENTS.has(eventType)) {
    return noStoreResponse(400);
  }

  const routeCategory = ALLOWED_ROUTES.has(payload.route) ? payload.route : 'home';
  const channel = normalizeChannel({
    ref: payload.ref,
    utmSource: payload.utm_source,
    referrerHost: payload.referrer_host,
  });
  const campaign = normalizeCampaign(payload.utm_campaign);
  const contentLabel = normalizeContentLabel(payload.utm_content);

  let platform = 'none';
  if (eventType === 'download_request') {
    if (!ALLOWED_PLATFORMS.has(payload.platform) || payload.platform === 'none') {
      return noStoreResponse(400);
    }
    platform = payload.platform;
  }

  let demoExample = 'none';
  if (eventType === 'demo_phrase_selection' || eventType === 'demo_interaction' || eventType === 'demo_replay') {
    demoExample = ALLOWED_DEMO_EXAMPLES.has(payload.demo_example) ? payload.demo_example : 'none';
  }

  const releaseVersion = normalizeVersion(payload.release_version);
  const deviceCategory = ALLOWED_DEVICES.has(payload.device_category)
    ? payload.device_category
    : getDeviceCategory(ua);

  if (!env.DB) {
    // Fail gracefully if D1 is unbound or unavailable
    return noStoreResponse(204);
  }

  const now = new Date();
  const bucketHour = utcHourBucket(now);
  const updatedAt = now.toISOString();

  try {
    await env.DB.prepare(
      `INSERT INTO event_counts (
        bucket_hour, event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example,
        count, updated_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
      ON CONFLICT (
        bucket_hour, event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example
      ) DO UPDATE SET
        count = count + 1,
        updated_at = excluded.updated_at`
    )
      .bind(
        bucketHour,
        eventType,
        channel,
        campaign,
        contentLabel,
        platform,
        releaseVersion,
        deviceCategory,
        routeCategory,
        demoExample,
        updatedAt
      )
      .run();
  } catch {
    // Never break client UX on D1 errors or free-tier quota limits
    return noStoreResponse(204);
  }

  return noStoreResponse(204);
}
