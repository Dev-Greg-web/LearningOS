// Silnik 3D Page Turn + 2-stronicowa rozkładówka + szybki cache stron LRU
(function () {
  let _pdfDoc = null;
  const _renderTasks = new Map();
  const _pageCache = new Map();
  const MAX_CACHE = 6;
  let _touchStartX = 0;
  let _zoomFactor = 1.0;
  let _cacheGeneration = 0;
  let _layoutMode = localStorage.getItem('br_layout_mode') || 'auto'; // 'auto' | 'single' | 'spread'

  function isDesktopSpread() {
    if (_layoutMode === 'single') return false;
    if (_layoutMode === 'spread') return window.innerWidth > 640;
    return window.innerWidth > 900;
  }

  function setLayoutMode(mode) {
    _layoutMode = ['single', 'spread', 'auto'].includes(mode) ? mode : 'auto';
    try { localStorage.setItem('br_layout_mode', _layoutMode); } catch (_) {}
    clearCache();
    return _layoutMode;
  }

  function getLayoutMode() {
    if (_layoutMode === 'single' || _layoutMode === 'spread') return _layoutMode;
    return isDesktopSpread() ? 'spread' : 'single';
  }

  function releaseCanvas(canvas) {
    if (!canvas) return;
    const ctx = canvas._ctx2d || canvas.getContext('2d', { alpha: false, willReadFrequently: true });
    if (ctx) { canvas._ctx2d = ctx; ctx.clearRect(0, 0, canvas.width, canvas.height); }
    canvas.width = 0;
    canvas.height = 0;
    canvas.style.width = '';
    canvas.style.height = '';
  }

  function clearCache() {
    _cacheGeneration++;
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

    const doc = _pdfDoc, generation = _cacheGeneration;
    const page = await doc.getPage(pageNum);
    if (doc !== _pdfDoc || generation !== _cacheGeneration) return null;
    const maxH = Math.max(320, window.innerHeight - 165);
    const spread = isDesktopSpread();
    const maxW = spread ? Math.floor((window.innerWidth - 360) / 2) : Math.max(320, window.innerWidth - 96);
    const baseVp = page.getViewport({ scale: 1 });
    const baseScale = Math.min(maxH / baseVp.height, Math.max(240, maxW) / baseVp.width, spread ? 1.75 : 2.2);
    const vp = page.getViewport({ scale: Math.max(0.5, baseScale * _zoomFactor) });
    const dpr = Math.min(window.devicePixelRatio || 1, 1.75);

    const off = document.createElement('canvas');
    off.width = Math.floor(vp.width * dpr);
    off.height = Math.floor(vp.height * dpr);
    off.style.width = `${Math.floor(vp.width)}px`;
    off.style.height = `${Math.floor(vp.height)}px`;
    off.dataset.baseW = String(Math.floor(vp.width / _zoomFactor));
    off.dataset.baseH = String(Math.floor(vp.height / _zoomFactor));

    const ctx = off.getContext('2d', { alpha: false });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    try { await page.render({ canvasContext: ctx, viewport: vp }).promise; }
    catch (err) {
      releaseCanvas(off);
      if (doc !== _pdfDoc || generation !== _cacheGeneration || err?.name === 'RenderingCancelledException') return null;
      throw err;
    }
    if (doc !== _pdfDoc || generation !== _cacheGeneration) { releaseCanvas(off); return null; }
    window.BookPdfSnap?.indexPage(page, pageNum, vp).catch(() => {});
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
    targetCanvas.dataset.baseW = off.dataset.baseW || '';
    targetCanvas.dataset.baseH = off.dataset.baseH || '';
    const tCtx = targetCanvas._ctx2d || targetCanvas.getContext('2d', { alpha: false, willReadFrequently: true });
    targetCanvas._ctx2d = tCtx;
    tCtx?.drawImage(off, 0, 0);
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
    const bookEl = document.getElementById('br-book-3d');
    const leftWrap = document.getElementById('br-page-left');
    const rightWrap = document.getElementById('br-page-current');
    const leftCanvas = document.getElementById('br-canvas-left');
    const rightCanvas = document.getElementById('br-canvas-current');
    const numLeft = document.getElementById('br-num-left');
    const numRight = document.getElementById('br-num-right');
    const spread = isDesktopSpread();
    bookEl?.classList.toggle('is-single-page', !spread);

    if (spread) {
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

  function isTouchDevice() {
    return ('ontouchstart' in window) || (navigator.maxTouchPoints > 0) || Boolean(window.matchMedia?.('(pointer: coarse)')?.matches);
  }

  function bindSwipeGestures(onPrev, onNext) {
    const stage = document.getElementById('br-stage-wrap');
    if (!stage || stage.dataset.swipeBound) return;
    stage.dataset.swipeBound = '1';

    stage.addEventListener('touchstart', (e) => {
      if (!isTouchDevice() || window.BookWorkbook?.getTool?.() !== 'browse') return;
      if (e.target?.closest?.('[data-wb-id], .wb-editing, .wb-note-card, .wb-handle, .wb-handle-rotate')) return;
      _touchStartX = e.changedTouches[0]?.clientX || 0;
    }, { passive: true });

    stage.addEventListener('touchend', (e) => {
      if (!isTouchDevice() || window.BookWorkbook?.getTool?.() !== 'browse' || !_touchStartX) return;
      if (e.target?.closest?.('[data-wb-id], .wb-editing, .wb-note-card, .wb-handle, .wb-handle-rotate')) { _touchStartX = 0; return; }
      const dx = (e.changedTouches[0]?.clientX || 0) - _touchStartX;
      _touchStartX = 0;
      if (Math.abs(dx) < 48) return;
      if (dx < 0) onNext();
      else onPrev();
    }, { passive: true });

    document.addEventListener('keydown', (e) => {
      if (state?.activeModule !== 'book-reader') return;
      const act = document.activeElement;
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(act?.tagName || '') || act?.isContentEditable) return;
      if (!document.getElementById('br-snip-modal')?.classList.contains('hidden')) return;
      if (!document.getElementById('br-fc-study-modal')?.classList.contains('hidden')) return;
      if (e.key === 'ArrowLeft') onPrev();
      if (e.key === 'ArrowRight') onNext();
    });
  }

  function setZoomFactor(nextZoom, cssOnly = false) {
    _zoomFactor = Math.max(0.5, Math.min(3.0, Number(nextZoom) || 1.0));
    if (cssOnly) {
      ['br-canvas-left', 'br-canvas-current'].forEach((id) => {
        const c = document.getElementById(id);
        const bw = Number(c?.dataset.baseW || 0), bh = Number(c?.dataset.baseH || 0);
        if (c && bw > 0 && bh > 0) {
          c.style.width = `${Math.floor(bw * _zoomFactor)}px`;
          c.style.height = `${Math.floor(bh * _zoomFactor)}px`;
        }
      });
    } else {
      clearCache();
    }
    return _zoomFactor;
  }

  function fitToWidth(stageEl) {
    const leftC = document.getElementById('br-canvas-left');
    const rightC = document.getElementById('br-canvas-current');
    const pages = (!leftC?.parentElement?.classList.contains('hidden') && Number(leftC?.dataset.baseW || 0) > 0 ? 1 : 0) +
                  (!rightC?.parentElement?.classList.contains('hidden') && Number(rightC?.dataset.baseW || 0) > 0 ? 1 : 0);
    const baseW = Number(rightC?.dataset.baseW || leftC?.dataset.baseW || 0);
    if (!stageEl || !baseW || !pages) return _zoomFactor;
    const avail = Math.max(240, stageEl.clientWidth - 64);
    return setZoomFactor(avail / (baseW * pages), false);
  }

  window.BookPageFlip3D = {
    isDesktopSpread,
    setLayoutMode,
    getLayoutMode,
    setPdfDoc(doc) { clearCache(); window.BookPdfSnap?.clearCache?.(); _pdfDoc = doc; },
    getPdfDoc() { return _pdfDoc; },
    getZoomFactor() { return _zoomFactor; },
    setZoomFactor,
    fitToWidth,
    toggleZoom() {
      return setZoomFactor(_zoomFactor > 1.05 ? 1.0 : 1.35, false);
    },
    renderSpread,
    playFlipAnimation,
    bindSwipeGestures,
  };
})();
