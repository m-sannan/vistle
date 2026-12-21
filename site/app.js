(() => {
  'use strict';

  const PUBLIC_URL = 'https://vistle.pages.dev/';
  const LINKEDIN_URL = 'https://www.linkedin.com/in/mohammedsannan/';
  const SUPPORT_URL = 'https://razorpay.me/@sannan';

  const isMacUA = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const authorEl = document.getElementById('footerAuthor');
  if (authorEl && /^https:\/\//.test(LINKEDIN_URL)) authorEl.href = LINKEDIN_URL;

  const supportEl = document.getElementById('supportLink');
  if (supportEl) {
    if (SUPPORT_URL && /^https:\/\//.test(SUPPORT_URL)) {
      supportEl.href = SUPPORT_URL;
      supportEl.hidden = false;
    } else {
      supportEl.hidden = true;
    }
  }

  let demoOS = isMacUA ? 'mac' : 'win';
  let currentScene = 'wispr';
  let waveTimer = null;
  let seqTimers = [];
  let typeTimer = null;

  const SYM_SET = new Set(['⌃', '⌥', '⌘', '⇧']);
  const SPOKEN_KEY = { '⌃': 'Control', '⌥': 'Option', '⌘': 'Command', '⇧': 'Shift' };
  const spokenShortcut = (labels) => labels.map((l) => SPOKEN_KEY[l] || l).join(' + ');

  const SCENES = {
    wispr: {
      word: '“Hey Wispr”',
      keys: { win: ['Ctrl', 'Win', 'Space'], mac: ['⌃', '⌥', 'Space'] },
      typed: 'Send the deck to Maya before Friday.',
    },
    capture: {
      word: '“Capture this”',
      keys: { win: ['Win', 'Shift', 'S'], mac: ['⌘', '⇧', '5'] },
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
          const scale = 0.24 + mid * (0.4 + Math.random() * 0.56);
          b.style.transform = `scaleY(${scale.toFixed(2)})`;
        });
      }, 80);
    } else if (mode === 'matched') {
      waveWrap.classList.add('is-matched');
      bars.forEach((b, idx) => {
        const mid = 1 - Math.abs(idx - 11.5) / 12;
        b.style.transform = `scaleY(${(0.24 + mid * 0.58).toFixed(2)})`;
      });
    } else {
      bars.forEach((b) => { b.style.transform = 'scaleY(0.24)'; });
    }
  }

  function renderKeycaps(labels) {
    const deck = document.getElementById('kbDeck');
    if (!deck) return [];
    deck.setAttribute('aria-label', `Keyboard shortcut: ${spokenShortcut(labels)}`);
    deck.replaceChildren();
    return labels.map((label) => {
      const k = document.createElement('div');
      k.className = 'keycap' + (label === 'Space' ? ' keycap-wide' : '');
      k.setAttribute('aria-hidden', 'true');
      const top = document.createElement('span');
      top.className = 'key-top';
      const leg = document.createElement('span');
      leg.className = 'key-legend' + (SYM_SET.has(label) ? ' is-sym' : '');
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
    }
  }

  function playScene(name, announce = false) {
    clearAll();
    currentScene = name;
    const sc = SCENES[name];
    const keys = sc.keys[demoOS];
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
    const caps = renderKeycaps(keys);

    if (announce) {
      const live = document.getElementById('stageLiveStatus');
      if (live) live.textContent = `Showing ${sc.word}, pressing ${spokenShortcut(keys)}.`;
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

  function setDemoOS(os) {
    demoOS = os;
    document.querySelectorAll('.os-btn').forEach((b) => {
      const on = b.dataset.os === os;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', String(on));
    });
    window.VistleAnalytics?.track('demo_interaction', { demo_example: currentScene });
    playScene(currentScene, true);
  }
  document.querySelectorAll('.os-btn').forEach((b) => b.addEventListener('click', () => setDemoOS(b.dataset.os)));
  document.querySelectorAll('.os-btn').forEach((b) => {
    const on = b.dataset.os === demoOS;
    b.classList.toggle('is-on', on);
    b.setAttribute('aria-pressed', String(on));
  });

  const tabs = Array.from(document.querySelectorAll('.scene-tab'));
  tabs.forEach((btn, idx) => {
    btn.addEventListener('click', () => {
      window.VistleAnalytics?.track('demo_phrase_selection', { demo_example: btn.dataset.scene });
      playScene(btn.dataset.scene, true);
    });
    btn.addEventListener('keydown', (e) => {
      let nextIdx = -1;
      if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
      else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (e.key === 'Home') nextIdx = 0;
      else if (e.key === 'End') nextIdx = tabs.length - 1;
      if (nextIdx >= 0) {
        e.preventDefault();
        tabs[nextIdx].focus();
        window.VistleAnalytics?.track('demo_phrase_selection', { demo_example: tabs[nextIdx].dataset.scene });
        playScene(tabs[nextIdx].dataset.scene, true);
      }
    });
  });

  document.getElementById('replayStageBtn').addEventListener('click', () => {
    window.VistleAnalytics?.track('demo_replay', { demo_example: currentScene });
    playScene(currentScene, true);
  });
  document.getElementById('saidTrigger').addEventListener('click', () => {
    window.VistleAnalytics?.track('demo_interaction', { demo_example: currentScene });
    document.getElementById('demo').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
    playScene(currentScene, true);
  });
  document.getElementById('heroPlayBtn').addEventListener('click', () => {
    window.VistleAnalytics?.track('demo_interaction', { demo_example: currentScene });
    document.getElementById('demo').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
    playScene(currentScene, true);
  });

  playScene('wispr', false);

  if (isMobile) {
    document.getElementById('heroDownloadBtn').hidden = true;
    document.getElementById('heroCopyLink').hidden = false;
    document.getElementById('mobileBanner').hidden = false;
    if (navigator.share) document.getElementById('mobileShareBtn').hidden = false;
  }

  async function copyDesktopUrl(el) {
    const shareUrl = window.VistleAnalytics?.getPublicShareUrl() || PUBLIC_URL;
    window.VistleAnalytics?.track('desktop_link_copy');
    try { await navigator.clipboard.writeText(shareUrl); el.textContent = 'Link copied.'; }
    catch { el.textContent = 'Copy URL from address bar.'; }
  }
  document.getElementById('heroCopyLink').addEventListener('click', () => copyDesktopUrl(document.getElementById('heroCopyStatus')));
  document.getElementById('copyDesktopLink').addEventListener('click', () => copyDesktopUrl(document.getElementById('copyDesktopNote')));
  document.getElementById('mobileShareBtn').addEventListener('click', () => {
    const shareUrl = window.VistleAnalytics?.getPublicShareUrl() || PUBLIC_URL;
    window.VistleAnalytics?.track('native_share');
    navigator.share?.({ title: 'Vistle', text: 'Trigger Wispr Flow or any desktop shortcut with your voice — runs locally on Mac & Windows, no AI or cloud:', url: shareUrl }).catch(() => {});
  });

  const PLATFORM_MAP = {
    'windows-x64': 'windows-installer',
    'windows-portable': 'windows-portable',
    'macos-arm64': 'mac-arm64',
    'macos-intel': 'mac-intel',
  };

  function bindDownloadTracking(anchor, platformId) {
    const analyticsPlatform = PLATFORM_MAP[platformId];
    if (!anchor || !analyticsPlatform) return;
    anchor.addEventListener('click', () => {
      window.VistleAnalytics?.track('download_request', { platform: analyticsPlatform });
    });
  }

  const ASSIST_COPY = {
    mac: {
      title: 'Downloaded Vistle?',
      steps: ['Open the .dmg', 'Drag Vistle into Applications', 'Allow the required permissions'],
      href: 'install/mac/',
    },
    windows: {
      title: 'Downloaded Vistle?',
      steps: ['Open the installer', 'Review the Windows security prompt', 'Allow microphone access'],
      href: 'install/windows/',
    },
  };

  let assistDismissed = false;
  let assistShown = false;

  function showAssistPanel(kind) {
    const panel = document.getElementById('dlAssistPanel');
    const cfg = ASSIST_COPY[kind];
    if (!panel || !cfg || assistDismissed || assistShown) return;
    assistShown = true;

    const head = document.createElement('div');
    head.className = 'dl-assist-head';
    const h3 = document.createElement('h3');
    h3.textContent = cfg.title;
    const dismissBtn = document.createElement('button');
    dismissBtn.type = 'button';
    dismissBtn.className = 'dl-assist-dismiss';
    dismissBtn.setAttribute('aria-label', 'Dismiss installation steps');
    dismissBtn.textContent = 'Dismiss';
    dismissBtn.addEventListener('click', () => {
      assistDismissed = true;
      panel.hidden = true;
    });
    head.append(h3, dismissBtn);

    const ol = document.createElement('ol');
    ol.className = 'dl-assist-steps';
    cfg.steps.forEach((txt, idx) => {
      const li = document.createElement('li');
      const num = document.createElement('span');
      num.className = 'dl-assist-num';
      num.textContent = `0${idx + 1}`;
      const span = document.createElement('span');
      span.textContent = txt;
      li.append(num, span);
      ol.appendChild(li);
    });

    const link = document.createElement('a');
    link.className = 'btn-ghost';
    link.href = cfg.href;
    link.textContent = 'View installation guide →';
    link.addEventListener('click', () => {
      window.VistleAnalytics?.track('installation_guide_open', { platform: kind });
    });

    panel.replaceChildren(head, ol, link);
    panel.hidden = false;
  }

  function makeHelpLink(kind, shortText) {
    const a = document.createElement('a');
    a.className = 'dl-help-link';
    a.href = kind === 'mac' ? 'install/mac/' : 'install/windows/';
    a.textContent = shortText
      ? 'Having trouble installing? View guide →'
      : kind === 'mac'
        ? 'Seeing ‘Vistle Not Opened’? Here’s how to open it →'
        : 'Seeing ‘Windows protected your PC’? Here’s what to do →';
    a.addEventListener('click', () => {
      window.VistleAnalytics?.track('installation_guide_open', { platform: kind });
    });
    return a;
  }

  fetch('releases.json', { cache: 'no-cache' })
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((data) => {
      const rel = data.targetRelease;
      window.VistleAnalytics?.setReleaseVersion(rel.packageVersion);
      document.getElementById('dlSubtitle').textContent = `Vistle ${rel.displayVersion} · Free and open source (MIT License).`;

      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      const arm = rel.platforms.find((p) => p.id === 'macos-arm64');
      const intel = rel.platforms.find((p) => p.id === 'macos-intel');
      const recommended = isMacUA ? arm : win;

      if (!isMobile && recommended) {
        const cta = document.getElementById('heroDownloadBtn');
        cta.textContent = isMacUA ? 'Download for Mac' : 'Download for Windows';
        cta.href = '#download';
      }

      const mb = (n) => (n ? (n / (1024 * 1024)).toFixed(1) + ' MB' : '');
      const shortSigning = (p) => (p.id.startsWith('macos-') ? 'Ad-hoc signed · not notarized' : 'Unsigned beta');
      const recBox = document.getElementById('dlRecommended');
      recBox.replaceChildren();
      if (isMacUA && arm && intel) {
        const card = document.createElement('div');
        card.className = 'dl-card-main';
        const info = document.createElement('div');
        const h3 = document.createElement('h3'); h3.textContent = 'Vistle for Mac';
        const p = document.createElement('p');
        p.textContent = `macOS 14+ · Apple Silicon (${mb(arm.sizeBytes)}) or Intel (${mb(intel.sizeBytes)})`;
        info.append(h3, p, makeHelpLink('mac', false));
        const actions = document.createElement('div');
        actions.className = 'dl-card-actions';
        [
          { build: arm, cls: 'btn-primary', label: 'Apple Silicon (M1–M4)' },
          { build: intel, cls: 'btn-ghost', label: 'Intel Mac' },
        ].forEach(({ build, cls, label }) => {
          const a = document.createElement('a');
          a.className = cls; a.href = build.url; a.rel = 'noopener noreferrer'; a.textContent = label;
          bindDownloadTracking(a, build.id);
          a.addEventListener('click', () => showAssistPanel('mac'));
          actions.appendChild(a);
        });
        card.append(info, actions);
        recBox.appendChild(card);
      } else if (recommended) {
        const card = document.createElement('div');
        card.className = 'dl-card-main';
        const info = document.createElement('div');
        const h3 = document.createElement('h3'); h3.textContent = recommended.label;
        const p = document.createElement('p');
        p.textContent = `${recommended.detail} · ${mb(recommended.sizeBytes)} · ${shortSigning(recommended)}`;
        info.append(h3, p, makeHelpLink('windows', false));
        const a = document.createElement('a');
        a.className = 'btn-primary'; a.href = recommended.url; a.rel = 'noopener noreferrer'; a.textContent = recommended.actionLabel;
        bindDownloadTracking(a, recommended.id);
        a.addEventListener('click', () => showAssistPanel('windows'));
        card.append(info, a);
        recBox.appendChild(card);
      }

      const altList = isMacUA ? [win] : [arm, intel];
      const altBox = document.getElementById('dlAlts');
      altBox.replaceChildren();
      altList.filter(Boolean).forEach((p) => {
        const kind = p.id.startsWith('macos-') ? 'mac' : 'windows';
        const row = document.createElement('div');
        row.className = 'dl-alt';
        const info = document.createElement('div');
        info.className = 'dl-alt-stack';
        const st = document.createElement('strong'); st.textContent = p.label;
        const sp = document.createElement('span'); sp.textContent = `${mb(p.sizeBytes)} · ${shortSigning(p)}`;
        info.append(st, sp, makeHelpLink(kind, true));
        const a = document.createElement('a');
        a.href = p.url; a.rel = 'noopener noreferrer'; a.textContent = 'Download';
        bindDownloadTracking(a, p.id);
        a.addEventListener('click', () => showAssistPanel(kind));
        row.append(info, a);
        altBox.appendChild(row);
      });
    })
    .catch(() => {
      document.getElementById('dlSubtitle').textContent = 'Check GitHub Releases for current builds.';
    });
})();
