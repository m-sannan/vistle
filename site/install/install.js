(() => {
  'use strict';

  const platform = document.body.dataset.guidePlatform || 'hub';
  const manifestUrl = document.body.dataset.manifestPath || '../releases.json';

  function trackGuide(event, extra = {}) {
    window.VistleAnalytics?.track(event, { platform, ...extra });
  }

  // Preserve approved campaign query parameters on internal guide links
  const qs = window.location.search;
  if (qs) {
    document.querySelectorAll('a[data-preserve-qs]').forEach((a) => {
      const href = a.getAttribute('href');
      if (!href || href.includes('?')) return;
      const [base, hash] = href.split('#');
      a.setAttribute('href', base + qs + (hash ? '#' + hash : ''));
    });
  }

  trackGuide('installation_guide_open');

  document.querySelectorAll('.guide-switcher a, .chooser-card').forEach((a) => {
    a.addEventListener('click', () => {
      const target = a.dataset.platformTarget || 'hub';
      trackGuide('installation_platform_select', { platform: target });
    });
  });

  document.querySelectorAll('a[data-pdf-platform]').forEach((a) => {
    a.addEventListener('click', () => {
      trackGuide('installation_pdf_download', { platform: a.dataset.pdfPlatform });
    });
  });

  document.querySelectorAll('.faq-items details').forEach((d) => {
    d.addEventListener('toggle', () => {
      if (d.open) trackGuide('installation_troubleshooting_open');
    });
  });

  document.querySelectorAll('a[data-support-link]').forEach((a) => {
    a.addEventListener('click', () => {
      trackGuide('installation_support_click');
    });
  });

  // Hydrate dynamic release filenames & links from releases.json
  fetch(manifestUrl, { cache: 'no-cache' })
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((data) => {
      const rel = data.targetRelease;
      if (!rel) return;

      document.querySelectorAll('[data-release-version]').forEach((el) => {
        el.textContent = rel.packageVersion;
      });
      document.querySelectorAll('[data-release-notes]').forEach((el) => {
        el.href = rel.notesUrl;
      });

      const win = rel.platforms.find((p) => p.id === 'windows-x64');
      const arm = rel.platforms.find((p) => p.id === 'macos-arm64');
      const intel = rel.platforms.find((p) => p.id === 'macos-intel');

      if (win) {
        document.querySelectorAll('[data-win-filename]').forEach((el) => { el.textContent = win.filename; });
        document.querySelectorAll('[data-win-sha]').forEach((el) => { el.textContent = win.sha256; });
        document.querySelectorAll('[data-win-url]').forEach((el) => { el.href = win.url; });
        const portableName = `Vistle-${rel.packageVersion}-windows-portable.zip`;
        document.querySelectorAll('[data-win-portable]').forEach((el) => { el.textContent = portableName; });
      }
      if (arm) {
        document.querySelectorAll('[data-mac-arm-filename]').forEach((el) => { el.textContent = arm.filename; });
        document.querySelectorAll('[data-mac-arm-sha]').forEach((el) => { el.textContent = arm.sha256; });
      }
      if (intel) {
        document.querySelectorAll('[data-mac-intel-filename]').forEach((el) => { el.textContent = intel.filename; });
        document.querySelectorAll('[data-mac-intel-sha]').forEach((el) => { el.textContent = intel.sha256; });
      }
    })
    .catch(() => {});
})();
