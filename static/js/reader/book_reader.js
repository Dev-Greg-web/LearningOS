// Główny kontroler modułu Book Reader 3D (Client-First PDF + Cloud Sync)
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

  function localBooksKey() {
    return 'learning_os_local_books_v1';
  }

  function getLocalBooks() {
    try {
      return JSON.parse(localStorage.getItem(localBooksKey()) || '[]');
    } catch (_) {
      return [];
    }
  }

  function saveLocalBookMeta(book) {
    try {
      const list = getLocalBooks().filter((b) => b.id !== book.id);
      list.unshift(book);
      localStorage.setItem(localBooksKey(), JSON.stringify(list.slice(0, 50)));
    } catch (_) {}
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
    if (btn) {
      btn.innerHTML = `<i data-lucide="bookmark" class="h-3.5 w-3.5"></i><span>Zakładka (${_bookmarkPage})</span>`;
      if (typeof refreshIcons === 'function') refreshIcons();
    }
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

  function updateProgressUi(customText = null) {
    const label = document.getElementById('br-progress-label');
    const bar = document.getElementById('br-progress-bar');
    if (customText) {
      if (label) label.textContent = customText;
      return;
    }
    const pct = _totalPages > 0 ? Math.round((_currentPage / _totalPages) * 100) : 0;
    if (label) label.textContent = `Strona ${_currentPage} / ${_totalPages} · ${pct}%`;
    if (bar) bar.style.width = `${pct}%`;
  }

  function scheduleSaveProgress(immediate = false) {
    if (!_activeBook) return;
    _activeBook.current_page = _currentPage;
    _activeBook.total_pages = _totalPages;
    saveLocalBookMeta(_activeBook);
    clearTimeout(_saveTimer);
    const delay = immediate ? 10 : 500;
    _saveTimer = setTimeout(async () => {
      await fetch(`/api/books/${encodeURIComponent(_activeBook.id)}/progress`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_page: _currentPage,
          total_pages: _totalPages,
          title: _activeBook.title || '',
        }),
      }).catch(() => {});
    }, delay);
  }

  function syncWorkbookOverlays() {
    if (!window.BookWorkbook) return;
    if (window.BookPageFlip3D.isDesktopSpread()) {
      const leftPage = _currentPage % 2 === 1 ? _currentPage : _currentPage - 1;
      const rightPage = leftPage + 1 <= _totalPages ? leftPage + 1 : 0;
      window.BookWorkbook.renderSpreadOverlays(leftPage, rightPage);
    } else {
      window.BookWorkbook.renderSpreadOverlays(0, _currentPage);
    }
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
    syncWorkbookOverlays();
    scheduleSaveProgress();
  }

  function stepPage(delta) {
    const step = window.BookPageFlip3D.isDesktopSpread() ? 2 : 1;
    goToPage(_currentPage + delta * step, delta > 0 ? 'next' : 'prev');
  }

  async function openBook(book, preloadedBuffer = null) {
    _activeBook = book;
    updateProgressUi('Ładowanie silnika PDF...');
    const pdfjs = await window.BookPdfBridge.ensurePdfJs();
    if (!pdfjs) throw new Error('Nie udało się załadować biblioteki PDF.js z internetu.');

    let buffer = preloadedBuffer || (await window.BookPdfBridge.getPdfFromIdb(book.id));
    if (!buffer && (book.filename || book.title)) {
      buffer = await window.BookPdfBridge.getPdfFromIdb(`name:${book.filename || book.title}`);
      if (buffer) await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
    }
    if (!buffer) {
      const showMissing = () => {
        document.getElementById('br-book-viewport')?.classList.add('hidden');
        const empty = document.getElementById('br-empty-state');
        if (empty) {
          empty.classList.remove('hidden');
          const p = empty.querySelector('p');
          if (p) p.textContent = `Plik PDF «${book.title}» jest zapisany lokalnie na innym urządzeniu — wskaż go z dysku, aby otworzyć z Twoimi wpisami.`;
        }
      };
      if (book.has_server_file === false) {
        showMissing();
        return;
      }
      const res = await fetch(`/api/books/${encodeURIComponent(book.id)}/file`);
      if (!res.ok || (res.headers.get('content-type') || '').includes('application/json')) {
        showMissing();
        return;
      }
      buffer = await res.arrayBuffer();
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
    }

    updateProgressUi('Otwieranie książki...');
    let doc;
    try {
      doc = await pdfjs.getDocument({ data: new Uint8Array(buffer) }).promise;
    } catch (_) {
      await window.BookPdfBridge.deletePdfFromIdb?.(book.id);
      if (book.title) await window.BookPdfBridge.deletePdfFromIdb?.(`name:${book.title}`);
      document.getElementById('br-book-viewport')?.classList.add('hidden');
      const empty = document.getElementById('br-empty-state');
      if (empty) {
        empty.classList.remove('hidden');
        const p = empty.querySelector('p');
        if (p) p.textContent = `Bufor pliku «${book.title}» był uszkodzony — wskaż plik PDF z dysku ponownie.`;
      }
      updateProgressUi('Strona 0 / 0 · 0%');
      return;
    }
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
    if (window.BookWorkbook) await window.BookWorkbook.loadForBook(book.id);
    window.BookNotesPanel.setPage(_currentPage);
    await window.BookPageFlip3D.renderSpread(_currentPage);
    syncWorkbookOverlays();
    scheduleSaveProgress();
  }

  async function refreshBooksList(selectId = null) {
    const localList = getLocalBooks();
    let serverList = [];
    try {
      const res = await fetch('/api/books');
      if (res.ok) {
        const data = await res.json();
        serverList = data.books || [];
      }
    } catch (_) {}

    const merged = new Map();
    [...serverList, ...localList].forEach((b) => {
      if (b && b.id && b.title && b.title !== 'Lokalny PDF' && !merged.has(b.id)) merged.set(b.id, b);
    });
    _books = Array.from(merged.values());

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
      updateProgressUi('Wczytywanie pliku PDF...');
      const buffer = await file.arrayBuffer();
      const stableId = `book_${file.name.replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 40)}_${file.size}`;
      let book = { id: stableId, title: file.name, current_page: 1, total_pages: 0 };

      // Zapisz natychmiast w przeglądarce (działa nawet dla plików > 4.5 MB na Vercel)
      await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
      await window.BookPdfBridge.savePdfToIdb(`name:${file.name}`, buffer);
      saveLocalBookMeta(book);

      // Otwórz od razu bez czekania na upload przez sieć
      await openBook(book, buffer);
      await fetch('/api/books/register-local', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          book_id: book.id,
          title: file.name,
          total_pages: _totalPages,
          file_size: file.size,
        }),
      }).catch(() => {});
      await refreshBooksList(book.id);

      // Jeśli plik < 3.8 MB, zsynchronizuj też plik z backendem w tle
      if (file.size < 3.8 * 1024 * 1024) {
        const form = new FormData();
        form.append('file', file);
        fetch('/api/books/upload', { method: 'POST', body: form })
          .then((r) => (r.ok ? r.json() : null))
          .then(async (data) => {
            if (data?.book?.id && data.book.id !== book.id) {
              await window.BookPdfBridge.savePdfToIdb(data.book.id, buffer);
              saveLocalBookMeta(data.book);
              _activeBook = data.book;
              await refreshBooksList(data.book.id);
            }
          })
          .catch(() => {});
      }
    } catch (err) {
      updateProgressUi('Strona 0 / 0 · 0%');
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
      document.getElementById('br-rename-book-btn')?.addEventListener('click', async () => {
        const sel = document.getElementById('br-book-select');
        const id = sel?.value || _activeBook?.id;
        const cur = _books.find((x) => x.id === id);
        if (!id || !cur) return;
        const nextTitle = prompt('Nowa nazwa książki:', cur.title || '');
        if (!nextTitle || !nextTitle.trim()) return;
        const res = await fetch(`/api/books/${encodeURIComponent(id)}/rename`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: nextTitle.trim() }),
        }).catch(() => null);
        if (res && res.ok) {
          cur.title = nextTitle.trim();
          saveLocalBookMeta(cur);
          await refreshBooksList(id);
        }
      });
      document.getElementById('br-delete-book-btn')?.addEventListener('click', async () => {
        const sel = document.getElementById('br-book-select');
        const id = sel?.value || _activeBook?.id;
        if (!id) return;
        const cur = _books.find((x) => x.id === id);
        await fetch(`/api/books/${encodeURIComponent(id)}`, { method: 'DELETE' }).catch(() => {});
        await window.BookPdfBridge.deletePdfFromIdb?.(id);
        if (cur?.title) await window.BookPdfBridge.deletePdfFromIdb?.(`name:${cur.title}`);
        try {
          const list = getLocalBooks().filter((b) => b.id !== id);
          localStorage.setItem(localBooksKey(), JSON.stringify(list));
        } catch (_) {}
        if (_activeBook?.id === id) _activeBook = null;
        await refreshBooksList(null);
        if (typeof refreshIcons === 'function') refreshIcons();
      });
      document.getElementById('br-prev-btn')?.addEventListener('click', () => stepPage(-1));
      document.getElementById('br-next-btn')?.addEventListener('click', () => stepPage(1));
      document.getElementById('br-set-bookmark-btn')?.addEventListener('click', setManualBookmark);
      document.getElementById('br-bookmark-btn')?.addEventListener('click', () => goToPage(_bookmarkPage, 'next'));
      document.getElementById('br-zoom-btn')?.addEventListener('click', async (e) => {
        const stage = document.getElementById('br-stage-wrap');
        const sx = stage?.scrollLeft || 0, sy = stage?.scrollTop || 0;
        const z = window.BookPageFlip3D.toggleZoom();
        e.currentTarget.innerHTML = `<i data-lucide="zoom-in" class="h-3.5 w-3.5"></i><span>${Math.round(z * 100)}%</span>`;
        if (typeof refreshIcons === 'function') refreshIcons();
        await window.BookPageFlip3D.renderSpread(_currentPage);
        syncWorkbookOverlays();
        if (stage) { stage.scrollLeft = sx; stage.scrollTop = sy; }
      });
      window.BookPageFlip3D.bindSwipeGestures(() => stepPage(-1), () => stepPage(1));
      window.BookNotesPanel.bindEvents((p) => goToPage(p));
    }
    try {
      await refreshBooksList(_activeBook?.id || null);
      if (typeof refreshIcons === 'function') refreshIcons();
    } catch (err) {
      console.error('[BookReader]', err);
    }
  };
  window.initBookReader = window.loadBookReaderModule;
})();