/**
 * Controlled taxonomy and strict validation for Vistle privacy-first analytics.
 * Shared across Pages Functions ingestion, client attribution, and the Vistle Insights dashboard.
 */

export const ALLOWED_REFS = new Set([
  'linkedin',
  'x',
  'threads',
  'whatsapp',
  'whatsapp-status',
  'aiweekends',
  'reddit',
  'reddit-wisprflow',
  'reddit-chatgpt',
  'reddit-claudecode',
  'reddit-openai',
  'reddit-windows11',
  'reddit-macapps',
  'reddit-sideproject',
  'reddit-productivityapps',
  'reddit-opensource',
  'producthunt',
  'hackernews',
  'github',
  'email',
  'chatgpt',
  'perplexity',
  'google',
  'bing',
  'facebook',
  'instagram',
  'other',
  'direct',
]);

export const CHANNEL_GROUPS = {
  reddit: {
    label: 'Reddit',
    children: [
      'reddit-wisprflow',
      'reddit-chatgpt',
      'reddit-claudecode',
      'reddit-openai',
      'reddit-windows11',
      'reddit-macapps',
      'reddit-sideproject',
      'reddit-productivityapps',
      'reddit-opensource',
      'reddit',
    ],
  },
  whatsapp: {
    label: 'WhatsApp',
    children: ['whatsapp-status', 'aiweekends', 'whatsapp'],
  },
};

export const CHANNEL_LABELS = {
  linkedin: 'LinkedIn',
  x: 'X (Twitter)',
  threads: 'Threads',
  whatsapp: 'WhatsApp (Other)',
  'whatsapp-status': 'WhatsApp Status',
  aiweekends: 'WhatsApp · AI & Weekends',
  reddit: 'Other Reddit',
  'reddit-wisprflow': 'r/WisprFlow',
  'reddit-chatgpt': 'r/ChatGPT',
  'reddit-claudecode': 'r/ClaudeCode',
  'reddit-openai': 'r/OpenAI',
  'reddit-windows11': 'r/Windows11',
  'reddit-macapps': 'r/macapps',
  'reddit-sideproject': 'r/SideProject',
  'reddit-productivityapps': 'r/ProductivityApps',
  'reddit-opensource': 'r/opensource',
  producthunt: 'Product Hunt',
  hackernews: 'Hacker News',
  github: 'GitHub',
  email: 'Email',
  chatgpt: 'ChatGPT',
  perplexity: 'Perplexity',
  google: 'Google Search',
  bing: 'Bing Search',
  facebook: 'Facebook',
  instagram: 'Instagram',
  other: 'Other External',
  direct: 'Direct / Unknown',
};

export const REFERRER_DOMAIN_MAP = [
  ['linkedin.com', 'linkedin'],
  ['lnkd.in', 'linkedin'],
  ['old.reddit.com', 'reddit'],
  ['reddit.com', 'reddit'],
  ['redd.it', 'reddit'],
  ['x.com', 'x'],
  ['twitter.com', 'x'],
  ['t.co', 'x'],
  ['threads.net', 'threads'],
  ['threads.com', 'threads'],
  ['facebook.com', 'facebook'],
  ['instagram.com', 'instagram'],
  ['github.com', 'github'],
  ['news.ycombinator.com', 'hackernews'],
  ['producthunt.com', 'producthunt'],
  ['chatgpt.com', 'chatgpt'],
  ['perplexity.ai', 'perplexity'],
  ['google.com', 'google'],
  ['bing.com', 'bing'],
];

export const ALLOWED_CAMPAIGNS = new Set([
  'hey-wispr',
  'hey-chatgpt',
  'voice-shortcuts',
  'hands-free-coding',
  'privacy',
  'beta-launch',
  'other',
  'none',
]);

export const CAMPAIGN_LABELS = {
  'hey-wispr': 'Hey Wispr',
  'hey-chatgpt': 'Hey ChatGPT',
  'voice-shortcuts': 'Voice shortcuts',
  'hands-free-coding': 'Hands-free coding',
  privacy: 'Privacy-first automation',
  'beta-launch': 'General beta launch',
  other: 'Other campaign',
  none: 'Unattributed',
};

