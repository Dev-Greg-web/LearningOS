// Silnik 3D Page Turn + HiDPI Retina + wirtualizacja Canvas (okno 3 stron)
(function () {
  let _pdfDoc = null;
  const _renderTasks = new Map();
  let _touchStartX = 0;
  let _zoomFactor = 1.0;

  function isDesktopSpread() {
    return window.innerWidth > 900;
  }

  function releaseCanvas(canvas) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
    canvas.width = 0;
    canvas.height = 0;
    canvas.style.width = '';
    canvas.style.height = '';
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
    const maxH = Math.max(320, window.innerHeight - 175);
    const maxW = isDesktopSpread() ? Math.floor((window.innerWidth - 420) / 2) : window.innerWidth - 36;
    const baseVp = page.getViewport({ scale: 1 });
    const baseScale = Math.min(maxH / baseVp.height, Math.max(240, maxW) / baseVp.width, 1.85);
    const vp = page.getViewport({ scale: Math.max(0.5, baseScale * _zoomFactor) });

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(vp.width * dpr);
    canvas.height = Math.floor(vp.height * dpr);
    canvas.style.width = `${Math.floor(vp.width)}px`;
    canvas.style.height = `${Math.floor(vp.height)}px`;

    const ctx = canvas.getContext('2d', { alpha: false });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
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
    const flipCanvas = document.getElementById('br-canvas-flip');
    const curCanvas = document.getElementById('br-canvas-current');
    if (!overlay || !flipCanvas || !curCanvas || curCanvas.width === 0) return;

    flipCanvas.width = curCanvas.width;
    flipCanvas.height = curCanvas.height;
    flipCanvas.style.width = curCanvas.style.width;
    flipCanvas.style.height = curCanvas.style.height;
    flipCanvas.getContext('2d')?.drawImage(curCanvas, 0, 0);

    overlay.classList.remove('hidden', 'flip-next', 'flip-prev');
    void overlay.offsetWidth;
    overlay.classList.add(direction === 'next' ? 'flip-next' : 'flip-prev');

    if (window.SoundFX && typeof window.SoundFX.playClick === 'function') {
      window.SoundFX.playClick();
    }
    setTimeout(() => {
      overlay.classList.add('hidden');
      overlay.classList.remove('flip-next', 'flip-prev');
      releaseCanvas(flipCanvas);
    }, 420);
  }

  async function renderSpread(currentPage) {
    if (!_pdfDoc) return;
    const leftWrap = document.getElementById('br-page-left');
    const leftCanvas = document.getElementById('br-canvas-left');
    const curCanvas = document.getElementById('br-canvas-current');

    if (isDesktopSpread() && currentPage > 1) {
      leftWrap?.classList.remove('hidden');
      await Promise.all([
        renderPageToCanvas(currentPage - 1, leftCanvas),
        renderPageToCanvas(currentPage, curCanvas),
      ]);
    } else {
      leftWrap?.classList.add('hidden');
      releaseCanvas(leftCanvas);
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

    // Kliknięcie w lewy lub prawy brzeg kartki przewraca stronę
    document.getElementById('br-book-3d')?.addEventListener('click', (e) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const relX = (e.clientX - rect.left) / rect.width;
      if (relX < 0.22) onPrev();
      else if (relX > 0.78) onNext();
    });
  }

  window.BookPageFlip3D = {
    setPdfDoc(doc) { _pdfDoc = doc; },
    getPdfDoc() { return _pdfDoc; },
    toggleZoom() {
      _zoomFactor = _zoomFactor > 1.05 ? 1.0 : 1.3;
      return _zoomFactor;
    },
    renderSpread,
    playFlipAnimation,
    bindSwipeGestures,
  };
})();
