import {
  CAMPAIGN_LABELS,
  CHANNEL_GROUPS,
  CHANNEL_LABELS,
} from '../../../analytics/shared/taxonomy.js';

const IST_OFFSET_MS = 330 * 60 * 1000;

export function getOffsetMs(tz) {
  return tz === 'UTC' ? 0 : IST_OFFSET_MS;
}

export function formatBucketInTz(utcBucketHour, tz, granularity = 'day') {
  const ms = Date.parse(`${utcBucketHour}:00:00Z`);
  if (Number.isNaN(ms)) return utcBucketHour;
  const shifted = new Date(ms + getOffsetMs(tz)).toISOString();
  return granularity === 'hour' ? shifted.slice(0, 13).replace('T', ' ') + ':00' : shifted.slice(0, 10);
}

export function computeDateRange({ range, from, to, tz = 'IST', startHourUtc, releaseStartIso }) {
  const offset = getOffsetMs(tz);
  const now = new Date();
  const nowLocal = new Date(now.getTime() + offset);
  const todayLocalStr = nowLocal.toISOString().slice(0, 10);

  const localDayStartUtcMs = (ymd) => Date.parse(`${ymd}T00:00:00.000Z`) - offset;
  const toHourBucket = (ms) => new Date(ms).toISOString().slice(0, 13);

  let startMs;
  let endMs = now.getTime();
  let granularity = 'day';

  switch (range) {
    case 'today':
      startMs = localDayStartUtcMs(todayLocalStr);
      granularity = 'hour';
      break;
    case 'yesterday': {
      const todayStart = localDayStartUtcMs(todayLocalStr);
      startMs = todayStart - 24 * 60 * 60 * 1000;
      endMs = todayStart - 1;
      granularity = 'hour';
      break;
    }
    case '24h':
      startMs = now.getTime() - 24 * 60 * 60 * 1000;
      granularity = 'hour';
      break;
    case '7d':
      startMs = localDayStartUtcMs(todayLocalStr) - 6 * 24 * 60 * 60 * 1000;
      break;
    case '30d':
      startMs = localDayStartUtcMs(todayLocalStr) - 29 * 24 * 60 * 60 * 1000;
      break;
    case '90d':
      startMs = localDayStartUtcMs(todayLocalStr) - 89 * 24 * 60 * 60 * 1000;
      break;
    case 'since_release':
      startMs = releaseStartIso ? Date.parse(releaseStartIso) : localDayStartUtcMs(todayLocalStr) - 29 * 24 * 60 * 60 * 1000;
      break;
    case 'custom': {
      const f = /^\d{4}-\d{2}-\d{2}$/.test(from || '') ? from : todayLocalStr;
      const t = /^\d{4}-\d{2}-\d{2}$/.test(to || '') ? to : todayLocalStr;
      startMs = localDayStartUtcMs(f);
      endMs = localDayStartUtcMs(t) + 24 * 60 * 60 * 1000 - 1;
      if (endMs - startMs <= 48 * 60 * 60 * 1000) granularity = 'hour';
      break;
    }
    case 'since_start':
    default:
      startMs = startHourUtc ? Date.parse(`${startHourUtc}:00:00Z`) : localDayStartUtcMs(todayLocalStr) - 29 * 24 * 60 * 60 * 1000;
      break;
  }

  const durationMs = Math.max(60 * 60 * 1000, endMs - startMs);
  const prevEndMs = startMs - 1;
  const prevStartMs = prevEndMs - durationMs;

  return {
    startHour: toHourBucket(startMs),
    endHour: toHourBucket(endMs),
    prevStartHour: toHourBucket(prevStartMs),
    prevEndHour: toHourBucket(prevEndMs),
    startIso: new Date(startMs).toISOString(),
    endIso: new Date(endMs).toISOString(),
    prevStartIso: new Date(prevStartMs).toISOString(),
    prevEndIso: new Date(prevEndMs).toISOString(),
    granularity,
  };
}

function pctChange(curr, prev) {
  if (prev === null || prev === undefined || prev === 0) return null;
  return Number((((curr - prev) / prev) * 100).toFixed(1));
}

