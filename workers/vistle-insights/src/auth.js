/**
 * Server-side Cloudflare Access JWT verification (RS256 via WebCrypto + JWKS).
 * Fails closed whenever configuration or token verification is missing/invalid.
 */

const JWKS_CACHE = {
  issuer: '',
  keys: new Map(),
  expiresAt: 0,
};

function base64UrlToUint8Array(str) {
  const padded = str.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (str.length % 4)) % 4);
  const bin = atob(padded);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

function decodeJwtPart(part) {
  const bytes = base64UrlToUint8Array(part);
  return JSON.parse(new TextDecoder().decode(bytes));
}

async function getAccessPublicKey(teamDomain, kid) {
  const issuer = teamDomain.replace(/\/+$/, '');
  const now = Date.now();
  if (JWKS_CACHE.issuer === issuer && now < JWKS_CACHE.expiresAt && JWKS_CACHE.keys.has(kid)) {
    return JWKS_CACHE.keys.get(kid);
  }

  const certsUrl = `${issuer}/cdn-cgi/access/certs`;
  const res = await fetch(certsUrl, { headers: { Accept: 'application/json' } });
  if (!res.ok) {
    throw new Error(`Failed to fetch Access JWKS: ${res.status}`);
  }
  const jwks = await res.json();
  const nextKeys = new Map();
  for (const jwk of jwks.keys || []) {
    if (jwk.kty === 'RSA' && jwk.kid) {
      const key = await crypto.subtle.importKey(
        'jwk',
        jwk,
        { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
        false,
        ['verify']
      );
      nextKeys.set(jwk.kid, key);
    }
  }
  JWKS_CACHE.issuer = issuer;
  JWKS_CACHE.keys = nextKeys;
  JWKS_CACHE.expiresAt = now + 10 * 60 * 1000;
  return nextKeys.get(kid) || null;
}

function extractJwt(request) {
  const headerJwt = request.headers.get('Cf-Access-Jwt-Assertion');
  if (headerJwt) return headerJwt.trim();

  const cookie = request.headers.get('Cookie') || '';
  const match = cookie.match(/(?:^|;\s*)CF_Authorization=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

export async function verifyAccessRequest(request, env) {
  // Local test-only bypass (strictly requires development env + explicit opt-in)
  if (env.ENVIRONMENT === 'development' && env.DEV_BYPASS_AUTH === 'true') {
    return { ok: true, email: env.OWNER_EMAIL || 'dev@localhost' };
  }

  const teamDomain = (env.ACCESS_TEAM_DOMAIN || '').replace(/\/+$/, '');
  const expectedAud = env.ACCESS_AUD || '';
  const ownerEmail = (env.OWNER_EMAIL || '').trim().toLowerCase();

  if (!teamDomain || !expectedAud || !ownerEmail) {
    return { ok: false, status: 503, reason: 'Access configuration missing (fail closed).' };
  }

  const token = extractJwt(request);
  if (!token) {
    return { ok: false, status: 401, reason: 'Missing Cloudflare Access token.' };
  }

  const parts = token.split('.');
  if (parts.length !== 3) {
    return { ok: false, status: 401, reason: 'Malformed JWT.' };
  }

  let header;
  let payload;
  try {
    header = decodeJwtPart(parts[0]);
    payload = decodeJwtPart(parts[1]);
  } catch {
    return { ok: false, status: 401, reason: 'Invalid JWT encoding.' };
  }

  if (header.alg !== 'RS256' || !header.kid) {
    return { ok: false, status: 401, reason: 'Unsupported JWT algorithm.' };
  }

  const nowSec = Math.floor(Date.now() / 1000);
  if (typeof payload.exp !== 'number' || payload.exp <= nowSec) {
    return { ok: false, status: 401, reason: 'Expired token.' };
  }
  if (typeof payload.nbf === 'number' && payload.nbf > nowSec + 30) {
    return { ok: false, status: 401, reason: 'Token not yet valid.' };
  }
  if (payload.iss !== teamDomain) {
    return { ok: false, status: 403, reason: 'Invalid issuer.' };
  }

  const audList = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!audList.includes(expectedAud)) {
    return { ok: false, status: 403, reason: 'Invalid audience.' };
  }

  const tokenEmail = (payload.email || '').trim().toLowerCase();
  if (!tokenEmail || tokenEmail !== ownerEmail) {
    return { ok: false, status: 403, reason: 'Unauthorized email.' };
  }

  try {
    const key = await getAccessPublicKey(teamDomain, header.kid);
    if (!key) {
      return { ok: false, status: 401, reason: 'Unknown signing key.' };
    }
    const signingInput = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
    const sig = base64UrlToUint8Array(parts[2]);
    const valid = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, sig, signingInput);
    if (!valid) {
      return { ok: false, status: 401, reason: 'Invalid JWT signature.' };
    }
  } catch {
    return { ok: false, status: 401, reason: 'JWT signature verification failed.' };
  }

  return { ok: true, email: tokenEmail };
}

export function verifyCsrfForMutation(request) {
  const secFetchSite = (request.headers.get('Sec-Fetch-Site') || '').toLowerCase();
  if (secFetchSite && secFetchSite !== 'same-origin') {
    return false;
  }
  const origin = request.headers.get('Origin');
  const url = new URL(request.url);
  if (origin && origin !== url.origin) {
    return false;
  }
  return true;
}
