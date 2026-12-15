// Główny kontroler modułu Book Reader 3D
(function () {
  let _books = [];
  let _activeBook = null;
  let _currentPage = 1;
  let _bookmarkPage = 1;
  let _totalPages = 0;
  let _saveTimer = null;

  function updateProgressUi() {
    const pct = _totalPages > 0 ? Math.round((_currentPage / _totalPages) * 100) : 0;
    const label = document.getElementById('br-progress-label');
    const bar = document.getElementById('br-progress-bar');
    const saveBmNum = document.getElementById('br-save-bm-num');
    const gotoBmNum = document.getElementById('br-goto-bm-num');
    if (label) label.textContent = `Strona ${_currentPage} / ${_totalPages} · ${pct}%`;
    if (bar) bar.style.width = `${pct}%`;
    if (saveBmNum) saveBmNum.textContent = String(_currentPage);
    if (gotoBmNum) gotoBmNum.textContent = String(_bookmarkPage);
  }

  function scheduleSaveProgress() {
    if (!_activeBook) return;
    clearTimeout(_saveTimer);
    _saveTimer = setTimeout(async () => {
      await fetch(`/api/books/${encodeURIComponent(_activeBook.id)}/progress`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_page: _currentPage, total_pages: _totalPages }),
      }).catch(() => {});
      _activeBook.current_page = _currentPage;
    }, 600);
  }

  async function saveBookmark() {
    if (!_activeBook) return;
    _bookmarkPage = _currentPage;
    updateProgressUi();
    await fetch(`/api/books/${encodeURIComponent(_activeBook.id)}/bookmark`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bookmark_page: _bookmarkPage }),
    }).catch(() => {});
    _activeBook.bookmark_page = _bookmarkPage;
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

  async function openBook(book, preloadedBuffer = null) {
    _activeBook = book;
    const pdfjs = await window.BookPdfBridge.ensurePdfJs();
    let buffer = preloadedBuffer || (await window.BookPdfBridge.getPdfFromIdb(book.id));
    if (!buffer) {
      const res = await fetch(`/api/books/${encodeURIComponent(book.id)}/file`);
      if (!res.ok) {
        alert('Nie znaleziono pliku PDF. Wgraj go ponownie.');
        return;
      }
      buffer = await res.arrayBuffer();
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
    }

    const doc = await pdfjs.getDocument({ data: buffer }).promise;
    window.BookPageFlip3D.setPdfDoc(doc);
    _totalPages = doc.numPages;
    _currentPage = Math.max(1, Math.min(_totalPages, Number(book.current_page || 1)));
    _bookmarkPage = Math.max(1, Math.min(_totalPages, Number(book.bookmark_page || _currentPage)));

    document.getElementById('br-empty-state')?.classList.add('hidden');
    document.getElementById('br-book-viewport')?.classList.remove('hidden');

    updateProgressUi();
    await window.BookNotesPanel.loadAllNotes(book.id);
    window.BookNotesPanel.setPage(_currentPage);
    await window.BookPageFlip3D.renderSpread(_currentPage);
  }

  async function refreshBooksList(selectId = null) {
    const res = await fetch('/api/books');
    if (!res.ok) return;
    const data = await res.json();
    _books = data.books || [];
    const sel = document.getElementById('br-book-select');
    if (sel) {
      sel.innerHTML = '<option value="">Wybierz książkę PDF...</option>' +
        _books.map((b) => `<option value="${b.id}">${b.title} (str. ${b.current_page})</option>`).join('');
      if (selectId) sel.value = selectId;
    }
  }

  async function handlePdfUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    const buffer = await file.arrayBuffer();
    const localId = `book_${Date.now().toString(36)}`;
    const book = { id: localId, title: file.name.replace(/\.pdf$/i, ''), total_pages: 0, current_page: 1, bookmark_page: 1 };

    await window.BookPdfBridge.savePdfToIdb(localId, buffer);
    await openBook(book, buffer);

    try {
      const regRes = await fetch('/api/books/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: localId, title: book.title, total_pages: _totalPages || 0, current_page: 1 }),
      });
      if (regRes.ok) {
        const regData = await regRes.json();
        if (regData.book) {
          _activeBook = regData.book;
          await refreshBooksList(regData.book.id);
        }
      }
    } catch (_) {}
  }

  function stepPages(delta) {
    const step = window.BookPageFlip3D.isDesktopSpread() ? 2 : 1;
    goToPage(_currentPage + delta * step, delta > 0 ? 'next' : 'prev');
  }

  window.loadBookReaderModule = async function loadBookReaderModule() {
    if (!window.__brBound) {
      window.__brBound = true;
      document.getElementById('br-pdf-upload')?.addEventListener('change', handlePdfUpload);
      document.getElementById('br-book-select')?.addEventListener('change', (e) => {
        const b = _books.find((x) => x.id === e.target.value);
        if (b) openBook(b);
      });
      document.getElementById('br-prev-btn')?.addEventListener('click', () => stepPages(-1));
      document.getElementById('br-next-btn')?.addEventListener('click', () => stepPages(1));
      document.getElementById('br-save-bookmark-btn')?.addEventListener('click', saveBookmark);
      document.getElementById('br-goto-bookmark-btn')?.addEventListener('click', () => goToPage(_bookmarkPage));
      document.getElementById('br-zoom-btn')?.addEventListener('click', async (e) => {
        const z = window.BookPageFlip3D.toggleZoom();
        e.currentTarget.textContent = `${Math.round(z * 100)}%`;
        await window.BookPageFlip3D.renderSpread(_currentPage);
      });
      window.BookPageFlip3D.bindSwipeGestures(() => stepPages(-1), () => stepPages(1));
      window.BookNotesPanel.bindEvents((p) => goToPage(p));
    }
    await refreshBooksList(_activeBook?.id || null);
  };
})();
