// Kontroler szybkich notatek (Quick Capture) do Second Brain (.md) w Book Reader 3D
(function () {
  const STORE_KEY = 'learning_os_second_brain_notes_v1';
  let _type = 'ksiazka';
  let _getContext = () => ({ book: null, page: 1 });

  function loadStoredNotes() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY) || '[]'); } catch (_) { return []; }
  }

  function saveStoredNote(note) {
    const list = loadStoredNotes().filter((n) => n.id !== note.id);
    list.unshift(note);
    try { localStorage.setItem(STORE_KEY, JSON.stringify(list.slice(0, 500))); } catch (_) {}
    return list;
  }

  function setType(nextType) {
    _type = nextType === 'ciekawostka' ? 'ciekawostka' : 'ksiazka';
    document.querySelectorAll('.br-qc-type-btn').forEach((btn) => {
      const active = btn.dataset.qcType === _type;
      btn.classList.toggle('wb-active', active);
      btn.classList.toggle('text-muted', !active);
    });
    const pageEl = document.getElementById('br-qc-page-input');
    const sourceEl = document.getElementById('br-qc-source-input');
    if (pageEl) pageEl.classList.toggle('hidden', _type === 'ciekawostka');
    if (sourceEl) {
      if (_type === 'ksiazka') {
        const ctx = _getContext();
        if (ctx.book?.title) sourceEl.value = ctx.book.title;
        if (pageEl) pageEl.value = String(ctx.page || 1);
      } else if (sourceEl.value === _getContext().book?.title) {
        sourceEl.value = '';
      }
      sourceEl.placeholder = _type === 'ksiazka' ? 'Źródło (nazwa PDF)' : 'Temat / źródło (opcjonalnie)';
    }
  }

  function syncFromReader() {
    if (_type !== 'ksiazka') return;
    const ctx = _getContext();
    const sourceEl = document.getElementById('br-qc-source-input');
    const pageEl = document.getElementById('br-qc-page-input');
    if (sourceEl && ctx.book?.title) sourceEl.value = ctx.book.title;
    if (pageEl) pageEl.value = String(ctx.page || 1);
  }

  function openDrawer(forceOpen = null) {
    const drawer = document.getElementById('br-quick-capture-drawer');
    if (!drawer) return;
    const nextShow = forceOpen === null ? drawer.classList.contains('hidden') : Boolean(forceOpen);
    drawer.classList.toggle('hidden', !nextShow);
    if (nextShow) {
      syncFromReader();
      document.getElementById('br-qc-body-input')?.focus();
    }
  }

  function buildNotePayload() {
    const md = window.SecondBrainMd;
    const body = (document.getElementById('br-qc-body-input')?.value || '').trim();
    const source = (document.getElementById('br-qc-source-input')?.value || '').trim();
    const page = _type === 'ksiazka' ? Math.max(1, Number(document.getElementById('br-qc-page-input')?.value || 1)) : null;
    const tags = md.parseTags(document.getElementById('br-qc-tags-input')?.value || '');
    const links = md.extractWikilinks(body);
    return {
      id: `sb_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
      type: _type,
      source: source || (_type === 'ciekawostka' ? 'Ciekawostka' : 'Książka PDF'),
      page,
      tags,
      links,
      body,
      created: new Date().toISOString(),
    };
  }

  function setStatus(msg) {
    const el = document.getElementById('br-qc-status');
    if (!el) return;
    el.textContent = msg;
    if (msg) setTimeout(() => { if (el.textContent === msg) el.textContent = ''; }, 2400);
  }

  async function saveQuickNote() {
    const note = buildNotePayload();
    if (!note.body) return setStatus('Wpisz treść notatki.');
    saveStoredNote(note);

    const ctx = _getContext();
    if (note.type === 'ksiazka' && ctx.book?.id) {
      const metaLine = note.tags.length ? `\n\n#${note.tags.join(' #')}` : '';
      const res = await fetch(`/api/books/${encodeURIComponent(ctx.book.id)}/notes/${note.page}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note_text: `${note.body}${metaLine}`, highlight_quote: '' }),
      }).catch(() => null);
      if (res?.ok && window.BookNotesPanel?.loadAllNotes) {
        await window.BookNotesPanel.loadAllNotes(ctx.book.id);
      }
    }
    const bodyEl = document.getElementById('br-qc-body-input');
    if (bodyEl) bodyEl.value = '';
    setStatus(`✓ Zapisano (${note.links.length} linków)`);
  }

  function downloadQuickNote() {
    const note = buildNotePayload();
    if (!note.body) return setStatus('Wpisz treść notatki.');
    window.SecondBrainMd.downloadMarkdownFile(note);
    setStatus('✓ Pobrano .md');
  }

  function bindEvents(getContext) {
    _getContext = getContext;
    if (window.__brQcBound) return;
    window.__brQcBound = true;

    document.getElementById('br-quick-note-btn')?.addEventListener('click', () => openDrawer());
    document.getElementById('br-qc-close-btn')?.addEventListener('click', () => openDrawer(false));
    document.querySelectorAll('.br-qc-type-btn').forEach((btn) => {
      btn.addEventListener('click', () => setType(btn.dataset.qcType));
    });
    document.getElementById('br-qc-save-btn')?.addEventListener('click', saveQuickNote);
    document.getElementById('br-qc-download-btn')?.addEventListener('click', downloadQuickNote);

    document.addEventListener('keydown', (e) => {
      const mod = typeof state !== 'undefined' ? state?.activeModule : window.state?.activeModule;
      if (mod !== 'book-reader') return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const act = document.activeElement;
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(act?.tagName || '') || act?.isContentEditable) return;
      if (!document.getElementById('br-snip-modal')?.classList.contains('hidden')) return;
      if (!document.getElementById('br-fc-study-modal')?.classList.contains('hidden')) return;
      if (e.key.toLowerCase() === 'n') {
        e.preventDefault();
        openDrawer();
      }
    });
  }

  window.BookQuickCapture = {
    bindEvents,
    openDrawer,
    syncFromReader,
    loadStoredNotes,
  };
})();
