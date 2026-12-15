// Leniwe ładowanie PDF.js + lokalny cache PDF w IndexedDB dla szybkiego otwierania na telefonie
(function () {
  const PDFJS_CDN = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';
  const PDFJS_WORKER = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
  const IDB_NAME = 'learning_os_books_v1';
  const IDB_STORE = 'pdf_blobs';

  async function ensurePdfJs() {
    if (window.pdfjsLib) return window.pdfjsLib;
    await window.loadScriptOnce(PDFJS_CDN);
    if (window.pdfjsLib) {
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
    }
    return window.pdfjsLib;
  }

  function openIdb() {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) return resolve(null);
      const req = indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(IDB_STORE)) {
          req.result.createObjectStore(IDB_STORE);
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    });
  }

  async function savePdfToIdb(bookId, arrayBuffer) {
    const db = await openIdb();
    if (!db) return;
    return new Promise((resolve) => {
      const tx = db.transaction(IDB_STORE, 'readwrite');
      tx.objectStore(IDB_STORE).put(arrayBuffer, bookId);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
  }

  async function getPdfFromIdb(bookId) {
    const db = await openIdb();
    if (!db) return null;
    return new Promise((resolve) => {
      const tx = db.transaction(IDB_STORE, 'readonly');
      const req = tx.objectStore(IDB_STORE).get(bookId);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    });
  }

  window.BookPdfBridge = {
    ensurePdfJs,
    savePdfToIdb,
    getPdfFromIdb,
  };
})();
