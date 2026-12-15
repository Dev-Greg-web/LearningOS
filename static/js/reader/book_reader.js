// Główny kontroler modułu Book Reader 3D
(function () {
  let _books = [];
  let _activeBook = null;
  let _currentPage = 1;
  let _bookmarkPage = 1;
  let _totalPages = 0;
  let _saveTimer = null;

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[char]);
  }

  function bookmarkKey(bookId) {
    return `br_bookmark_${bookId}`;
  }

  function loadBookmark(book) {
    const saved = Number(localStorage.getItem(bookmarkKey(book.id)) || 0);
    return saved >= 1 ? saved : Math.max(1, Number(book.current_page || 1));
  }

  function updateBookmarkUi() {
    const btn = document.getElementById('br-bookmark-btn');
    if (btn) btn.textContent = `🔖 Zakładka (${_bookmarkPage})`;
  }

  function setManualBookmark() {
    if (!_activeBook) return;
    _bookmarkPage = _currentPage;
    try {
      localStorage.setItem(bookmarkKey(_activeBook.id), String(_bookmarkPage));
    } catch (_) {}
    updateBookmarkUi();
    const setBtn = document.getElementById('br-set-bookmark-btn');
    if (setBtn) {
      setBtn.textContent = `✓ Przypięto (str. ${_bookmarkPage})`;
      setTimeout(() => { setBtn.textContent = '📌 Przypnij'; }, 1600);
    }
    scheduleSaveProgress(true);
  }

  function updateProgressUi() {
    const pct = _totalPages > 0 ? Math.round((_currentPage / _totalPages) * 100) : 0;
    const label = document.getElementById('br-progress-label');
    const bar = document.getElementById('br-progress-bar');
    if (label) label.textContent = `Strona ${_currentPage} / ${_totalPages} · ${pct}%`;
    if (bar) bar.style.width = `${pct}%`;
  }

  function scheduleSaveProgress(immediate = false) {
    if (!_activeBook) return;
    clearTimeout(_saveTimer);
    const delay = immediate ? 10 : 500;
    _saveTimer = setTimeout(async () => {
      await fetch(`/api/books/${encodeURIComponent(_activeBook.id)}/progress`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_page: _currentPage, total_pages: _totalPages }),
      }).catch(() => {});
    }, delay);
  }

  async function goToPage(page, animateDir = null) {
    const doc = window.BookPageFlip3D.getPdfDoc();
    if (!doc) return;
    const target = Math.max(1, Math.min(doc.numPages, page));
    if (target === _currentPage && animateDir) return;
    if (animateDir) window.BookPageFlip3D.playFlipAnimation(animateDir);
    _currentPage = target;
    updateProgressUi();
    window.BookNotesPanel.setPage(_currentPage);
    await window.BookPageFlip3D.renderSpread(_currentPage);
    scheduleSaveProgress();
  }

  function stepPage(delta) {
    const step = window.BookPageFlip3D.isDesktopSpread() ? 2 : 1;
    goToPage(_currentPage + delta * step, delta > 0 ? 'next' : 'prev');
  }

  async function openBook(book, preloadedBuffer = null) {
    _activeBook = book;
    const pdfjs = await window.BookPdfBridge.ensurePdfJs();
    if (!pdfjs) throw new Error('Nie udało się załadować PDF.js.');
    let buffer = preloadedBuffer || (await window.BookPdfBridge.getPdfFromIdb(book.id));
    if (!buffer) {
      const res = await fetch(`/api/books/${encodeURIComponent(book.id)}/file`);
      if (!res.ok) throw new Error('Wgraj ten plik PDF ponownie na tym urządzeniu.');
      buffer = await res.arrayBuffer();
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
    }

    const doc = await pdfjs.getDocument({ data: buffer }).promise;
    const previousDoc = window.BookPageFlip3D.getPdfDoc();
    if (previousDoc && previousDoc !== doc) await previousDoc.destroy().catch(() => {});
    window.BookPageFlip3D.setPdfDoc(doc);
    _totalPages = doc.numPages;
    _bookmarkPage = Math.min(_totalPages, loadBookmark(book));
    _currentPage = Math.max(1, Math.min(_totalPages, Number(book.current_page || _bookmarkPage)));

    document.getElementById('br-empty-state')?.classList.add('hidden');
    document.getElementById('br-book-viewport')?.classList.remove('hidden');

    updateBookmarkUi();
    updateProgressUi();
    await window.BookNotesPanel.loadAllNotes(book.id);
    window.BookNotesPanel.setPage(_currentPage);
    await window.BookPageFlip3D.renderSpread(_currentPage);
    scheduleSaveProgress();
  }

  async function refreshBooksList(selectId = null) {
    const res = await fetch('/api/books');
    if (!res.ok) return;
    const data = await res.json();
    _books = data.books || [];
    const sel = document.getElementById('br-book-select');
    if (sel) {
      sel.innerHTML = '<option value="">Wybierz książkę PDF...</option>' +
        _books.map((b) => `<option value="${escapeHtml(b.id)}">${escapeHtml(b.title)} (str. ${Number(b.current_page) || 1})</option>`).join('');
      if (selectId) sel.value = selectId;
    }
  }

  async function handlePdfUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const buffer = await file.arrayBuffer();
      const form = new FormData();
      form.append('file', file);
      const response = await fetch('/api/books/upload', { method: 'POST', body: form });
      const data = await response.json().catch(() => ({}));
      const book = data.book || { id: `local_${Date.now()}`, title: file.name, current_page: 1 };
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
      await openBook(book, buffer);
      await refreshBooksList(book.id);
    } catch (err) {
      alert(err.message || 'Nie udało się otworzyć pliku PDF.');
    } finally {
      e.target.value = '';
    }
  }

  window.loadBookReaderModule = async function loadBookReaderModule() {
    if (!window.__brBound) {
      window.__brBound = true;
      document.getElementById('br-pdf-upload')?.addEventListener('change', handlePdfUpload);
      document.getElementById('br-pdf-upload-empty')?.addEventListener('change', handlePdfUpload);
      document.getElementById('br-book-select')?.addEventListener('change', (e) => {
        const b = _books.find((x) => x.id === e.target.value);
        if (b) openBook(b).catch((err) => alert(err.message));
      });
      document.getElementById('br-prev-btn')?.addEventListener('click', () => stepPage(-1));
      document.getElementById('br-next-btn')?.addEventListener('click', () => stepPage(1));
      document.getElementById('br-set-bookmark-btn')?.addEventListener('click', setManualBookmark);
      document.getElementById('br-bookmark-btn')?.addEventListener('click', () => goToPage(_bookmarkPage, 'next'));
      document.getElementById('br-zoom-btn')?.addEventListener('click', async (e) => {
        const z = window.BookPageFlip3D.toggleZoom();
        e.currentTarget.textContent = `🔍 ${Math.round(z * 100)}%`;
        await window.BookPageFlip3D.renderSpread(_currentPage);
      });
      window.BookPageFlip3D.bindSwipeGestures(() => stepPage(-1), () => stepPage(1));
      window.BookNotesPanel.bindEvents((p) => goToPage(p));
    }
    try {
      await refreshBooksList(_activeBook?.id || null);
    } catch (err) {
      console.error('[BookReader]', err);
    }
  };
  window.initBookReader = window.loadBookReaderModule;
})();