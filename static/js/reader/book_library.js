// Zarządzanie biblioteką książek PDF (lista, upload, zmiana nazwy, usuwanie, localStorage)
(function () {
  const LOCAL_KEY = 'learning_os_local_books_v1';
  let _books = [];
  let _localPreviewUrl = null;

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[ch]);
  }

  function getLocalBooks() {
    try { return JSON.parse(localStorage.getItem(LOCAL_KEY) || '[]'); }
    catch (err) { console.warn('[BookLibrary] Nie udało się odczytać metadanych lokalnych:', err); return []; }
  }

  function saveLocalBookMeta(book) {
    try {
      const list = getLocalBooks().filter((b) => b.id !== book.id);
      list.unshift(book);
      localStorage.setItem(LOCAL_KEY, JSON.stringify(list.slice(0, 50)));
    } catch (err) { console.warn('[BookLibrary] Nie udało się zapisać metadanych lokalnych:', err); }
  }

  async function responseError(res, action) {
    let detail = '';
    try {
      const rawText = await res.text();
      if (rawText) {
        console.error(`[BookLibrary] Błąd HTTP ${res.status} (${action}):`, rawText);
        try {
          const data = JSON.parse(rawText);
          const errVal = data.detail ?? data.error;
          if (typeof errVal === 'string') detail = errVal;
          else if (errVal && typeof errVal === 'object') detail = errVal.message || errVal.code || JSON.stringify(errVal);
          else if (typeof data.message === 'string') detail = data.message;
        } catch {
          detail = rawText.slice(0, 240);
        }
      }
    } catch (err) {
      console.warn('[BookLibrary] Nie udało się odczytać treści błędu dla operacji:', action, err);
    }
    return String(detail || `${action} nie powiodło się (HTTP ${res.status}).`);
  }

  function showUploadStatus(message) {
    const status = document.getElementById('br-reader-status');
    if (!status) { console.warn('[BookLibrary]', message); return; }
    status.textContent = message;
    status.classList.remove('hidden');
    clearTimeout(status._hideTimer);
    status._hideTimer = setTimeout(() => status.classList.add('hidden'), 9000);
  }

  async function refreshBooksList(selectId = null) {
    const localList = getLocalBooks();
    let serverList = [];
    try {
      const res = await fetch('/api/books');
      if (res.ok) serverList = (await res.json()).books || [];
    } catch (err) { console.warn('[BookLibrary] Nie udało się odświeżyć biblioteki z serwera:', err); }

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
    return _books;
  }

  function bindLibraryEvents({ getActiveBook, setActiveBook, openBook, updateProgressUi, getTotalPages }) {
    const handlePdfUpload = async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      let previewUrl = null;
      try {
        if (!file.name.toLowerCase().endsWith('.pdf')) throw new Error('Wybierz plik z rozszerzeniem .pdf.');
        if (!file.size || file.size > 250 * 1024 * 1024) throw new Error('Rozmiar PDF musi wynosić od 1 bajta do 250 MB.');
        const header = await file.slice(0, 1024).text();
        if (!header.includes('%PDF-')) throw new Error('Plik nie ma poprawnego nagłówka PDF.');
        updateProgressUi('Sprawdzanie trwałego zapisu PDF...');
        const active = getActiveBook?.();
        const existing = (active && (active.title === file.name || active.filename === file.name))
          ? active
          : _books.find((b) => b.title === file.name || b.filename === file.name);
        const stableId = existing?.id || `book_${file.name.replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 40)}_${file.size}`;
        const book = existing ? { ...existing } : { id: stableId, title: file.name, current_page: 1, total_pages: 0 };
        book.title = file.name;
        book.file_size = file.size;
        const safeId = String(book.id || '').replace(/[^a-zA-Z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 80) || 'book';
        const safeStem = file.name.replace(/\.pdf$/i, '').replace(/[^a-zA-Z0-9._-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60) || 'book';
        const blobPathname = `books/${safeId}/${safeStem}.pdf`;
        let cachedBuffer = null;
        try {
          cachedBuffer = await file.arrayBuffer();
          if (cachedBuffer?.byteLength) {
            await window.BookPdfBridge?.savePdfToIdb?.(book.id, cachedBuffer);
            await window.BookPdfBridge?.savePdfToIdb?.(`name:${file.name}`, cachedBuffer);
          }
        } catch (idbErr) {
          console.warn('[BookLibrary] Nie udało się wstępnie zapisać PDF w IndexedDB:', idbErr);
        }

        // Natychmiastowa rejestracja lokalnych metadanych i otwarcie książki bez blokowania UI
        const initRegRes = await fetch('/api/books/register-local', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ book_id: book.id, title: file.name, total_pages: 0, file_size: file.size, file_url: book.file_url || '' }),
        }).catch(() => null);
        const initialBook = initRegRes?.ok ? ((await initRegRes.json()).book || book) : book;
        saveLocalBookMeta(initialBook);
        previewUrl = URL.createObjectURL(file);
        await openBook({ ...initialBook, file_url: initialBook.file_url || previewUrl, has_server_file: true }, cachedBuffer);
        if (_localPreviewUrl) URL.revokeObjectURL(_localPreviewUrl);
        _localPreviewUrl = previewUrl;
        await refreshBooksList(initialBook.id);
        showUploadStatus('Książka otwarta lokalnie — trwa synchronizacja w tle z chmurą...');

        // Asynchroniczny upload do Vercel Blob w tle (bez blokowania czytania)
        (async () => {
          const abortCtrl = new AbortController();
          const uploadTimer = setTimeout(() => abortCtrl.abort(new Error('timeout 12s')), 12000);
          try {
            const cfgRes = await fetch('/api/blob-token?mode=config').catch(() => null);
            const cfg = cfgRes?.ok ? await cfgRes.json().catch(() => null) : null;
            if (!cfg?.configured || cfg?.ok !== true) {
              clearTimeout(uploadTimer);
              const reason = cfg?.detail || (cfg?.configured === false ? 'brak konfiguracji Vercel Blob' : `status ${cfg?.status || 'offline'}`);
              console.warn('[Blob Background Sync] Pominięto upload (diagnostyka):', cfg || 'brak odpowiedzi');
              showUploadStatus(`Książka działa lokalnie (chmura niedostępna: ${reason}).`);
              return;
            }
            const { upload } = await import('https://esm.sh/@vercel/blob@1.1.1/client');
            const blob = await upload(blobPathname, file, {
              access: 'public',
              handleUploadUrl: '/api/blob-token',
              contentType: 'application/pdf',
              multipart: file.size > 4.5 * 1024 * 1024,
              abortSignal: abortCtrl.signal,
              clientPayload: JSON.stringify({ book_id: book.id, filename: file.name, file_size: file.size }),
            });
            clearTimeout(uploadTimer);
            if (!/^https:\/\//i.test(String(blob?.url || ''))) throw new Error('Brak adresu HTTPS z Vercel Blob.');
            const syncedBook = { ...initialBook, file_url: blob.url, has_server_file: true, is_shared: true };
            if (cachedBuffer?.byteLength) {
              const cKey = window.BookPdfBridge?.getCacheKey?.(syncedBook);
              if (cKey) await window.BookPdfBridge?.savePdfToIdb?.(cKey, cachedBuffer);
            }
            const regRes = await fetch('/api/books/register-local', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ book_id: book.id, title: file.name, total_pages: getTotalPages?.() || 0, file_size: file.size, file_url: blob.url }),
            }).catch(() => null);
            saveLocalBookMeta(regRes?.ok ? ((await regRes.json()).book || syncedBook) : syncedBook);
            showUploadStatus('PDF zsynchronizowany z chmurą Vercel Blob.');
          } catch (uploadErr) {
            clearTimeout(uploadTimer);
            const msg = uploadErr?.message || String(uploadErr || 'Failed to fetch');
            console.warn('[Blob Background Sync] Błąd uploadu (książka działa lokalnie):', uploadErr);
            showUploadStatus(`Książka działa lokalnie (synchronizacja w chmurze niedostępna: ${msg}).`);
          }
        })();
      } catch (err) {
        const message = err.message || 'Nie udało się przesłać ani otworzyć pliku PDF.';
        showUploadStatus(`Błąd PDF: ${message} Wybierz plik ponownie, aby spróbować jeszcze raz.`);
        alert(message);
      } finally {
        e.target.value = '';
      }
    };

    document.getElementById('br-pdf-upload')?.addEventListener('change', handlePdfUpload);
    document.getElementById('br-pdf-upload-empty')?.addEventListener('change', handlePdfUpload);
    document.getElementById('br-book-select')?.addEventListener('change', (e) => {
      const b = _books.find((x) => x.id === e.target.value);
      if (b) openBook(b).catch((err) => console.error('[BookLibrary] Błąd otwierania książki:', err));
    });
    document.getElementById('br-rename-book-btn')?.addEventListener('click', async () => {
      const id = document.getElementById('br-book-select')?.value || getActiveBook()?.id;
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
      const id = document.getElementById('br-book-select')?.value || getActiveBook()?.id;
      if (!id) return;
      const cur = _books.find((x) => x.id === id);
      await fetch(`/api/books/${encodeURIComponent(id)}`, { method: 'DELETE' }).catch(() => {});
      await window.BookPdfBridge.deletePdfFromIdb?.(id);
      if (cur?.title) await window.BookPdfBridge.deletePdfFromIdb?.(`name:${cur.title}`);
      try {
        localStorage.setItem(LOCAL_KEY, JSON.stringify(getLocalBooks().filter((b) => b.id !== id)));
      } catch (err) { console.warn('[BookLibrary] Nie udało się usunąć metadanych lokalnych:', err); }
      if (getActiveBook()?.id === id) setActiveBook(null);
      await refreshBooksList(null);
      if (typeof refreshIcons === 'function') refreshIcons();
    });
  }

  window.BookLibrary = { saveLocalBookMeta, refreshBooksList, bindLibraryEvents };
})();
