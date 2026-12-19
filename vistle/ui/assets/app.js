// Keep lexical names private. pywebview injects global variables when returning API calls.
(() => {
  'use strict';
  const PRESETS_WIN = [
    {
      key: 'wispr',
      name: 'Wispr Flow',
      sub: 'Start dictation',
      label: 'Open Wispr Flow',
      say: 'Hey Wispr',
      keys: 'ctrl+windows+space',
      glyph: 'W',
    },
    {
      key: 'chatgpt',
      name: 'ChatGPT Voice',
      sub: 'Talk to ChatGPT',
      label: 'ChatGPT voice',
      say: 'Talk to me',
      keys: 'ctrl+shift+v',
      glyph: 'G',
    },
    {
      key: 'snip',
      name: 'Snipping Tool',
      sub: 'Grab the screen',
      label: 'Screenshot',
      say: 'Snap this',
      keys: 'windows+shift+s',
      glyph: 'S',
    },
    {
      key: 'run',
      name: 'PowerToys Run',
      sub: 'Open launcher',
      label: 'Launcher',
      say: 'Find it',
      keys: 'alt+space',
      glyph: 'P',
    },
    {
      key: 'desktop',
      name: 'Show desktop',
      sub: 'Hide windows',
      label: 'Show desktop',
      say: 'Clear screen',
      keys: 'windows+d',
      glyph: 'D',
    },
    { key: 'custom', name: 'Custom', sub: 'Any shortcut', label: '', say: '', keys: '', glyph: '+' },
  ];
  // Mac: Flow's default hands-free key is Fn+Space, which a synthetic key press
  // may not reproduce. The preset presses Ctrl+Opt+Space; the hint card tells
  // the user to set that in Flow once.
  const PRESETS_MAC = [
    {
      key: 'wispr',
      name: 'Wispr Flow',
      sub: 'Start dictation',
      label: 'Open Wispr Flow',
      say: 'Hey Wispr',
      keys: 'ctrl+alt+space',
      glyph: 'W',
    },
    {
      key: 'snip',
      name: 'Screenshot',
      sub: 'Capture tools',
      label: 'Screenshot',
      say: 'Snap this',
      keys: 'cmd+shift+5',
      glyph: 'S',
    },
    {
      key: 'spot',
      name: 'Spotlight',
      sub: 'Search your Mac',
      label: 'Spotlight',
      say: 'Find it',
      keys: 'cmd+space',
      glyph: 'F',
    },
    {
      key: 'chatgpt',
      name: 'ChatGPT',
      sub: 'Open chat bar',
      label: 'ChatGPT',
      say: 'Talk to me',
      keys: 'alt+space',
      glyph: 'G',
    },
    {
      key: 'mission',
      name: 'Mission Control',
      sub: 'See all windows',
      label: 'Mission Control',
      say: 'Show windows',
      keys: 'ctrl+up',
      glyph: 'M',
    },
    { key: 'custom', name: 'Custom', sub: 'Any shortcut', label: '', say: '', keys: '', glyph: '+' },
  ];
  let PLATFORM = /Mac/i.test(navigator.platform || '') ? 'darwin' : 'win32';
  let PRESETS = PLATFORM === 'darwin' ? PRESETS_MAC : PRESETS_WIN;
  const isMac = () => PLATFORM === 'darwin';
  // Keys Vistle can press. Matches VK_MAP in vistle/hotkey.py.
  const CODE_MAP = {
    Space: 'space',
    Enter: 'enter',
    Tab: 'tab',
    Escape: 'esc',
    Backspace: 'backspace',
    Delete: 'delete',
    Insert: 'insert',
    Home: 'home',
    End: 'end',
    PageUp: 'pageup',
    PageDown: 'pagedown',
    ArrowUp: 'up',
    ArrowDown: 'down',
    ArrowLeft: 'left',
    ArrowRight: 'right',
    CapsLock: 'capslock',
  };
  const CAP_LABEL_MAC = {
    ctrl: '⌃',
    control: '⌃',
    alt: '⌥',
    opt: '⌥',
    option: '⌥',
    shift: '⇧',
    cmd: '⌘',
    command: '⌘',
    windows: '⌘',
    win: '⌘',
    super: '⌘',
    meta: '⌘',
    fn: 'fn',
    space: 'Space',
    enter: '↩',
    esc: 'esc',
    escape: 'esc',
    tab: '⇥',
    backspace: '⌫',
    up: '↑',
    down: '↓',
    left: '←',
    right: '→',
  };
  const CAP_LABEL = {
    cmd: 'Win',
    command: 'Win',
    opt: 'Alt',
    option: 'Alt',
    ctrl: 'Ctrl',
    control: 'Ctrl',
    alt: 'Alt',
    shift: 'Shift',
    windows: 'Win',
    win: 'Win',
    super: 'Win',
    meta: 'Win',
    space: 'Space',
    enter: '↵',
    esc: 'Esc',
    escape: 'Esc',
    tab: 'Tab',
    backspace: '⌫',
    up: '↑',
    down: '↓',
    left: '←',
    right: '→',
  };

  const esc = (s) =>
    String(s == null ? '' : s).replace(
      /[&<>"']/g,
      (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
    );

  function capsHtml(spec) {
    const parts = String(spec || '')
      .split('+')
      .map((s) => s.trim())
      .filter(Boolean);
    return parts
      .map((k) => {
        const low = k.toLowerCase();
        const map = isMac() ? CAP_LABEL_MAC : CAP_LABEL;
        const label = map[low] || (k.length === 1 ? k.toUpperCase() : k.charAt(0).toUpperCase() + k.slice(1));
        return `<kbd>${esc(label)}</kbd>`;
      })
      .join('');
  }

  function captureKeys(e) {
    if (e.key === 'Tab' && !e.ctrlKey && !e.altKey && !e.metaKey) return;
    e.preventDefault();
    const parts = [];
    if (e.ctrlKey) parts.push('ctrl');
    if (e.altKey) parts.push('alt');
    if (e.shiftKey) parts.push('shift');
    if (e.metaKey) parts.push(isMac() ? 'cmd' : 'windows');
    const c = e.code || '';
    let key = null;
    if (/^Key[A-Z]$/.test(c)) key = c.slice(3).toLowerCase();
    else if (/^Digit[0-9]$/.test(c)) key = c.slice(5);
    else if (/^F([1-9]|1[0-9]|2[0-4])$/.test(c)) key = c.toLowerCase();
    else if (CODE_MAP[c]) key = CODE_MAP[c];
    else if (/^(Control|Alt|Shift|Meta|OS)/.test(c) || ['Control', 'Alt', 'Shift', 'Meta'].includes(e.key))
      key = '';
    if (key === null) {
      toast('Vistle can’t press that key yet.');
      return;
    }
    if (key) parts.push(key);
    if (key) {
      e.target.value = parts.join('+');
      e.target.dispatchEvent(new Event('input'));
    }
  }

  const $ = (id) => document.getElementById(id);
  const view = $('view');
  const icon = (name) =>
    `<svg width="17" height="17" aria-hidden="true" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none"><use href="#i-${name}"/></svg>`;
  const colors = [
    ['#f8ead0', '#86540f'],
    ['#f9e3da', '#a24228'],
    ['#e9e4f6', '#6247a6'],
    ['#e0ede3', '#346445'],
    ['#e4eaf6', '#405b90'],
  ];
  const symbols = {
    spot: 'search',
    wispr: 'audio-lines',
    snip: 'scan',
    chatgpt: 'message-circle',
    mission: 'panels-top-left',
    desktop: 'monitor',
    run: 'search',
    custom: 'command',
  };
  function badge(key) {
    const [bg, fg] = colors[Math.max(0, ['spot', 'wispr', 'snip', 'chatgpt', 'mission'].indexOf(key))];
    return `<span class="badge" style="background:${bg};color:${fg}">${icon(symbols[key] || 'command')}</span>`;
  }
  function button(id, text, cls = '') {
    return `<button type="button" id="${id}" class="${cls}">${text}</button>`;
  }
  const primary = (id, text) => button(id, text, 'solid');
  const keys = (k) => '<span class="keys">' + capsHtml(k) + '</span>';
  function title(h, p) {
    return `<div><h2>${h}</h2><p>${p}</p></div>`;
  }
  function waveform(done = false) {
    return (
      '<div class="sound ' +
      (done ? 'green' : '') +
      '" aria-hidden="true">' +
      Array.from({ length: 57 }, (_, i) => {
        const h =
          5 +
          Math.sin((Math.PI * i) / 56) ** 2 *
            (11 + Math.pow(Math.sin(i * 0.22), 2) * 64) *
            (0.84 + 0.3 * Math.cos(i * 4));
        return `<i style="height:${h}%;opacity:${0.28 + 0.72 * Math.sin((i * Math.PI) / 56)}"></i>`;
      }).join('') +
      '</div>'
    );
  }
  function level(v) {
    if ($('meterFill')) $('meterFill').style.width = 100 * v + '%';
    document
      .querySelectorAll('.sound i')
      .forEach(
        (bar, i) =>
          (bar.style.transform =
            'scaleY(' + Math.min(1.2, 0.08 + v * (1.6 + 0.45 * Math.sin(i + Date.now() / 110))) + ')'),
      );
  }
  const meter = '<div class="live" aria-hidden="true"><div id="meterFill"></div></div>';
  let api,
    rows = [],
    filter = 'all',
    stage = '',
    engineStatus = {},
    draft,
    redo = null,
    takes = [],
    mic = false,
    recording = false,
    deadline,
    poll,
    run = 0,
    busy = false,
    first = true;
  function toast(t = '') {
    $('err').textContent = t;
    $('err').hidden = !t;
  }
  function check(result) {
    if (!result?.ok)
      throw new Error(result?.error || result?.message || 'Vistle could not complete this step. Try again.');
    return result;
  }
  function message(error) {
    toast(error?.message || String(error) || 'Something went wrong. Try again.');
  }
  async function guarded(fn) {
    if (busy) return;
    busy = true;
    try {
      toast();
      await fn();
    } catch (e) {
      message(e);
    } finally {
      busy = false;
    }
  }
  function bind(id, fn) {
    if ($(id)) $(id).onclick = () => guarded(fn);
  }
  function page(name, html, hint = '', progress = '') {
    stage = name;
    toast();
    $('status').textContent = hint;
    $('engine').hidden = name !== 'hub';
    $('progress').textContent = progress;
    $('progress').hidden = !progress;
    $('privacy').hidden = ['test', 'teach', 'privacy', 'about', 'edit'].includes(name);
    if ($('about')) $('about').hidden = ['test', 'teach', 'privacy', 'about', 'edit'].includes(name);
    view.innerHTML = html;
    window.scrollTo(0, 0);
  }
  function scene(name, content, n, foot = '', hint = '') {
    const bar =
      typeof n === 'number'
        ? '<div class="steps" aria-hidden="true">' +
          [1, 2, 3, 4].map((i) => '<i class="' + (i <= n ? 'past' : '') + '"></i>').join('') +
          '</div>'
        : '';
    page(
      name,
      '<section class="stage">' + bar + content + foot + '</section>',
      hint,
      typeof n === 'number' ? 'Step ' + n + ' of 4' : n,
    );
  }
  function mapping() {
    return (
      '<div class="center">' +
      badge(draft.key) +
      '<b>' +
      esc(draft.name) +
      '</b>' +
      keys(draft.hotkey) +
      '</div>'
    );
  }
  async function refresh() {
    rows = check(await api.list_phrases()).phrases;
  }
  async function sync() {
    const s = await api.get_status();
    if (!s?.ok) return;
    engineStatus = s;
    if (stage === 'hub') {
      const active = s.state === 'listening';
      const uiState = s.permission_denied ? 'permission_denied' : s.state;
      const label = {
        listening: 'Listening',
        testing: 'Testing (no keys pressed)',
        error: 'Mic unavailable',
        permission_denied: 'Permission denied',
        paused: 'Paused for another app',
        stopped: 'Paused',
      };
      const engEl = $('engine');
      if (engEl) {
        engEl.dataset.state = uiState || 'stopped';
        if (!engEl.querySelector('.state-dot')) {
          const dot = document.createElement('span');
          dot.className = 'state-dot';
          dot.setAttribute('aria-hidden', 'true');
          engEl.prepend(dot);
        }
      }
      $('state').textContent = label[uiState] || 'Idle';
      const b = document.querySelector('.pause');
      b.disabled = s.state === 'testing';
      b.innerHTML = active
        ? icon('pause') + 'Pause'
        : icon('play') + (s.state === 'error' ? 'Retry' : 'Resume');
      document.querySelector('.wave').className = 'wave' + (active ? '' : ' quiet');
      const n = rows.filter((p) => p.enabled).length;
      $('status').textContent =
        active && n
          ? 'Listening for ' + n + (n === 1 ? ' phrase' : ' phrases')
          : !n
            ? 'No active shortcuts'
            : label[uiState];
      $('ax').hidden = !isMac() || s.accessibility !== false;
    }
    if (stage === 'permissions' && $('allow1')) {
      $('allow1').textContent = s.accessibility ? 'Allowed' : 'Allow access';
      $('allow1').disabled = !!s.accessibility;
    }
  }
  document.querySelector('.wave').innerHTML = [5, 10, 17, 9, 24, 14, 8, 18, 10, 5]
    .map((h) => '<i style="height:' + h + 'px"></i>')
    .join('');
  document.querySelector('.pause').onclick = () =>
    guarded(async () => {
      const s = check(await api.set_listening(engineStatus.state !== 'listening'));
      await sync();
      if (s.error) toast(s.error);
    });
  function welcome() {
    const p = PRESETS[0];
    scene(
      'welcome',
      title(
        'Your voice is a shortcut.',
        isMac()
          ? 'Say “Find it” to open Spotlight. Vistle learns your phrase and presses the keys for you.'
          : 'Say “Snap this” to open Snipping Tool. Vistle learns your phrase and presses the keys for you.',
      ) +
        `<article><div class="quote">“${p.say}”</div>${waveform()}<div class="center">${badge(p.key)}${p.name}${keys(p.keys)}</div></article>`,
      'Welcome',
      '<div class="center">' +
        primary('begin', 'Set up my first shortcut ' + icon('arrow-right')) +
        '</div><small>Voice matching happens on this computer. Vistle doesn’t save raw audio.</small>',
    );
    bind('begin', openSheet);
  }
  function fromPreset(p) {
    return { key: p.key, name: p.name === 'Custom' ? '' : p.name, spoken: p.say, hotkey: p.keys };
  }
  async function openSheet() {
    await cancelTest();
    await reset();
    redo = null;
    draft = fromPreset(PRESETS.find((a) => !rows.some((r) => r.hotkey_spec === a.keys)) || PRESETS[0]);
    choose();
  }
  async function reset() {
    stopTimers();
    check(await api.reset_enrollment());
    takes = [];
    recording = false;
  }
  function choose() {
    const picker = PRESETS.map(
      (p) =>
        `<button type="button" data-app="${p.key}" aria-pressed="${p.key === draft.key}">${badge(p.key)}${p.name}</button>`,
    ).join('');
    scene(
      'choose',
      title('What would you like to do?', 'Pick an action and choose a phrase you’ll remember.') +
        `<article><div class="pick">${picker}</div>
 ${draft.key === 'custom' ? '<label>Shortcut name<input id="name" maxlength="60" value="' + esc(draft.name) + '"></label>' : ''}
 <div class="pair"><label>What you say<input id="spoken" maxlength="60" value="${esc(draft.spoken)}"></label>
 <label>Keys Vistle presses<input id="hotkey" maxlength="80" autocomplete="off" spellcheck="false" value="${esc(draft.hotkey)}"></label></div>
 <div class="center" id="keyPreview"></div>
 <small>${
   draft.key === 'wispr'
     ? isMac()
       ? 'Flow’s default Fn+Space cannot be sent reliably on Mac. In Wispr Flow → Settings → Shortcuts, map Hands-free to Control + Option + Space to match this shortcut. '
       : 'In Wispr Flow, set Hands-free to the same shortcut. '
     : ''
 }Use a shortcut that already works. Type keys joined by + or press a key combination.</small></article>`,
      1,
      '<div class="line">' +
        button('back', first ? 'Back' : 'Cancel') +
        primary('btnNext', 'Continue ' + icon('arrow-right')) +
        '</div>',
    );
    function preview() {
      $('keyPreview').innerHTML = keys(draft.hotkey);
    }
    preview();
    document.querySelectorAll('[data-app]').forEach(
      (b) =>
        (b.onclick = () =>
          guarded(async () => {
            if (draft.key === b.dataset.app) return;
            await reset();
            draft = fromPreset(PRESETS.find((x) => x.key === b.dataset.app));
            choose();
          })),
    );
    for (const k of ['spoken', 'name', 'hotkey'])
      if ($(k))
        $(k).oninput = (e) => {
          draft[k] = e.target.value;
          preview();
        };
    attachKeys();
    bind('back', async () => {
      await reset();
      if (first) {
        await api.setup_draft({});
        welcome();
      } else hub();
    });
    bind('btnNext', async () => {
      for (const k of ['name', 'spoken', 'hotkey']) draft[k] = draft[k].trim();
      draft.hotkey = draft.hotkey.toLowerCase().replace(/ *\+ */g, '+');
      check(await api.validate_shortcut(draft.name, draft.spoken, draft.hotkey));
      if (takes.length && draft.spoken !== trainedText) await reset();
      if (first) check(await api.setup_draft(draft));
      await sync();
      if (engineStatus.state === 'listening') mic = true;
      if (mic && (!isMac() || engineStatus.accessibility)) teach();
      else permissions();
    });
  }
  function attachKeys() {
    $('hotkey').onkeydown = (e) => {
      if ((e.ctrlKey || e.altKey || e.metaKey) && !['Control', 'Alt', 'Shift', 'Meta'].includes(e.key))
        captureKeys(e);
    };
  }
  function permissions() {
    const row = (id, key, h, p, done) =>
      `<div class="access">${icon(key)}<div><b>${h}</b><small>${p}</small></div>${button(id, done ? 'Allowed' : 'Allow access', 'muted')}</div>`;
    scene(
      'permissions',
      title(
        isMac() ? 'Give Vistle two permissions' : 'Check your microphone',
        'Vistle needs the microphone to learn your phrase and listen for it locally.',
      ) +
        '<article>' +
        row('allow0', 'mic', 'Microphone', 'Check the input device. Allow access if prompted.', mic) +
        (isMac()
          ? row(
              'allow1',
              'keyboard',
              'Accessibility',
              'To press keys, enable Vistle in System Settings → Privacy & Security → Accessibility.',
              engineStatus.accessibility,
            )
          : '') +
        '<small>If access was denied, enable microphone access for desktop apps in your privacy settings, then retry.</small></article>',
      2,
      '<div class="line">' + button('back', 'Back') + primary('train', 'Start training') + '</div>',
    );
    $('allow0').disabled = mic;
    if ($('allow1')) $('allow1').disabled = !!engineStatus.accessibility;
    bind('allow0', async () => {
      $('allow0').textContent = 'Checking…';
      try {
        check(await api.check_microphone());
        mic = true;
      } finally {
        permissions();
      }
    });
    bind('allow1', async () => {
      check(await api.request_accessibility());
      await sync();
      if (!engineStatus.accessibility)
        toast('Enable Vistle in Accessibility, then return here. If prompted, reopen Vistle.');
    });
    bind('back', choose);
    bind('train', async () => {
      await sync();
      if (!mic) return toast('Check microphone access above first.');
      if (isMac() && !engineStatus.accessibility)
        return toast('Turn on Accessibility for Vistle to continue.');
      teach();
    });
  }
  let trainedText = '';
  function stopTimers() {
    run++;
    clearTimeout(deadline);
    clearTimeout(poll);
  }
  function teach() {
    const ready = takes.length === 3,
      next = [0, 1, 2].find((i) => !takes.includes(i));
    const labels = [0, 1, 2]
      .map(
        (i) =>
          `<button id="take${i}" class="${takes.includes(i) ? 'take muted' : next === i ? 'go' : ''}" ${!takes.includes(i) || recording ? 'disabled' : ''}>${takes.includes(i) ? icon('check') : ''}Take ${i + 1}</button>`,
      )
      .join('');
    scene(
      'teach',
      title(
        'Teach Vistle your phrase',
        recording ? 'Speak now, then press Stop.' : 'Record the same words three times in your normal voice.',
      ) +
        `<article id="stageTeach" class="active">${mapping()}<div class="quote" id="teachPhrase">“${esc(draft.spoken)}”</div><div id="micWrap" class="${recording ? 'rec' : ''}">${waveform(ready)}</div><div class="center">${labels}</div>
 <small>${recording ? 'Recording stops after eight seconds.' : ready ? 'All three takes are ready. Choose a take to redo it.' : 'Press Record, say the phrase, then press Stop.'}</small></article>`,
      3,
      '<div class="line">' +
        button('btnCancel', recording ? 'Cancel take' : redo ? 'Cancel' : 'Back') +
        (ready
          ? primary('try', 'Continue to test')
          : button(
              'btnRecord',
              recording ? icon('square') + 'Stop' : icon('mic') + 'Record take ' + (next + 1) + ' of 3',
              recording ? 'solid recording' : 'solid',
            )) +
        '</div>',
      recording ? 'Microphone on' : 'Audio stays on this computer',
    );
    if (recording) level(0);
    takes.forEach((slot, i) =>
      bind('take' + slot, async () => {
        check(await api.discard_take(i));
        takes.splice(i, 1);
        teach();
      }),
    );
    bind('btnCancel', async () => {
      if (recording) {
        await cancelTake();
        teach();
      } else if (redo) {
        await reset();
        hub();
      } else choose();
    });
    bind('try', () => testScreen(null));
    bind('btnRecord', async () => {
      if (recording) {
        stopTimers();
        recording = false;
        try {
          check(await api.stop_sample());
          takes.push(next);
          trainedText = draft.spoken;
        } finally {
          teach();
        }
      } else {
        const res = await api.start_enrollment();
        if (!res.ok) {
          mic = false;
          return toast(res.error || 'Check microphone access and try again.');
        }
        recording = true;
        teach();
        const id = ++run;
        deadline = setTimeout(() => {
          if (id === run && recording) $('btnRecord')?.click();
        }, 8000);
        async function tick() {
          try {
            const s = await api.sample_status();
            if (id !== run) return;
            if (!s.recording) {
              stopTimers();
              recording = false;
              teach();
              toast('Recording stopped. Try that take again.');
              return;
            }
            level(s.level);
            poll = setTimeout(tick, 90);
          } catch (e) {
            if (id === run) {
              await cancelTake();
              teach();
              message(e);
            }
          }
        }
        tick();
      }
    });
  }
  async function cancelTake() {
    stopTimers();
    recording = false;
    check(await api.cancel_sample());
  }

  // Both paths use the same suspended-engine dry run. Only saved shortcuts can be tuned.
  let savedTest = null,
    starting = null;
  async function cancelTest() {
    stopTimers();
    if (starting) await starting.catch(() => {});
    await api.cancel_calibration();
  }
  function testScreen(saved) {
    savedTest = saved;
    if (saved)
      draft = { key: keyFor(saved), name: saved.name, spoken: saved.phrase, hotkey: saved.hotkey_spec };
    scene(
      'test',
      title(
        saved ? 'Test your shortcut' : 'Try your shortcut',
        saved
          ? 'Say your phrase three times. In the last five seconds, try a soundalike or stay quiet.'
          : 'Say your phrase once more, then pause briefly.',
      ) +
        `<article id="stageTest" class="active">${mapping()}<div class="quote">“${esc(draft.spoken)}”</div>${waveform()}${meter}
 <div role="status" id="testInstr">This checks recognition without pressing any keys.</div>
 <div id="resultCard" hidden><h3 id="resultTitle"></h3><small id="resultStats"></small><p id="detail"></p></div></article>`,
      saved ? 'Dry run' : 4,
      '<div class="line">' +
        button('btnX', saved ? 'Close' : 'Back') +
        '<div id="controls" class="center">' +
        primary('btnStart', icon('mic') + 'Start test') +
        '</div></div><div id="options" class="center"></div>',
      'Keyboard actions are suspended during the test.',
    );
    bind('btnX', leaveTest);
    bind('btnStart', () => {
      startTest();
    });
    if (saved) startTest();
    else {
      $('options').innerHTML = button('btnSkipTest', 'Skip test & save');
      bind('btnSkipTest', save);
    }
  }
  async function leaveTest() {
    await cancelTest();
    if (savedTest) {
      await refresh();
      hub();
    } else teach();
  }
  async function startTest() {
    const id = ++run;
    $('controls').innerHTML = button('btnSkipTest', 'Stop test', 'muted');
    bind('btnSkipTest', leaveTest);
    $('options').replaceChildren();
    $('resultCard').hidden = true;
    $('testInstr').textContent = 'Opening microphone…';
    level(0);
    try {
      starting = savedTest
        ? api.start_calibration(savedTest.id)
        : api.start_draft_test(draft.spoken, redo?.id || null);
      const st = await starting;
      if (id === run) report(st, id);
    } catch (e) {
      if (id === run) failed(e);
    } finally {
      starting = null;
    }
  }
  function failed(e) {
    stopTimers();
    api.cancel_calibration().catch(message);
    result({
      status: 'error',
      title: 'Couldn’t run the test',
      detail: e.message || String(e),
      summary: 'Try again or check your microphone.',
    });
  }
  function report(st, id) {
    if (id !== run || stage !== 'test') return;
    if (st.result) {
      result(st.result);
      return;
    }
    if (!st.active) {
      failed(new Error(st.error || 'The test stopped.'));
      return;
    }
    const s = st.live;
    level(s.level_meter);
    $('testInstr').textContent =
      (s.phase === 'quiet' ? (savedTest ? 'Say a soundalike or stay quiet' : 'Stay quiet') : `Say “${draft.spoken}” · ${s.hits} of ${s.target_hits} heard`) +
      ` · ${Math.ceil(s.remaining_s)}s`;
    poll = setTimeout(async () => {
      try {
        report(await api.poll_calibration(), id);
      } catch (e) {
        if (id === run) failed(e);
      }
    }, 100);
  }
  function result(r) {
    const pass = r.status === 'pass';
    $('testInstr').textContent = '';
    $('resultCard').hidden = false;
    $('resultTitle').textContent = !savedTest && pass ? 'Phrase matched' : r.title;
    $('resultStats').textContent = r.summary;
    $('detail').textContent =
      !savedTest && pass ? 'Vistle recognized your voice. No keys were pressed.' : r.detail;
    view.querySelector('.sound').classList.toggle('green', pass);
    level(pass ? 0.68 : 0);
    $('controls').innerHTML =
      button('btnRetry', 'Try again', 'muted') +
      (savedTest ? primary('btnDone', 'Done') : primary('btnSave', pass ? 'Save shortcut' : 'Save anyway'));
    $('options').innerHTML =
      button('btnRerecord', icon('rotate-ccw') + 'Record again') +
      (savedTest && r.recommended_threshold != null
        ? button('btnNudge', 'Adjust sensitivity & retest', 'muted')
        : '');
    if (savedTest && r.false_triggers && r.hits >= r.target_hits) {
      $('detail').textContent = 'If you said a different phrase in the last five seconds, save its sound pattern on this device to ignore it. No audio is saved.';
      $('controls').insertAdjacentHTML('afterbegin', button('btnIgnore', 'Ignore soundalike', 'muted'));
    } else if (savedTest && r.ignored_count) {
      $('options').insertAdjacentHTML('beforeend', button('btnClearIgnored', 'Forget soundalikes'));
    }
    const train = async (reset) => {
      check(await api.update_soundalikes(savedTest.id, reset));
      startTest();
    };
    bind('btnIgnore', () => train(false));
    bind('btnClearIgnored', () => train(true));
    bind('btnRetry', () => {
      startTest();
    });
    bind('btnDone', leaveTest);
    bind('btnNudge', async () => {
      check(await api.apply_calibration_nudge());
      startTest();
    });
    bind('btnSave', save);
    bind('btnRerecord', async () => {
      await cancelTest();
      await reset();
      if (savedTest) redo = savedTest;
      teach();
    });
  }
  async function save() {
    await cancelTest();
    const res = check(
      redo
        ? await api.rerecord_phrase(redo.id)
        : await api.save_phrase(draft.name, draft.spoken, draft.hotkey),
    );
    const wasFirst = first;
    first = false;
    filter = 'all';
    let cleanupMessage = '';
    try {
      await reset();
      if (wasFirst) await api.setup_draft({});
      await sync();
    } catch (err) {
      cleanupMessage = 'Saved, but setup cleanup failed. Reopen Vistle if needed.';
    }
    scene(
      'success',
      title(
        'Shortcut saved',
        res.phrase.enabled
          ? 'Say “' + esc(res.phrase.phrase) + '” while Vistle is listening. You can pause anytime.'
          : 'This shortcut is off. Turn it on in Voice shortcuts when you’re ready.',
      ) +
        '<article>' +
        mapping() +
        '<div class="center done">' +
        icon('circle-check') +
        'Saved on this computer</div></article>',
      'Ready',
      '<div class="center">' +
        primary('btnDone', 'View my shortcuts ' + icon('arrow-right')) +
        button('another', 'Add another') +
        '</div>',
    );
    if (cleanupMessage) toast(cleanupMessage);
    bind('btnDone', async () => {
      await refresh();
      hub();
    });
    bind('another', async () => {
      await refresh();
      await openSheet();
    });
  }
  function keyFor(p) {
    return PRESETS.find((a) => a.keys === p.hotkey_spec)?.key || 'custom';
  }
  function hub() {
    const count = rows.filter((p) => p.enabled).length;
    const tabs = ['All', 'On', 'Off']
      .map(
        (t, i) =>
          `<button data-filter="${t.toLowerCase()}" aria-pressed="${filter === t.toLowerCase()}">${t} <small>${[rows.length, count, rows.length - count][i]}</small></button>`,
      )
      .join('');
    page(
      'hub',
      `<div class="line"><h2>Voice shortcuts</h2>${primary('btnAdd', icon('plus') + 'New shortcut')}</div>
 <div class="notice" id="ax" hidden>To press keys, enable Vistle in System Settings → Privacy & Security → Accessibility.</div>
 <div class="tabs">${tabs}</div><div class="grid"></div>`,
    );
    document.querySelector('.pause').disabled = true;
    const grid = view.querySelector('.grid');
    for (const p of rows) {
      if (filter !== 'all' && p.enabled !== (filter === 'on')) continue;
      const card = document.createElement('article');
      card.className = 'tile' + (p.enabled ? '' : ' off');
      card.innerHTML = `<div class="line"><div class="line topname">${badge(keyFor(p))}<span class="subtitle">${esc(p.name)}</span></div>
 <div class="line"><button class="edit" aria-label="Edit ${esc(p.phrase)}">${icon('pencil')}</button>
 <button class="switch" role="switch" aria-checked="${p.enabled}" aria-label="${esc(p.phrase)}"><span></span></button></div></div>
 <div class="phrase">“${esc(p.phrase)}”</div><div class="line">${p.action_type === 'hotkey' ? keys(p.hotkey_spec) : 'Launch app'}<button class="test" data-act="test">${icon('play')}Test</button></div>`;
      grid.append(card);
      card.querySelector('.switch').onclick = () =>
        guarded(async () => {
          rows = check(await api.toggle_phrase(p.id)).phrases;
          hub();
        });
      card.querySelector('.test').onclick = () => guarded(() => testScreen(p));
      card.querySelector('.edit').onclick = () => guarded(() => editor(p));
    }
    if (!grid.children.length)
      grid.textContent = rows.length
        ? 'No shortcuts in this view.'
        : 'Add a shortcut to teach Vistle a phrase.';
    bind('btnAdd', openSheet);
    document.querySelectorAll('[data-filter]').forEach(
      (b) =>
        (b.onclick = () => {
          filter = b.dataset.filter;
          hub();
          view.querySelector('[aria-pressed=true]').focus();
        }),
    );
    sync().catch(message);
  }
  function editor(p) {
    page(
      'edit',
      `<div class="line"><h2>Edit shortcut</h2>${button('back', 'Cancel')}</div>
 <form><label>Name<input id="name" maxlength="60" value="${esc(p.name)}"></label>
 <div class="line"><div class="quote">“${esc(p.phrase)}”</div>${button('retrain', 'Record again', 'muted')}</div>
 ${p.action_type === 'hotkey' ? '<label>Keys Vistle presses<input id="hotkey" maxlength="80" value="' + esc(p.hotkey_spec) + '"></label><small>Type keys joined by + or press a key combination.</small>' : ''}
 <div class="line">${button('delete', 'Delete shortcut', 'danger')}${primary('saveKeys', 'Save changes')}</div></form>`,
    );
    if ($('hotkey')) attachKeys();
    bind('back', hub);
    bind('retrain', async () => {
      await reset();
      redo = p;
      draft = { name: p.name, spoken: p.phrase, key: keyFor(p), hotkey: p.hotkey_spec };
      teach();
    });
    bind('delete', async () => {
      if (!$('delete').dataset.confirm) {
        $('delete').dataset.confirm = 'yes';
        $('delete').textContent = 'Confirm deletion';
        return toast('This removes the shortcut and its voice templates.');
      }
      rows = check(await api.delete_phrase(p.id)).phrases;
      filter = 'all';
      hub();
    });
    view.querySelector('form').onsubmit = (e) => {
      e.preventDefault();
      $('saveKeys').click();
    };
    bind('saveKeys', async () => {
      const name = $('name').value.trim(),
        k = $('hotkey')
          ?.value.trim()
          .toLowerCase()
          .replace(/ *\+ */g, '+');
      if (!name || ($('hotkey') && !k)) return toast('Enter a name and shortcut.');
      rows = check(await api.update_phrase(p.id, name, k || null, null)).phrases;
      hub();
    });
  }
  function privacy() {
    const from = stage;
    scene(
      'privacy',
      title('Privacy & permissions', 'Vistle matches your voice on this computer. No account is required.') +
        '<article><b>What stays on your device</b><div>Vistle keeps the shortcut, phrase text and numerical patterns from your training takes. Raw audio is discarded. Your target app has its own privacy settings.</div><b>Microphone</b><div>Pause listening to stop capture. Recording and dry runs use your microphone when you start them.</div>' +
        (isMac()
          ? '<b>Accessibility</b><div>Open System Settings → Privacy & Security → Accessibility and enable Vistle to let it press keys.</div>'
          : '') +
        '</article>',
      '',
      primary('back', 'Back'),
    );
    bind('back', () => {
      if (from === 'welcome') welcome();
      else if (from === 'choose') choose();
      else if (from === 'permissions') permissions();
      else hub();
    });
  }
  bind('privacy', privacy);
  async function about() {
    const from = stage;
    let info = { version: '0.2.1', build: 'beta-1', display_version: '0.2.1 Beta 1', platform: PLATFORM };
    if (api && typeof api.get_version === 'function') {
      try {
        const res = await api.get_version();
        if (res?.ok) info = res;
      } catch (_e) {}
    }
    const osName = info.platform === 'darwin' ? 'macOS' : info.platform === 'win32' ? 'Windows' : info.platform;
    scene(
      'about',
      title('Vistle Beta', 'Local voice shortcuts for your desktop. Free and open source.') +
        `<article><div><b>Version ${esc(info.display_version)}</b></div>
<div>Vistle matches phrases you teach it and presses an existing keyboard shortcut. Matching runs locally and raw microphone audio is discarded after processing. Wispr Flow is separate software.</div>
<details class="build-details"><summary>Build details</summary><dl><dt>Package version</dt><dd>${esc(info.version)}</dd><dt>Build ID</dt><dd>${esc(info.build)}</dd><dt>Platform</dt><dd>${esc(osName)}</dd></dl></details></article>`,
      '',
      primary('back', 'Back'),
    );
    bind('back', () => {
      if (from === 'welcome') welcome();
      else if (from === 'choose') choose();
      else if (from === 'permissions') permissions();
      else hub();
    });
  }
  bind('about', about);
  async function boot() {
    if (api) return;
    api = window.pywebview.api;
    PLATFORM = check(await api.get_platform()).platform;
    const presets = isMac() ? PRESETS_MAC : PRESETS_WIN;
    const primaryKey = isMac() ? 'spot' : 'snip';
    PRESETS = [presets.find((x) => x.key === primaryKey), ...presets.filter((x) => x.key !== primaryKey)];
    await refresh();
    await sync();
    first = !rows.length;
    if (first) {
      const d = check(await api.setup_draft()).draft;
      if (d && PRESETS.some((x) => x.key === d.key)) {
        draft = d;
        choose();
        $('status').textContent = 'Setup resumed. Check your shortcut before recording.';
      } else welcome();
    } else if ((await api.get_start_view()).view === 'enroll') await openSheet();
    else hub();
    setInterval(() => {
      if (['hub', 'permissions'].includes(stage)) sync().catch(message);
    }, 1500);
  }
  window.vistleShow = (dest) =>
    guarded(async () => {
      if (recording) await cancelTake();
      if (stage === 'test') await cancelTest();
      await refresh();
      if (dest === 'enroll' && rows.length) await openSheet();
      else if (stage === 'teach' || (stage === 'test' && !savedTest)) teach();
      else if (rows.length) hub();
      else if (stage === 'permissions') permissions();
      else if (stage !== 'choose') welcome();
    });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !e.defaultPrevented) {
      const id = stage === 'test' ? 'btnX' : stage === 'teach' ? 'btnCancel' : 'back';
      $(id)?.click();
    }
  });
  window.addEventListener('pywebviewready', () => guarded(boot));
  if (window.pywebview?.api) guarded(boot);
})();
