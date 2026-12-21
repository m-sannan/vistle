-- Vistle Privacy-First Analytics — D1 Schema (SQLite)
-- All timestamps stored in UTC (ISO-8601).
-- Daily/hourly boundaries in IST (Asia/Kolkata, UTC+05:30) are computed at query time from bucket_hour (YYYY-MM-DDTHH).

-- 1. Aggregate event counters (never stores individual events, IPs, UAs, or visitor IDs)
CREATE TABLE IF NOT EXISTS event_counts (
  bucket_hour TEXT NOT NULL,           -- UTC hour bucket: YYYY-MM-DDTHH
  event_type TEXT NOT NULL,            -- Allowlisted event name
  channel TEXT NOT NULL DEFAULT 'direct',
  campaign TEXT NOT NULL DEFAULT 'none',
  content_label TEXT NOT NULL DEFAULT 'none',
  platform TEXT NOT NULL DEFAULT 'none',        -- mac-arm64 | mac-intel | windows-installer | windows-portable | none
  release_version TEXT NOT NULL DEFAULT 'none', -- e.g. 0.2.1 | none
  device_category TEXT NOT NULL DEFAULT 'unknown', -- desktop | mobile | tablet | unknown
  route_category TEXT NOT NULL DEFAULT 'home',  -- home | privacy | terms
  demo_example TEXT NOT NULL DEFAULT 'none',    -- wispr | capture | none
  count INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (
    bucket_hour,
    event_type,
    channel,
    campaign,
    content_label,
    platform,
    release_version,
    device_category,
    route_category,
    demo_example
  )
);

CREATE INDEX IF NOT EXISTS idx_event_counts_hour ON event_counts (bucket_hour);
CREATE INDEX IF NOT EXISTS idx_event_counts_type_hour ON event_counts (event_type, bucket_hour);

-- 2. Daily rollups for long-term retention (90d+ detailed -> up to 24m daily)
CREATE TABLE IF NOT EXISTS event_daily_rollups (
  bucket_date_utc TEXT NOT NULL,       -- YYYY-MM-DD (UTC)
  event_type TEXT NOT NULL,
  channel TEXT NOT NULL DEFAULT 'direct',
  campaign TEXT NOT NULL DEFAULT 'none',
  content_label TEXT NOT NULL DEFAULT 'none',
  platform TEXT NOT NULL DEFAULT 'none',
  release_version TEXT NOT NULL DEFAULT 'none',
  device_category TEXT NOT NULL DEFAULT 'unknown',
  route_category TEXT NOT NULL DEFAULT 'home',
  demo_example TEXT NOT NULL DEFAULT 'none',
  count INTEGER NOT NULL DEFAULT 0,
  rolled_up_at TEXT NOT NULL,
  PRIMARY KEY (
    bucket_date_utc,
    event_type,
    channel,
    campaign,
    content_label,
    platform,
    release_version,
    device_category,
    route_category,
    demo_example
  )
);

-- 3. Known GitHub release installer assets (excludes checksums, signatures, source archives)
CREATE TABLE IF NOT EXISTS release_assets (
  asset_id INTEGER PRIMARY KEY,
  release_tag TEXT NOT NULL,
  release_published_at TEXT NOT NULL,
  asset_name TEXT NOT NULL,
  platform_category TEXT NOT NULL,     -- mac-arm64 | mac-intel | windows-installer | windows-portable
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  last_download_count INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1
);

-- 4. Historical GitHub asset snapshots & 6-hour deltas
CREATE TABLE IF NOT EXISTS github_asset_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  snapshot_at TEXT NOT NULL,           -- UTC ISO-8601
  release_tag TEXT NOT NULL,
  release_published_at TEXT NOT NULL,
  asset_id INTEGER NOT NULL,
  asset_name TEXT NOT NULL,
  platform_category TEXT NOT NULL,
  download_count INTEGER NOT NULL,
  delta_count INTEGER NOT NULL DEFAULT 0,
  is_baseline INTEGER NOT NULL DEFAULT 0 -- 1 for initial seed snapshot (not counted as new downloads)
);

CREATE INDEX IF NOT EXISTS idx_gh_snapshots_at ON github_asset_snapshots (snapshot_at);
CREATE INDEX IF NOT EXISTS idx_gh_snapshots_asset ON github_asset_snapshots (asset_id, snapshot_at);

-- 5. Positioning campaign definitions
CREATE TABLE IF NOT EXISTS campaign_definitions (
  campaign_key TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  positioning_note TEXT NOT NULL,
  example_channel TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1
);

INSERT OR IGNORE INTO campaign_definitions (campaign_key, display_name, positioning_note, example_channel) VALUES
  ('hey-wispr', 'Hey Wispr', 'Hands-free wake phrase for Wispr Flow', 'reddit-wisprflow'),
  ('hey-chatgpt', 'Hey ChatGPT', 'Hands-free voice trigger for ChatGPT Desktop', 'reddit-chatgpt'),
  ('voice-shortcuts', 'Voice shortcuts', 'General spoken phrase to any keyboard shortcut', 'linkedin'),
  ('hands-free-coding', 'Hands-free coding', 'Voice-triggered IDE / terminal / Claude Code workflows', 'reddit-claudecode'),
  ('privacy', 'Privacy-first automation', '100% local CPU matching, no AI or cloud', 'reddit-opensource'),
  ('beta-launch', 'General beta launch', 'General v0.2.1 beta announcement', 'whatsapp-status');

-- 6. GitHub sync & retention job status
CREATE TABLE IF NOT EXISTS sync_status (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_type TEXT NOT NULL,              -- github_sync | retention_rollup
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,                -- running | ok | error
  error_message TEXT,
  releases_checked INTEGER NOT NULL DEFAULT 0,
  assets_updated INTEGER NOT NULL DEFAULT 0
);

-- 7. Pre-tracking historical reference observations (Dec 21, 2026) — never mixed with live counters
CREATE TABLE IF NOT EXISTS historical_references (
  ref_key TEXT PRIMARY KEY,
  source_system TEXT NOT NULL,
  observed_date TEXT NOT NULL,
  notes TEXT NOT NULL,
  payload_json TEXT NOT NULL
);
