(() => {
  'use strict';

  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '') || window.innerWidth < 640;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const SCENES = {
    wispr: {
      word: '“Hey Wispr”',
      keys: isMac ? ['⌃', '⌥', 'Space'] : ['Ctrl', 'Win', 'Space'],
      typed: 'Send the deck to Maya before Friday.',
    },
    capture: {
      word: '“Capture this”',
      keys: isMac ? ['⌘', '⇧', '5'] : ['Win', 'Shift', 'S'],
    },
    find: {
      word: '“Find something”',
      keys: isMac ? ['⌘', 'Space'] : ['Alt', 'Space'],
    },
    mute: {
      word: '“Mute me”',
      keys: isMac ? ['⌘', '⇧', 'A'] : ['Ctrl', 'Shift', 'M'],
    },
  };

  // Build waveform bars
  const waveWrap = document.getElementById('waveWrap');
  const bars = [];
  if (waveWrap) {
    for (let i = 0; i < 24; i++) {
      const b = document.createElement('span');
      b.className = 'wave-bar';
      waveWrap.appendChild(b);
      bars.push(b);
    }
  }

  let waveTimer = null;
  let seqTimers = [];
  let typeTimer = null;
  let currentScene = 'wispr';

  function clearAll() {
    seqTimers.forEach(clearTimeout);
    seqTimers = [];
    clearInterval(waveTimer);
    clearInterval(typeTimer);
  }

  function setWave(mode) {
    if (!waveWrap) return;
    waveWrap.classList.remove('is-speaking', 'is-matched');
    clearInterval(waveTimer);
    if (mode === 'speaking') {
      waveWrap.classList.add('is-speaking');
      waveTimer = setInterval(() => {
        bars.forEach((b, idx) => {
          const mid = 1 - Math.abs(idx - 11.5) / 12;
          b.style.height = Math.round(8 + mid * (14 + Math.random() * 20)) + 'px';
        });
      }, 95);
    } else if (mode === 'matched') {
      waveWrap.classList.add('is-matched');
      bars.forEach((b, idx) => {
        const mid = 1 - Math.abs(idx - 11.5) / 12;
        b.style.height = Math.round(8 + mid * 20) + 'px';
      });
    } else {
      bars.forEach((b) => { b.style.height = '8px'; });
    }
  }

  function renderKeycaps(labels) {
    const deck = document.getElementById('kbDeck');
    if (!deck) return [];
    deck.setAttribute('aria-label', `Keyboard shortcut: ${labels.join(' + ')}`);
    deck.replaceChildren();
    return labels.map((label) => {
      const k = document.createElement('div');
      k.className = 'keycap' + (label === 'Space' ? ' keycap-wide' : '');
      k.setAttribute('aria-hidden', 'true');
      const top = document.createElement('span');
      top.className = 'key-top';
      const leg = document.createElement('span');
      leg.className = 'key-legend';
      leg.textContent = label;
      top.appendChild(leg);
      k.appendChild(top);
      deck.appendChild(k);
      return k;
    });
  }

  function resetOutcomes() {
    document.getElementById('typedText').textContent = '';
    document.getElementById('flowPill').classList.remove('is-live');
    document.querySelector('.flow-label').textContent = 'Wispr Flow · Ready';
    document.getElementById('captureFrame').classList.remove('is-snapped');
    document.getElementById('launcherBar').classList.remove('is-open');
    document.getElementById('launcherResults').classList.remove('is-open');
    document.getElementById('launcherText').textContent = 'Search apps and files…';
    document.getElementById('callMicRing').classList.remove('is-muted');
    document.getElementById('callMicLabel').textContent = 'Mic On';
    document.getElementById('callStatus').textContent = 'Say “Mute me” to toggle your mute shortcut.';
  }

  function runOutcome(name) {
    if (name === 'wispr') {
      const pill = document.getElementById('flowPill');
      const label = document.querySelector('.flow-label');
      const target = document.getElementById('typedText');
      pill.classList.add('is-live');
      label.textContent = 'Wispr Flow · Dictating';
      const full = SCENES.wispr.typed;
      if (reduced) { target.textContent = full; return; }
      let i = 0;
      typeTimer = setInterval(() => {
        target.textContent = full.slice(0, ++i);
        if (i >= full.length) clearInterval(typeTimer);
      }, 28);
    } else if (name === 'capture') {
      document.getElementById('captureFrame').classList.add('is-snapped');
    } else if (name === 'find') {
      document.getElementById('launcherBar').classList.add('is-open');
      document.getElementById('launcherResults').classList.add('is-open');
      document.getElementById('launcherText').textContent = 'Figma';
    } else if (name === 'mute') {
      document.getElementById('callMicRing').classList.add('is-muted');
      document.getElementById('callMicLabel').textContent = 'Muted';
      document.getElementById('callStatus').textContent = 'Global mute shortcut triggered.';
    }
  }

  function playScene(name, announce = false) {
    clearAll();
    currentScene = name;
    const sc = SCENES[name];
    document.querySelectorAll('.scene-tab').forEach((t) => {
      const active = t.dataset.scene === name;
      t.setAttribute('aria-selected', String(active));
      t.tabIndex = active ? 0 : -1;
    });
    document.querySelectorAll('.outcome-panel').forEach((p) => {
      const active = p.dataset.panel === name;
      p.classList.toggle('is-active', active);
      p.hidden = !active;
    });
    document.getElementById('phraseWord').textContent = sc.word;
    const cue = document.getElementById('phraseCue');
    resetOutcomes();
    const caps = renderKeycaps(sc.keys);

    if (announce) {
      const live = document.getElementById('stageLiveStatus');
      if (live) live.textContent = `Showing ${sc.word}, pressing ${sc.keys.join(' + ')}.`;
    }

    if (reduced) {
      cue.textContent = 'Matched locally';
      setWave('matched');
      caps.forEach((c) => c.classList.add('is-down'));
      runOutcome(name);
      return;
    }

    cue.textContent = 'Speaking phrase…';
    setWave('speaking');
    seqTimers.push(setTimeout(() => {
      cue.textContent = 'Pressing shortcut';
      setWave('matched');
      caps.forEach((c, idx) => seqTimers.push(setTimeout(() => c.classList.add('is-down'), idx * 80)));
      seqTimers.push(setTimeout(() => runOutcome(name), 260));
    }, 680));
  }

  const tabs = Array.from(document.querySelectorAll('.scene-tab'));
  tabs.forEach((btn, idx) => {
    btn.addEventListener('click', () => playScene(btn.dataset.scene, true));
    btn.addEventListener('keydown', (e) => {
      let nextIdx = -1;
      if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
      else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (e.key === 'Home') nextIdx = 0;
      else if (e.key === 'End') nextIdx = tabs.length - 1;
      if (nextIdx >= 0) {
        e.preventDefault();
        tabs[nextIdx].focus();
        playScene(tabs[nextIdx].dataset.scene, true);
      }
    });
  });
  document.getElementById('replayStageBtn').addEventListener('click', () => playScene(currentScene, true));
  document.getElementById('heroPlayBtn').addEventListener('click', () => {
    document.getElementById('demo').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
    playScene(currentScene, true);
  });

  // Start once on load
  playScene('wispr', false);

  // Manifest-driven downloads
  if (isMobile) document.getElementById('mobileBanner').hidden = false;
  document.getElementById('copyDesktopLink').addEventListener('click', async () => {
    const note = document.getElementById('copyDesktopNote');
    try { await navigator.clipboard.writeText(window.location.href); note.textContent = 'Link copied.'; }
    catch { note.textContent = 'Copy URL from address bar.'; }
  });

  fetch('../shared/releases.json', { cache: 'no-cache' })
    .then((r) => r.json())
    .then((data) => {
      const rel = data.targetRelease;
      document.getElementById('dlSubtitle').textContent = `Vistle ${rel.displayVersion} · Free and open source.`;
      const cards = document.getElementById('dlCards');
      const list = document.getElementById('checksumList');
      cards.replaceChildren();
      list.replaceChildren();

      const ordered = [...rel.platforms];
      if (isMac) ordered.sort((a, b) => (a.id.startsWith('macos') ? -1 : 1) - (b.id.startsWith('macos') ? -1 : 1));

      ordered.forEach((p) => {
        const mb = p.sizeBytes ? (p.sizeBytes / (1024 * 1024)).toFixed(1) + ' MB' : '';
        const card = document.createElement('article');
        card.className = 'dl-card';
        const top = document.createElement('div');
        const h3 = document.createElement('h3'); h3.textContent = p.label;
        const det = document.createElement('p'); det.textContent = p.detail;
        const meta = document.createElement('div'); meta.className = 'dl-meta';
        meta.textContent = [mb, p.signing.includes('not notarized') ? 'Unsigned / not notarized' : 'Unsigned beta'].filter(Boolean).join(' · ');
        top.append(h3, det, meta);
        const a = document.createElement('a');
        a.className = 'btn-primary';
        a.textContent = p.actionLabel;
        a.href = p.url;
        a.rel = 'noopener noreferrer';
        card.append(top, a);
        cards.appendChild(card);

        const row = document.createElement('div');
        row.textContent = `${p.filename}: ${p.sha256}`;
        list.appendChild(row);
      });

      const heroBtn = document.getElementById('heroDownloadBtn');
      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      if (!isMac && win) { heroBtn.textContent = 'Download for Windows'; heroBtn.href = win.url; }
      else if (isMac) { heroBtn.textContent = 'Choose Mac build'; heroBtn.href = '#download'; }
    })
    .catch(() => {
      document.getElementById('dlSubtitle').textContent = 'Unable to load release list right now. Check GitHub Releases directly.';
    });

  // Feedback copy
  document.getElementById('fbForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const os = document.getElementById('fbOs').value;
    const mic = document.getElementById('fbMic').value.trim() || 'unspecified';
    const note = document.getElementById('fbNote').value.trim() || 'none';
    const text = `Vistle Beta Feedback · ${os} · Mic: ${mic} · Note: ${note}`;
    const st = document.getElementById('fbStatus');
    try { await navigator.clipboard.writeText(text); st.textContent = 'Copied to clipboard — nothing was sent.'; }
    catch { st.textContent = `Nothing sent. Copy: ${text}`; }
  });
})();
