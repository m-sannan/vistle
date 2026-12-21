import { verifyAccessRequest, verifyCsrfForMutation } from './auth.js';
import { runRetentionRollup, syncGitHubDownloads } from './github-sync.js';
import { buildDashboardReport, reportToCsv } from './queries.js';
import { renderDashboardHtml } from './ui.js';

function privateHeaders(contentType) {
  return {
    'Content-Type': contentType,
    'Cache-Control': 'no-store, private, max-age=0',
    'X-Robots-Tag': 'noindex, nofollow',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'no-referrer',
    'Content-Security-Policy':
      "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Fail closed on every route unless Cloudflare Access JWT + owner email pass
    const auth = await verifyAccessRequest(request, env);
    if (!auth.ok) {
      return new Response(JSON.stringify({ error: auth.reason }), {
        status: auth.status,
        headers: privateHeaders('application/json; charset=utf-8'),
      });
    }

    if (!env.DB) {
      return new Response(JSON.stringify({ error: 'Database binding unavailable.' }), {
        status: 503,
        headers: privateHeaders('application/json; charset=utf-8'),
      });
    }

    if (request.method === 'GET' && url.pathname === '/') {
      return new Response(renderDashboardHtml(), {
        status: 200,
        headers: privateHeaders('text/html; charset=utf-8'),
      });
    }

    if (request.method === 'GET' && url.pathname === '/api/report') {
      const report = await buildDashboardReport(env.DB, {
        range: url.searchParams.get('range') || '7d',
        from: url.searchParams.get('from') || '',
        to: url.searchParams.get('to') || '',
        tz: url.searchParams.get('tz') || 'IST',
        release: url.searchParams.get('release') || '',
      });
      return new Response(JSON.stringify(report), {
        status: 200,
        headers: privateHeaders('application/json; charset=utf-8'),
      });
    }

    if (request.method === 'GET' && url.pathname === '/api/export.csv') {
      const report = await buildDashboardReport(env.DB, {
        range: url.searchParams.get('range') || '7d',
        from: url.searchParams.get('from') || '',
        to: url.searchParams.get('to') || '',
        tz: url.searchParams.get('tz') || 'IST',
        release: url.searchParams.get('release') || '',
      });
      const csv = reportToCsv(report);
      return new Response(csv, {
        status: 200,
        headers: {
          ...privateHeaders('text/csv; charset=utf-8'),
          'Content-Disposition': 'attachment; filename="vistle-insights.csv"',
        },
      });
    }

    if (request.method === 'POST' && url.pathname === '/api/sync') {
      if (!verifyCsrfForMutation(request)) {
        return new Response(JSON.stringify({ error: 'CSRF check failed.' }), {
          status: 403,
          headers: privateHeaders('application/json; charset=utf-8'),
        });
      }
      const res = await syncGitHubDownloads(env.DB, env);
      return new Response(JSON.stringify(res), {
        status: res.ok ? 200 : 502,
        headers: privateHeaders('application/json; charset=utf-8'),
      });
    }

    return new Response(JSON.stringify({ error: 'Not found' }), {
      status: 404,
      headers: privateHeaders('application/json; charset=utf-8'),
    });
  },

  async scheduled(event, env, ctx) {
    if (!env.DB) return;
    ctx.waitUntil(
      (async () => {
        await syncGitHubDownloads(env.DB, env);
        await runRetentionRollup(env.DB);
      })()
    );
  },
};
