export function renderDashboardHtml() {
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="robots" content="noindex, nofollow" />
    <title>Vistle Insights — Private Analytics</title>
    <style>
      :root {
        --canvas: #ffffeb;
        --canvas-soft: #eae8dc;
        --canvas-deep: #dedcd0;
        --surface: #fffef6;
        --ink: #1a1a1a;
        --muted: #535249;
        --spruce: #034f46;
        --spruce-deep: #023b34;
        --amber: #ffa946;
        --amber-ink: #3a2304;
        --border: rgba(26, 26, 26, 0.22);
        --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      }
      * { box-sizing: border-box; }
      html, body {
        margin: 0;
        background: var(--canvas);
        color: var(--ink);
        font-family: var(--sans);
        font-size: 14px;
        line-height: 1.5;
        overflow-x: clip;
      }
      .wrap { max-width: 1200px; margin: 0 auto; padding: 20px 20px 56px; }
      header.top {
        display: flex; flex-wrap: wrap; gap: 14px;
        align-items: center; justify-content: space-between;
        border-bottom: 1.5px solid var(--border);
        padding-bottom: 16px; margin-bottom: 18px;
      }
      .brand { display: flex; align-items: center; gap: 10px; }
      .brand h1 { margin: 0; font-size: 22px; font-weight: 800; letter-spacing: -0.02em; }
      .badge {
        background: var(--amber); color: var(--amber-ink);
        font-size: 11px; font-weight: 700; padding: 2px 8px;
        border-radius: 5px; transform: rotate(-2deg);
      }
      .meta-strip { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--muted); font-family: var(--mono); }
      .controls {
        display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
        margin-bottom: 20px;
      }
      select, input[type="date"], input[type="text"], button {
        font-family: inherit; font-size: 13px;
        border: 1.5px solid var(--border); border-radius: 8px;
        padding: 7px 11px; background: var(--surface); color: var(--ink);
      }
      button { cursor: pointer; font-weight: 600; }
      button.primary { background: var(--spruce); color: var(--canvas); border-color: var(--spruce); }
      button.primary:hover { background: var(--spruce-deep); }
      .tz-toggle { display: inline-flex; border: 1.5px solid var(--border); border-radius: 8px; overflow: hidden; }
      .tz-toggle button { border: 0; border-radius: 0; background: var(--surface); padding: 6px 10px; }
      .tz-toggle button.active { background: var(--spruce); color: var(--canvas); }
      .kpi-grid {
        display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
        gap: 12px; margin-bottom: 22px;
      }
      .card {
        background: var(--surface); border: 1.5px solid var(--border);
        border-radius: 12px; padding: 14px 16px;
      }
      .kpi-label { font-size: 12px; color: var(--muted); font-weight: 600; }
      .kpi-val { font-size: 28px; font-weight: 800; letter-spacing: -0.02em; margin: 4px 0; font-family: var(--mono); }
      .kpi-delta { font-size: 12px; color: var(--muted); }
      .kpi-delta.up { color: var(--spruce); font-weight: 600; }
      section.panel {
        background: var(--surface); border: 1.5px solid var(--border);
        border-radius: 14px; padding: 18px; margin-bottom: 18px;
      }
      section.panel h2 {
        margin: 0 0 12px; font-size: 16px; font-weight: 800;
        display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;
      }
      .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }
      .table-wrap { overflow-x: auto; }
      table { width: 100%; border-collapse: collapse; font-size: 13px; }
      th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid rgba(26,26,26,0.1); }
      th { font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); cursor: pointer; }
      td.num, th.num { text-align: right; font-family: var(--mono); }
      tr.subrow td:first-child { padding-left: 28px; color: var(--muted); }
      .expand-btn {
        border: 0; background: transparent; padding: 0 6px 0 0; font-weight: 700; color: var(--spruce);
      }
      .pill {
        display: inline-block; font-size: 11px; padding: 2px 7px; border-radius: 999px;
        background: var(--canvas-soft); color: var(--muted); font-weight: 600;
      }
      .pill.warn { background: #ffe4c2; color: var(--amber-ink); }
      .note { font-size: 12px; color: var(--muted); margin: 8px 0 0; }
      .chart-box { width: 100%; overflow-x: auto; }
      svg.chart { width: 100%; min-width: 520px; height: 220px; display: block; }
      .legend { display: flex; gap: 16px; font-size: 12px; margin-top: 8px; color: var(--muted); }
      .legend span { display: inline-flex; align-items: center; gap: 6px; }
      .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
      .gen-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin-bottom: 12px; }
      .gen-out {
        display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
        background: var(--canvas-soft); padding: 10px 12px; border-radius: 8px;
        font-family: var(--mono); font-size: 12px; word-break: break-all;
      }
    </style>
  </head>
  <body>
    <div class="wrap">
      <header class="top">
        <div class="brand">
          <h1>Vistle Insights</h1>
          <span class="badge">Private</span>
        </div>
        <div class="meta-strip">
          <span id="metaStart">Collection start: —</span>
          <span id="metaSync">Last GitHub sync: —</span>
          <span id="metaRange">Range: —</span>
        </div>
      </header>

      <div class="controls">
        <select id="rangeSelect" aria-label="Date range">
          <option value="today">Today</option>
          <option value="yesterday">Yesterday</option>
          <option value="24h">Last 24 hours</option>
          <option value="7d" selected>Last 7 days</option>
          <option value="30d">Last 30 days</option>
          <option value="90d">Last 90 days</option>
          <option value="since_start">Since tracking began</option>
          <option value="since_release">Since selected release</option>
          <option value="custom">Custom range</option>
        </select>
        <input type="date" id="fromDate" hidden aria-label="From date" />
        <input type="date" id="toDate" hidden aria-label="To date" />
        <select id="releaseSelect" aria-label="Release filter" hidden></select>
        <div class="tz-toggle" role="group" aria-label="Timezone">
          <button type="button" id="tzIst" class="active">IST</button>
          <button type="button" id="tzUtc">UTC</button>
        </div>
        <button type="button" id="refreshBtn" class="primary">Refresh</button>
        <button type="button" id="syncBtn">Sync GitHub</button>
        <button type="button" id="csvBtn">Export CSV</button>
      </div>

      <!-- SECTION A: Overview -->
      <div class="kpi-grid" id="kpiGrid"></div>

      <!-- SECTION B: Time series -->
      <section class="panel">
        <h2><span>Traffic &amp; Downloads Over Time</span><span class="pill" id="granularityBadge">Daily</span></h2>
        <div class="chart-box" id="chartWrap"></div>
        <div class="legend">
          <span><i class="dot" style="background:#034f46"></i> Page views</span>
          <span><i class="dot" style="background:#ffa946"></i> Website download requests</span>
          <span><i class="dot" style="background:#1a1a1a"></i> GitHub download deltas</span>
        </div>
      </section>

      <!-- SECTION C: Channel Performance -->
      <section class="panel">
        <h2><span>Channel Performance</span><span class="note" style="margin:0">Click Reddit / WhatsApp to expand</span></h2>
        <div class="table-wrap">
          <table id="channelTable">
            <thead>
              <tr>
                <th>Channel</th>
                <th class="num">Page views</th>
                <th class="num">Download requests</th>
                <th class="num">Req / 100 views</th>
                <th class="num">Mac</th>
                <th class="num">Windows</th>
                <th class="num">Link copies</th>
                <th class="num">Feedback</th>
              </tr>
            </thead>
            <tbody></tbody>
          </table>
        </div>
      </section>

      <!-- SECTION D & E -->
      <div class="grid-2">
        <section class="panel">
          <h2>Campaign Performance</h2>
          <div class="table-wrap">
            <table id="campaignTable">
              <thead><tr><th>Campaign</th><th class="num">Views</th><th class="num">Requests</th><th class="num">Rate</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
          <p class="note">Campaigns with &lt;10 views are flagged as low sample.</p>
        </section>

        <section class="panel">
          <h2>Download Breakdown (Website vs GitHub)</h2>
          <div class="table-wrap">
            <table id="downloadTable">
              <thead><tr><th>Platform</th><th class="num">Website requests</th><th class="num">GitHub cumulative</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
          <p class="note">Website download requests are intentional button clicks; GitHub counts are cumulative release downloads.</p>
        </section>
      </div>

      <!-- SECTION F & G -->
      <div class="grid-2">
        <section class="panel">
          <h2>Mobile Audience &amp; Handoff</h2>
          <div id="mobileStats"></div>
          <p class="note">Handoff attempts count Copy desktop link + native Share actions (not verified cross-device opens).</p>
        </section>

        <section class="panel">
          <h2>Product Interest (Interactive Demo)</h2>
          <div id="productStats"></div>
          <p class="note">Only predefined example IDs (wispr, capture) are counted.</p>
        </section>
      </div>

      <!-- Campaign Link Generator -->
      <section class="panel">
        <h2>Campaign Links</h2>
        <div class="gen-grid">
          <select id="genPlatform" aria-label="Platform">
            <option value="reddit">Reddit</option>
            <option value="linkedin">LinkedIn</option>
            <option value="x">X</option>
            <option value="threads">Threads</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="producthunt">Product Hunt</option>
            <option value="hackernews">Hacker News</option>
            <option value="email">Email</option>
          </select>
          <select id="genCommunity" aria-label="Community">
            <option value="reddit-wisprflow">r/WisprFlow</option>
            <option value="reddit-chatgpt">r/ChatGPT</option>
            <option value="reddit-claudecode">r/ClaudeCode</option>
            <option value="reddit-openai">r/OpenAI</option>
            <option value="reddit-windows11">r/Windows11</option>
            <option value="reddit-macapps">r/macapps</option>
            <option value="reddit-sideproject">r/SideProject</option>
            <option value="reddit-productivityapps">r/ProductivityApps</option>
            <option value="reddit-opensource">r/opensource</option>
            <option value="linkedin">LinkedIn Feed</option>
            <option value="x">X Feed</option>
            <option value="threads">Threads</option>
            <option value="whatsapp-status">WhatsApp Status</option>
            <option value="aiweekends">AI &amp; Weekends</option>
            <option value="whatsapp">WhatsApp Other</option>
          </select>
          <select id="genCampaign" aria-label="Campaign">
            <option value="hey-wispr">Hey Wispr</option>
            <option value="hey-chatgpt">Hey ChatGPT</option>
            <option value="voice-shortcuts">Voice shortcuts</option>
            <option value="hands-free-coding">Hands-free coding</option>
            <option value="privacy">Privacy</option>
            <option value="beta-launch">General beta launch</option>
          </select>
          <select id="genType" aria-label="Content type">
            <option value="post">Post</option>
            <option value="comment">Comment</option>
            <option value="status">Status</option>
            <option value="dm">DM</option>
          </select>
          <input type="text" id="genLabel" value="launch-01" placeholder="launch-01" aria-label="Label" />
        </div>
        <div class="gen-out">
          <span id="genUrl" style="flex:1"></span>
          <button type="button" id="copyGenBtn" class="primary">Copy campaign URL</button>
          <button type="button" id="copyCleanBtn">Copy clean URL</button>
        </div>
        <div class="table-wrap" style="margin-top:12px">
          <table id="contentTable">
            <thead><tr><th>Channel</th><th>Campaign</th><th>Content label</th><th class="num">Views</th><th class="num">Requests</th></tr></thead>
            <tbody></tbody>
          </table>
        </div>
      </section>

      <!-- SECTION H & I -->
      <div class="grid-2">
        <section class="panel">
          <h2>GitHub Reconciliation</h2>
          <div class="table-wrap">
            <table id="reconTable">
              <thead><tr><th>Release</th><th>Asset</th><th class="num">Latest</th><th class="num">Prev</th><th class="num">Delta</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
          <p class="note">Website download requests and GitHub totals differ due to direct GitHub visits, ad blockers, GPC opt-outs, and aborted downloads.</p>
        </section>

        <section class="panel">
          <h2>Analytics Health &amp; Historical References</h2>
          <div id="healthBox"></div>
        </section>
      </div>
    </div>

    <script>
      (() => {
        let tz = 'IST';
        let lastReport = null;
        const expanded = new Set(['reddit', 'whatsapp']);

        const el = (id) => document.getElementById(id);
        const fmtPct = (v) => (v === null || v === undefined ? 'Insufficient data' : (v >= 0 ? '+' + v + '%' : v + '%'));

        function queryString() {
          const p = new URLSearchParams({ range: el('rangeSelect').value, tz });
          if (el('rangeSelect').value === 'custom') {
            if (el('fromDate').value) p.set('from', el('fromDate').value);
            if (el('toDate').value) p.set('to', el('toDate').value);
          }
          if (el('rangeSelect').value === 'since_release' && el('releaseSelect').value) {
            p.set('release', el('releaseSelect').value);
          }
          return p.toString();
        }

        function updateGenerator() {
          const ref = el('genCommunity').value;
          const camp = el('genCampaign').value;
          const type = el('genType').value;
          const label = (el('genLabel').value || 'launch-01').toLowerCase().replace(/[^a-z0-9_-]/g, '-').slice(0, 32);
          const content = type + '-' + label;
          el('genUrl').textContent = 'https://vistle.pages.dev/?ref=' + encodeURIComponent(ref) + '&utm_campaign=' + encodeURIComponent(camp) + '&utm_content=' + encodeURIComponent(content);
        }

        function renderChart(series) {
          const wrap = el('chartWrap');
          if (!series || !series.length) {
            wrap.innerHTML = '<p class="note">No time-series events recorded in this period yet.</p>';
            return;
          }
          const W = 720, H = 210, padL = 42, padR = 16, padT = 16, padB = 34;
          const plotW = W - padL - padR, plotH = H - padT - padB;
          const maxY = Math.max(1, ...series.flatMap((d) => [d.page_views, d.download_requests, d.github_deltas]));
          const xAt = (i) => padL + (series.length === 1 ? plotW / 2 : (i / (series.length - 1)) * plotW);
          const yAt = (v) => padT + plotH - (v / maxY) * plotH;
          const linePath = (key) => series.map((d, i) => (i === 0 ? 'M' : 'L') + xAt(i).toFixed(1) + ',' + yAt(d[key]).toFixed(1)).join(' ');

          const ticks = [0, Math.ceil(maxY / 2), maxY];
          const grid = ticks.map((t) => '<line x1="' + padL + '" y1="' + yAt(t).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yAt(t).toFixed(1) + '" stroke="rgba(26,26,26,0.1)" /><text x="' + (padL - 6) + '" y="' + (yAt(t) + 4).toFixed(1) + '" text-anchor="end" font-size="10" fill="#535249">' + t + '</text>').join('');
          const step = Math.max(1, Math.ceil(series.length / 6));
          const xLabels = series.map((d, i) => (i % step === 0 || i === series.length - 1) ? '<text x="' + xAt(i).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="10" fill="#535249">' + d.label.slice(-8) + '</text>' : '').join('');

          wrap.innerHTML = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '">' +
            grid + xLabels +
            '<path d="' + linePath('page_views') + '" fill="none" stroke="#034f46" stroke-width="2.5" />' +
            '<path d="' + linePath('download_requests') + '" fill="none" stroke="#ffa946" stroke-width="2.5" />' +
            '<path d="' + linePath('github_deltas') + '" fill="none" stroke="#1a1a1a" stroke-width="2" stroke-dasharray="4 3" />' +
            '</svg>';
        }

        function renderReport(r) {
          lastReport = r;
          el('metaStart').textContent = 'Start: ' + (r.meta.collection_start_utc ? r.meta.collection_start_utc.slice(0, 16) + 'Z' : 'No events yet');
          el('metaSync').textContent = 'GitHub sync: ' + (r.meta.last_github_sync_utc ? r.meta.last_github_sync_utc.slice(0, 16) + 'Z' : 'Pending');
          el('metaRange').textContent = 'TZ: ' + r.meta.tz + ' (' + r.meta.bounds.granularity + ')';
          el('granularityBadge').textContent = r.meta.bounds.granularity === 'hour' ? 'Hourly' : 'Daily';

          const relSel = el('releaseSelect');
          if (r.meta.releases && r.meta.releases.length && !relSel.options.length) {
            r.meta.releases.forEach((tag) => {
              const o = document.createElement('option');
              o.value = tag; o.textContent = tag;
              relSel.appendChild(o);
            });
          }

          const kpis = [
            ['Page views (anon)', r.overview.page_views],
            ['Download requests', r.overview.download_requests],
            ['GitHub downloads (delta)', r.overview.github_downloads],
            ['Requests / 100 views', r.overview.requests_per_100_views],
            ['Desktop link copies', r.overview.desktop_link_copies],
            ['Feedback clicks', r.overview.feedback_clicks],
          ];
          el('kpiGrid').innerHTML = kpis.map(([label, obj]) => {
            const deltaText = fmtPct(obj.change_pct);
            const cls = obj.change_pct > 0 ? 'kpi-delta up' : 'kpi-delta';
            return '<div class="card"><div class="kpi-label">' + label + '</div><div class="kpi-val">' + obj.value + '</div><div class="' + cls + '">' + deltaText + '</div></div>';
          }).join('');

          renderChart(r.time_series);

          // Channels
          const chBody = el('channelTable').querySelector('tbody');
          chBody.innerHTML = '';
          r.channels.forEach((ch) => {
            const tr = document.createElement('tr');
            const hasKids = ch.children && ch.children.length > 0;
            const isOpen = expanded.has(ch.channel);
            tr.innerHTML = '<td>' + (hasKids ? '<button type="button" class="expand-btn" data-grp="' + ch.channel + '">' + (isOpen ? '▾' : '▸') + '</button>' : '') + '<strong>' + ch.label + '</strong></td>' +
              '<td class="num">' + ch.page_views + '</td><td class="num">' + ch.download_requests + '</td><td class="num">' + ch.rate + '</td>' +
              '<td class="num">' + ch.mac + '</td><td class="num">' + ch.windows + '</td><td class="num">' + ch.link_copies + '</td><td class="num">' + ch.feedback_clicks + '</td>';
            chBody.appendChild(tr);
            if (hasKids && isOpen) {
              ch.children.forEach((sub) => {
                const str = document.createElement('tr');
                str.className = 'subrow';
                str.innerHTML = '<td>' + sub.label + '</td><td class="num">' + sub.page_views + '</td><td class="num">' + sub.download_requests + '</td><td class="num">' + sub.rate + '</td>' +
                  '<td class="num">' + sub.mac + '</td><td class="num">' + sub.windows + '</td><td class="num">' + sub.link_copies + '</td><td class="num">' + sub.feedback_clicks + '</td>';
                chBody.appendChild(str);
              });
            }
          });

          // Campaigns
          el('campaignTable').querySelector('tbody').innerHTML = r.campaigns.map((c) =>
            '<tr><td>' + c.label + (c.low_sample ? ' <span class="pill warn">Low sample</span>' : '') + '</td><td class="num">' + c.page_views + '</td><td class="num">' + c.download_requests + '</td><td class="num">' + c.rate + '%</td></tr>'
          ).join('');

          // Downloads
          const w = r.downloads.website, g = r.downloads.github_cumulative;
          const platRows = [
            ['Mac Apple Silicon', w['mac-arm64'], g['mac-arm64']],
            ['Mac Intel', w['mac-intel'], g['mac-intel']],
            ['Windows Installer', w['windows-installer'], g['windows-installer']],
            ['Windows Portable', w['windows-portable'], g['windows-portable']],
            ['<strong>Mac Total</strong>', '<strong>' + w.mac_total + '</strong>', '<strong>' + g.mac_total + '</strong>'],
            ['<strong>Windows Total</strong>', '<strong>' + w.windows_total + '</strong>', '<strong>' + g.windows_total + '</strong>'],
          ];
          el('downloadTable').querySelector('tbody').innerHTML = platRows.map(([n, a, b]) =>
            '<tr><td>' + n + '</td><td class="num">' + a + '</td><td class="num">' + b + '</td></tr>'
          ).join('');

          // Mobile & Product interest
          el('mobileStats').innerHTML = '<p>Mobile views: <strong>' + r.mobile.mobile_views + '</strong> · Desktop views: <strong>' + r.mobile.desktop_views + '</strong> · Tablet: <strong>' + r.mobile.tablet_views + '</strong></p>' +
            '<p>Copy desktop link: <strong>' + r.mobile.copy_desktop_link + '</strong> · Native share: <strong>' + r.mobile.native_share + '</strong> · Handoff attempts: <strong>' + r.mobile.handoff_attempts + '</strong></p>';

          el('productStats').innerHTML = '<p>Demo interactions: <strong>' + r.product_interest.demo_interactions + '</strong> · Replays: <strong>' + r.product_interest.demo_replays + '</strong> · Tab switches: <strong>' + r.product_interest.demo_phrase_selections + '</strong></p>' +
            '<p>“Hey Wispr”: <strong>' + r.product_interest.examples.wispr + '</strong> · “Capture this”: <strong>' + r.product_interest.examples.capture + '</strong></p>' +
            '<p class="note">GitHub clicks: ' + r.product_interest.secondary.github_clicks + ' · LinkedIn: ' + r.product_interest.secondary.linkedin_clicks + ' · Support: ' + r.product_interest.secondary.donation_clicks + '</p>';

          // Content labels
          el('contentTable').querySelector('tbody').innerHTML = r.content_links.length
            ? r.content_links.map((x) => '<tr><td>' + x.channel + '</td><td>' + x.campaign + '</td><td>' + x.content_label + '</td><td class="num">' + x.page_views + '</td><td class="num">' + x.download_requests + '</td></tr>').join('')
            : '<tr><td colspan="5" class="note">No tagged utm_content traffic yet.</td></tr>';

          // Reconciliation
          el('reconTable').querySelector('tbody').innerHTML = r.github_reconciliation.length
            ? r.github_reconciliation.map((a) => '<tr><td>' + a.release_tag + '</td><td>' + a.asset_name + '</td><td class="num">' + a.latest_count + '</td><td class="num">' + (a.previous_count ?? '—') + '</td><td class="num">' + a.delta + '</td></tr>').join('')
            : '<tr><td colspan="5" class="note">No GitHub snapshots yet. Click Sync GitHub.</td></tr>';

          // Health & Historical
          const histHtml = (r.historical_references || []).map((h) =>
            '<p><strong>' + h.source_system + ' (' + h.observed_date + '):</strong> ' + h.notes + '</p>'
          ).join('');
          el('healthBox').innerHTML =
            '<p>GitHub sync: <strong id="syncHealth"></strong></p>' +
            '<p class="note">Limitations: GPC/DNT users and ad blockers are not counted; origin checks do not guarantee human-only counts; free-tier D1 limits apply.</p>' +
            histHtml;
          el('syncHealth').textContent = r.meta.last_github_error ? r.meta.last_github_error.message : (r.meta.last_github_sync_utc ? 'Successful' : 'Pending');
        }

        async function load() {
          const res = await fetch('/api/report?' + queryString(), { credentials: 'same-origin' });
          if (!res.ok) return;
          const data = await res.json();
          renderReport(data);
        }

        el('channelTable').addEventListener('click', (e) => {
          const btn = e.target.closest('.expand-btn');
          if (!btn || !lastReport) return;
          const g = btn.dataset.grp;
          if (expanded.has(g)) expanded.delete(g); else expanded.add(g);
          renderReport(lastReport);
        });

        el('rangeSelect').addEventListener('change', () => {
          const v = el('rangeSelect').value;
          el('fromDate').hidden = v !== 'custom';
          el('toDate').hidden = v !== 'custom';
          el('releaseSelect').hidden = v !== 'since_release';
          load();
        });
        el('fromDate').addEventListener('change', load);
        el('toDate').addEventListener('change', load);
        el('releaseSelect').addEventListener('change', load);
        el('tzIst').addEventListener('click', () => { tz = 'IST'; el('tzIst').classList.add('active'); el('tzUtc').classList.remove('active'); load(); });
        el('tzUtc').addEventListener('click', () => { tz = 'UTC'; el('tzUtc').classList.add('active'); el('tzIst').classList.remove('active'); load(); });
        el('refreshBtn').addEventListener('click', load);
        el('csvBtn').addEventListener('click', () => { window.location.href = '/api/export.csv?' + queryString(); });
        el('syncBtn').addEventListener('click', async () => {
          el('syncBtn').disabled = true;
          try {
            const response = await fetch('/api/sync', { method: 'POST', credentials: 'same-origin' });
            const result = await response.json();
            await load();
            if (!response.ok || !result.ok) alert('GitHub sync failed. Check Analytics Health for details.');
          } catch {
            alert('Could not confirm the sync. Refresh the dashboard to check its status.');
          } finally {
            el('syncBtn').disabled = false;
          }
        });

        ['genPlatform', 'genCommunity', 'genCampaign', 'genType', 'genLabel'].forEach((id) => {
          el(id).addEventListener('input', updateGenerator);
          el(id).addEventListener('change', updateGenerator);
        });
        el('copyGenBtn').addEventListener('click', () => navigator.clipboard?.writeText(el('genUrl').textContent));
        el('copyCleanBtn').addEventListener('click', () => navigator.clipboard?.writeText('https://vistle.pages.dev/'));

        updateGenerator();
        load();
      })();
    </script>
  </body>
</html>`;
}
