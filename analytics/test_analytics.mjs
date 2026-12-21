import test from 'node:test';
import assert from 'node:assert/strict';

import {
  classifyReleaseAssetPlatform,
  normalizeCampaign,
  normalizeChannel,
  normalizeContentLabel,
  resolveChannelFromReferrer,
} from './shared/taxonomy.js';
import { onRequest as eventHandler } from '../functions/api/event.js';
import { verifyAccessRequest, verifyCsrfForMutation } from '../workers/vistle-insights/src/auth.js';
import { computeDateRange, escapeCsvCell, formatBucketInTz } from '../workers/vistle-insights/src/queries.js';

function makeMockDb({ shouldFail = false } = {}) {
  const writes = [];
  return {
    writes,
    prepare(sql) {
      return {
        bind(...args) {
          return {
            async run() {
              if (shouldFail) throw new Error('D1 quota exceeded');
              writes.push({ sql, args });
              return { success: true, meta: { last_row_id: writes.length } };
            },
          };
        },
      };
    },
  };
}

test('Channel attribution priority and safe subdomain matching', () => {
  assert.equal(normalizeChannel({ ref: 'reddit-wisprflow', utmSource: 'linkedin', referrerHost: 'x.com' }), 'reddit-wisprflow');
  assert.equal(normalizeChannel({ ref: '', utmSource: 'linkedin', referrerHost: 'x.com' }), 'linkedin');
  assert.equal(normalizeChannel({ ref: '', utmSource: '', referrerHost: 'old.reddit.com' }), 'reddit');
  assert.equal(normalizeChannel({ ref: '', utmSource: '', referrerHost: 'sub.chatgpt.com' }), 'chatgpt');
  assert.equal(normalizeChannel({ ref: '', utmSource: '', referrerHost: 'evilreddit.com' }), 'other');
  assert.equal(normalizeChannel({ ref: 'unknown_spam_tag', utmSource: '', referrerHost: '' }), 'other');
  assert.equal(normalizeChannel({ ref: '', utmSource: '', referrerHost: '' }), 'direct');
  assert.equal(resolveChannelFromReferrer('https://l.threads.net/post/123'), 'threads');
});

test('Campaign and content normalization', () => {
  assert.equal(normalizeCampaign('hey-wispr'), 'hey-wispr');
  assert.equal(normalizeCampaign('hey-chatgpt'), 'hey-chatgpt');
  assert.equal(normalizeCampaign('random-hack'), 'other');
  assert.equal(normalizeContentLabel('post-launch-01'), 'post-launch-01');
  assert.equal(normalizeContentLabel('bad<script>'), 'none');
});

test('Release asset classification excludes checksums and classifies installers', () => {
  assert.equal(classifyReleaseAssetPlatform('Vistle-Setup-0.2.1.exe'), 'windows-installer');
  assert.equal(classifyReleaseAssetPlatform('Vistle-0.2.1-windows-portable.zip'), 'windows-portable');
  assert.equal(classifyReleaseAssetPlatform('Vistle-0.2.1-Mac-Apple-Silicon.dmg'), 'mac-arm64');
  assert.equal(classifyReleaseAssetPlatform('Vistle-0.2.1-Mac-Intel.dmg'), 'mac-intel');
  assert.equal(classifyReleaseAssetPlatform('SHA256SUMS.txt'), null);
  assert.equal(classifyReleaseAssetPlatform('vistle-0.2.1.tar.gz'), null);
});