function summarizeRows(rows) {
  const kpi = {
    page_views: 0,
    download_requests: 0,
    desktop_link_copies: 0,
    native_shares: 0,
    feedback_clicks: 0,
    github_clicks: 0,
    linkedin_clicks: 0,
    donation_clicks: 0,
    demo_interactions: 0,
    demo_replays: 0,
    demo_phrase_selections: 0,
    mobile_views: 0,
    desktop_views: 0,
    tablet_views: 0,
    unknown_device_views: 0,
    privacy_views: 0,
    terms_views: 0,
  };
  for (const r of rows) {
    const c = Number(r.count || 0);
    if (r.event_type === 'page_view') {
      kpi.page_views += c;
      if (r.device_category === 'mobile') kpi.mobile_views += c;
      else if (r.device_category === 'desktop') kpi.desktop_views += c;
      else if (r.device_category === 'tablet') kpi.tablet_views += c;
      else kpi.unknown_device_views += c;
    } else if (r.event_type === 'download_request') kpi.download_requests += c;
    else if (r.event_type === 'desktop_link_copy') kpi.desktop_link_copies += c;
    else if (r.event_type === 'native_share') kpi.native_shares += c;
    else if (r.event_type === 'feedback_click') kpi.feedback_clicks += c;
    else if (r.event_type === 'github_click') kpi.github_clicks += c;
    else if (r.event_type === 'linkedin_click') kpi.linkedin_clicks += c;
    else if (r.event_type === 'donation_click') kpi.donation_clicks += c;
    else if (r.event_type === 'demo_interaction') kpi.demo_interactions += c;
    else if (r.event_type === 'demo_replay') kpi.demo_replays += c;
    else if (r.event_type === 'demo_phrase_selection') kpi.demo_phrase_selections += c;
    else if (r.event_type === 'privacy_page_view') kpi.privacy_views += c;
    else if (r.event_type === 'terms_page_view') kpi.terms_views += c;
  }
  return kpi;
}

