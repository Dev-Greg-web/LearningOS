// Leniwe ładowanie PDF.js (singleton + timeout) oraz trwały cache dużych plików PDF w IndexedDB
(function () {
  const DB_NAME = 'learning_os_books_v1';
  const STORE_NAME = 'pdfs';
  const DB_VERSION = 2;
  const ENGINE_TIMEOUT_MS = 12000;
  const CDNS = [
    {
      lib: 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js',
      worker: 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js',
    },
    {
      lib: 'https://unpkg.com/pdfjs-dist@3.11.174/build/pdf.min.js',
      worker: 'https://unpkg.com/pdfjs-dist@3.11.174/build/pdf.worker.min.js',
    },
  ];
  let _pdfjsLib = null;
  let _loadingPromise = null;
  const _idbReadErrors = new Map();

  function openDb(version = DB_VERSION) {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) return reject(new Error('Brak IndexedDB'));
      const req = indexedDB.open(DB_NAME, version);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME);
        }
      };
      req.onsuccess = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          const nextVersion = db.version + 1;
          db.close();
          openDb(nextVersion).then(resolve, reject);
          return;
        }
        resolve(db);
      };
      req.onerror = () => reject(req.error);
    });
  }

  function getCacheKey(book) {
    if (!book) return '';
    const url = book.file_url || book.shared_url || book.url || book.download_url;
    const version = book.file_hash || book.hash || book.file_size || '';
    const identity = url ? `${url}:${version}` : `${book.file_hash || book.hash || book.file_id || book.id || ''}:${book.file_size || ''}`;
    return identity ? `shared:${identity}` : '';
  }

  async function savePdfToIdb(bookId, arrayBuffer) {
    try {
      const db = await openDb();
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_NAME, 'readwrite');
        tx.objectStore(STORE_NAME).put(arrayBuffer.slice(0), String(bookId));
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => { console.error('[BookPdfBridge] Transakcja zapisu IndexedDB nie powiodła się:', tx.error); resolve(false); };
        tx.onabort = () => { console.error('[BookPdfBridge] Transakcja zapisu IndexedDB została przerwana:', tx.error); resolve(false); };
      });
    } catch (err) {
      console.error('[BookPdfBridge] Błąd zapisu do IndexedDB:', err);
      return false;
    }
  }

  async function getPdfFromIdb(bookId) {
    const key = String(bookId);
    _idbReadErrors.delete(key);
    try {
      const db = await openDb();
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_NAME, 'readonly');
        const req = tx.objectStore(STORE_NAME).get(key);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => {
          _idbReadErrors.set(key, req.error || new Error('Nieznany błąd odczytu IndexedDB'));
          console.warn('[BookPdfBridge] Błąd odczytu IndexedDB dla klucza:', key, req.error);
          resolve(null);
        };
      });
    } catch (err) {
      _idbReadErrors.set(key, err);
      console.warn('[BookPdfBridge] Wyjątek odczytu IndexedDB:', err);
      return null;
    }
  }

  async function deletePdfFromIdb(bookId) {
    try {
      const db = await openDb();
      return await new Promise((resolve) => {
        const tx = db.transaction(STORE_NAME, 'readwrite');
        tx.objectStore(STORE_NAME).delete(String(bookId));
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      });
    } catch (err) {
      console.warn('[BookPdfBridge] Nie udało się usunąć wpisu IndexedDB:', bookId, err);
      return false;
    }
  }

  function loadScript(src, timeoutMs = ENGINE_TIMEOUT_MS) {
    return new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = src;
      s.async = true;
      let done = false;
      const cleanup = () => {
        s.onload = null;
        s.onerror = null;
      };
      const timer = setTimeout(() => {
        if (done) return;
        done = true;
        cleanup();
        s.remove();
        reject(new Error(`Timeout ładowania silnika PDF (${Math.round(timeoutMs / 1000)}s): ${src}`));
      }, timeoutMs);

      s.onload = () => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        cleanup();
        resolve();
      };
      s.onerror = () => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        cleanup();
        s.remove();
        reject(new Error(`Błąd sieci/CORS/404 podczas ładowania: ${src}`));
      };
      document.head.appendChild(s);
    });
  }

  async function loadPdfJsFromCdns() {
    let lastError = null;
    for (const cdn of CDNS) {
      try {
        await loadScript(cdn.lib, ENGINE_TIMEOUT_MS);
        if (window.pdfjsLib) {
          window.pdfjsLib.GlobalWorkerOptions.workerSrc = cdn.worker;
          _pdfjsLib = window.pdfjsLib;
          return _pdfjsLib;
        }
        throw new Error(`Skrypt załadowany, ale brak window.pdfjsLib (${cdn.lib})`);
      } catch (err) {
        lastError = err;
        console.error('[BookPdfBridge] Nie udało się załadować PDF.js z CDN:', cdn.lib, err);
      }
    }
    throw lastError || new Error('Nie udało się załadować silnika PDF.js z żadnego źródła.');
  }

  async function ensurePdfJs() {
    if (_pdfjsLib) return _pdfjsLib;
    if (window.pdfjsLib) {
      if (!window.pdfjsLib.GlobalWorkerOptions?.workerSrc) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = CDNS[0].worker;
      }
      _pdfjsLib = window.pdfjsLib;
      return _pdfjsLib;
    }
    if (!_loadingPromise) {
      _loadingPromise = loadPdfJsFromCdns().catch((err) => {
        _loadingPromise = null;
        throw err;
      });
    }
    return _loadingPromise;
  }

  function isSharedBook(book) {
    return Boolean(book && (book.file_url || book.shared_url || book.url || book.download_url ||
      book.has_server_file === true || book.is_shared === true || book.shared === true || book.file_id || book.server_path));
  }

  function getSharedFileUrl(book) {
    if (!book) return null;
    const explicit = book.file_url || book.shared_url || book.url || book.download_url;
    if (explicit) return String(explicit);
    if (isSharedBook(book) || book.has_server_file !== false) {
      return `/api/books/${encodeURIComponent(book.file_id || book.id)}/file`;
    }
    return null;
  }

  async function resolveCachedBuffer(book, preloadedBuffer = null) {
    const cacheKey = getCacheKey(book);
    let lastReadError = null;
    const read = async (key) => {
      const data = await getPdfFromIdb(key);
      lastReadError = _idbReadErrors.get(String(key)) || lastReadError;
      return data;
    };
    let buffer = preloadedBuffer || (await read(cacheKey));
    const hasCloudUrl = Boolean(book.file_url || book.shared_url || book.url || book.download_url);
    if (!buffer && !hasCloudUrl && cacheKey !== String(book.id)) buffer = await read(book.id);
    const candidates = hasCloudUrl ? [] : [book.filename && `name:${book.filename}`, book.title && `name:${book.title}`, book.title && !String(book.title).endsWith('.pdf') && `name:${book.title}.pdf`].filter(Boolean);
    for (const key of candidates) {
      if (buffer) break;
      buffer = await read(key);
      if (buffer) {
        console.warn('[BookPdfBridge] Odzyskano PDF z zapasowego klucza IndexedDB:', key, '-> zapisuję pod:', cacheKey);
        await savePdfToIdb(cacheKey, buffer);
        if (cacheKey !== String(book.id)) await savePdfToIdb(book.id, buffer);
      }
    }
    if (!buffer) console.warn('[BookPdfBridge] Brak lokalnego PDF w IndexedDB:', { id: book.id, cacheKey, title: book.title, file_url: book.file_url || '' });
    return { cacheKey, buffer, cacheError: lastReadError?.message || null };
  }

  function openPdfDocument(pdfjs, { buffer, sharedUrl, onProgress, setTask }) {
    const isExternal = Boolean(sharedUrl && /^https?:\/\//i.test(sharedUrl));
    const src = buffer
      ? { data: new Uint8Array(buffer) }
      : { url: sharedUrl, withCredentials: !isExternal, rangeChunkSize: 131072, disableAutoFetch: false, disableStream: false };
    const loadingTask = pdfjs.getDocument(src);
    if (typeof setTask === 'function') setTask(loadingTask);
    if (sharedUrl && typeof onProgress === 'function') {
      loadingTask.onProgress = ({ loaded, total }) => {
        const lMb = (loaded / 1048576).toFixed(1);
        if (total > 0) {
          const pct = Math.min(100, Math.round((loaded / total) * 100));
          onProgress(`Pobieranie: ${pct}% (${lMb} / ${(total / 1048576).toFixed(1)} MB)`, pct);
        } else {
          onProgress(`Pobieranie: ${lMb} MB`, null);
        }
      };
    }
    return loadingTask;
  }

  function cacheLoadedDoc(doc, book, cacheKey, isStale) {
    if (!doc || typeof doc.getData !== 'function') return;
    doc.getData().then((u8) => {
      if (u8?.byteLength && !isStale?.()) {
        const copy = u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength);
        savePdfToIdb(cacheKey, copy);
        if (cacheKey !== String(book.id)) savePdfToIdb(book.id, copy);
      }
    }).catch((err) => console.warn('[BookPdfBridge] Nie udało się odczytać danych PDF do cache:', err));
  }

  async function classifyOpenError(err, book, hasBuffer, cacheKey) {
    if (err?.status || err?.name === 'UnexpectedResponseException') {
      const hasCloud = Boolean(book?.file_url || isSharedBook(book));
      return {
        message: hasCloud
          ? `Nie udało się pobrać pliku z chmury (błąd ${err.status || 'połączenia'}) — kliknij „Spróbuj ponownie” lub wskaż kopię z dysku.`
          : `Brak lokalnej kopii PDF w tej przeglądarce — wskaż plik z dysku, aby otworzyć go z Twoimi wpisami (i zapisać w chmurze).`,
        canRetry: hasCloud,
      };
    }
    if (hasBuffer && err?.name === 'InvalidPDFException') {
      await deletePdfFromIdb(cacheKey);
      await deletePdfFromIdb(book.id);
      if (book.title) await deletePdfFromIdb(`name:${book.title}`);
      return {
        message: book?.file_url
          ? `Lokalny cache PDF był uszkodzony; plik chmurowy może zostać pobrany ponownie.`
          : `Lokalny cache PDF był uszkodzony — wskaż plik PDF ponownie.`,
        canRetry: Boolean(book?.file_url),
      };
    }
    return {
      message: `Nie udało się otworzyć «${book.title}» (${err?.message || 'błąd silnika PDF'}).`,
      canRetry: true,
    };
  }

  window.BookPdfBridge = {
    ensurePdfJs,
    getCacheKey,
    isSharedBook,
    getSharedFileUrl,
    resolveCachedBuffer,
    openPdfDocument,
    cacheLoadedDoc,
    classifyOpenError,
    savePdfToIdb,
    getPdfFromIdb,
    deletePdfFromIdb,
  };
})();
