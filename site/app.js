(() => {
  'use strict';

  const S = window.VistleScroll;
  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Single rAF scroll loop
  S.startScroll();

  const progressBar = document.getElementById('scrollProgress');
  const strip = document.getElementById('pipelineStrip');
  const stripLine = document.getElementById('stripLine');

  let lastProg = -1;
  let lastLine = -1;
  S.onFrame(() => {
    const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    const prog = S.clamp(window.scrollY / docH);
    if (progressBar && Math.abs(prog - lastProg) >= 0.0005) {
      lastProg = prog;
      progressBar.style.transform = `scaleX(${prog})`;
    }
    if (strip && stripLine) {
      const rect = strip.getBoundingClientRect();
      const vh = window.innerHeight || 1;
      const t = S.easeOutCubic(S.clamp((vh * 0.9 - rect.top) / (vh * 0.55)));
      if (Math.abs(t - lastLine) >= 0.002) {
        lastLine = t;
        stripLine.style.strokeDashoffset = String(1 - t);
      }
    }
  });

  // Inline phrase -> keycap interactive example (zero mic access)
  const demoBar = document.querySelector('.demo-bar');
  const demoBtn = document.getElementById('replayDemo');
  const demoCaps = document.getElementById('demoKeycaps');
  const stageStatus = document.getElementById('stageStatus');

  if (demoCaps && isMac) {
    demoCaps.innerHTML = '<kbd>⌃</kbd><kbd>⌥</kbd><kbd>Space</kbd>';
  }

  let timers = [];
  function playExample() {
    if (!demoBar || !demoCaps) return;
    timers.forEach(clearTimeout);
    timers = [];
    const caps = Array.from(demoCaps.querySelectorAll('kbd'));
    demoBar.classList.remove('is-listening', 'is-matched');
    caps.forEach((k) => k.classList.remove('is-pressed'));

    if (prefersReduced) {
      demoBar.classList.add('is-matched');
      caps.forEach((k) => k.classList.add('is-pressed'));
      if (stageStatus) stageStatus.textContent = 'Matched';
      return;
    }

    demoBar.classList.add('is-listening');
    if (stageStatus) stageStatus.textContent = 'Listening…';
    timers.push(
      setTimeout(() => {
        demoBar.classList.remove('is-listening');
        demoBar.classList.add('is-matched');
        if (stageStatus) stageStatus.textContent = 'Matched';
        caps.forEach((cap, idx) => {
          timers.push(setTimeout(() => cap.classList.add('is-pressed'), idx * 70));
        });
      }, 480),
    );
  }

  if (demoBtn) demoBtn.addEventListener('click', playExample);

  // Screenshot toggle
  const heroShot = document.getElementById('heroShot');
  document.querySelectorAll('[data-shot]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-shot]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b === btn));
      });
      if (!heroShot) return;
      if (btn.dataset.shot === 'soundalike') {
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

  // Release-aware downloads (Windows + Apple Silicon primary, Intel + previous preview one-liners)
  const releaseSummary = document.getElementById('releaseSummary');
  const primaryGrid = document.getElementById('primaryPlatforms');
  const secondaryBox = document.getElementById('secondaryPlatform');
  const previewBox = document.getElementById('existingPreviewBox');
  const heroPrimaryBtn = document.getElementById('heroPrimaryBtn');
  const heroSecondaryBtn = document.getElementById('heroSecondaryBtn');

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

  function isVerified(p) {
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
      releaseSummary.textContent = `${rel.displayVersion} · unsigned beta builds`;
    }

    const win = rel.platforms.find((p) => p.id === 'windows-x64');
    const arm = rel.platforms.find((p) => p.id === 'macos-arm64');
    const intel = rel.platforms.find((p) => p.id === 'macos-intel');
    const primary = isMac ? [arm, win].filter(Boolean) : [win, arm].filter(Boolean);

    if (primaryGrid) {
      primaryGrid.replaceChildren();
      primary.forEach((p) => {
        const card = el('div', 'dl-card');
        const info = el('div');
        info.appendChild(el('h3', '', p.label));
        info.appendChild(
          el('p', '', `${p.architecture} · ${formatBytes(p.sizeBytes)} · ${p.signing}`),
        );
        if (isVerified(p)) {
          info.appendChild(el('div', 'dl-hash', `SHA-256: ${p.sha256}`));
        }
        card.appendChild(info);

        if (isVerified(p)) {
          const btn = el('a', 'btn btn-primary btn-sm', 'Download');
          btn.href = p.url;
          btn.rel = 'noopener noreferrer';
          card.appendChild(btn);
        } else {
          card.appendChild(el('span', 'section-sub', 'Coming soon'));
        }
        primaryGrid.appendChild(card);
      });
    }

    if (heroPrimaryBtn && isVerified(win)) {
      heroPrimaryBtn.href = isMac && isVerified(arm) ? arm.url : win.url;
      heroPrimaryBtn.textContent = isMac ? 'Download for Mac' : 'Download for Windows';
    }
    if (heroSecondaryBtn && isVerified(arm)) {
      heroSecondaryBtn.href = isMac && isVerified(win) ? win.url : arm.url;
      heroSecondaryBtn.textContent = isMac ? 'Windows (x64)' : 'Mac (Apple Silicon)';
    }

    if (secondaryBox && intel && isVerified(intel)) {
      secondaryBox.hidden = false;
      secondaryBox.replaceChildren();
      secondaryBox.appendChild(document.createTextNode('Older Intel Mac (2020 and earlier)? '));
      const a = el('a', '', `Download ${intel.filename}`);
      a.href = intel.url;
      a.rel = 'noopener noreferrer';
      secondaryBox.appendChild(a);
      secondaryBox.appendChild(
        document.createTextNode(
          ` (${formatBytes(intel.sizeBytes)}, unsigned — untested on physical Intel hardware).`,
        ),
      );
    }

    if (previewBox && data.existingPreview?.url) {
      const prev = data.existingPreview;
      previewBox.hidden = false;
      previewBox.replaceChildren();
      previewBox.appendChild(document.createTextNode('Previous Windows preview: '));
      const dl = el('a', '', prev.filename);
      dl.href = prev.url;
      dl.rel = 'noopener noreferrer';
      previewBox.appendChild(dl);
      previewBox.appendChild(document.createTextNode(' (unsigned, for existing testers).'));
    }
  }

  fetch('releases.json', { cache: 'no-cache' })
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then(renderManifest)
    .catch(() => {
      if (releaseSummary) {
        releaseSummary.textContent = 'Check GitHub Releases for current builds.';
      }
    });

  // Copy link
  const copyPageBtn = document.getElementById('copyPageLink');
  const copyPageStatus = document.getElementById('copyPageStatus');
  if (copyPageBtn && copyPageStatus) {
    copyPageBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(window.location.href);
        copyPageStatus.textContent = 'Copied';
      } catch (_err) {
        copyPageStatus.textContent = 'Copy URL from address bar';
      }
    });
  }

  // Local feedback copy (never sends anything)
  const fbForm = document.getElementById('feedbackForm');
  const fbStatus = document.getElementById('feedbackStatus');
  if (fbForm && fbStatus) {
    fbForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const os = document.getElementById('fbOs').value;
      const mic = document.getElementById('fbMic').value.trim() || 'unspecified';
      const note = document.getElementById('fbNote').value.trim() || 'none';
      const text = `Vistle Beta 0.2.1 · ${os} · Mic: ${mic} · Note: ${note}`;
      try {
        await navigator.clipboard.writeText(text);
        fbStatus.textContent = 'Copied locally — nothing was sent.';
      } catch (_err) {
        fbStatus.textContent = `Nothing sent. Copy: ${text}`;
      }
    });
  }
})();
