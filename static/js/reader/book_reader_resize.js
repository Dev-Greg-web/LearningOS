// Odświeża skalę strony po zmianie okna, nie przerywając edycji ani dyktowania.
(function () {
  let timer = null, pending = false;

  function bind(renderPage, refreshOverlays) {
    const refresh = () => {
      clearTimeout(timer);
      timer = setTimeout(async () => {
        if (!window.BookPageFlip3D?.getPdfDoc?.()) return;
        const active = document.activeElement;
        if (active?.id === 'br-note-input' || active?.classList.contains('wb-text-input')) { pending = true; return; }
        pending = false;
        try {
          window.BookPageFlip3D.setZoomFactor(window.BookPageFlip3D.getZoomFactor(), false);
          await renderPage(); refreshOverlays();
        }
        catch (err) { console.error('[BookReader] Nie udało się odświeżyć układu po zmianie rozmiaru:', err); }
      }, 140);
    };
    window.addEventListener('resize', refresh);
    document.addEventListener('focusout', () => { if (pending) refresh(); });
  }

  window.BookReaderResize = { bind };
})();
