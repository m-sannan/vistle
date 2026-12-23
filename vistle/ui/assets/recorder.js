// Only the focused dialog receives keys. No global keyboard hooks.
window.attachShortcutRecorder = function (field, { api, check, keys, shortcutSpec, message }) {
  const record = document.createElement('button');
  record.type = 'button';
  record.className = 'solid';
  record.id = 'recordShortcut';
  record.textContent = 'Record shortcut';
  const preview = document.getElementById('keyPreview');
  const row = document.createElement('div');
  row.className = 'center';
  if (preview) preview.after(row);
  else field.closest('label').after(row);
  row.append(record);
  if (preview) row.append(preview);

  record.onclick = async () => {
    if (record.disabled) return;
    record.disabled = true;
    const dialog = document.createElement('dialog');
    dialog.setAttribute('aria-labelledby', 'shortcutTitle');
    dialog.style.cssText = 'width:min(420px,90vw);padding:24px;border:1px solid var(--vl);border-radius:20px;background:var(--vc);color:var(--vi)';
    dialog.innerHTML = `
      <h2 id="shortcutTitle">Record shortcut</h2>
      <p id="shortcutHint" role="status">Pausing voice triggers…</p>
      <div class="center" style="min-height:56px" id="shortcutKeys" aria-live="polite"></div>
      <p><small>Some system shortcuts may still run. Press Esc to cancel.</small></p>
      <div class="line">
        <button type="button" id="cancelShortcut">Cancel</button>
        <button type="button" id="retryShortcut" disabled>Try again</button>
        <button type="button" id="useShortcut" class="solid" disabled>Use shortcut</button>
      </div>`;
    field.closest('#view').append(dialog);
    const hint = dialog.querySelector('#shortcutHint');
    const caps = dialog.querySelector('#shortcutKeys');
    const use = dialog.querySelector('#useShortcut');
    const retry = dialog.querySelector('#retryShortcut');
    const cancel = dialog.querySelector('#cancelShortcut');
    let token, candidate, timer, done = false;
    const finish = async (apply = false) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      window.removeEventListener('blur', abort);
      document.removeEventListener('visibilitychange', hidden);
      observer.disconnect();
      dialog.close();
      dialog.remove();
      if (apply && candidate && field.isConnected) {
        field.value = candidate;
        field.dispatchEvent(new Event('input', { bubbles: true }));
      }
      try {
        if (token != null) check(await api.end_shortcut(token));
      } catch (error) {
        message(error);
      } finally {
        record.disabled = false;
        if (record.isConnected && document.hasFocus()) record.focus();
      }
    };
    const abort = () => finish();
    const hidden = () => { if (document.hidden) abort(); };
    const observer = new MutationObserver(() => { if (!dialog.isConnected) abort(); });
    observer.observe(document.getElementById('view'), { childList: true });
    dialog.oncancel = cancel.onclick = abort;
    window.addEventListener('blur', abort);
    document.addEventListener('visibilitychange', hidden);
    use.onclick = () => finish(true);
    const listen = () => {
      candidate = '';
      caps.replaceChildren();
      use.disabled = retry.disabled = true;
      hint.textContent = 'Press the keys together. Voice triggers are paused.';
      cancel.focus();
    };
    retry.onclick = listen;
    dialog.onkeydown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        return abort();
      }
      if (event.key === 'Tab' && !event.ctrlKey && !event.altKey && !event.metaKey) return;
      if (candidate && ['Enter', ' '].includes(event.key) && !event.repeat) return;
      event.preventDefault();
      event.stopPropagation();
      if (token == null || event.repeat || event.isComposing || candidate) return;
      const spec = shortcutSpec(event);
      if (spec === '') return;
      if (!spec) {
        hint.textContent = 'That key is unsupported. Try another shortcut.';
        return;
      }
      candidate = spec;
      caps.innerHTML = keys(spec);
      hint.textContent = 'Use these keys for your phrase?';
      use.disabled = retry.disabled = false;
      use.focus();
    };
    try {
      dialog.showModal();
      timer = setTimeout(abort, 45000);
      token = check(await api.begin_shortcut()).token;
      if (done) check(await api.end_shortcut(token));
      else listen();
    } catch (error) {
      await finish();
      message(error);
    }
  };
};