export const PRIMARY_EVENTS = new Set([
  'page_view',
  'download_request',
  'desktop_link_copy',
  'native_share',
]);

export const SECONDARY_EVENTS = new Set([
  'demo_interaction',
  'demo_replay',
  'demo_phrase_selection',
  'feedback_click',
  'github_click',
  'linkedin_click',
  'donation_click',
  'checksum_expand',
  'installation_guide_open',
  'installation_pdf_download',
  'installation_platform_select',
  'installation_troubleshooting_open',
  'installation_support_click',
  'privacy_page_view',
  'terms_page_view',
]);

export const ALLOWED_EVENTS = new Set([...PRIMARY_EVENTS, ...SECONDARY_EVENTS]);

export const ALLOWED_PLATFORMS = new Set([
  'mac-arm64',
  'mac-intel',
  'windows-installer',
  'windows-portable',
  'none',
]);

export const ALLOWED_DEVICES = new Set(['desktop', 'mobile', 'tablet', 'unknown']);
export const ALLOWED_ROUTES = new Set(['home', 'privacy', 'terms']);
export const ALLOWED_DEMO_EXAMPLES = new Set(['wispr', 'capture', 'none']);

const SLUG_RE = /^[a-z0-9][a-z0-9_-]{0,47}$/;
const VERSION_RE = /^[a-zA-Z0-9._-]{1,24}$/;

export function normalizeSlug(val, fallback = 'none') {
  if (typeof val !== 'string') return fallback;
  const clean = val.trim().toLowerCase();
  return SLUG_RE.test(clean) ? clean : fallback;
}

export function resolveChannelFromReferrer(referrerOriginOrHost) {
  if (typeof referrerOriginOrHost !== 'string' || !referrerOriginOrHost) return null;
  let host = referrerOriginOrHost.trim().toLowerCase();
  try {
    if (host.includes('://')) host = new URL(host).hostname.toLowerCase();
  } catch {
    return null;
  }
  if (!host || host === 'vistle.pages.dev') return null;
  for (const [domain, channel] of REFERRER_DOMAIN_MAP) {
    if (host === domain || host.endsWith('.' + domain)) {
      return channel;
    }
  }
  return 'other';
}

export function normalizeChannel({ ref, utmSource, referrerHost }) {
  const refSlug = normalizeSlug(ref, '');
  if (refSlug) {
    return ALLOWED_REFS.has(refSlug) ? refSlug : 'other';
  }
  const utmSlug = normalizeSlug(utmSource, '');
  if (utmSlug) {
    return ALLOWED_REFS.has(utmSlug) ? utmSlug : 'other';
  }
  const fromRef = resolveChannelFromReferrer(referrerHost);
  if (fromRef) return fromRef;
  return 'direct';
}

export function normalizeCampaign(val) {
  const slug = normalizeSlug(val, 'none');
  if (slug === 'none') return 'none';
  return ALLOWED_CAMPAIGNS.has(slug) ? slug : 'other';
}

export function normalizeContentLabel(val) {
  const slug = normalizeSlug(val, 'none');
  return slug;
}

export function normalizeVersion(val) {
  if (typeof val !== 'string') return 'none';
  const clean = val.trim();
  return VERSION_RE.test(clean) ? clean : 'none';
}

export function classifyReleaseAssetPlatform(assetName) {
  if (typeof assetName !== 'string') return null;
  const n = assetName.toLowerCase();
  if (n.endsWith('.txt') || n.endsWith('.sig') || n.endsWith('.asc') || n.endsWith('.sha256') || n.endsWith('.tar.gz')) {
    return null;
  }
  if (n.endsWith('.dmg')) {
    if (n.includes('apple-silicon') || n.includes('arm64')) return 'mac-arm64';
    if (n.includes('intel') || n.includes('x64') || n.includes('x86_64')) return 'mac-intel';
  }
  if (n === 'vistle-windows-x64.exe') return 'windows-installer';
  if (n.endsWith('.exe') && (n.includes('setup') || n.includes('installer'))) {
    return 'windows-installer';
  }
  if (n.endsWith('.zip') && n.includes('portable')) {
    return 'windows-portable';
  }
  return null;
}
