import { classifyReleaseAssetPlatform } from '../../../analytics/shared/taxonomy.js';

function parseNextLink(linkHeader) {
  if (!linkHeader) return null;
  const match = linkHeader.match(/<([^>]+)>;\s*rel="next"/);
  return match ? match[1] : null;
}

export async function fetchAllGitHubReleases(repo, token) {
  const releases = [];
  let nextUrl = `https://api.github.com/repos/${repo}/releases?per_page=100`;
  const headers = {
    Accept: 'application/vnd.github+json',
    'User-Agent': 'vistle-insights-sync/1.0',
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let pages = 0;
  while (nextUrl && pages < 10) {
    pages += 1;
    const res = await fetch(nextUrl, { headers });
    if (!res.ok) {
      const remaining = res.headers.get('X-RateLimit-Remaining');
      throw new Error(`GitHub API ${res.status}${remaining === '0' ? ' (rate limited)' : ''}`);
    }
    const batch = await res.json();
    if (!Array.isArray(batch)) break;
    releases.push(...batch);
    nextUrl = parseNextLink(res.headers.get('Link'));
  }
  return releases;
}

export async function syncGitHubDownloads(db, env) {
  const repo = env.GITHUB_REPO || 'm-sannan/vistle';
  const startedAt = new Date().toISOString();
  const syncRow = await db
    .prepare(`INSERT INTO sync_status (job_type, started_at, status) VALUES ('github_sync', ?, 'running')`)
    .bind(startedAt)
    .run();
  const syncId = syncRow.meta?.last_row_id;

  try {
    const releases = await fetchAllGitHubReleases(repo, env.GITHUB_TOKEN);
    const snapshotAt = new Date().toISOString();
    const seenAssetIds = new Set();
    let assetsUpdated = 0;

    for (const rel of releases) {
      if (rel.draft) continue;
      const tag = rel.tag_name || 'unknown';
      const publishedAt = rel.published_at || rel.created_at || snapshotAt;

      for (const asset of rel.assets || []) {
        const platformCategory = classifyReleaseAssetPlatform(asset.name);
        if (!platformCategory) continue;

        seenAssetIds.add(asset.id);
        const count = Number(asset.download_count || 0);

        const existing = await db
          .prepare(`SELECT last_download_count FROM release_assets WHERE asset_id = ?`)
          .bind(asset.id)
          .first();

        const isBaseline = existing ? 0 : 1;
        const prevCount = existing ? Number(existing.last_download_count || 0) : count;
        const deltaCount = isBaseline ? 0 : Math.max(0, count - prevCount);

        await db
          .prepare(
            `INSERT INTO release_assets (
              asset_id, release_tag, release_published_at, asset_name, platform_category,
              first_seen_at, last_seen_at, last_download_count, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT (asset_id) DO UPDATE SET
              release_tag = excluded.release_tag,
              release_published_at = excluded.release_published_at,
              asset_name = excluded.asset_name,
              platform_category = excluded.platform_category,
              last_seen_at = excluded.last_seen_at,
              last_download_count = excluded.last_download_count,
              is_active = 1`
          )
          .bind(asset.id, tag, publishedAt, asset.name, platformCategory, snapshotAt, snapshotAt, count)
          .run();

        await db
          .prepare(
            `INSERT INTO github_asset_snapshots (
              snapshot_at, release_tag, release_published_at, asset_id, asset_name,
              platform_category, download_count, delta_count, is_baseline
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
          )
          .bind(snapshotAt, tag, publishedAt, asset.id, asset.name, platformCategory, count, deltaCount, isBaseline)
          .run();

        assetsUpdated += 1;
      }
    }

    // Mark deleted/removed assets inactive without erasing historical counts
    if (seenAssetIds.size > 0) {
      const allActive = await db.prepare(`SELECT asset_id FROM release_assets WHERE is_active = 1`).all();
      for (const row of allActive.results || []) {
        if (!seenAssetIds.has(row.asset_id)) {
          await db.prepare(`UPDATE release_assets SET is_active = 0 WHERE asset_id = ?`).bind(row.asset_id).run();
        }
      }
    }

    const finishedAt = new Date().toISOString();
    if (syncId) {
      await db
        .prepare(
          `UPDATE sync_status SET finished_at = ?, status = 'ok', releases_checked = ?, assets_updated = ? WHERE id = ?`
        )
        .bind(finishedAt, releases.length, assetsUpdated, syncId)
        .run();
    }

    return { ok: true, releasesChecked: releases.length, assetsUpdated, snapshotAt };
  } catch (err) {
    const finishedAt = new Date().toISOString();
    if (syncId) {
      await db
        .prepare(`UPDATE sync_status SET finished_at = ?, status = 'error', error_message = ? WHERE id = ?`)
        .bind(finishedAt, String(err?.message || err).slice(0, 300), syncId)
        .run();
    }
    return { ok: false, error: String(err?.message || err) };
  }
}

export async function runRetentionRollup(db) {
  const now = new Date();
  const cutoff90d = new Date(now.getTime() - 90 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
  const cutoff24m = new Date(now.getTime() - 730 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
  const rolledUpAt = now.toISOString();

  await db
    .prepare(
      `INSERT INTO event_daily_rollups (
        bucket_date_utc, event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example,
        count, rolled_up_at
      )
      SELECT
        substr(bucket_hour, 1, 10) AS bucket_date_utc,
        event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example,
        SUM(count) AS count,
        ? AS rolled_up_at
      FROM event_counts
      WHERE substr(bucket_hour, 1, 10) < ?
      GROUP BY
        substr(bucket_hour, 1, 10),
        event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example
      ON CONFLICT (
        bucket_date_utc, event_type, channel, campaign, content_label,
        platform, release_version, device_category, route_category, demo_example
      ) DO UPDATE SET
        count = event_daily_rollups.count + excluded.count,
        rolled_up_at = excluded.rolled_up_at`
    )
    .bind(rolledUpAt, cutoff90d)
    .run();

  await db.prepare(`DELETE FROM event_counts WHERE substr(bucket_hour, 1, 10) < ?`).bind(cutoff90d).run();
  await db.prepare(`DELETE FROM event_daily_rollups WHERE bucket_date_utc < ?`).bind(cutoff24m).run();
}
