// Single rAF scroll engine following Scrolltide patterns/engine.md & patterns/reveals.md
// Zero external dependencies, zero framework state updates during scroll.
(() => {
  'use strict';

  const clamp = (v, min = 0, max = 1) => Math.min(max, Math.max(min, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const range = (v, a, b) => clamp((v - a) / (b - a));
  const smoothstep = (t) => t * t * (3 - 2 * t);
  const easeOutCubic = (t) => 1 - (1 - t) ** 3;

  function pinProgress(el) {
    const rect = el.getBoundingClientRect();
    const vh = window.innerHeight || 1;
    const span = Math.max(1, rect.height - vh);
    return { p: clamp(-rect.top / span), rect, vh };
  }

  const subscribers = new Set();
  let rafId = 0;

  function loop(time) {
    subscribers.forEach((fn) => fn(time));
    rafId = requestAnimationFrame(loop);
  }

  function startScroll() {
    if (!rafId) rafId = requestAnimationFrame(loop);
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = 0;
    };
  }

  function onFrame(fn) {
    subscribers.add(fn);
    return () => subscribers.delete(fn);
  }

  function drive(section, render) {
    if (!section) return () => {};
    let last = -1;
    let firstRun = true;
    return onFrame(() => {
      const { p, rect, vh } = pinProgress(section);
      if (!firstRun && (rect.bottom < -120 || rect.top > vh + 120)) return;
      if (!firstRun && Math.abs(p - last) < 0.0002) return;
      firstRun = false;
      last = p;
      render(p, rect, vh);
    });
  }

  function watchReveals(root = document) {
    const targets = () => root.querySelectorAll('[data-reveal]:not(.is-in)');
    if (!('IntersectionObserver' in window)) {
      root.querySelectorAll('[data-reveal]').forEach((el) => el.classList.add('is-in'));
      return () => {};
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.classList.add('is-in');
          io.unobserve(e.target);
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.05 },
    );
    const observeAll = () => targets().forEach((el) => io.observe(el));
    observeAll();

    // Safety fallback so nothing is ever stuck invisible
    const fallback = setTimeout(() => {
      targets().forEach((el) => el.classList.add('is-in'));
    }, 2200);

    return () => {
      clearTimeout(fallback);
      io.disconnect();
    };
  }

  window.VistleScroll = {
    clamp,
    lerp,
    range,
    smoothstep,
    easeOutCubic,
    pinProgress,
    startScroll,
    onFrame,
    drive,
    watchReveals,
  };
})();
