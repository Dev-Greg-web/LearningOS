// Silnik 3D Page Turn + wirtualizacja Canvas (okno 3 stron: prev, current, next)
(function () {
  let _pdfDoc = null;
  let _renderTasks = new Map();
  let _touchStartX = 0;

  function isDesktopSpread() {
    return window.innerWidth > 900;
  }

  function releaseCanvas(canvas) {
    if (!canvas) return;
    const task = _renderTasks.get(canvas.id);
    if (task) {
      try { task.cancel(); } catch (_) {}
      _renderTasks.delete(canvas.id);
    }
    const ctx = canvas.getContext('2d');
    if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
    canvas.width = 0;
    canvas.height = 0;
  }

  async function renderPageToCanvas(pageNum, canvas) {
    if (!_pdfDoc || !canvas || pageNum < 1 || pageNum > _pdfDoc.numPages) {
      releaseCanvas(canvas);
      return;
    }
    const prevTask = _renderTasks.get(canvas.id);
    if (prevTask) {
      try { prevTask.cancel(); } catch (_) {}
    }

    const page = await _pdfDoc.getPage(pageNum);
    const maxH = Math.max(320, window.innerHeight - 160);
    const maxW = isDesktopSpread() ? Math.floor((window.innerWidth - 420) / 2) : window.innerWidth - 32;
    const baseVp = page.getViewport({ scale: 1 });
    const scale = Math.min(maxH / baseVp.height, Math.max(240, maxW) / baseVp.width, 1.75);
    const vp = page.getViewport({ scale: Math.max(0.5, scale) });

    canvas.width = Math.floor(vp.width);
    canvas.height = Math.floor(vp.height);
    const ctx = canvas.getContext('2d', { alpha: false });
    const task = page.render({ canvasContext: ctx, viewport: vp });
    _renderTasks.set(canvas.id, task);
    try {
      await task.promise;
    } catch (_) {
      // Anulowane renderowanie przy szybkim przewracaniu stron
    }
  }

  function playFlipAnimation(direction) {
    const overlay = document.getElementById('br-page-flip-overlay');
    const curCanvas = document.getElementById('br-canvas-current');
    const page = document.getElementById('br-page-current');
    const book = document.getElementById('br-book-3d');
    const spine = book?.querySelector('.br-spine-shadow');
    if (!overlay || !page || !book || !curCanvas || curCanvas.width === 0) return;
    try {
      const pageRect = page.getBoundingClientRect();
      const bookRect = book.getBoundingClientRect();
      overlay.style.left = `${pageRect.left - bookRect.left}px`;
      overlay.style.top = `${pageRect.top - bookRect.top}px`;
      overlay.style.right = 'auto';
      overlay.style.width = `${pageRect.width}px`;
      overlay.style.height = `${pageRect.height}px`;
      overlay.style.backgroundImage = `url("${curCanvas.toDataURL('image/png')}")`;
    } catch (_) {
      return;
    }

    overlay.classList.remove('hidden', 'flip-next', 'flip-prev');
    spine?.classList.add('is-flipping');
    void overlay.offsetWidth;
    overlay.classList.add(direction === 'next' ? 'flip-next' : 'flip-prev');

    if (window.SoundFX && typeof window.SoundFX.playClick === 'function') {
      window.SoundFX.playClick();
    }
    setTimeout(() => {
      overlay.classList.add('hidden');
      overlay.classList.remove('flip-next', 'flip-prev');
      overlay.style.backgroundImage = '';
      spine?.classList.remove('is-flipping');
    }, 420);
  }

  async function renderSpread(currentPage) {
    if (!_pdfDoc) return;
    const leftWrap = document.getElementById('br-page-left');
    const rightWrap = document.getElementById('br-page-right');
    const leftCanvas = document.getElementById('br-canvas-left');
    const curCanvas = document.getElementById('br-canvas-current');
    const rightCanvas = document.getElementById('br-canvas-right');

    if (isDesktopSpread()) {
      leftWrap?.classList.toggle('hidden', currentPage <= 1);
      rightWrap?.classList.toggle('hidden', currentPage >= _pdfDoc.numPages);
      await Promise.all([
        renderPageToCanvas(currentPage - 1, leftCanvas),
        renderPageToCanvas(currentPage, curCanvas),
        renderPageToCanvas(currentPage + 1, rightCanvas),
      ]);
    } else {
      leftWrap?.classList.add('hidden');
      rightWrap?.classList.add('hidden');
      releaseCanvas(leftCanvas);
      releaseCanvas(rightCanvas);
      await renderPageToCanvas(currentPage, curCanvas);
    }
  }

  function bindSwipeGestures(onPrev, onNext) {
    const stage = document.getElementById('br-stage-wrap');
    if (!stage || stage.dataset.swipeBound) return;
    stage.dataset.swipeBound = '1';

    stage.addEventListener('touchstart', (e) => {
      _touchStartX = e.changedTouches[0]?.clientX || 0;
    }, { passive: true });

    stage.addEventListener('touchend', (e) => {
      const dx = (e.changedTouches[0]?.clientX || 0) - _touchStartX;
      if (Math.abs(dx) < 45) return;
      if (dx < 0) onNext();
      else onPrev();
    }, { passive: true });
  }

  window.BookPageFlip3D = {
    setPdfDoc(doc) { _pdfDoc = doc; },
    getPdfDoc() { return _pdfDoc; },
    renderSpread,
    playFlipAnimation,
    bindSwipeGestures,
  };
})();
