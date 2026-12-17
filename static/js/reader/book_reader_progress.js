// Zapis postępu czytania z migawką danych i debouncingiem osobnym dla każdej książki.
(function () {
  const timers = new Map();

  function schedule(book, currentPage, totalPages, immediate = false) {
    if (!book?.id) return;
    book.current_page = currentPage;
    book.total_pages = totalPages;
    window.BookLibrary?.saveLocalBookMeta(book);
    const bookId = book.id;
    const payload = { current_page: currentPage, total_pages: totalPages, title: book.title || '' };
    clearTimeout(timers.get(bookId));
    timers.set(bookId, setTimeout(async () => {
      timers.delete(bookId);
      try {
        const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/progress`, {
          method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
        });
        if (!res.ok) console.warn('[BookReaderProgress] Synchronizacja postępu nie powiodła się:', bookId, res.status);
      } catch (err) { console.warn('[BookReaderProgress] Nie udało się zsynchronizować postępu:', bookId, err); }
    }, immediate ? 10 : 500));
  }

  window.BookReaderProgress = { schedule };
})();