export async function buildDashboardReport(db, params) {
  const tz = params.tz === 'UTC' ? 'UTC' : 'IST';
  const range = params.range || '7d';
  const releaseFilter = params.release || '';

  const [firstEventRow, latestSyncRow, latestSyncErrorRow, releaseListRes, historicalRes] = await Promise.all([
    db.prepare(`SELECT MIN(bucket_hour) AS min_hour FROM event_counts`).first(),
    db.prepare(`SELECT * FROM sync_status WHERE job_type = 'github_sync' AND status = 'ok' ORDER BY id DESC LIMIT 1`).first(),
    db.prepare(`SELECT * FROM sync_status WHERE job_type = 'github_sync' AND status = 'error' ORDER BY id DESC LIMIT 1`).first(),
    db.prepare(`SELECT release_tag, MIN(release_published_at) AS pub FROM release_assets GROUP BY release_tag ORDER BY pub DESC`).all(),
    db.prepare(`SELECT * FROM historical_references`).all(),
  ]);

  const releases = releaseListRes.results || [];
  const selectedReleaseObj = releaseFilter
    ? releases.find((r) => r.release_tag === releaseFilter)
    : releases[0];

  const bounds = computeDateRange({
    range,
    from: params.from,
    to: params.to,
    tz,
    startHourUtc: firstEventRow?.min_hour || null,
    releaseStartIso: selectedReleaseObj?.pub || null,
  });

  const [currEventsRes, prevEventsRes, ghAssetsRes, ghSnapsCurrRes, ghSnapsPrevRes, recentSnapsRes] = await Promise.all([
    db
      .prepare(
        `SELECT bucket_hour, event_type, channel, campaign, content_label, platform, release_version, device_category, route_category, demo_example, count
         FROM event_counts
         WHERE bucket_hour >= ? AND bucket_hour <= ?`
      )
      .bind(bounds.startHour, bounds.endHour)
      .all(),
    db
      .prepare(
        `SELECT event_type, device_category, count
         FROM event_counts
         WHERE bucket_hour >= ? AND bucket_hour <= ?`
      )
      .bind(bounds.prevStartHour, bounds.prevEndHour)
      .all(),
    db.prepare(`SELECT * FROM release_assets ORDER BY release_published_at DESC, platform_category ASC`).all(),
    db
      .prepare(
        `SELECT snapshot_at, release_tag, platform_category, delta_count, download_count, is_baseline
         FROM github_asset_snapshots
         WHERE snapshot_at >= ? AND snapshot_at <= ?`
      )
      .bind(bounds.startIso, bounds.endIso)
      .all(),
    db
      .prepare(
        `SELECT delta_count, is_baseline
         FROM github_asset_snapshots
         WHERE snapshot_at >= ? AND snapshot_at <= ?`
      )
      .bind(bounds.prevStartIso, bounds.prevEndIso)
      .all(),
    db
      .prepare(
        `SELECT asset_id, asset_name, release_tag, platform_category, download_count, delta_count, snapshot_at
         FROM github_asset_snapshots
         ORDER BY id DESC LIMIT 40`
      )
      .all(),
  ]);

  const currRows = currEventsRes.results || [];
  const prevRows = prevEventsRes.results || [];
  const kpi = summarizeRows(currRows);
  const prevKpi = summarizeRows(prevRows);

  const ghCurrSnaps = ghSnapsCurrRes.results || [];
  const ghPrevSnaps = ghSnapsPrevRes.results || [];
  const ghDownloadsCurr = ghCurrSnaps.reduce((s, r) => s + (r.is_baseline ? 0 : Number(r.delta_count || 0)), 0);
  const ghDownloadsPrev = ghPrevSnaps.reduce((s, r) => s + (r.is_baseline ? 0 : Number(r.delta_count || 0)), 0);

  const reqPer100 = kpi.page_views > 0 ? Number(((kpi.download_requests / kpi.page_views) * 100).toFixed(1)) : 0;
  const prevReqPer100 = prevKpi.page_views > 0 ? Number(((prevKpi.download_requests / prevKpi.page_views) * 100).toFixed(1)) : 0;

  const hasPrevData = prevRows.length > 0;
  const overview = {
    page_views: { value: kpi.page_views, change_pct: hasPrevData ? pctChange(kpi.page_views, prevKpi.page_views) : null },
    download_requests: { value: kpi.download_requests, change_pct: hasPrevData ? pctChange(kpi.download_requests, prevKpi.download_requests) : null },
    github_downloads: { value: ghDownloadsCurr, change_pct: ghPrevSnaps.length > 0 ? pctChange(ghDownloadsCurr, ghDownloadsPrev) : null },
    requests_per_100_views: { value: reqPer100, change_pct: hasPrevData && prevReqPer100 > 0 ? pctChange(reqPer100, prevReqPer100) : null },
    desktop_link_copies: { value: kpi.desktop_link_copies, change_pct: hasPrevData ? pctChange(kpi.desktop_link_copies, prevKpi.desktop_link_copies) : null },
    feedback_clicks: { value: kpi.feedback_clicks, change_pct: hasPrevData ? pctChange(kpi.feedback_clicks, prevKpi.feedback_clicks) : null },
  };

  // Section B — Time series
  const seriesMap = new Map();
  const ensureBucket = (label) => {
    if (!seriesMap.has(label)) {
      seriesMap.set(label, { label, page_views: 0, download_requests: 0, github_deltas: 0 });
    }
    return seriesMap.get(label);
  };
  for (const r of currRows) {
    const label = formatBucketInTz(r.bucket_hour, tz, bounds.granularity);
    const b = ensureBucket(label);
    if (r.event_type === 'page_view') b.page_views += Number(r.count || 0);
    if (r.event_type === 'download_request') b.download_requests += Number(r.count || 0);
  }
  for (const s of ghCurrSnaps) {
    if (s.is_baseline) continue;
    const label = formatBucketInTz(s.snapshot_at.slice(0, 13), tz, bounds.granularity);
    ensureBucket(label).github_deltas += Number(s.delta_count || 0);
  }
  const timeSeries = Array.from(seriesMap.values()).sort((a, b) => a.label.localeCompare(b.label));

  // Section C — Channel performance (with grouped Reddit & WhatsApp)
  const chanMap = new Map();
  const initChan = (ch) => ({
    channel: ch,
    label: CHANNEL_LABELS[ch] || ch,
    page_views: 0,
    download_requests: 0,
    mac: 0,
    windows: 0,
    link_copies: 0,
    feedback_clicks: 0,
  });

  for (const r of currRows) {
    const ch = r.channel || 'direct';
    if (!chanMap.has(ch)) chanMap.set(ch, initChan(ch));
    const row = chanMap.get(ch);
    const c = Number(r.count || 0);
    if (r.event_type === 'page_view') row.page_views += c;
    else if (r.event_type === 'download_request') {
      row.download_requests += c;
      if (r.platform === 'mac-arm64' || r.platform === 'mac-intel') row.mac += c;
      if (r.platform === 'windows-installer' || r.platform === 'windows-portable') row.windows += c;
    } else if (r.event_type === 'desktop_link_copy') row.link_copies += c;
    else if (r.event_type === 'feedback_click') row.feedback_clicks += c;
  }

  const groupedChannels = [];
  const usedChildren = new Set();
  for (const [groupKey, groupDef] of Object.entries(CHANNEL_GROUPS)) {
    const children = [];
    const agg = initChan(groupKey);
    agg.label = groupDef.label;
    for (const childKey of groupDef.children) {
      if (chanMap.has(childKey)) {
        const cr = chanMap.get(childKey);
        usedChildren.add(childKey);
        children.push({
          ...cr,
          rate: cr.page_views > 0 ? Number(((cr.download_requests / cr.page_views) * 100).toFixed(1)) : 0,
        });
        agg.page_views += cr.page_views;
        agg.download_requests += cr.download_requests;
        agg.mac += cr.mac;
        agg.windows += cr.windows;
        agg.link_copies += cr.link_copies;
        agg.feedback_clicks += cr.feedback_clicks;
      }
    }
    if (children.length > 0) {
      groupedChannels.push({
        ...agg,
        rate: agg.page_views > 0 ? Number(((agg.download_requests / agg.page_views) * 100).toFixed(1)) : 0,
        children: children.sort((a, b) => b.page_views - a.page_views),
      });
    }
  }
  for (const [ch, row] of chanMap.entries()) {
    if (!usedChildren.has(ch)) {
      groupedChannels.push({
        ...row,
        rate: row.page_views > 0 ? Number(((row.download_requests / row.page_views) * 100).toFixed(1)) : 0,
        children: [],
      });
    }
  }
  groupedChannels.sort((a, b) => b.page_views - a.page_views || b.download_requests - a.download_requests);

  // Section D — Campaign performance
  const campMap = new Map();
  for (const [key, label] of Object.entries(CAMPAIGN_LABELS)) {
    campMap.set(key, { campaign: key, label, page_views: 0, download_requests: 0 });
  }
  for (const r of currRows) {
    const k = r.campaign || 'none';
    if (!campMap.has(k)) campMap.set(k, { campaign: k, label: CAMPAIGN_LABELS[k] || k, page_views: 0, download_requests: 0 });
    const row = campMap.get(k);
    const c = Number(r.count || 0);
    if (r.event_type === 'page_view') row.page_views += c;
    if (r.event_type === 'download_request') row.download_requests += c;
  }
  const campaigns = Array.from(campMap.values())
    .filter((c) => c.page_views > 0 || c.download_requests > 0 || c.campaign !== 'other')
    .map((c) => ({
      ...c,
      rate: c.page_views > 0 ? Number(((c.download_requests / c.page_views) * 100).toFixed(1)) : 0,
      low_sample: c.page_views < 10,
    }))
    .sort((a, b) => b.page_views - a.page_views);

  // Content label breakdown (for Campaign Links performance)
  const contentMap = new Map();
  for (const r of currRows) {
    if (!r.content_label || r.content_label === 'none') continue;
    const key = `${r.channel}|${r.campaign}|${r.content_label}`;
    if (!contentMap.has(key)) {
      contentMap.set(key, {
        channel: r.channel,
        campaign: r.campaign,
        content_label: r.content_label,
        page_views: 0,
        download_requests: 0,
      });
    }
    const item = contentMap.get(key);
    const c = Number(r.count || 0);
    if (r.event_type === 'page_view') item.page_views += c;
    if (r.event_type === 'download_request') item.download_requests += c;
  }

  // Section E — Download breakdown (Website requests vs GitHub cumulative)
  const webByPlatform = { 'mac-arm64': 0, 'mac-intel': 0, 'windows-installer': 0, 'windows-portable': 0 };
  const webByRelease = new Map();
  for (const r of currRows) {
    if (r.event_type !== 'download_request') continue;
    const c = Number(r.count || 0);
    if (r.platform in webByPlatform) webByPlatform[r.platform] += c;
    const ver = r.release_version || 'none';
    webByRelease.set(ver, (webByRelease.get(ver) || 0) + c);
  }

  const ghAssets = ghAssetsRes.results || [];
  const ghByPlatform = { 'mac-arm64': 0, 'mac-intel': 0, 'windows-installer': 0, 'windows-portable': 0 };
  const ghByRelease = new Map();
  for (const a of ghAssets) {
    const c = Number(a.last_download_count || 0);
    if (a.platform_category in ghByPlatform) ghByPlatform[a.platform_category] += c;
    ghByRelease.set(a.release_tag, (ghByRelease.get(a.release_tag) || 0) + c);
  }

  // Section G — Product interest (demo examples)
  const demoExamples = { wispr: 0, capture: 0 };
  for (const r of currRows) {
    if (r.event_type === 'demo_phrase_selection' || r.event_type === 'demo_interaction' || r.event_type === 'demo_replay') {
      if (r.demo_example in demoExamples) {
        demoExamples[r.demo_example] += Number(r.count || 0);
      }
    }
  }

  // Section H — GitHub reconciliation (latest vs previous snapshot per active asset)
  const recentSnaps = recentSnapsRes.results || [];
  const snapByAsset = new Map();
  for (const s of recentSnaps) {
    if (!snapByAsset.has(s.asset_id)) snapByAsset.set(s.asset_id, []);
    snapByAsset.get(s.asset_id).push(s);
  }
  const reconciliation = ghAssets.map((a) => {
    const list = snapByAsset.get(a.asset_id) || [];
    const latest = list[0];
    const prev = list[1];
    return {
      release_tag: a.release_tag,
      asset_name: a.asset_name,
      platform_category: a.platform_category,
      latest_count: Number(a.last_download_count || 0),
      previous_count: prev ? Number(prev.download_count) : null,
      delta: latest ? Number(latest.delta_count || 0) : 0,
      last_seen_at: a.last_seen_at,
    };
  });

  return {
    meta: {
      tz,
      range,
      bounds,
      collection_start_utc: firstEventRow?.min_hour ? `${firstEventRow.min_hour}:00:00Z` : null,
      last_github_sync_utc: latestSyncRow?.finished_at || null,
      last_github_error: latestSyncErrorRow && (!latestSyncRow || latestSyncErrorRow.id > latestSyncRow.id)
        ? { at: latestSyncErrorRow.finished_at, message: latestSyncErrorRow.error_message }
        : null,
      releases: releases.map((r) => r.release_tag),
    },
    overview,
    time_series: timeSeries,
    channels: groupedChannels,
    campaigns,
    content_links: Array.from(contentMap.values()).sort((a, b) => b.page_views - a.page_views),
    downloads: {
      website: {
        ...webByPlatform,
        mac_total: webByPlatform['mac-arm64'] + webByPlatform['mac-intel'],
        windows_total: webByPlatform['windows-installer'] + webByPlatform['windows-portable'],
        by_release: Array.from(webByRelease.entries()).map(([release, count]) => ({ release, count })),
      },
      github_cumulative: {
        ...ghByPlatform,
        mac_total: ghByPlatform['mac-arm64'] + ghByPlatform['mac-intel'],
        windows_total: ghByPlatform['windows-installer'] + ghByPlatform['windows-portable'],
        by_release: Array.from(ghByRelease.entries()).map(([release, count]) => ({ release, count })),
      },
    },
    mobile: {
      mobile_views: kpi.mobile_views,
      desktop_views: kpi.desktop_views,
      tablet_views: kpi.tablet_views,
      copy_desktop_link: kpi.desktop_link_copies,
      native_share: kpi.native_shares,
      handoff_attempts: kpi.desktop_link_copies + kpi.native_shares,
    },
    product_interest: {
      demo_interactions: kpi.demo_interactions,
      demo_replays: kpi.demo_replays,
      demo_phrase_selections: kpi.demo_phrase_selections,
      examples: demoExamples,
      secondary: {
        github_clicks: kpi.github_clicks,
        linkedin_clicks: kpi.linkedin_clicks,
        donation_clicks: kpi.donation_clicks,
        privacy_views: kpi.privacy_views,
        terms_views: kpi.terms_views,
      },
    },
    github_reconciliation: reconciliation,
    historical_references: (historicalRes.results || []).map((h) => ({
      ref_key: h.ref_key,
      source_system: h.source_system,
      observed_date: h.observed_date,
      notes: h.notes,
      payload: JSON.parse(h.payload_json),
    })),
  };
}

