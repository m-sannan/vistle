(() => {
  'use strict';

  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '') || window.innerWidth < 640;

  const ITEMS = [
    {
      from: '“Hey Wispr”',
      to: isMac ? '⌃ · ⌥ · Space' : 'Ctrl · Win · Space',
      note: 'Starts dictation in Wispr Flow (separate app).',
    },
    {
      from: '“Capture this”',
      to: isMac ? '⌘ · ⇧ · 5' : 'Win · Shift · S',
      note: 'Opens your built-in screenshot tool.',
    },
    {
      from: '“Find something”',
      to: isMac ? '⌘ · Space' : 'Alt · Space',
      note: 'Opens your configured application launcher.',
    },
    {
      from: '“Mute me”',
      to: isMac ? '⌘ · ⇧ · A' : 'Ctrl · Shift · M',
      note: 'Triggers your configured call mute shortcut.',
    },
  ];

  let idx = 0;
  function show(i, announce = false) {
    idx = (i + ITEMS.length) % ITEMS.length;
    const it = ITEMS[idx];
    document.getElementById('giantFrom').textContent = it.from;
    document.getElementById('giantTo').textContent = it.to;
    document.getElementById('giantNote').textContent = it.note;
    document.querySelectorAll('.pi-btn').forEach((b) => {
      const active = Number(b.dataset.idx) === idx;
      b.classList.toggle('is-on', active);
      b.setAttribute('aria-pressed', String(active));
    });
    if (announce) {
      document.getElementById('transformStatus').textContent = `${it.from} maps to ${it.to}. ${it.note}`;
    }
  }

  document.getElementById('giantToggle').addEventListener('click', () => show(idx + 1, true));
  document.querySelectorAll('.pi-btn').forEach((b) => b.addEventListener('click', () => show(Number(b.dataset.idx), true)));
  show(0, false);

  if (isMobile) document.getElementById('mobNote').hidden = false;
  document.getElementById('copyBtn').addEventListener('click', async () => {
    const s = document.getElementById('copyState');
    try { await navigator.clipboard.writeText(window.location.href); s.textContent = 'Copied.'; }
    catch { s.textContent = 'Copy URL.'; }
  });

  fetch('../shared/releases.json', { cache: 'no-cache' })
    .then((r) => r.json())
    .then((data) => {
      const rel = data.targetRelease;
      document.getElementById('dlVersion').textContent = `Vistle ${rel.displayVersion} · Free & open source.`;
      const list = document.getElementById('dlList');
      const mono = document.getElementById('monoList');
      list.replaceChildren(); mono.replaceChildren();
      const ordered = [...rel.platforms];
      if (isMac) ordered.sort((a, b) => (a.id.startsWith('macos') ? -1 : 1) - (b.id.startsWith('macos') ? -1 : 1));
      ordered.forEach((p) => {
        const mb = p.sizeBytes ? (p.sizeBytes / (1024 * 1024)).toFixed(1) + ' MB' : '';
        const row = document.createElement('div'); row.className = 'dl-item';
        const left = document.createElement('div');
        const st = document.createElement('strong'); st.textContent = p.label;
        const sp = document.createElement('span'); sp.textContent = `${mb} · unsigned beta`;
        left.append(st, sp);
        const a = document.createElement('a'); a.className = 'cta-text'; a.textContent = p.actionLabel; a.href = p.url; a.rel = 'noopener noreferrer';
        row.append(left, a); list.appendChild(row);
        const m = document.createElement('div'); m.textContent = `${p.filename} — ${p.sha256}`; mono.appendChild(m);
      });
      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      if (!isMac && win) document.getElementById('heroLink').href = win.url;
    })
    .catch(() => {
      const list = document.getElementById('dlList');
      const row = document.createElement('div'); row.className = 'dl-item';
      const msg = document.createElement('span'); msg.textContent = 'Release list unavailable right now.';
      const a = document.createElement('a'); a.className = 'cta-text'; a.textContent = 'View releases on GitHub ↗';
      a.href = 'https://github.com/m-sannan/vistle/releases'; a.target = '_blank'; a.rel = 'noopener noreferrer';
      row.append(msg, a); list.replaceChildren(row);
    });

  document.getElementById('fbForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = `Vistle Beta · ${document.getElementById('fbOs').value.trim() || 'OS?'} · Mic: ${document.getElementById('fbMic').value.trim() || '?'} · ${document.getElementById('fbNote').value.trim() || 'no note'}`;
    const msg = document.getElementById('fbMsg');
    try { await navigator.clipboard.writeText(text); msg.textContent = 'Copied to clipboard. Nothing was sent.'; }
    catch { msg.textContent = `Nothing sent. Copy: ${text}`; }
  });
})();
