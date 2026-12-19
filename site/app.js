(() => {
  'use strict';

  const isMac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || '');
  const isWindows = /Win/i.test(navigator.platform || navigator.userAgent || '');

  // Signature Example interaction (purely visual, never touches microphone)
  const demoBtn = document.getElementById('replayDemo');
  const demoCaps = document.getElementById('demoKeycaps');
  const heroShot = document.getElementById('heroShot');

  if (demoCaps && isMac) {
    demoCaps.innerHTML = '<kbd>⌃</kbd><kbd>⌥</kbd><kbd>Space</kbd>';
  }

  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let demoTimer = null;

  function playExample() {
    if (!demoBtn || !demoCaps) return;
    clearTimeout(demoTimer);
    demoBtn.classList.remove('matched');
    demoCaps.classList.remove('flash');
    if (prefersReduced) {
      demoBtn.classList.add('matched');
      demoCaps.classList.add('flash');
      return;
    }
    demoBtn.classList.add('listening');
    demoTimer = setTimeout(() => {
      demoBtn.classList.remove('listening');
      demoBtn.classList.add('matched');
      demoCaps.classList.add('flash');
    }, 650);
  }

  if (demoBtn) {
    demoBtn.addEventListener('click', playExample);
  }

  // Screenshot state toggle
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
          'Vistle desktop window showing a completed dry run for the phrase Hey Wispr with 3 of 3 heard and 0 false triggers.';
      }
    });
  });

  // Release-aware download manifest
  const releaseSummary = document.getElementById('releaseSummary');
  const platformList = document.getElementById('platformList');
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

  function isVerifiedAsset(p) {
    return (
      p &&
      p.published === true &&
      typeof p.url === 'string' &&
      p.url.startsWith('https://') &&
      typeof p.sha256 === 'string' &&
      /^[a-f0-9]{64}$/i.test(p.sha256) &&
      typeof p.architecture === 'string' &&
      p.architecture.length > 0
    );
  }

  function renderManifest(data) {
    const rel = data.targetRelease;
    if (releaseSummary) {
      releaseSummary.textContent = `${data.product} · Target ${rel.displayVersion}. Downloads appear here once each build is published and verified with a matching SHA-256 checksum.`;
    }

    if (platformList && Array.isArray(rel.platforms)) {
      platformList.replaceChildren();
      // Suggest platform order gently without ever guessing Mac CPU.
      const ordered = [...rel.platforms];
      if (isMac) {
        ordered.sort((a, b) => (a.id.startsWith('macos') ? -1 : 1) - (b.id.startsWith('macos') ? -1 : 1));
      }

      ordered.forEach((p) => {
        const row = el('div', 'dl-row');
        const info = el('div');

        const title = el('div', 'dl-title', p.label);
        info.appendChild(title);
        info.appendChild(el('p', 'dl-detail', p.detail));

        const metaParts = [p.filename, p.architecture, p.signing];
        const sizeStr = formatBytes(p.sizeBytes);
        if (sizeStr) metaParts.push(sizeStr);
        info.appendChild(el('p', 'dl-meta', metaParts.filter(Boolean).join(' · ')));

        if (isVerifiedAsset(p)) {
          const hashLine = el('p', 'dl-meta dl-hash', `SHA-256: ${p.sha256}`);
          info.appendChild(hashLine);
        } else if (p.note) {
          info.appendChild(el('p', 'dl-meta', p.note));
        }

        const actionWrap = el('div');
        if (isVerifiedAsset(p)) {
          const a = el('a', 'btn btn-primary', p.actionLabel);
          a.href = p.url;
          a.rel = 'noopener noreferrer';
          actionWrap.appendChild(a);
        } else {
          actionWrap.appendChild(el('span', 'coming-soon', 'Coming soon'));
        }

        row.appendChild(info);
        row.appendChild(actionWrap);
        platformList.appendChild(row);
      });

      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      if (heroPrimaryBtn && heroSecondaryBtn) {
        if (isWindows && isVerifiedAsset(win)) {
          heroPrimaryBtn.textContent = 'Download for Windows';
          heroPrimaryBtn.href = win.url;
          heroSecondaryBtn.textContent = 'See Mac options';
          heroSecondaryBtn.href = '#downloads';
        } else if (isMac) {
          heroPrimaryBtn.textContent = 'See Mac options';
          heroPrimaryBtn.href = '#downloads';
          heroSecondaryBtn.textContent = 'Windows status';
          heroSecondaryBtn.href = '#downloads';
        } else {
          heroPrimaryBtn.textContent = 'Download for Windows';
          heroPrimaryBtn.href = '#downloads';
          heroSecondaryBtn.textContent = 'See Mac options';
          heroSecondaryBtn.href = '#downloads';
        }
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

      const relLink = el('a', 'nav-link', 'Release notes');
      relLink.href = prev.releasePageUrl;
      relLink.target = '_blank';
      relLink.rel = 'noopener noreferrer';
      actions.appendChild(relLink);

      previewBox.appendChild(actions);
      previewBox.appendChild(el('p', 'dl-meta dl-hash', `SHA-256: ${prev.sha256}`));
    }
  }

  fetch('releases.json')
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

  // Copy desktop page link (helpful for mobile visitors)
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

  // No-account local feedback formatter (sends nothing)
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
        `Vistle Beta Feedback`,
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
