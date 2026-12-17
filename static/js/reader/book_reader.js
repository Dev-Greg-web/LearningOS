// Główny kontroler modułu Book Reader 3D (Client-First PDF + Cloud Sync)
(function () {
  let _activeBook = null;
  let _currentPage = 1;
  let _bookmarkPage = 1;
  let _totalPages = 0;
  let _openSeq = 0;
  let _activeAbortController = null;
  let _activeLoadingTask = null;
  const bookmarkKey = (bookId) => `br_bookmark_${bookId}`;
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
    try { localStorage.setItem(bookmarkKey(_activeBook.id), String(_bookmarkPage)); }
    catch (err) { console.warn('[BookReader] Nie udało się zapisać zakładki lokalnie:', err); }
    updateBookmarkUi();
    const setBtn = document.getElementById('br-set-bookmark-btn');
    if (setBtn) {
      setBtn.textContent = `✓ Przypięto (str. ${_bookmarkPage})`;
      setTimeout(() => { setBtn.textContent = '📌 Przypnij'; }, 1600);
    }
    scheduleSaveProgress(true);
  }
  function updateProgressUi(customText = null, pctOverride = null) {
    const label = document.getElementById('br-progress-label');
    const bar = document.getElementById('br-progress-bar');
    if (customText) {
      if (label) label.textContent = customText;
      if (bar && pctOverride !== null) bar.style.width = `${Math.max(0, Math.min(100, pctOverride))}%`;
      return;
    }
    const pct = _totalPages > 0 ? Math.round((_currentPage / _totalPages) * 100) : 0;
    const jump = document.getElementById('br-page-jump');
    if (jump) { jump.max = String(_totalPages || 1); jump.value = String(_currentPage || 1); }
    if (label) label.textContent = `/ ${_totalPages} · ${pct}%`;
    if (bar) bar.style.width = `${pct}%`;
  }
  function showEmptyMessage(message, retryFn = null) {
    document.getElementById('br-book-viewport')?.classList.add('hidden');
    const empty = document.getElementById('br-empty-state');
    if (empty) {
      empty.classList.remove('hidden');
      const p = empty.querySelector('p');
      if (p) p.textContent = message;
      const lbl = document.getElementById('br-pdf-upload-empty')?.parentElement;
      if (lbl?.firstChild?.nodeType === 3) lbl.firstChild.textContent = (message.includes('file_url') || message.includes('IndexedDB') || message.includes('wyślij ponownie')) ? 'Wybierz i wyślij ponownie\n                  ' : 'Wybierz plik PDF z dysku\n                  ';
    }
    const retryBtn = document.getElementById('br-retry-btn');
    if (retryBtn) {
      retryBtn.classList.toggle('hidden', typeof retryFn !== 'function');
      retryBtn.onclick = typeof retryFn === 'function' ? retryFn : null;
    }
  }
  function scheduleSaveProgress(immediate = false) {
    if (!_activeBook) return;
    window.BookReaderProgress?.schedule(_activeBook, _currentPage, _totalPages, immediate);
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
    window.BookQuickCapture?.syncFromReader?.();
    await window.BookPageFlip3D.renderSpread(_currentPage);
    syncWorkbookOverlays();
    scheduleSaveProgress();
  }

  function stepPage(delta) {
    const step = window.BookPageFlip3D.isDesktopSpread() ? 2 : 1;
    goToPage(_currentPage + delta * step, delta > 0 ? 'next' : 'prev');
  }

  function updateLayoutButtons() {
    const mode = window.BookPageFlip3D.getLayoutMode();
    document.querySelectorAll('[data-br-layout]').forEach((b) => {
      b.classList.toggle('wb-active', b.dataset.brLayout === mode);
    });
  }


  async function openBook(book, preloadedBuffer = null, options = {}) {
    const seq = ++_openSeq;
    _activeAbortController?.abort();
    const controller = new AbortController();
    _activeAbortController = controller;
    if (_activeLoadingTask) { _activeLoadingTask.destroy().catch(() => {}); _activeLoadingTask = null; }
    const isStale = () => seq !== _openSeq || controller.signal.aborted;
    const retryOpen = () => openBook(book, preloadedBuffer);

    _activeBook = book;
    updateProgressUi('Ładowanie silnika PDF...', 0);
    let pdfjs;
    try {
      pdfjs = await window.BookPdfBridge.ensurePdfJs();
    } catch (err) {
      if (isStale()) return;
      console.error('[BookReader] Błąd inicjalizacji silnika PDF:', err);
      updateProgressUi('Błąd silnika PDF', 0);
      return showEmptyMessage(`Nie udało się uruchomić silnika PDF (${err?.message || 'błąd sieci/timeout'}).`, retryOpen);
    }
    if (isStale()) return;

    const bridge = window.BookPdfBridge;
    const resolved = options.skipCache
      ? { cacheKey: bridge.getCacheKey(book), buffer: null, cacheError: null }
      : await bridge.resolveCachedBuffer(book, preloadedBuffer);
    const { cacheKey, buffer, cacheError } = resolved;
    if (isStale()) return;

    const remoteUrl = bridge.getSharedFileUrl(book);
    const sharedUrl = buffer ? null : remoteUrl;
    if (!buffer && !sharedUrl) {
      updateProgressUi('/ 0 · 0%', 0);
      const readReason = cacheError ? ` Odczyt IndexedDB nie powiódł się: ${cacheError}.` : '';
      return showEmptyMessage(`Brak PDF w lokalnym cache IndexedDB i brak file_url w bazie książek.${readReason} Wybierz plik z dysku, aby ponowić upload do chmury.`);
    }

    updateProgressUi(sharedUrl ? 'Łączenie z plikiem...' : 'Otwieranie książki...', 0);
    let doc;
    try {
      const loadingTask = bridge.openPdfDocument(pdfjs, {
        buffer,
        sharedUrl,
        setTask: (t) => { _activeLoadingTask = t; },
        onProgress: (txt, pct) => { if (!isStale()) updateProgressUi(txt, pct); },
      });
      doc = await loadingTask.promise;
      if (_activeLoadingTask === loadingTask) _activeLoadingTask = null;
    } catch (err) {
      if (isStale()) return;
      console.error('[BookReader] Błąd ładowania pliku PDF:', err);
      updateProgressUi('/ 0 · 0%', 0);
      if (!options.skipCache && buffer && remoteUrl && err?.name === 'InvalidPDFException') {
        await bridge.classifyOpenError(err, book, true, cacheKey);
        if (isStale()) return;
        updateProgressUi('Cache lokalny był uszkodzony; pobieram PDF z chmury...', 0);
        return openBook(book, null, { skipCache: true });
      }
      const info = await bridge.classifyOpenError(err, book, Boolean(buffer), cacheKey);
      if (!isStale()) showEmptyMessage(info.message, info.canRetry ? retryOpen : null);
      return;
    }
    if (isStale()) { await doc.destroy().catch(() => {}); return; }
    if (sharedUrl) bridge.cacheLoadedDoc(doc, book, cacheKey, isStale);
    const previousDoc = window.BookPageFlip3D.getPdfDoc();
    if (previousDoc && previousDoc !== doc) await previousDoc.destroy().catch(() => {});
    window.BookPageFlip3D.setPdfDoc(doc);
    _totalPages = doc.numPages;
    _bookmarkPage = Math.min(_totalPages, loadBookmark(book));
    _currentPage = Math.max(1, Math.min(_totalPages, Number(book.current_page || _bookmarkPage)));

    document.getElementById('br-retry-btn')?.classList.add('hidden');
    document.getElementById('br-empty-state')?.classList.add('hidden');
    document.getElementById('br-book-viewport')?.classList.remove('hidden');

    updateBookmarkUi();
    updateProgressUi();
    updateLayoutButtons();
    await window.BookNotesPanel.loadAllNotes(book.id);
    if (isStale()) return;
    if (window.BookWorkbook) {
      await window.BookWorkbook.loadForBook(book.id);
      window.BookWorkbook.setMode?.('study');
    }
    if (isStale()) return;
    if (window.WorkbookFlashcards) window.WorkbookFlashcards.loadForBook(book.id, book.title);
    window.BookNotesPanel.setPage(_currentPage);
    window.BookQuickCapture?.syncFromReader?.();
    await window.BookPageFlip3D.renderSpread(_currentPage);
    if (isStale()) return;
    syncWorkbookOverlays();
    scheduleSaveProgress();
  }

  window.loadBookReaderModule = async function loadBookReaderModule() {
    if (!window.__brBound) {
      window.__brBound = true;
      window.BookLibrary?.bindLibraryEvents({
        getActiveBook: () => _activeBook,
        setActiveBook: (b) => { _activeBook = b; },
        openBook,
        updateProgressUi,
        getTotalPages: () => _totalPages,
      });
      document.getElementById('br-prev-btn')?.addEventListener('click', () => stepPage(-1));
      document.getElementById('br-next-btn')?.addEventListener('click', () => stepPage(1));
      document.getElementById('br-page-jump')?.addEventListener('change', (e) => { const p = Number(e.target.value); if (p >= 1) goToPage(p, p > _currentPage ? 'next' : 'prev'); });
      document.getElementById('br-set-bookmark-btn')?.addEventListener('click', setManualBookmark);
      document.getElementById('br-bookmark-btn')?.addEventListener('click', () => goToPage(_bookmarkPage, 'next'));

      document.querySelectorAll('[data-br-layout]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          window.BookPageFlip3D.setLayoutMode(btn.dataset.brLayout);
          updateLayoutButtons();
          if (window.BookPageFlip3D.getPdfDoc()) {
            await window.BookPageFlip3D.renderSpread(_currentPage);
            syncWorkbookOverlays();
          }
        });
      });

      const updateZoomUi = (z) => { const lbl = document.getElementById('br-zoom-reset-btn'); if (lbl) lbl.textContent = `${Math.round(z * 100)}%`; };
      let _btnZoomTimer = null;
      const applyZoom = (nextZ, instantCss = false) => {
        const stage = document.getElementById('br-book-3d')?.parentElement || document.getElementById('br-stage-wrap');
        const sx = stage?.scrollLeft || 0, sy = stage?.scrollTop || 0;
        const z = window.BookPageFlip3D.setZoomFactor(nextZ, true);
        updateZoomUi(z);
        syncWorkbookOverlays();
        clearTimeout(_btnZoomTimer);
        _btnZoomTimer = setTimeout(async () => {
          window.BookPageFlip3D.setZoomFactor(z, false);
          await window.BookPageFlip3D.renderSpread(_currentPage);
          syncWorkbookOverlays();
          if (stage) { stage.scrollLeft = sx; stage.scrollTop = sy; }
        }, instantCss ? 150 : 10);
        return z;
      };
      document.getElementById('br-zoom-in-btn')?.addEventListener('click', () => applyZoom(window.BookPageFlip3D.getZoomFactor() + 0.2, true));
      document.getElementById('br-zoom-out-btn')?.addEventListener('click', () => applyZoom(window.BookPageFlip3D.getZoomFactor() - 0.2, true));
      document.getElementById('br-zoom-reset-btn')?.addEventListener('click', () => applyZoom(1.0, false));
      document.getElementById('br-zoom-fit-btn')?.addEventListener('click', async () => {
        const stage = document.getElementById('br-book-3d')?.parentElement || document.getElementById('br-stage-wrap');
        updateZoomUi(window.BookPageFlip3D.fitToWidth(stage));
        await window.BookPageFlip3D.renderSpread(_currentPage);
        syncWorkbookOverlays();
      });
      let _wheelZoomTimer = null;
      document.getElementById('br-stage-wrap')?.addEventListener('wheel', (e) => {
        if (!e.ctrlKey && !e.metaKey) return;
        e.preventDefault();
        const stage = e.currentTarget, book = document.getElementById('br-book-3d');
        if (!stage || !book) return;
        const bRect = book.getBoundingClientRect();
        const relX = bRect.width ? (e.clientX - bRect.left) / bRect.width : 0.5;
        const relY = bRect.height ? (e.clientY - bRect.top) / bRect.height : 0.5;
        const z = window.BookPageFlip3D.setZoomFactor(window.BookPageFlip3D.getZoomFactor() * (e.deltaY < 0 ? 1.1 : 0.9), true);
        updateZoomUi(z);
        const nRect = book.getBoundingClientRect();
        stage.scrollLeft += (nRect.left + relX * nRect.width) - e.clientX;
        stage.scrollTop += (nRect.top + relY * nRect.height) - e.clientY;
        syncWorkbookOverlays();
        clearTimeout(_wheelZoomTimer);
        _wheelZoomTimer = setTimeout(async () => {
          const sx = stage.scrollLeft, sy = stage.scrollTop;
          window.BookPageFlip3D.setZoomFactor(z, false);
          await window.BookPageFlip3D.renderSpread(_currentPage);
          syncWorkbookOverlays();
          stage.scrollLeft = sx; stage.scrollTop = sy;
        }, 140);
      }, { passive: false });

      window.BookPageFlip3D.bindSwipeGestures(() => stepPage(-1), () => stepPage(1));
      window.BookReaderResize?.bind(() => window.BookPageFlip3D.renderSpread(_currentPage), syncWorkbookOverlays);
      window.BookNotesPanel.bindEvents((p) => goToPage(p));
      window.BookQuickCapture?.bindEvents(() => ({ book: _activeBook, page: _currentPage }));
      updateLayoutButtons();
    }
    try {
      await window.BookLibrary?.refreshBooksList(_activeBook?.id || null);
      if (typeof refreshIcons === 'function') refreshIcons();
    } catch (err) {
      console.error('[BookReader]', err);
    }
  };
  window.initBookReader = window.loadBookReaderModule;
})();
