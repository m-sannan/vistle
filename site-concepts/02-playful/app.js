(() => {
  'use strict';

  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '') || window.innerWidth < 640;
  const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Interactive Whistle brand object
  const whistle = document.getElementById('whistleUnit');
  const whistleHint = document.getElementById('whistleHint');
  const quips = ['MATCHED LOCALLY', 'NO AUDIO SAVED', 'PRESSING KEYS', 'ZERO CLOUD'];
  let blowCount = 0;

  function blow(announce = true) {
    if (!prefersReducedMotion) {
      whistle.classList.remove('is-blowing');
      void whistle.offsetWidth;
      whistle.classList.add('is-blowing');
    }
    if (announce) {
      whistleHint.textContent = quips[blowCount++ % quips.length];
    }
  }
  whistle.addEventListener('click', () => blow(true));
  whistle.addEventListener('mouseenter', () => blow(false));

  // Hardware Shortcut Soundboard
  const PADS = {
    wispr: {
      phrase: '“Hey Wispr”',
      keys: isMac ? ['⌃', '⌥', 'Space'] : ['Ctrl', 'Win', 'Space'],
      outcome: 'Dictation starts → “Pick up coffee beans on the way home.” (Wispr Flow is separate)',
    },
    capture: {
      phrase: '“Capture this”',
      keys: isMac ? ['⌘', '⇧', '5'] : ['Win', 'Shift', 'S'],
      outcome: 'Screenshot tool opens instantly. Keep both hands off the keyboard.',
    },
    find: {
      phrase: '“Find something”',
      keys: isMac ? ['⌘', 'Space'] : ['Alt', 'Space'],
      outcome: 'Launcher pops up ready to search apps, files, or quick commands.',
    },
    mute: {
      phrase: '“Mute me”',
      keys: isMac ? ['⌘', '⇧', 'A'] : ['Ctrl', 'Shift', 'M'],
      outcome: 'Your configured call mute shortcut toggles without hunting for the mic icon.',
    },
  };

  const lcd = document.getElementById('lcdScreen');
  const lcdStatus = document.getElementById('lcdStatus');
  const lcdPhrase = document.getElementById('lcdPhrase');
  const lcdKeys = document.getElementById('lcdKeys');
  const lcdOutcome = document.getElementById('lcdOutcome');
  let padTimer = null;

  function triggerPad(id, animate = true) {
    const p = PADS[id];
    document.querySelectorAll('.pad').forEach((b) => {
      const active = b.dataset.pad === id;
      b.classList.toggle('is-active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    lcdPhrase.textContent = p.phrase;
    lcdKeys.replaceChildren(...p.keys.map((k) => { const e = document.createElement('kbd'); e.textContent = k; return e; }));
    lcdOutcome.textContent = p.outcome;
    clearTimeout(padTimer);
    if (!animate) {
      lcd.classList.remove('is-fired');
      lcdStatus.textContent = '● READY';
      return;
    }
    if (prefersReducedMotion) {
      lcd.classList.add('is-fired');
      lcdStatus.textContent = '● KEYS PRESSED';
      return;
    }
    lcd.classList.remove('is-fired');
    lcdStatus.textContent = '● HEARD';
    padTimer = setTimeout(() => {
      lcd.classList.add('is-fired');
      lcdStatus.textContent = '● KEYS PRESSED';
    }, 180);
  }

  document.querySelectorAll('.pad').forEach((btn) => btn.addEventListener('click', () => triggerPad(btn.dataset.pad, true)));
  triggerPad('wispr', false);

  // Manifest-driven downloads
  if (isMobile) document.getElementById('mobileStrip').hidden = false;
  document.getElementById('copyDeskBtn').addEventListener('click', async () => {
    const out = document.getElementById('copyDeskOut');
    try { await navigator.clipboard.writeText(window.location.href); out.textContent = 'COPIED'; }
    catch { out.textContent = 'COPY URL'; }
  });

  fetch('../shared/releases.json', { cache: 'no-cache' })
    .then((r) => r.json())
    .then((data) => {
      const rel = data.targetRelease;
      document.getElementById('dlSub').textContent = `Vistle ${rel.displayVersion} · Unsigned beta builds.`;
      const grid = document.getElementById('dlGrid');
      const box = document.getElementById('hashBox');
      grid.replaceChildren(); box.replaceChildren();
      const list = [...rel.platforms];
      if (isMac) list.sort((a, b) => (a.id.startsWith('macos') ? -1 : 1) - (b.id.startsWith('macos') ? -1 : 1));
      list.forEach((p) => {
        const mb = p.sizeBytes ? (p.sizeBytes / (1024 * 1024)).toFixed(1) + ' MB' : '';
        const tile = document.createElement('div'); tile.className = 'dl-tile';
        const top = document.createElement('div');
        const h3 = document.createElement('h3'); h3.textContent = p.label;
        const det = document.createElement('p'); det.textContent = `${p.detail} · ${mb} · unsigned`;
        top.append(h3, det);
        const a = document.createElement('a'); a.className = 'btn-black'; a.textContent = p.actionLabel; a.href = p.url; a.rel = 'noopener noreferrer';
        tile.append(top, a); grid.appendChild(tile);
        const h = document.createElement('div'); h.textContent = `${p.filename}: ${p.sha256}`; box.appendChild(h);
      });
      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      if (!isMac && win) document.getElementById('heroDl').href = win.url;
    })
    .catch(() => {
      document.getElementById('dlSub').textContent = 'Could not load release info. Visit GitHub Releases to download.';
    });

  document.getElementById('fbForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = `Vistle Beta · ${document.getElementById('fbOs').value} · Mic: ${document.getElementById('fbMic').value.trim() || 'unspecified'} · ${document.getElementById('fbNote').value.trim() || 'no note'}`;
    const out = document.getElementById('fbOut');
    try { await navigator.clipboard.writeText(text); out.textContent = 'COPIED LOCALLY — NOTHING SENT.'; }
    catch { out.textContent = `NOTHING SENT. COPY: ${text}`; }
  });
})();