export function escapeCsvCell(val) {
  const s = String(val ?? '');
  const neutralized = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  if (/[",\n\r]/.test(neutralized)) {
    return `"${neutralized.replace(/"/g, '""')}"`;
  }
  return neutralized;
}

export function reportToCsv(report) {
  const lines = [
    ['Section', 'Dimension', 'Subdimension', 'Page Views', 'Download Requests', 'Mac', 'Windows', 'Link Copies', 'Feedback Clicks', 'Rate (%)'].map(escapeCsvCell).join(','),
  ];
  for (const ch of report.channels) {
    lines.push(['Channel', ch.label, '', ch.page_views, ch.download_requests, ch.mac, ch.windows, ch.link_copies, ch.feedback_clicks, ch.rate].map(escapeCsvCell).join(','));
    for (const sub of ch.children || []) {
      lines.push(['Channel-Sub', ch.label, sub.label, sub.page_views, sub.download_requests, sub.mac, sub.windows, sub.link_copies, sub.feedback_clicks, sub.rate].map(escapeCsvCell).join(','));
    }
  }
  for (const camp of report.campaigns) {
    lines.push(['Campaign', camp.label, camp.low_sample ? 'Low sample' : '', camp.page_views, camp.download_requests, '', '', '', '', camp.rate].map(escapeCsvCell).join(','));
  }
  return lines.join('\r\n');
}
