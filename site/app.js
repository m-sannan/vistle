(() => {
  'use strict';

  // Production configuration (set SUPPORT_URL only once an approved Razorpay Payment Page exists).
  const PUBLIC_URL = 'https://vistle.pages.dev/';
  const LINKEDIN_URL = 'https://www.linkedin.com/in/mohammedsannan/';
  const SUPPORT_URL = '';

  const isMacUA = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Wire configurable LinkedIn & optional Razorpay Support URLs
  const linkedinIds = ['founderLinkedIn', 'footerLinkedIn', 'footerAuthor'];
  if (LINKEDIN_URL && /^https:\/\//.test(LINKEDIN_URL)) {
    linkedinIds.forEach((id) => {
      const el = document.getElementById(id);
      if (el) { el.href = LINKEDIN_URL; el.hidden = false; }
    });
  } else {
    linkedinIds.forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    });
  }

  const supportEl = document.getElementById('supportLink');
  const supportHelper = document.getElementById('supportHelper');
  if (SUPPORT_URL && /^https:\/\//.test(SUPPORT_URL)) {
    if (supportEl) { supportEl.href = SUPPORT_URL; supportEl.hidden = false; }
    if (supportHelper) supportHelper.hidden = false;
  } else {
    if (supportEl) supportEl.hidden = true;
    if (supportHelper) supportHelper.hidden = true;
  }

  let demoOS = isMacUA ? 'mac' : 'win';
  let currentScene = 'capture';
  let seqTimers = [];
  let waveTimer = null;
  let typeTimer = null;

  const SCENES = {
    capture: {
      phrase: '“Capture this”',
      keys: { win: ['Win', 'Shift', 'S'], mac: ['⌘', '⇧', '5'] },
      announce: 'Capture this triggers the screenshot shortcut and selects a screen area.',
    },
    mute: {
      phrase: '“Mute me”',
      keys: { win: ['Ctrl', 'Shift', 'M'], mac: ['⌘', '⇧', 'A'] },
      announce: 'Mute me triggers your configured call mute shortcut.',
    },
    find: {
      phrase: '“Find something”',
      keys: { win: ['Alt', 'Space'], mac: ['⌘', 'Space'] },
      announce: 'Find something opens your system search or launcher.',
    },
    wispr: {
      phrase: '“Hey Wispr”',
      keys: { win: ['Ctrl', 'Win', 'Space'], mac: ['⌃', '⌥', 'Space'] },
      typed: 'Send the revised schedule before Friday.',
      announce: 'Hey Wispr opens Wispr Flow (separate app) and starts dictation.',
    },
  };

  // Build waveform bars
  const waveform = document.getElementById('waveform');
  const bars = [];
  for (let i = 0; i < 14; i++) {
    const b = document.createElement('span');
    b.className = 'w-bar';
    waveform.appendChild(b);
    bars.push(b);
  }

  function clearAll() {
    seqTimers.forEach(clearTimeout);
    seqTimers = [];
    clearInterval(waveTimer);
    clearInterval(typeTimer);
  }

  function setWave(mode) {
    clearInterval(waveTimer);
    if (mode === 'listen') {
      waveTimer = setInterval(() => {
        bars.forEach((b, i) => {
          const mid = 1 - Math.abs(i - 6.5) / 7;
          b.style.height = Math.round(6 + mid * (10 + Math.random() * 12)) + 'px';
        });
      }, 95);
    } else if (mode === 'done') {
      bars.forEach((b, i) => {
        const mid = 1 - Math.abs(i - 6.5) / 7;
        b.style.height = Math.round(6 + mid * 14) + 'px';
      });
    } else {
      bars.forEach((b) => { b.style.height = '6px'; });
    }
  }

  function renderKeys(labels) {
    const deck = document.getElementById('kbDeck');
    deck.setAttribute('aria-label', `Keyboard shortcut: ${labels.join(' plus ')}`);
    deck.replaceChildren();
    return labels.map((label) => {
      const k = document.createElement('span');
      k.className = 'keycap' + (label === 'Space' ? ' is-wide' : '');
      k.setAttribute('aria-hidden', 'true');
      k.textContent = label;
      deck.appendChild(k);
      return k;
    });
  }

  function resetOutcomes() {
    document.getElementById('captureSelection').classList.remove('is-on');
    document.getElementById('captureShutter').classList.remove('is-flash');
    document.getElementById('captureToast').classList.remove('is-on');
    document.getElementById('captureState').textContent = 'Standby';
    document.getElementById('captureState').classList.remove('is-live');

    document.getElementById('micBadge').classList.remove('is-muted');
    document.getElementById('micText').textContent = 'Microphone active';
    document.getElementById('muteState').textContent = 'Configured shortcut';
    document.getElementById('muteState').classList.remove('is-live');

    document.getElementById('findBar').classList.remove('is-on');
    document.getElementById('findHits').classList.remove('is-on');
    document.getElementById('findQuery').textContent = 'Search apps and files…';
    document.getElementById('findState').textContent = 'Closed';
    document.getElementById('findState').classList.remove('is-live');

    document.getElementById('wisprText').textContent = '';
    document.getElementById('wisprPill').classList.remove('is-on');
    document.getElementById('wisprPill').textContent = 'Wispr Flow · Ready';
    document.getElementById('wisprState').textContent = 'Idle';
    document.getElementById('wisprState').classList.remove('is-live');
  }

  function fireOutcome(name) {
    if (name === 'capture') {
      const sel = document.getElementById('captureSelection');
      const shut = document.getElementById('captureShutter');
      const toast = document.getElementById('captureToast');
      sel.classList.add('is-on');
      if (!reduced) {
        shut.classList.remove('is-flash');
        void shut.offsetWidth;
        shut.classList.add('is-flash');
      }
      seqTimers.push(setTimeout(() => toast.classList.add('is-on'), reduced ? 0 : 180));
      const st = document.getElementById('captureState');
      st.textContent = 'Captured'; st.classList.add('is-live');
    } else if (name === 'mute') {
      document.getElementById('micBadge').classList.add('is-muted');
      document.getElementById('micText').textContent = 'Microphone muted';
      const st = document.getElementById('muteState');
      st.textContent = 'Muted'; st.classList.add('is-live');
    } else if (name === 'find') {
      document.getElementById('findBar').classList.add('is-on');
      document.getElementById('findHits').classList.add('is-on');
      document.getElementById('findQuery').textContent = 'Calendar';
      const st = document.getElementById('findState');
      st.textContent = 'Open'; st.classList.add('is-live');
    } else if (name === 'wispr') {
      const pill = document.getElementById('wisprPill');
      const st = document.getElementById('wisprState');
      const out = document.getElementById('wisprText');
      pill.classList.add('is-on'); pill.textContent = 'Wispr Flow · Dictating';
      st.textContent = 'Active'; st.classList.add('is-live');
      const full = SCENES.wispr.typed;
      if (reduced) { out.textContent = full; return; }
      let idx = 0;
      typeTimer = setInterval(() => {
        out.textContent = full.slice(0, ++idx);
        if (idx >= full.length) clearInterval(typeTimer);
      }, 28);
    }
  }

  function playScene(name, userTriggered = false) {
    clearAll();
    currentScene = name;
    const sc = SCENES[name];
    const consoleEl = document.getElementById('console');
    const statusEl = document.getElementById('consoleStatus');
    const liveEl = document.getElementById('demoLive');

    document.querySelectorAll('.pad').forEach((p) => {
      const active = p.dataset.scene === name;
      p.classList.toggle('is-active', active);
      p.setAttribute('aria-selected', String(active));
      p.tabIndex = active ? 0 : -1;
    });
    document.querySelectorAll('.mini-panel').forEach((p) => {
      p.classList.toggle('is-active', p.dataset.panel === name);
    });

    document.getElementById('voicePhrase').textContent = sc.phrase;
    resetOutcomes();
    const caps = renderKeys(sc.keys[demoOS]);
    consoleEl.classList.remove('is-listening', 'is-done');

    if (userTriggered) liveEl.textContent = sc.announce;

    if (reduced) {
      statusEl.textContent = 'DONE';
      consoleEl.classList.add('is-done');
      setWave('done');
      caps.forEach((c) => c.classList.add('is-down'));
      fireOutcome(name);
      return;
    }

    statusEl.textContent = 'LISTENING';
    consoleEl.classList.add('is-listening');
    setWave('listen');

    seqTimers.push(setTimeout(() => {
      statusEl.textContent = 'KEYS PRESSED';
      consoleEl.classList.remove('is-listening');
      consoleEl.classList.add('is-done');
      setWave('done');
      caps.forEach((c, idx) => seqTimers.push(setTimeout(() => c.classList.add('is-down'), idx * 80)));
      seqTimers.push(setTimeout(() => fireOutcome(name), 280));
    }, 820));
  }

  function setDemoOS(os) {
    demoOS = os;
    document.querySelectorAll('.os-btn').forEach((b) => {
      const on = b.dataset.os === os;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', String(on));
    });
    playScene(currentScene, true);
  }
  document.querySelectorAll('.os-btn').forEach((b) => b.addEventListener('click', () => setDemoOS(b.dataset.os)));
  document.querySelectorAll('.os-btn').forEach((b) => {
    const on = b.dataset.os === demoOS;
    b.classList.toggle('is-on', on);
    b.setAttribute('aria-pressed', String(on));
  });

  const tabs = Array.from(document.querySelectorAll('.pad'));
  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => playScene(tab.dataset.scene, true));
    tab.addEventListener('keydown', (e) => {
      let next = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (idx + 1) % tabs.length;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (idx - 1 + tabs.length) % tabs.length;
      if (e.key === 'Home') next = 0;
      if (e.key === 'End') next = tabs.length - 1;
      if (next !== null) {
        e.preventDefault();
        tabs[next].focus();
        playScene(tabs[next].dataset.scene, true);
      }
    });
  });

  document.getElementById('whistleTrigger').addEventListener('click', () => playScene(currentScene, true));
  document.getElementById('saidTrigger').addEventListener('click', () => {
    document.getElementById('demo').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
    playScene(currentScene, true);
  });
  document.getElementById('heroTryBtn').addEventListener('click', () => {
    document.getElementById('demo').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
    playScene(currentScene, true);
  });

  playScene('capture', false);

  // Mobile copy/share controls (uses current public origin/URL)
  if (isMobile) {
    document.getElementById('heroPrimaryCta').hidden = true;
    document.getElementById('heroCopyLink').hidden = false;
    document.getElementById('mobileDlNote').hidden = false;
    if (navigator.share) document.getElementById('mobileShareBtn').hidden = false;
  }

  async function copyDesktopUrl(targetEl) {
    try {
      await navigator.clipboard.writeText(PUBLIC_URL);
      targetEl.textContent = 'Link copied.';
    } catch {
      targetEl.textContent = 'Copy URL from address bar.';
    }
  }
  document.getElementById('heroCopyLink').addEventListener('click', () => copyDesktopUrl(document.getElementById('heroCopyStatus')));
  document.getElementById('mobileCopyBtn').addEventListener('click', () => copyDesktopUrl(document.getElementById('mobileCopyStatus')));
  document.getElementById('mobileShareBtn').addEventListener('click', () => {
    navigator.share?.({ title: 'Vistle', text: 'Some shortcuts are easier said than done.', url: PUBLIC_URL }).catch(() => {});
  });

  // Production release metadata
  fetch('releases.json', { cache: 'no-cache' })
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((data) => {
      const rel = data.targetRelease;
      document.getElementById('dlMeta').textContent = `Vistle ${rel.displayVersion} · Free and open source.`;

      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      const arm = rel.platforms.find((p) => p.id === 'macos-arm64');
      const intel = rel.platforms.find((p) => p.id === 'macos-intel');
      const recommended = isMacUA ? arm : win;

      if (!isMobile && recommended) {
        const cta = document.getElementById('heroPrimaryCta');
        cta.textContent = isMacUA ? 'Download for Mac' : 'Download for Windows';
        // Always route through #download so visitors see the unsigned notice before downloading.
        cta.href = '#download';
      }

      const mb = (n) => (n ? (n / (1024 * 1024)).toFixed(1) + ' MB' : '');
      const shortSigning = (p) => (p.id.startsWith('macos-') ? 'Ad-hoc signed · not notarized' : 'Unsigned beta');
      const recBox = document.getElementById('dlRecommended');
      recBox.replaceChildren();
      if (isMacUA && arm && intel) {
        // Never guess Apple Silicon vs Intel on Mac; offer both explicitly.
        const card = document.createElement('div');
        card.className = 'dl-card-main';
        const info = document.createElement('div');
        const h3 = document.createElement('h3');
        h3.textContent = 'Vistle for Mac';
        const p = document.createElement('p');
        p.textContent = `macOS 14 Sonoma or later · Apple Silicon (${mb(arm.sizeBytes)}) or Intel (${mb(intel.sizeBytes)}) · not notarized`;
        info.append(h3, p);
        const actions = document.createElement('div');
        actions.className = 'dl-card-actions';
        [
          { build: arm, cls: 'btn btn-primary', label: 'Apple Silicon (M1–M4)' },
          { build: intel, cls: 'btn btn-secondary', label: 'Intel Mac' },
        ].forEach(({ build, cls, label }) => {
          const a = document.createElement('a');
          a.className = cls;
          a.href = build.url;
          a.rel = 'noopener noreferrer';
          a.textContent = label;
          actions.appendChild(a);
        });
        card.append(info, actions);
        recBox.appendChild(card);
      } else if (recommended) {
        const card = document.createElement('div');
        card.className = 'dl-card-main';
        const info = document.createElement('div');
        const h3 = document.createElement('h3');
        h3.textContent = `${recommended.label} (Recommended)`;
        const p = document.createElement('p');
        p.textContent = `${recommended.detail} · ${mb(recommended.sizeBytes)} · ${recommended.signing}`;
        info.append(h3, p);
        const a = document.createElement('a');
        a.className = 'btn btn-primary';
        a.href = recommended.url;
        a.rel = 'noopener noreferrer';
        a.textContent = recommended.actionLabel;
        card.append(info, a);
        recBox.appendChild(card);
      }

      const altList = isMacUA ? [win] : [arm, intel];
      const altBox = document.getElementById('dlAlts');
      altBox.replaceChildren();
      altList.filter(Boolean).forEach((p) => {
        const row = document.createElement('div');
        row.className = 'dl-alt';
        const info = document.createElement('div');
        const st = document.createElement('strong'); st.textContent = p.label;
        const sp = document.createElement('span'); sp.textContent = `${mb(p.sizeBytes)} · ${shortSigning(p)}`;
        info.append(st, sp);
        const a = document.createElement('a');
        a.href = p.url;
        a.rel = 'noopener noreferrer';
        a.textContent = 'Download';
        row.append(info, a);
        altBox.appendChild(row);
      });
    })
    .catch(() => {
      document.getElementById('dlMeta').textContent = 'Check GitHub Releases for current builds.';
    });
})();
