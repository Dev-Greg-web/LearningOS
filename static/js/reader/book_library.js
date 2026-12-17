// Zarządzanie biblioteką książek PDF (lista, upload, zmiana nazwy, usuwanie, localStorage)
(function () {
  const LOCAL_KEY = 'learning_os_local_books_v1';
  let _books = [];

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[ch]);
  }

  function getLocalBooks() {
    try { return JSON.parse(localStorage.getItem(LOCAL_KEY) || '[]'); } catch (_) { return []; }
  }

  function saveLocalBookMeta(book) {
    try {
      const list = getLocalBooks().filter((b) => b.id !== book.id);
      list.unshift(book);
      localStorage.setItem(LOCAL_KEY, JSON.stringify(list.slice(0, 50)));
    } catch (_) {}
  }

  async function refreshBooksList(selectId = null) {
    const localList = getLocalBooks();
    let serverList = [];
    try {
      const res = await fetch('/api/books');
      if (res.ok) serverList = (await res.json()).books || [];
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
    return _books;
  }

  function bindLibraryEvents({ getActiveBook, setActiveBook, openBook, updateProgressUi, getTotalPages }) {
    const handlePdfUpload = async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        updateProgressUi('Wczytywanie pliku PDF...');
        const buffer = await file.arrayBuffer();
        const active = getActiveBook?.();
        const existing = (active && (active.title === file.name || active.filename === file.name))
          ? active
          : _books.find((b) => b.title === file.name || b.filename === file.name);
        const stableId = existing?.id || `book_${file.name.replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 40)}_${file.size}`;
        const book = existing ? { ...existing } : { id: stableId, title: file.name, current_page: 1, total_pages: 0 };

        await window.BookPdfBridge.savePdfToIdb(window.BookPdfBridge.getCacheKey(book) || book.id, buffer);
        await window.BookPdfBridge.savePdfToIdb(book.id, buffer);
        await window.BookPdfBridge.savePdfToIdb(`name:${file.name}`, buffer);
        saveLocalBookMeta(book);

        await openBook(book, buffer);
        let cloudUrl = '';
        let cloudError = '';
        try {
          const tokRes = await fetch('/api/books/blob-token', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ book_id: book.id, filename: file.name, file_size: file.size }),
          });
          const tok = tokRes.ok ? await tokRes.json() : null;
          if (!tokRes.ok) {
            cloudError = `Błąd autoryzacji chmury (HTTP ${tokRes.status}).`;
          } else if (tok?.configured && tok.upload_url && tok.client_token) {
            updateProgressUi('Synchronizacja z chmurą...', 50);
            const upRes = await fetch(tok.upload_url, {
              method: 'PUT',
              headers: {
                Authorization: `Bearer ${tok.client_token}`,
                'x-api-version': '7',
                'x-content-type': 'application/pdf',
                'x-add-random-suffix': '1',
              },
              body: file,
            });
            if (upRes.ok) {
              const upData = await upRes.json();
              cloudUrl = upData?.url || '';
              if (cloudUrl) { book.file_url = cloudUrl; book.has_server_file = true; book.is_shared = true; saveLocalBookMeta(book); }
            } else {
              cloudError = `Błąd uploadu do Vercel Blob (HTTP ${upRes.status}).`;
            }
          } else if (tok && tok.configured === false) {
            cloudError = tok.detail || 'Brak zmiennej BLOB_READ_WRITE_TOKEN na Vercel.';
            console.warn('[BookLibrary]', cloudError);
          }
        } catch (upErr) {
          cloudError = `Błąd uploadu do Vercel Blob: ${upErr?.message || upErr}`;
          console.warn('[BookLibrary] Błąd uploadu do Vercel Blob:', upErr);
        }
        if (!cloudUrl && cloudError && file.size >= 3.8 * 1024 * 1024) {
          alert(`Uwaga: ${cloudError}\nPlik został zapisany tylko lokalnie na tym urządzeniu.`);
        }
        await fetch('/api/books/register-local', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ book_id: book.id, title: file.name, total_pages: getTotalPages(), file_size: file.size, file_url: cloudUrl }),
        }).catch(() => {});
        await refreshBooksList(book.id);

        if (!cloudUrl && file.size < 3.8 * 1024 * 1024) {
          const form = new FormData();
          form.append('file', file);
          fetch('/api/books/upload', { method: 'POST', body: form })
            .then((r) => (r.ok ? r.json() : null))
            .then(async (data) => {
              if (data?.book?.id && data.book.id !== book.id) {
                await window.BookPdfBridge.savePdfToIdb(data.book.id, buffer);
                saveLocalBookMeta(data.book);
                setActiveBook(data.book);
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
      } catch (_) {}
      if (getActiveBook()?.id === id) setActiveBook(null);
      await refreshBooksList(null);
      if (typeof refreshIcons === 'function') refreshIcons();
    });
  }

  window.BookLibrary = { saveLocalBookMeta, refreshBooksList, bindLibraryEvents };
})();
