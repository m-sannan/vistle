(() => {
  'use strict';

  const S = window.VistleScroll;
  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isWindows = /Win/i.test(navigator.platform || navigator.userAgent || '');
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. Start single rAF scroll loop + reveal observer
  S.startScroll();
  S.watchReveals(document);

  // Global top progress bar
  const progressBar = document.getElementById('scrollProgress');
  if (progressBar) {
    let lastProg = -1;
    S.onFrame(() => {
      const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const prog = S.clamp(window.scrollY / docH);
      if (Math.abs(prog - lastProg) < 0.0004) return;
      lastProg = prog;
      progressBar.style.transform = `scaleX(${prog})`;
    });
  }

  // 2. Layered parallax hero (Scrolltide patterns/layers.md)
  const heroStage = document.getElementById('hero');
  if (heroStage) {
    const arcs = heroStage.querySelector('[data-layer="arcs"]');
    const copy = heroStage.querySelector('[data-layer="copy"]');
    const win = heroStage.querySelector('[data-layer="window"]');

    S.drive(heroStage, (p) => {
      const copyOut = S.smoothstep(S.range(p, 0.14, 0.58));
      const winRise = S.easeOutCubic(S.range(p, 0.05, 0.72));

      if (arcs) {
        arcs.style.transform = `translate3d(0, ${S.lerp(0, -10, p)}svh, 0) scale(${S.lerp(1, 1.18, p)})`;
      }
      if (copy) {
        copy.style.transform = `translate3d(0, ${S.lerp(0, -16, copyOut)}svh, 0)`;
        copy.style.opacity = String(1 - S.range(p, 0.22, 0.62));
      }
      if (win) {
        const y = S.lerp(62, 0, winRise);
        const sc = S.lerp(0.88, 1, winRise);
        const op = S.clamp(S.range(p, 0.02, 0.26));
        win.style.transform = `translate3d(0, ${y}svh, 0) scale(${sc})`;
        win.style.opacity = String(op);
      }
    });
  }

  // 3. Pinned self-drawing acoustic signal path (Scrolltide patterns/drawn.md)
  const filmStage = document.getElementById('pipeline');
  if (filmStage) {
    const legs = Array.from(filmStage.querySelectorAll('.drawn-legs path'));
    const nodes = Array.from(filmStage.querySelectorAll('.pipeline-nodes circle'));
    const rider = document.getElementById('pathRider');
    const mfccCounter = document.getElementById('mfccCounter');
    const stepCounter = document.getElementById('stepCounter');
    const filmStepIndex = document.getElementById('filmStepIndex');
    const filmStepTitle = document.getElementById('filmStepTitle');
    const filmStepBody = document.getElementById('filmStepBody');
    const filmKeycaps = document.getElementById('filmKeycaps');
    const stepBars = Array.from(filmStage.querySelectorAll('.step-bars i'));
    const apron = document.getElementById('filmApron');

    if (filmKeycaps && isMac) {
      filmKeycaps.innerHTML =
        '<kbd class="keycap-md" aria-label="Control">⌃</kbd><kbd class="keycap-md" aria-label="Option">⌥</kbd><kbd class="keycap-md">Space</kbd>';
    }

    const STEPS = [
      {
        index: '01',
        title: 'Speak your phrase',
        body: 'Audio enters a volatile memory buffer in 32 ms chunks. Nothing is written to disk or sent over the network.',
      },
      {
        index: '02',
        title: 'Segment from room noise',
        body: 'An adaptive loudness gate trims dead air and isolates the exact spoken phrase.',
      },
      {
        index: '03',
        title: 'Match locally in memory',
        body: '39-D MFCC features are compared against your three saved takes—and any soundalikes you chose to ignore.',
      },
      {
        index: '04',
        title: 'Press the shortcut',
        body: 'When it matches, Vistle presses your chosen keys and pauses while your dictation app runs.',
      },
    ];

    let activeStep = -1;

    S.drive(filmStage, (p) => {
      // 0.04..0.82 draws the 4 legs; 0.80..1.0 lifts the dark-ink apron cleanly
      const u = S.range(p, 0.04, 0.82) * legs.length;
      const stepIdx = S.clamp(Math.floor(u), 0, legs.length - 1);

      legs.forEach((path, i) => {
        const k = S.easeOutCubic(S.clamp(u - i));
        path.style.strokeDashoffset = String(1 - k);
        if (i === stepIdx && rider) {
          const pt = path.getPointAtLength(path.getTotalLength() * k);
          rider.setAttribute('transform', `translate(${pt.x} ${pt.y})`);
        }
      });

      nodes.forEach((circle, i) => {
        const reached = u >= i - 0.04;
        circle.classList.toggle('is-reached', reached);
        if (i === nodes.length - 1) {
          circle.classList.toggle('is-final', true);
        }
      });

      if (mfccCounter) {
        const dims = Math.round(S.easeOutCubic(S.clamp(u / 3)) * 39);
        mfccCounter.textContent = String(dims);
      }

      if (filmKeycaps) {
        filmKeycaps.classList.toggle('is-fired', u >= 3.72);
      }

      if (apron) {
        const lift = S.smoothstep(S.range(p, 0.83, 1.0));
        apron.style.transform = `translate3d(0, ${-lift * 100}svh, 0)`;
      }

      if (stepIdx !== activeStep) {
        activeStep = stepIdx;
        const st = STEPS[stepIdx];
        if (stepCounter) stepCounter.textContent = `${st.index} / 04`;
        if (filmStepIndex) filmStepIndex.textContent = st.index;
        if (filmStepTitle) filmStepTitle.textContent = st.title;
        if (filmStepBody) filmStepBody.textContent = st.body;
        stepBars.forEach((bar, i) => {
          bar.classList.toggle('is-active', i === stepIdx);
          bar.classList.toggle('is-done', i < stepIdx);
        });
      }
    });
  }

  // 4. Interactive phrase playground (browser-only; never touches microphone)
  const PRESETS = {
    wispr: {
      phrase: '“Hey Wispr”',
      keys: isMac ? ['⌃', '⌥', 'Space'] : ['Ctrl', 'Win', 'Space'],
      action: 'Dictation shortcut pressed',
    },
    snap: {
      phrase: '“Snap this”',
      keys: isMac ? ['⌘', '⇧', '5'] : ['Win', 'Shift', 'S'],
      action: 'Screenshot shortcut pressed',
    },
    find: {
      phrase: '“Find it”',
      keys: isMac ? ['⌘', 'Space'] : ['Alt', 'Space'],
      action: 'Launcher shortcut pressed',
    },
  };

  const cardEl = document.querySelector('.trigger-card');
  const stageStatus = document.getElementById('stageStatus');
  const demoBtn = document.getElementById('replayDemo');
  const demoText = demoBtn?.querySelector('.trigger-label');
  const demoCaps = document.getElementById('demoKeycaps');
  let activePreset = 'wispr';
  let timers = [];

  function clearTimers() {
    timers.forEach(clearTimeout);
    timers = [];
  }

  const SYMBOL_NAMES = { '⌃': 'Control', '⌥': 'Option', '⌘': 'Command', '⇧': 'Shift' };

  function renderPreset(key) {
    const p = PRESETS[key] || PRESETS.wispr;
    activePreset = key;
    if (demoText) demoText.textContent = p.phrase;
    if (demoCaps) {
      demoCaps.replaceChildren();
      p.keys.forEach((label) => {
        const kbd = document.createElement('kbd');
        kbd.className = 'keycap-lg';
        kbd.textContent = label;
        if (SYMBOL_NAMES[label]) kbd.setAttribute('aria-label', SYMBOL_NAMES[label]);
        demoCaps.appendChild(kbd);
      });
    }
    if (cardEl) cardEl.classList.remove('is-listening', 'is-matched');
    if (stageStatus) stageStatus.textContent = 'Ready — click to preview';
    document.querySelectorAll('[data-preset]').forEach((btn) => {
      btn.setAttribute('aria-pressed', String(btn.dataset.preset === key));
    });
  }

  function playExample() {
    if (!cardEl || !demoCaps) return;
    clearTimers();
    const p = PRESETS[activePreset] || PRESETS.wispr;
    const caps = Array.from(demoCaps.querySelectorAll('kbd'));

    cardEl.classList.remove('is-listening', 'is-matched');
    caps.forEach((k) => k.classList.remove('is-pressed'));

    if (prefersReduced) {
      cardEl.classList.add('is-matched');
      caps.forEach((k) => k.classList.add('is-pressed'));
      if (stageStatus) stageStatus.textContent = `Matched · ${p.action}`;
      return;
    }

    cardEl.classList.add('is-listening');
    if (stageStatus) stageStatus.textContent = `Listening for ${p.phrase}…`;
    timers.push(
      setTimeout(() => {
        cardEl.classList.remove('is-listening');
        cardEl.classList.add('is-matched');
        if (stageStatus) stageStatus.textContent = `Matched · ${p.action}`;
        caps.forEach((cap, idx) => {
          timers.push(setTimeout(() => cap.classList.add('is-pressed'), idx * 80));
        });
      }, 600),
    );
  }

  renderPreset('wispr');
  if (demoBtn) demoBtn.addEventListener('click', playExample);
  document.querySelectorAll('[data-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      clearTimers();
      renderPreset(btn.dataset.preset);
      playExample();
    });
  });

  // Real screenshot switcher
  const heroShot = document.getElementById('heroShot');
  document.querySelectorAll('[data-shot]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const mode = btn.dataset.shot;
      document.querySelectorAll('[data-shot]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b === btn));
      });
      if (!heroShot) return;
      if (mode === 'soundalike') {
        heroShot.src = 'assets/sound-test.png';
        heroShot.alt =
          'Vistle desktop window showing a false trigger caught in Test mode with an Ignore soundalike button.';
      } else {
        heroShot.src = 'assets/sound-pass.png';
        heroShot.alt =
          'Vistle desktop window showing a completed dry run for Hey Wispr with 3 of 3 heard and 0 false triggers.';
      }
    });
  });

  // 5. Release-aware Downloads (Windows + Mac Apple Silicon primary, Intel subtle)
  const releaseSummary = document.getElementById('releaseSummary');
  const primaryGrid = document.getElementById('primaryPlatforms');
  const secondaryBox = document.getElementById('secondaryPlatform');
  const previewBox = document.getElementById('existingPreviewBox');
  const heroPrimaryBtn = document.getElementById('heroPrimaryBtn');

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return '';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function isVerifiedAsset(p) {
    return (
      p &&
      p.published === true &&
      typeof p.url === 'string' &&
      p.url.startsWith('https://') &&
      typeof p.sha256 === 'string' &&
      /^[a-f0-9]{64}$/i.test(p.sha256)
    );
  }

  function renderManifest(data) {
    const rel = data.targetRelease;
    if (releaseSummary) {
      releaseSummary.textContent = `${data.product} · ${rel.displayVersion}. Every published download lists its exact signing status and SHA-256 checksum.`;
    }

    const win = rel.platforms.find((p) => p.id === 'windows-x64');
    const arm = rel.platforms.find((p) => p.id === 'macos-arm64');
    const intel = rel.platforms.find((p) => p.id === 'macos-intel');
    const primary = isMac ? [arm, win].filter(Boolean) : [win, arm].filter(Boolean);

    if (primaryGrid) {
      primaryGrid.replaceChildren();
      primary.forEach((p) => {
        const card = el('div', 'dl-card');
        const top = el('div');
        top.appendChild(el('span', 'dl-card-os', `${p.architecture} · ${formatBytes(p.sizeBytes)}`));
        top.appendChild(el('h3', '', p.label));
        top.appendChild(el('p', '', p.detail));

        const meta = el('div', 'dl-meta-block');
        meta.appendChild(el('span', '', `${p.filename} · ${p.signing}`));
        if (isVerifiedAsset(p)) {
          meta.appendChild(el('span', 'dl-hash', `SHA-256: ${p.sha256}`));
        }
        top.appendChild(meta);
        card.appendChild(top);

        if (isVerifiedAsset(p)) {
          const btn = el('a', 'btn btn-primary btn-lg', p.actionLabel);
          btn.href = p.url;
          btn.rel = 'noopener noreferrer';
          card.appendChild(btn);
        } else {
          card.appendChild(el('span', 'muted', 'Coming soon'));
        }
        primaryGrid.appendChild(card);
      });
    }

    if (secondaryBox && intel) {
      secondaryBox.hidden = false;
      secondaryBox.replaceChildren();
      secondaryBox.appendChild(document.createTextNode('Older Intel Mac (2020 and earlier)? '));
      if (isVerifiedAsset(intel)) {
        const a = el('a', '', `Download ${intel.filename}`);
        a.href = intel.url;
        a.rel = 'noopener noreferrer';
        secondaryBox.appendChild(a);
        secondaryBox.appendChild(
          document.createTextNode(
            ` (${formatBytes(intel.sizeBytes)}, ${intel.signing} — CI verified, untested on physical Intel hardware).`,
          ),
        );
      } else {
        secondaryBox.appendChild(document.createTextNode('Intel Mac build coming soon.'));
      }
    }

    if (heroPrimaryBtn) {
      const target = isMac ? arm : win;
      if (isVerifiedAsset(target)) {
        heroPrimaryBtn.textContent = isMac ? 'Download for Mac' : 'Download for Windows';
        heroPrimaryBtn.href = target.url;
      }
    }

    if (previewBox && data.existingPreview && data.existingPreview.url) {
      const prev = data.existingPreview;
      previewBox.hidden = false;
      previewBox.replaceChildren();
      previewBox.appendChild(el('h3', '', prev.label));
      previewBox.appendChild(
        el('p', '', `${prev.releaseTitle} — ${prev.note} (${prev.signing})`),
      );
      const actions = el('div', 'preview-actions');
      const dl = el('a', 'btn btn-secondary btn-sm', `Download ${prev.filename}`);
      dl.href = prev.url;
      dl.rel = 'noopener noreferrer';
      actions.appendChild(dl);

      const relLink = el('a', 'nav-link', 'Release notes ↗');
      relLink.href = prev.releasePageUrl;
      relLink.target = '_blank';
      relLink.rel = 'noopener noreferrer';
      relLink.appendChild(el('span', 'sr-only', ' (opens in a new tab)'));
      actions.appendChild(relLink);
      previewBox.appendChild(actions);
      previewBox.appendChild(el('div', 'dl-hash', `SHA-256: ${prev.sha256}`));
    }
  }

  fetch('releases.json', { cache: 'no-cache' })
    .then((r) => {
      if (!r.ok) throw new Error('Manifest unavailable');
      return r.json();
    })
    .then(renderManifest)
    .catch(() => {
      if (releaseSummary) {
        releaseSummary.textContent =
          'Could not load release manifest. Check GitHub Releases for current builds.';
      }
    });

  // Copy desktop link
  const copyPageBtn = document.getElementById('copyPageLink');
  const copyPageStatus = document.getElementById('copyPageStatus');
  if (copyPageBtn && copyPageStatus) {
    copyPageBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(window.location.href);
        copyPageStatus.textContent = 'Link copied.';
      } catch (_err) {
        copyPageStatus.textContent = 'Copy the address bar URL to open on desktop.';
      }
    });
  }

  // Local feedback formatter
  const fbForm = document.getElementById('feedbackForm');
  const fbStatus = document.getElementById('feedbackStatus');
  if (fbForm && fbStatus) {
    fbForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const os = document.getElementById('fbOs').value;
      const build = document.getElementById('fbBuild').value.trim() || 'unspecified';
      const mic = document.getElementById('fbMic').value.trim() || 'unspecified';
      const hits = document.getElementById('fbHits').value.trim() || '_';
      const falses = document.getElementById('fbFalse').value.trim() || '_';
      const note = document.getElementById('fbNote').value.trim() || 'none';

      const text = [
        'Vistle Beta Feedback',
        `OS: ${os}`,
        `Build: ${build}`,
        `Microphone: ${mic}`,
        `Intended hits: ${hits}/3`,
        `False triggers: ${falses}`,
        `Notes: ${note}`,
      ].join('\n');

      try {
        await navigator.clipboard.writeText(text);
        fbStatus.className = 'feedback-status copied';
        fbStatus.textContent =
          'Feedback copied to your clipboard. Nothing was sent from this page.';
      } catch (_err) {
        fbStatus.className = 'feedback-status';
        fbStatus.textContent =
          'Could not access clipboard automatically. Nothing was sent. Details: ' + text;
      }
    });
  }
})();
