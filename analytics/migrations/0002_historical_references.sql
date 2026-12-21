-- Historical reference observations from December 21, 2026 (prior to first-party tracking).
-- Preserved separately from live first-party counters and never mixed into channel attribution.

INSERT OR IGNORE INTO historical_references (ref_key, source_system, observed_date, notes, payload_json) VALUES
  (
    'github_v021_2026_12_21',
    'GitHub Releases (v0.2.1)',
    '2026-12-21',
    'Pre-tracking cumulative counts: Mac Apple Silicon 6, Mac Intel 4, Windows Installer 6, Windows Portable 1 (Total: 17). Not attributed to channels.',
    '{"release":"v0.2.1","mac-arm64":6,"mac-intel":4,"windows-installer":6,"windows-portable":1,"total":17}'
  ),
  (
    'cf_web_analytics_2026_12_21',
    'Cloudflare Web Analytics',
    '2026-12-21',
    '17 visits, 21 page views (15 direct/unattributed, 1 LinkedIn, 1 ChatGPT; 10 mobile, 7 desktop). Kept separate from first-party counters.',
    '{"visits":17,"page_views":21,"direct":15,"linkedin":1,"chatgpt":1,"mobile":10,"desktop":7}'
  );
