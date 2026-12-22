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
        let persistedBook = null, syncError = '', cloudUploaded = false;
        let tokRes = await fetch('/api/blob-token', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ book_id: book.id, filename: file.name, file_size: file.size }),
        });
        if (tokRes.status === 404) {
          tokRes = await fetch('/api/books/blob-token', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ book_id: book.id, filename: file.name, file_size: file.size }),
          });
        }
        const tok = tokRes.ok ? await tokRes.json() : null;
        if (!tokRes.ok) syncError = await responseError(tokRes, 'Uzyskanie tokenu uploadu PDF');
        else if (tok?.configured && tok.upload_url && tok.client_token) {
          updateProgressUi('Wysyłanie PDF bezpośrednio do Vercel Blob...', 20);
          try {
            const upRes = await fetch(tok.upload_url, {
              method: 'PUT',
              headers: { Authorization: `Bearer ${tok.client_token}`, 'x-api-version': '7', 'x-content-type': 'application/pdf' },
              body: file,
            });
            if (!upRes.ok) {
              const errText = await upRes.text().catch(() => '');
              console.error('[Blob PUT Error]', upRes.status, errText);
              try {
                const parsed = errText ? JSON.parse(errText) : null;
                const msg = parsed?.error?.message || parsed?.message || (typeof parsed?.error === 'string' ? parsed.error : '') || errText;
                syncError = String(msg || `Upload PDF do Vercel Blob nie powiódł się (HTTP ${upRes.status}).`);
              } catch {
                syncError = String(errText || `Upload PDF do Vercel Blob nie powiódł się (HTTP ${upRes.status}).`);
              }
            }
            else {
              const upData = await upRes.json();
              if (!/^https:\/\//i.test(String(upData?.url || ''))) throw new Error('Vercel Blob nie zwrócił trwałego adresu HTTPS dla PDF.');
              book.file_url = upData.url;
              book.has_server_file = true;
              book.is_shared = true;
              cloudUploaded = true;
              const regRes = await fetch('/api/books/register-local', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ book_id: book.id, title: file.name, total_pages: 0, file_size: file.size, file_url: book.file_url }),
              });
              if (regRes.ok) persistedBook = (await regRes.json()).book || book;
              else syncError = `PDF trafił do Blob, ale zapis metadanych w bazie nie powiódł się: ${await responseError(regRes, 'Rejestracja PDF')}`;
            }
          } catch (uploadErr) {
            syncError = `Błąd CORS lub sieci podczas wysyłania do Vercel Blob (${uploadErr?.message || 'Failed to fetch'})`;
            console.warn('[BookLibrary] Fallback do lokalnego IndexedDB po błędzie Blob:', uploadErr);
          }
        } else if (tok?.configured === false && tok.cloud_required === false) {
          const form = new FormData();
          form.append('file', file);
          form.append('book_id', book.id);
          const localRes = await fetch('/api/books/upload', { method: 'POST', body: form });
          if (localRes.ok) persistedBook = (await localRes.json()).book || null;
          else syncError = await responseError(localRes, 'Zapis PDF na serwerze lokalnym');
        } else if (tok?.configured === false) syncError = tok.detail || 'Vercel Blob nie jest skonfigurowany; nie wysłano PDF przez limitowaną funkcję serverless.';

        if (persistedBook) {
          saveLocalBookMeta(persistedBook);
          await openBook(persistedBook);
          if (_localPreviewUrl) URL.revokeObjectURL(_localPreviewUrl);
          _localPreviewUrl = null;
          await refreshBooksList(persistedBook.id);
        } else {
          if (existing?.file_url && !cloudUploaded) {
            const message = `Nie udało się zastąpić PDF: ${syncError || 'brak potwierdzenia uploadu do chmury'}. Poprzednia wersja w chmurze pozostała bez zmian. Wybierz plik ponownie, aby spróbować jeszcze raz.`;
            showUploadStatus(message);
            alert(message);
            return;
          }
          if (tok?.cloud_required === true) {
            const regRes = await fetch('/api/books/register-local', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ book_id: book.id, title: file.name, total_pages: 0, file_size: file.size, file_url: '' }),
            });
            if (!regRes.ok) syncError += ` Rejestracja książki: ${await responseError(regRes, 'Zapis metadanych')}`;
          }
          try {
            const buf = await file.arrayBuffer();
            if (buf?.byteLength) {
              await window.BookPdfBridge?.savePdfToIdb?.(book.id, buf);
              await window.BookPdfBridge?.savePdfToIdb?.(`name:${file.name}`, buf);
            }
          } catch (idbErr) {
            console.warn('[BookLibrary] Nie udało się zapisać kopii PDF w IndexedDB:', idbErr);
          }
          saveLocalBookMeta(book);
          if (cloudUploaded) await openBook(book);
          else {
            previewUrl = URL.createObjectURL(file);
            await openBook({ ...book, file_url: previewUrl, has_server_file: true });
          }
          if (_localPreviewUrl) URL.revokeObjectURL(_localPreviewUrl);
          _localPreviewUrl = previewUrl;
          const reason = syncError || 'Nie udało się potwierdzić trwałego zapisu PDF w chmurze.';
          const message = cloudUploaded
            ? `PDF jest w Blob, ale jego metadane nie zostały zapisane w bazie: ${reason} Wybierz plik ponownie po naprawieniu bazy.`
            : `PDF otwarto tylko w tej przeglądarce. Synchronizacja nie powiodła się: ${reason} Wybierz plik ponownie po naprawieniu połączenia lub konfiguracji Blob.`;
          showUploadStatus(message);
          alert(message);
        }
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