test('Public event endpoint validates method, origin, payload, GPC, bots, and D1 outage resilience', async () => {
  const db = makeMockDb();
  const prodEnv = { DB: db, ENVIRONMENT: 'production', ALLOWED_ORIGIN: 'https://vistle.pages.dev' };

  const getRes = await eventHandler({ request: new Request('https://vistle.pages.dev/api/event', { method: 'GET' }), env: prodEnv });
  assert.equal(getRes.status, 405);

  const badOrigin = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://evil.example', 'Content-Type': 'application/json' },
      body: JSON.stringify({ event: 'page_view' }),
    }),
    env: prodEnv,
  });
  assert.equal(badOrigin.status, 403);

  const gpcRes = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://vistle.pages.dev', 'Content-Type': 'application/json', 'Sec-GPC': '1' },
      body: JSON.stringify({ event: 'page_view' }),
    }),
    env: prodEnv,
  });
  assert.equal(gpcRes.status, 204);
  assert.equal(db.writes.length, 0);

  const botRes = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://vistle.pages.dev', 'Content-Type': 'application/json', 'User-Agent': 'LinkedInBot/1.0' },
      body: JSON.stringify({ event: 'page_view' }),
    }),
    env: prodEnv,
  });
  assert.equal(botRes.status, 204);
  assert.equal(db.writes.length, 0);

  const badPlatform = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://vistle.pages.dev', 'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)' },
      body: JSON.stringify({ event: 'download_request', platform: 'invalid' }),
    }),
    env: prodEnv,
  });
  assert.equal(badPlatform.status, 400);

  const validDl = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://vistle.pages.dev', 'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)' },
      body: JSON.stringify({ event: 'download_request', platform: 'windows-installer', ref: 'reddit-wisprflow', utm_campaign: 'hey-wispr', release_version: '0.2.1' }),
    }),
    env: prodEnv,
  });
  assert.equal(validDl.status, 204);
  assert.equal(db.writes.length, 1);
  assert.equal(db.writes[0].args[1], 'download_request');
  assert.equal(db.writes[0].args[2], 'reddit-wisprflow');
  assert.equal(db.writes[0].args[3], 'hey-wispr');
  assert.equal(db.writes[0].args[5], 'windows-installer');

  // D1 failure must still return 204 gracefully
  const failDb = makeMockDb({ shouldFail: true });
  const failRes = await eventHandler({
    request: new Request('https://vistle.pages.dev/api/event', {
      method: 'POST',
      headers: { Origin: 'https://vistle.pages.dev', 'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0' },
      body: JSON.stringify({ event: 'page_view' }),
    }),
    env: { DB: failDb, ENVIRONMENT: 'production', ALLOWED_ORIGIN: 'https://vistle.pages.dev' },
  });
  assert.equal(failRes.status, 204);
});

test('Private dashboard auth fails closed and rejects invalid JWTs', async () => {
  const missingCfg = await verifyAccessRequest(new Request('https://vistle-insights.workers.dev/'), {});
  assert.equal(missingCfg.ok, false);
  assert.equal(missingCfg.status, 503);

  const env = { ACCESS_TEAM_DOMAIN: 'https://example.cloudflareaccess.com', ACCESS_AUD: 'aud-123', OWNER_EMAIL: 'owner@example.com' };
  const noJwt = await verifyAccessRequest(new Request('https://vistle-insights.workers.dev/'), env);
  assert.equal(noJwt.ok, false);
  assert.equal(noJwt.status, 401);

  const b64 = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url');
  const wrongEmailJwt = `${b64({ alg: 'RS256', kid: 'k1' })}.${b64({
    iss: 'https://example.cloudflareaccess.com',
    aud: ['aud-123'],
    exp: Math.floor(Date.now() / 1000) + 300,
    email: 'attacker@example.com',
  })}.sig`;
  const badEmailRes = await verifyAccessRequest(
    new Request('https://vistle-insights.workers.dev/', { headers: { 'Cf-Access-Jwt-Assertion': wrongEmailJwt } }),
    env
  );
  assert.equal(badEmailRes.ok, false);
  assert.equal(badEmailRes.status, 403);

  assert.equal(
    verifyCsrfForMutation(new Request('https://vistle-insights.workers.dev/api/sync', { method: 'POST', headers: { 'Sec-Fetch-Site': 'cross-site' } })),
    false
  );
  assert.equal(
    verifyCsrfForMutation(new Request('https://vistle-insights.workers.dev/api/sync', { method: 'POST', headers: { 'Sec-Fetch-Site': 'same-origin' } })),
    true
  );
});

test('IST (+05:30) formatting and CSV formula-injection protection', () => {
  assert.equal(formatBucketInTz('2026-12-21T18', 'IST', 'hour'), '2026-12-21 23:00');
  assert.equal(formatBucketInTz('2026-12-21T19', 'IST', 'day'), '2026-12-22');
  assert.equal(formatBucketInTz('2026-12-21T19', 'UTC', 'day'), '2026-12-21');

  const bounds = computeDateRange({ range: '7d', tz: 'IST' });
  assert.equal(bounds.granularity, 'day');

  assert.equal(escapeCsvCell('=CMD("calc")'), `"'=CMD(""calc"")"`);
  assert.equal(escapeCsvCell('+1+1'), "'+1+1");
  assert.equal(escapeCsvCell('@SUM(A1)'), "'@SUM(A1)");
  assert.equal(escapeCsvCell('r/WisprFlow'), 'r/WisprFlow');
});
