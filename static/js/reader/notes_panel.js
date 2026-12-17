// Panel notatek per strona dla Book Reader 3D: indeksacja po stronie, szybkie usuwanie, Wispr Flow <textarea>
(function () {
  const SB_STORE_KEY = 'learning_os_second_brain_notes_v1';
  let _bookId = null;
  let _currentPage = 1;
  let _allNotes = [];
  const _notesByPage = new Map();
  let _onJumpToPage = null;
  let _draftTimer = null;
  let _loadSeq = 0;

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function rebuildIndex() {
    _notesByPage.clear();
    for (const n of _allNotes) {
      const p = Number(n.page_number) || 1;
      if (!_notesByPage.has(p)) _notesByPage.set(p, []);
      _notesByPage.get(p).push(n);
    }
  }

  function renderAllNotesSummary() {
    const indexEl = document.getElementById('br-all-notes-index');
    const allListEl = document.getElementById('br-all-notes-list');
    if (indexEl) {
      const pages = [..._notesByPage.keys()].sort((a, b) => a - b);
      indexEl.innerHTML = pages.length
        ? pages.map((p) => `<button type="button" data-jump-page="${p}" class="rounded px-2 py-0.5 text-[11px] border hairline ${p === _currentPage ? 'bg-amber-500 text-black font-bold' : 'bg-surface text-muted hover:text-ink'}">str. ${p}</button>`).join('')
        : '<span class="text-[11px] text-muted">Brak zapisanych stron.</span>';
    }
    if (allListEl) {
      allListEl.innerHTML = _allNotes.map((n) => `
        <div data-jump-page="${Number(n.page_number)}" title="Kliknij, aby skoczyć do strony ${Number(n.page_number)}"
             class="cursor-pointer rounded-lg border border-white/10 bg-white/[0.03] px-2.5 py-1.5 hover:border-amber-400/50 transition">
          <div class="flex items-center justify-between gap-2 text-[10px] text-amber-300 font-semibold">
            <span>Strona ${Number(n.page_number)}</span>
            <div class="flex items-center gap-2">
              <button type="button" data-export-md="${escapeHtml(n.id)}" class="text-emerald-300 hover:underline">.md</button>
              <button type="button" data-del-note="${escapeHtml(n.id)}" class="text-red-400 hover:underline">Usuń</button>
            </div>
          </div>
          <p class="text-[11px] text-ink/90 line-clamp-2 mt-0.5">${escapeHtml(n.note_text || n.highlight_quote || '')}</p>
        </div>
      `).join('');
    }
  }

  function renderPageNotes() {
    const pageNumEl = document.getElementById('br-notes-page-num');
    const countEl = document.getElementById('br-notes-count');
    const listEl = document.getElementById('br-page-notes-list');

    if (pageNumEl) pageNumEl.textContent = String(_currentPage);
    const pageNotes = _notesByPage.get(Number(_currentPage)) || [];
    if (countEl) countEl.textContent = String(pageNotes.length);

    if (listEl) {
      if (pageNotes.length === 0) {
        listEl.innerHTML = '<p class="text-xs text-muted">Brak notatek na tej stronie.</p>';
      } else {
        listEl.innerHTML = pageNotes.map((n) => `
          <div class="rounded-lg border hairline bg-surface p-2.5 space-y-1.5">
            ${n.highlight_quote ? `<blockquote class="border-l-2 border-amber-400 pl-2 text-[11px] italic text-amber-200/90">„${escapeHtml(n.highlight_quote)}”</blockquote>` : ''}
            <p class="text-xs text-ink whitespace-pre-wrap">${escapeHtml(n.note_text)}</p>
            <div class="flex items-center justify-between pt-1">
              <button type="button" data-send-fiszki="${escapeHtml(n.id)}" class="text-[11px] text-sky-300 hover:underline">→ Wyślij do Fiszek</button>
              <button type="button" data-del-note="${escapeHtml(n.id)}" title="Usuń notatkę"
                      class="inline-flex items-center gap-1 text-[11px] text-red-400 hover:text-red-300 hover:underline">
                <i data-lucide="trash-2" class="h-3 w-3"></i><span>Usuń</span>
              </button>
            </div>
          </div>
        `).join('');
        if (typeof refreshIcons === 'function') refreshIcons(listEl);
      }
    }
  }

  function renderNotes(full = true) {
    renderPageNotes();
    if (full) renderAllNotesSummary();
  }

  const draftKey = (bId, page) => `br_note_draft_${bId}_${page}`;

  function loadDraftIntoInput() {
    const noteEl = document.getElementById('br-note-input');
    if (!noteEl || !_bookId || document.activeElement === noteEl) return;
    try {
      noteEl.value = localStorage.getItem(draftKey(_bookId, _currentPage)) || '';
      autoSizeTextarea(noteEl);
    } catch (err) { console.warn('[BookNotesPanel] Nie udało się odczytać szkicu:', err); }
  }

  function autoSizeTextarea(el) {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.max(150, Math.min(360, el.scrollHeight))}px`;
  }

  async function loadAllNotes(bookId) {
    const seq = ++_loadSeq;
    const changedBook = _bookId !== bookId;
    _bookId = bookId;
    if (changedBook) { _allNotes = []; rebuildIndex(); renderNotes(true); }
    if (!bookId) {
      _allNotes = [];
      rebuildIndex();
      renderNotes(true);
      return;
    }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/notes`);
      const data = res.ok ? await res.json() : null;
      if (seq !== _loadSeq) return;
      _allNotes = data?.notes || [];
      if (!res.ok) console.warn('[BookNotesPanel] Pobranie notatek nie powiodło się:', res.status);
    } catch (err) {
      if (seq !== _loadSeq) return;
      _allNotes = [];
      console.warn('[BookNotesPanel] Nie udało się pobrać notatek:', err);
    }
    rebuildIndex();
    renderNotes(true);
    loadDraftIntoInput();
  }

  async function addNote() {
    if (!_bookId) return;
    const bookId = _bookId, page = _currentPage;
    const noteEl = document.getElementById('br-note-input');
    const quoteEl = document.getElementById('br-quote-input');
    const noteText = (noteEl?.value || '').trim();
    const quoteText = (quoteEl?.value || '').trim();
    if (!noteText && !quoteText) return;

    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/notes/${page}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note_text: noteText, highlight_quote: quoteText }),
      });
      if (res.ok) {
        const data = await res.json();
        if (_bookId !== bookId) return;
        if (data.note) _allNotes.unshift(data.note);
        if (noteEl) { noteEl.value = ''; autoSizeTextarea(noteEl); }
        if (quoteEl) quoteEl.value = '';
        try { localStorage.removeItem(draftKey(bookId, page)); }
        catch (err) { console.warn('[BookNotesPanel] Nie udało się usunąć lokalnego szkicu:', err); }
        rebuildIndex();
        renderNotes(true);
      } else console.warn('[BookNotesPanel] Zapis notatki nie powiódł się:', res.status);
    } catch (err) { console.error('[BookNotesPanel] Nie udało się zapisać notatki:', err); }
  }

  function deleteNoteOptimistic(id) {
    if (!id) return;
    _allNotes = _allNotes.filter((n) => n.id !== id);
    rebuildIndex();
    renderNotes(true);
    try {
      const sbList = JSON.parse(localStorage.getItem(SB_STORE_KEY) || '[]');
      localStorage.setItem(SB_STORE_KEY, JSON.stringify(sbList.filter((n) => n.id !== id)));
    } catch (err) { console.warn('[BookNotesPanel] Nie udało się usunąć notatki z lokalnego cache:', err); }
    if (_bookId) {
      const bookId = _bookId;
      fetch(`/api/books/${encodeURIComponent(bookId)}/notes/${encodeURIComponent(id)}`, { method: 'DELETE' })
        .then((res) => { if (!res.ok) console.warn('[BookNotesPanel] Usunięcie notatki z serwera nie powiodło się:', res.status); })
        .catch((err) => console.warn('[BookNotesPanel] Nie udało się usunąć notatki z serwera:', err));
    }
  }

  function bindEvents(onJumpToPage) {
    _onJumpToPage = onJumpToPage;
    const panel = document.getElementById('br-notes-panel');
    const noteEl = document.getElementById('br-note-input');
    document.getElementById('br-notes-toggle-btn')?.addEventListener('click', () => panel?.classList.toggle('hidden'));
    document.getElementById('br-notes-close-btn')?.addEventListener('click', () => panel?.classList.add('hidden'));
    document.getElementById('br-add-note-btn')?.addEventListener('click', addNote);
    document.getElementById('br-export-md-zip-btn')?.addEventListener('click', () => {
      if (_bookId) window.location.href = `/api/books/${encodeURIComponent(_bookId)}/notes/export-md`;
    });

    if (noteEl) {
      noteEl.addEventListener('input', () => {
        autoSizeTextarea(noteEl);
        if (!_bookId) return;
        clearTimeout(_draftTimer);
        const snapBook = _bookId, snapPage = _currentPage, snapVal = noteEl.value;
        _draftTimer = setTimeout(() => {
          try {
            if (snapVal) localStorage.setItem(draftKey(snapBook, snapPage), snapVal);
            else localStorage.removeItem(draftKey(snapBook, snapPage));
          } catch (err) { console.warn('[BookNotesPanel] Nie udało się zapisać szkicu:', err); }
        }, 400);
      });
      noteEl.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); addNote(); }
      });
    }

    panel?.addEventListener('click', async (e) => {
      const delBtn = e.target.closest('[data-del-note]');
      if (delBtn) { e.stopPropagation(); deleteNoteOptimistic(delBtn.dataset.delNote); return; }
      const mdBtn = e.target.closest('[data-export-md]');
      if (mdBtn && window.SecondBrainMd) {
        e.stopPropagation();
        const note = _allNotes.find((n) => n.id === mdBtn.dataset.exportMd);
        if (note) {
          const title = document.querySelector('#br-book-select option:checked')?.textContent?.replace(/\s*\(str\.\s*\d+\)\s*$/, '') || 'Książka';
          window.SecondBrainMd.downloadMarkdownFile({ id: note.id, type: 'ksiazka', source: title, page: note.page_number, body: note.note_text, quote: note.highlight_quote, created: note.updated_at });
        }
        return;
      }
      const jumpBtn = e.target.closest('[data-jump-page]');
      if (jumpBtn && _onJumpToPage) { _onJumpToPage(Number(jumpBtn.dataset.jumpPage)); return; }
      const fiszkiBtn = e.target.closest('[data-send-fiszki]');
      if (fiszkiBtn) {
        const note = _allNotes.find((n) => n.id === fiszkiBtn.dataset.sendFiszki);
        if (note) {
          await fetch('/api/fiszki/decks', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              id: `book_${_bookId}`,
              name: `Notatki z książki (str. ${note.page_number})`,
              subject: 'Book Reader 3D',
              cards: [{ front: note.highlight_quote || `Strona ${note.page_number}`, back: note.note_text }],
            }),
          });
          fiszkiBtn.textContent = '✓ Wysłano do Fiszek';
        }
      }
    });
  }

  window.BookNotesPanel = {
    bindEvents,
    loadAllNotes,
    setPage(page) {
      _currentPage = Number(page) || 1;
      renderNotes(false);
      loadDraftIntoInput();
    },
  };
})();
