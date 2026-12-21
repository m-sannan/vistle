(() => {
  'use strict';

  const ENDPOINT = '/api/event';
  const PUBLIC_ORIGIN = 'https://vistle.pages.dev';
  const SLUG_RE = /^[a-z0-9][a-z0-9_-]{0,47}$/;

  const gpcEnabled = navigator.globalPrivacyControl === true || navigator.doNotTrack === '1' || window.doNotTrack === '1';

  function cleanSlug(val) {
    if (typeof val !== 'string') return '';
    const s = val.trim().toLowerCase();
    return SLUG_RE.test(s) ? s : '';
  }

  function parseAttribution() {
    const params = new URLSearchParams(window.location.search);
    const attr = {};
    ['ref', 'utm_source', 'utm_medium', 'utm_campaign', 'utm_content'].forEach((k) => {
      const v = cleanSlug(params.get(k));
      if (v) attr[k] = v;
    });
    let referrerHost = '';
    try {
      if (document.referrer) {
        const u = new URL(document.referrer);
        if (u.hostname && u.hostname !== window.location.hostname) {
          referrerHost = u.hostname.toLowerCase();
        }
      }
    } catch {
      referrerHost = '';
    }
    return { attr, referrerHost };
  }

  const { attr, referrerHost } = parseAttribution();

  function getRouteCategory() {
    const p = window.location.pathname.toLowerCase();
    if (p.endsWith('/privacy') || p.endsWith('/privacy.html')) return 'privacy';
    if (p.endsWith('/terms') || p.endsWith('/terms.html')) return 'terms';
    return 'home';
  }

  const routeCategory = getRouteCategory();
  let releaseVersion = 'none';
  let pageViewSent = false;
  const recentKeys = new Map();

  function isDuplicate(dedupeKey, windowMs) {
    const now = Date.now();
    const prev = recentKeys.get(dedupeKey);
    if (prev && now - prev < windowMs) return true;
    recentKeys.set(dedupeKey, now);
    return false;
  }

  function sendPayload(bodyObj) {
    if (gpcEnabled) return;
    const json = JSON.stringify(bodyObj);
    try {
      if (navigator.sendBeacon) {
        const blob = new Blob([json], { type: 'application/json' });
        if (navigator.sendBeacon(ENDPOINT, blob)) return;
      }
    } catch {
      // Fallback to keepalive fetch
    }
    try {
      fetch(ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: json,
        keepalive: true,
        credentials: 'omit',
      }).catch(() => {});
    } catch {
      // Fail silently
    }
  }

  function track(event, extra = {}) {
    if (gpcEnabled) return;
    const dedupeMs = event === 'download_request' ? 2000 : 800;
    const key = `${event}:${extra.platform || ''}:${extra.demo_example || ''}`;
    if (isDuplicate(key, dedupeMs)) return;

    const payload = {
      event,
      route: routeCategory,
      release_version: releaseVersion,
      ...attr,
    };
    if (referrerHost) payload.referrer_host = referrerHost;
    if (extra.platform) payload.platform = extra.platform;
    if (extra.demo_example) payload.demo_example = extra.demo_example;

    sendPayload(payload);
  }

  function buildAttributedUrl(baseUrl) {
    const keys = Object.keys(attr);
    if (!keys.length) return baseUrl;
    try {
      const u = new URL(baseUrl, window.location.origin);
      keys.forEach((k) => {
        if (!u.searchParams.has(k)) u.searchParams.set(k, attr[k]);
      });
      return u.toString();
    } catch {
      return baseUrl;
    }
  }

  function getPublicShareUrl() {
    return buildAttributedUrl(PUBLIC_ORIGIN + '/');
  }

  function propagateInternalLinks() {
    if (!Object.keys(attr).length) return;
    document.querySelectorAll('a[href]').forEach((a) => {
      const href = a.getAttribute('href');
      if (!href || href.startsWith('#') || /^https?:\/\//i.test(href) || href.startsWith('mailto:')) return;
      const [pathPart, hashPart] = href.split('#');
      if (pathPart === 'index.html' || pathPart === 'privacy.html' || pathPart === 'terms.html' || pathPart === '/') {
        const next = new URL(pathPart, window.location.origin);
        Object.entries(attr).forEach(([k, v]) => next.searchParams.set(k, v));
        a.setAttribute('href', next.pathname + next.search + (hashPart ? '#' + hashPart : ''));
      }
    });
  }

  function attachGlobalLinkListeners() {
    document.addEventListener('click', (e) => {
      const a = e.target.closest('a[href]');
      if (!a) return;
      const href = a.getAttribute('href') || '';
      if (href.includes('github.com/m-sannan/vistle/issues')) {
        track('feedback_click');
      } else if (href.includes('github.com/m-sannan/vistle')) {
        track('github_click');
      } else if (href.includes('linkedin.com/in/mohammedsannan')) {
        track('linkedin_click');
      } else if (href.includes('razorpay.me')) {
        track('donation_click');
      }
    });
  }

  function init() {
    propagateInternalLinks();
    attachGlobalLinkListeners();
    if (!pageViewSent) {
      pageViewSent = true;
      if (routeCategory === 'privacy') {
        track('privacy_page_view');
      } else if (routeCategory === 'terms') {
        track('terms_page_view');
      } else {
        track('page_view');
      }
    }
  }

  window.VistleAnalytics = {
    track,
    getPublicShareUrl,
    setReleaseVersion: (v) => {
      if (typeof v === 'string' && v.trim()) releaseVersion = v.trim();
    },
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
