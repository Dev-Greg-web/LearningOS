// Główny kontroler modułu Book Reader 3D
(function () {
  let _books = [];
  let _activeBook = null;
  let _currentPage = 1;
  let _totalPages = 0;
  let _saveTimer = null;

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[char]);
  }

  function updateProgressUi() {
    const pct = _totalPages > 0 ? Math.round((_currentPage / _totalPages) * 100) : 0;
    const label = document.getElementById('br-progress-label');
    const bar = document.getElementById('br-progress-bar');
    if (label) label.textContent = `Strona ${_currentPage} / ${_totalPages} · ${pct}%`;
    if (bar) bar.style.width = `${pct}%`;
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
    if (!pdfjs) throw new Error('Nie udało się załadować PDF.js. Sprawdź połączenie z CDN.');
    let buffer = preloadedBuffer || (await window.BookPdfBridge.getPdfFromIdb(book.id));
    if (!buffer) {
      const res = await fetch(`/api/books/${encodeURIComponent(book.id)}/file`);
      if (!res.ok) {
        throw new Error('Nie znaleziono pliku PDF. Wgraj go ponownie na tym urządzeniu.');
      }
      buffer = await res.arrayBuffer();
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
    }

    const doc = await pdfjs.getDocument({ data: buffer }).promise;
    const previousDoc = window.BookPageFlip3D.getPdfDoc();
    if (previousDoc && previousDoc !== doc) await previousDoc.destroy().catch(() => {});
    window.BookPageFlip3D.setPdfDoc(doc);
    _totalPages = doc.numPages;
    _currentPage = Math.max(1, Math.min(_totalPages, Number(book.current_page || 1)));

    document.getElementById('br-empty-state')?.classList.add('hidden');
    document.getElementById('br-book-viewport')?.classList.remove('hidden');

    updateProgressUi();
    await window.BookNotesPanel.loadAllNotes(book.id);
    window.BookNotesPanel.setPage(_currentPage);
    await window.BookPageFlip3D.renderSpread(_currentPage);
    scheduleSaveProgress();
  }

  async function refreshBooksList(selectId = null) {
    const res = await fetch('/api/books');
    if (!res.ok) throw new Error('Nie udało się pobrać biblioteki książek.');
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
      if (!response.ok || !data.book) throw new Error(data.detail || 'Nie udało się zapisać pliku PDF.');
      await window.BookPdfBridge.savePdfToIdb(data.book.id, buffer);
      await openBook(data.book, buffer);
      await refreshBooksList(data.book.id);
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
      document.getElementById('br-book-select')?.addEventListener('change', (e) => {
        const b = _books.find((x) => x.id === e.target.value);
        if (b) openBook(b).catch((err) => alert(err.message));
      });
      document.getElementById('br-prev-btn')?.addEventListener('click', () => goToPage(_currentPage - 1, 'prev'));
      document.getElementById('br-next-btn')?.addEventListener('click', () => goToPage(_currentPage + 1, 'next'));
      document.getElementById('br-bookmark-btn')?.addEventListener('click', () => {
        if (_activeBook?.current_page) goToPage(Number(_activeBook.current_page));
      });
      window.BookPageFlip3D.bindSwipeGestures(
        () => goToPage(_currentPage - 1, 'prev'),
        () => goToPage(_currentPage + 1, 'next')
      );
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
