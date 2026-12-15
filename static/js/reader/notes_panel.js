// Panel notatek per strona dla Book Reader 3D + eksport do Fiszek
(function () {
  let _bookId = null;
  let _currentPage = 1;
  let _allNotes = [];
  let _onJumpToPage = null;

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderNotes() {
    const pageNumEl = document.getElementById('br-notes-page-num');
    const countEl = document.getElementById('br-notes-count');
    const listEl = document.getElementById('br-page-notes-list');
    const indexEl = document.getElementById('br-all-notes-index');

    if (pageNumEl) pageNumEl.textContent = String(_currentPage);
    const pageNotes = _allNotes.filter((n) => Number(n.page_number) === Number(_currentPage));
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
              <button type="button" data-del-note="${escapeHtml(n.id)}" class="text-[11px] text-red-400 hover:underline">Usuń</button>
            </div>
          </div>
        `).join('');
      }
    }

    if (indexEl) {
      const pagesWithNotes = [...new Set(_allNotes.map((n) => Number(n.page_number)))].sort((a, b) => a - b);
      indexEl.innerHTML = pagesWithNotes.length
        ? pagesWithNotes.map((p) => `<button type="button" data-jump-page="${p}" class="rounded px-2 py-0.5 text-[11px] border hairline ${p === _currentPage ? 'bg-amber-500 text-black font-bold' : 'bg-surface text-muted hover:text-ink'}">str. ${p}</button>`).join('')
        : '<span class="text-[11px] text-muted">Brak zapisanych stron.</span>';
    }
  }

  async function loadAllNotes(bookId) {
    _bookId = bookId;
    if (!bookId) {
      _allNotes = [];
      renderNotes();
      return;
    }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/notes`);
      if (res.ok) {
        const data = await res.json();
        _allNotes = data.notes || [];
      } else {
        _allNotes = [];
      }
    } catch (_) {
      _allNotes = [];
    }
    renderNotes();
  }

  async function addNote() {
    if (!_bookId) return;
    const noteEl = document.getElementById('br-note-input');
    const quoteEl = document.getElementById('br-quote-input');
    const noteText = (noteEl?.value || '').trim();
    const quoteText = (quoteEl?.value || '').trim();
    if (!noteText && !quoteText) return;

    try {
      const res = await fetch(`/api/books/${encodeURIComponent(_bookId)}/notes/${_currentPage}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note_text: noteText, highlight_quote: quoteText }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.note) _allNotes.unshift(data.note);
        if (noteEl) noteEl.value = '';
        if (quoteEl) quoteEl.value = '';
        renderNotes();
      }
    } catch (_) {}
  }

  function bindEvents(onJumpToPage) {
    _onJumpToPage = onJumpToPage;
    const panel = document.getElementById('br-notes-panel');
    document.getElementById('br-notes-toggle-btn')?.addEventListener('click', () => panel?.classList.toggle('hidden'));
    document.getElementById('br-notes-close-btn')?.addEventListener('click', () => panel?.classList.add('hidden'));
    document.getElementById('br-add-note-btn')?.addEventListener('click', addNote);

    panel?.addEventListener('click', async (e) => {
      const jumpBtn = e.target.closest('[data-jump-page]');
      if (jumpBtn && _onJumpToPage) {
        _onJumpToPage(Number(jumpBtn.dataset.jumpPage));
        return;
      }
      const delBtn = e.target.closest('[data-del-note]');
      if (delBtn && _bookId) {
        const id = delBtn.dataset.delNote;
        const res = await fetch(`/api/books/${encodeURIComponent(_bookId)}/notes/${encodeURIComponent(id)}`, { method: 'DELETE' });
        if (res.ok) {
          _allNotes = _allNotes.filter((n) => n.id !== id);
          renderNotes();
        }
        return;
      }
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
      _currentPage = page;
      renderNotes();
    },
  };
})();
