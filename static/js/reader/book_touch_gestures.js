// Obsługa gestów dotykowych Book Reader 3D: pinch-to-zoom (2 palce), pan i swipe
(function () {
  let _touchStartX = 0;
  let _touchStartY = 0;
  let _isPanning = false;
  let _panStartX = 0;
  let _panStartY = 0;
  let _scrollStartL = 0;
  let _scrollStartT = 0;
  let _pinchDist = 0;
  let _pinchZoom = 1.0;
  let _pinching = false;

  function isTouchDevice() {
    return ('ontouchstart' in window) || (navigator.maxTouchPoints > 0) || Boolean(window.matchMedia?.('(pointer: coarse)')?.matches);
  }

  function isEditableTarget(target) {
    return Boolean(target?.closest?.('[data-wb-id], .wb-editing, .wb-note-card, .wb-handle, .wb-handle-rotate'));
  }

  function touchDistance(t1, t2) {
    return Math.hypot((t2.clientX || 0) - (t1.clientX || 0), (t2.clientY || 0) - (t1.clientY || 0));
  }

  function syncZoomAttr(stage, zoom) {
    if (stage) stage.dataset.zoomed = zoom > 1.05 ? '1' : '0';
  }

  function bind({ stage, onPrev, onNext, getZoom, setZoom, onReRender }) {
    if (!stage || stage.dataset.touchGesturesBound) return;
    stage.dataset.touchGesturesBound = '1';
    syncZoomAttr(stage, getZoom());

    stage.addEventListener('touchstart', (e) => {
      if (!isTouchDevice()) return;
      const tool = window.BookWorkbook?.getTool?.() || 'browse';
      const touches = e.touches;

      if (touches.length === 2) {
        if (tool !== 'browse') return;
        _pinching = true;
        _isPanning = false;
        _touchStartX = 0;
        _pinchDist = touchDistance(touches[0], touches[1]);
        _pinchZoom = getZoom();
        return;
      }

      if (touches.length !== 1 || tool !== 'browse' || isEditableTarget(e.target)) {
        _touchStartX = 0;
        _isPanning = false;
        return;
      }

      const t = touches[0];
      _touchStartX = t.clientX;
      _touchStartY = t.clientY;

      if (getZoom() > 1.05) {
        _isPanning = true;
        _panStartX = t.clientX;
        _panStartY = t.clientY;
        _scrollStartL = stage.scrollLeft;
        _scrollStartT = stage.scrollTop;
      } else {
        _isPanning = false;
      }
    }, { passive: true });

    stage.addEventListener('touchmove', (e) => {
      if (!isTouchDevice()) return;
      const tool = window.BookWorkbook?.getTool?.() || 'browse';
      const touches = e.touches;

      if (_pinching && touches.length === 2) {
        if (tool !== 'browse') return;
        e.preventDefault();
        const dist = touchDistance(touches[0], touches[1]);
        if (_pinchDist > 10) {
          const next = setZoom(_pinchZoom * (dist / _pinchDist), true);
          syncZoomAttr(stage, next);
        }
        return;
      }

      if (_isPanning && touches.length === 1 && tool === 'browse') {
        e.preventDefault();
        const t = touches[0];
        stage.scrollLeft = _scrollStartL - (t.clientX - _panStartX);
        stage.scrollTop = _scrollStartT - (t.clientY - _panStartY);
      }
    }, { passive: false });

    stage.addEventListener('touchend', (e) => {
      if (!isTouchDevice()) return;

      if (_pinching) {
        if (e.touches.length < 2) {
          _pinching = false;
          _pinchDist = 0;
          const finalZoom = setZoom(getZoom(), false);
          syncZoomAttr(stage, finalZoom);
          onReRender?.();
        }
        return;
      }

      if (_isPanning) {
        if (e.touches.length === 0) _isPanning = false;
        _touchStartX = 0;
        return;
      }

      const tool = window.BookWorkbook?.getTool?.() || 'browse';
      if (tool !== 'browse' || getZoom() > 1.05 || !_touchStartX || isEditableTarget(e.target)) {
        _touchStartX = 0;
        return;
      }

      const endT = e.changedTouches[0];
      const dx = (endT?.clientX || 0) - _touchStartX;
      const dy = (endT?.clientY || 0) - _touchStartY;
      _touchStartX = 0;
      _touchStartY = 0;
      if (Math.abs(dx) < 48 || Math.abs(dx) <= Math.abs(dy) * 1.2) return;
      if (dx < 0) onNext();
      else onPrev();
    }, { passive: true });

    stage.addEventListener('touchcancel', () => {
      _pinching = false;
      _isPanning = false;
      _touchStartX = 0;
      _pinchDist = 0;
    }, { passive: true });
  }

  window.BookTouchGestures = { bind, syncZoomAttr, isTouchDevice };
})();
