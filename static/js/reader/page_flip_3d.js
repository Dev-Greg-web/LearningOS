// Silnik 3D Page Turn + 2-stronicowa rozkładówka + szybki cache stron LRU
(function () {
  let _pdfDoc = null;
  const _renderTasks = new Map();
  const _pageCache = new Map();
  const MAX_CACHE = 6;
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

  function clearCache() {
    _pageCache.forEach((c) => releaseCanvas(c));
    _pageCache.clear();
  }

  function touchLru(pageNum, offscreen) {
    if (_pageCache.has(pageNum)) _pageCache.delete(pageNum);
    _pageCache.set(pageNum, offscreen);
    while (_pageCache.size > MAX_CACHE) {
      const oldestKey = _pageCache.keys().next().value;
      const oldestCanvas = _pageCache.get(oldestKey);
      _pageCache.delete(oldestKey);
      releaseCanvas(oldestCanvas);
    }
  }

  async function renderToOffscreen(pageNum) {
    if (!_pdfDoc || pageNum < 1 || pageNum > _pdfDoc.numPages) return null;
    if (_pageCache.has(pageNum)) {
      const cached = _pageCache.get(pageNum);
      touchLru(pageNum, cached);
      return cached;
    }

    const page = await _pdfDoc.getPage(pageNum);
    const maxH = Math.max(320, window.innerHeight - 165);
    const maxW = isDesktopSpread() ? Math.floor((window.innerWidth - 360) / 2) : window.innerWidth - 32;
    const baseVp = page.getViewport({ scale: 1 });
    const baseScale = Math.min(maxH / baseVp.height, Math.max(240, maxW) / baseVp.width, 1.75);
    const vp = page.getViewport({ scale: Math.max(0.5, baseScale * _zoomFactor) });
    const dpr = Math.min(window.devicePixelRatio || 1, 1.75);

    const off = document.createElement('canvas');
    off.width = Math.floor(vp.width * dpr);
    off.height = Math.floor(vp.height * dpr);
    off.style.width = `${Math.floor(vp.width)}px`;
    off.style.height = `${Math.floor(vp.height)}px`;

    const ctx = off.getContext('2d', { alpha: false });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    await page.render({ canvasContext: ctx, viewport: vp }).promise;
    touchLru(pageNum, off);
    return off;
  }

  async function drawPageToSlot(pageNum, targetCanvas) {
    if (!_pdfDoc || !targetCanvas || pageNum < 1 || pageNum > _pdfDoc.numPages) {
      releaseCanvas(targetCanvas);
      return;
    }
    const prevTask = _renderTasks.get(targetCanvas.id);
    if (prevTask) prevTask.cancelled = true;
    const token = { cancelled: false };
    _renderTasks.set(targetCanvas.id, token);

    const off = await renderToOffscreen(pageNum);
    if (token.cancelled || !off) return;

    targetCanvas.width = off.width;
    targetCanvas.height = off.height;
    targetCanvas.style.width = off.style.width;
    targetCanvas.style.height = off.style.height;
    targetCanvas.getContext('2d', { alpha: false })?.drawImage(off, 0, 0);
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
    }, 360);
  }

  async function renderSpread(currentPage) {
    if (!_pdfDoc) return;
    const leftWrap = document.getElementById('br-page-left');
    const rightWrap = document.getElementById('br-page-current');
    const leftCanvas = document.getElementById('br-canvas-left');
    const rightCanvas = document.getElementById('br-canvas-current');
    const numLeft = document.getElementById('br-num-left');
    const numRight = document.getElementById('br-num-right');

    if (isDesktopSpread()) {
      const leftPage = currentPage % 2 === 1 ? currentPage : currentPage - 1;
      const rightPage = leftPage + 1;
      leftWrap?.classList.remove('hidden');
      if (numLeft) numLeft.textContent = `${leftPage}`;
      await drawPageToSlot(leftPage, leftCanvas);

      if (rightPage <= _pdfDoc.numPages) {
        rightWrap?.classList.remove('hidden');
        if (numRight) numRight.textContent = `${rightPage}`;
        await drawPageToSlot(rightPage, rightCanvas);
      } else {
        rightWrap?.classList.add('hidden');
        releaseCanvas(rightCanvas);
      }
      setTimeout(() => {
        renderToOffscreen(rightPage + 1).catch(() => {});
        renderToOffscreen(rightPage + 2).catch(() => {});
        renderToOffscreen(leftPage - 1).catch(() => {});
      }, 20);
    } else {
      leftWrap?.classList.add('hidden');
      rightWrap?.classList.remove('hidden');
      if (numRight) numRight.textContent = `${currentPage} / ${_pdfDoc.numPages}`;
      releaseCanvas(leftCanvas);
      await drawPageToSlot(currentPage, rightCanvas);
      setTimeout(() => {
        renderToOffscreen(currentPage + 1).catch(() => {});
        renderToOffscreen(currentPage - 1).catch(() => {});
      }, 20);
    }
  }

  function bindSwipeGestures(onPrev, onNext) {
    const stage = document.getElementById('br-stage-wrap');
    if (!stage || stage.dataset.swipeBound) return;
    stage.dataset.swipeBound = '1';

    stage.addEventListener('touchstart', (e) => {
      if (window.BookWorkbook?.getTool?.() !== 'browse' || e.target?.closest?.('[data-wb-id], .wb-editing')) return;
      _touchStartX = e.changedTouches[0]?.clientX || 0;
    }, { passive: true });

    stage.addEventListener('touchend', (e) => {
      if (window.BookWorkbook?.getTool?.() !== 'browse' || e.target?.closest?.('[data-wb-id], .wb-editing')) return;
      const dx = (e.changedTouches[0]?.clientX || 0) - _touchStartX;
      if (Math.abs(dx) < 40) return;
      if (dx < 0) onNext();
      else onPrev();
    }, { passive: true });

    document.getElementById('br-book-3d')?.addEventListener('click', (e) => {
      if (window.BookWorkbook?.getTool?.() !== 'browse') return;
      if (e.target?.closest?.('[data-wb-id], .wb-editing, .wb-handle, .wb-handle-rotate')) return;
      const rect = e.currentTarget.getBoundingClientRect();
      const relX = (e.clientX - rect.left) / rect.width;
      if (relX < 0.25) onPrev();
      else if (relX > 0.75) onNext();
    });

    document.addEventListener('keydown', (e) => {
      if (state?.activeModule !== 'book-reader') return;
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
      if (e.key === 'ArrowLeft') onPrev();
      if (e.key === 'ArrowRight') onNext();
    });
  }

  window.BookPageFlip3D = {
    isDesktopSpread,
    setPdfDoc(doc) { clearCache(); _pdfDoc = doc; },
    getPdfDoc() { return _pdfDoc; },
    toggleZoom() {
      _zoomFactor = _zoomFactor > 1.05 ? 1.0 : 1.35;
      clearCache();
      return _zoomFactor;
    },
    renderSpread,
    playFlipAnimation,
    bindSwipeGestures,
  };
})();