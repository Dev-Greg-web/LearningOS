// Kontroler Smart Workbook Pro (Tryb Nauki vs Edycji, Warstwy Rozwiązania/Notatki, Active Recall)
(function () {
  const S = () => window.WorkbookStore;
  const R = () => window.WorkbookRender;
  const M = () => window.WorkbookMasks;
  let _mode = 'study', _layer = 'solution', _tool = 'browse', _color = '#1d4ed8';
  let _fontSize = 8, _fontFamily = '"Inter", "Segoe UI", system-ui, sans-serif';
  let _bold = false, _italic = false, _underline = false, _align = 'left', _strokeWidth = 3, _hlWidth = 14, _opacity = 0.36;
  let _shapeType = 'rect', _textMode = 'lines', _fitMode = 'fit-width', _eraserSize = 24, _focusId = null;
  let _lineHeightMult = 1.12, _letterSpacing = 0, _padding = 0, _bgColor = 'none', _minFontSize = 8, _lineHeightPct = 2.0;
  let _fillColor = 'none', _cornerRadius = 0.6, _lineStyle = 'solid', _arrowStyle = 'triangle';
  let _drag = null, _action = null, _erasingDrag = false;
  const getPages = () => ({
    left: Number(document.getElementById('br-overlay-left')?.dataset.page || 0),
    right: Number(document.getElementById('br-overlay-right')?.dataset.page || 0),
  });
  const syncHistoryBtns = () => _tbCtx && window.WorkbookToolbar?.syncHistoryBtns?.();
  let _tbCtx = null;
  function syncPropsBar() {
    if (_tbCtx) window.WorkbookToolbar?.syncPropsBar(_tbCtx);
  }
  function renderSpread() {
    const { left, right } = getPages();
    const opts = { tool: _tool, mode: _mode, focusId: _focusId, handlers };
    _focusId = null;
    R().renderPageOverlay(document.getElementById('br-overlay-left'), left, opts);
    R().renderPageOverlay(document.getElementById('br-overlay-right'), right, opts);
    syncPropsBar();
  }
  const txtStyle = () => ({ layer: _layer, color: _color, fontSize: _fontSize, fontFamily: _fontFamily, bold: _bold, italic: _italic, underline: _underline, align: _align, fitMode: _fitMode, lineHeightMult: _lineHeightMult, letterSpacing: _letterSpacing, padding: _padding, bgColor: _bgColor, opacity: 1, minFontSize: _minFontSize, lineHeightPct: _lineHeightPct });
  const handlers = {
    onSave: () => { S().scheduleSync(); syncHistoryBtns(); }, onRefresh: () => renderSpread(),
    onDuplicate: (id) => { S().select(id, false); if (S().duplicateSelected().length) renderSpread(); }, onRemoveEmpty: (id) => { S().removeIds([id]); renderSpread(); },
    onSelectBlank: (page, b) => { const it = window.BookPdfSnap?.createFromBlank(page, b, txtStyle()); if (it) { _focusId = it.id; S().addItem(it); renderSpread(); } },
    onAdvanceLine: (item, ov) => { const n = window.BookPdfSnap?.findNextBlank(item.page, item, ov), it = n && window.BookPdfSnap?.createFromBlank(item.page, n, txtStyle()); if (it) { _focusId = it.id; S().addItem(it); renderSpread(); } },
    onItemPointerDown: (e, overlay, item, el) => {
      e.stopPropagation();
      if (_mode === 'study' || item.locked) return;
      if (_tool === 'eraser') { S().removeIds([item.id]); return renderSpread(); }
      let selChanged = false;
      if (e.shiftKey || e.ctrlKey || e.metaKey) { S().toggleSelect(item.id); selChanged = true; }
      else if (!S().getSelectedIds().has(item.id)) { S().select(item.id, false); selChanged = true; }
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      S().pushHistory();
      const items = S().getSelectedItems().map((it) => ({
        it, origX: it.x, origY: it.y, origX1: it.x1, origY1: it.y1, origX2: it.x2, origY2: it.y2,
        origPts: Array.isArray(it.points) ? it.points.map((p) => [...p]) : null,
      }));
      _action = { kind: 'move', overlay, rect, startX: e.clientX, startY: e.clientY, moved: false, items, el, clickedMask: item.type === 'mask' ? item : null };
      if (selChanged) renderSpread();
    },
    onResizeStart: (e, overlay, item, dir) => {
      if (item.locked) return;
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      S().pushHistory();
      _action = { kind: 'resize', rect, item, dir, startX: e.clientX, startY: e.clientY, orig: { x: item.x, y: item.y, w: item.w || 14, h: item.h || 6 } };
    },
    onRotateStart: (e, overlay, item, el) => {
      const box = el.getBoundingClientRect();
      S().pushHistory();
      _action = { kind: 'rotate', item, cx: box.left + box.width / 2, cy: box.top + box.height / 2 };
    },
  };
  function applyPropToSelected(mutator) {
    const items = S().getSelectedItems();
    if (!items.length) return false;
    S().pushHistory(); items.forEach(mutator); S().scheduleSync(); renderSpread(); return true;
  }
  const syncStageAttrs = () => { const s = document.getElementById('br-stage-wrap'); if (s) { s.dataset.wbMode = _mode; s.dataset.wbTool = _tool; } };
  function setMode(mode) {
    _mode = mode === 'edit' ? 'edit' : 'study';
    if (_mode === 'study') {
      _tool = 'browse'; S().clearSelection(); R().hideFloatingFmtBar?.();
      const ring = document.getElementById('wb-eraser-ring'); if (ring) ring.style.display = 'none';
    }
    syncStageAttrs();
    document.querySelectorAll('#br-workbook-toolbar .wb-tool-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbTool === _tool));
    renderSpread();
  }
  function setTool(name) {
    if (_mode === 'study' && name !== 'browse') setMode('edit');
    _tool = name || 'browse';
    if (_tool === 'text' && _color.toLowerCase() === '#facc15') _color = '#1b2432';
    if (_tool === 'highlight' && _color.toLowerCase() === '#0f172a') _color = '#facc15';
    syncStageAttrs();
    document.querySelectorAll('#br-workbook-toolbar .wb-tool-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbTool === _tool));
    const ring = document.getElementById('wb-eraser-ring');
    if (ring && _tool !== 'eraser') ring.style.display = 'none';
    renderSpread();
  }
  function eraseAtPoint(clientX, clientY) {
    const hit = document.elementsFromPoint(clientX, clientY).find((n) => n.dataset?.wbId || n.closest?.('[data-wb-id]'));
    const node = hit?.dataset?.wbId ? hit : hit?.closest?.('[data-wb-id]');
    if (node?.dataset?.wbId) { S().removeIds([node.dataset.wbId]); renderSpread(); }
  }
  function bindOverlay(overlayId, canvasId) {
    const overlay = document.getElementById(overlayId);
    if (!overlay || overlay.dataset.wbBound === '1') return;
    overlay.dataset.wbBound = '1';
    overlay.addEventListener('click', (e) => { if (_mode === 'edit' && _tool !== 'browse') e.stopPropagation(); });
    overlay.addEventListener('pointerdown', async (e) => {
      const page = Number(overlay.dataset.page || 0);
      if (_mode === 'study' || !page || _tool === 'browse') {
        if (_mode === 'edit' && _tool === 'browse' && S().getSelectedIds().size) { S().clearSelection(); renderSpread(); }
        return;
      }
      if (_tool === 'eraser') { _erasingDrag = true; eraseAtPoint(e.clientX, e.clientY); return; }
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.max(0, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100));
      e.preventDefault(); e.stopPropagation();
      if (_tool === 'text') {
        const box = document.createElement('div');
        box.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:1.5px dashed #38bdf8;background:rgba(56,189,248,0.1);pointer-events:none;z-index:45;`;
        overlay.appendChild(box);
        _drag = { kind: 'text-create', overlay, canvasId, page, startX: x, startY: y, startClientX: e.clientX, startClientY: e.clientY, rect, box };
        return;
      }
      if (_tool === 'note') {
        S().addItem({ id: `a_${Date.now()}`, page, type: 'note', layer: 'note', x, y, w: 24, title: 'Notatka', text: '', bgColor: '#fef9c3', textColor: '#0f172a', collapsed: false });
        return renderSpread();
      }
      if (_tool === 'pen' || _tool === 'highlight') {
        const svg = overlay.querySelector('svg'), path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        const sw = _tool === 'highlight' ? (_hlWidth * 0.18).toFixed(2) : (_strokeWidth * 0.16).toFixed(2);
        path.setAttribute('fill', 'none'); path.setAttribute('stroke', _color); path.setAttribute('stroke-width', sw);
        path.setAttribute('stroke-linecap', 'round'); path.setAttribute('stroke-opacity', _tool === 'highlight' ? String(_opacity) : '1');
        svg?.appendChild(path);
        _drag = { kind: 'stroke', overlay, page, points: [[x, y]], path, rect };
        return;
      }
      if (_tool === 'shape') {
        const svg = overlay.querySelector('svg'), g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('stroke', _color); g.setAttribute('stroke-width', (_strokeWidth * 0.16).toFixed(2)); g.setAttribute('fill', 'none');
        svg?.appendChild(g);
        _drag = { kind: 'shape', overlay, canvasId, page, startX: x, startY: y, rect, g };
        return;
      }
      const box = document.createElement('div');
      box.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:2px dashed ${_color};background:${_color}26;pointer-events:none;z-index:45;`;
      overlay.appendChild(box);
      _drag = { kind: 'box', overlay, canvasId, page, startX: x, startY: y, rect, box };
    });
  }

  window.addEventListener('pointermove', (e) => {
    const ring = document.getElementById('wb-eraser-ring');
    if (ring && _tool === 'eraser' && _mode === 'edit') {
      const over = e.target?.closest?.('.br-wb-overlay');
      ring.style.display = over ? 'block' : 'none';
      ring.style.left = `${e.clientX}px`; ring.style.top = `${e.clientY}px`;
      ring.style.width = `${_eraserSize}px`; ring.style.height = `${_eraserSize}px`;
      if (_erasingDrag && over) eraseAtPoint(e.clientX, e.clientY);
    }
    if (_action) {
      if (_action.kind === 'move') {
        const dx = ((e.clientX - _action.startX) / _action.rect.width) * 100, dy = ((e.clientY - _action.startY) / _action.rect.height) * 100;
        if (Math.hypot(e.clientX - _action.startX, e.clientY - _action.startY) > 3) _action.moved = true;
        window.BookPdfSnap?.hideGuideLines();
        _action.items.forEach(({ it, origX, origY, origX1, origY1, origX2, origY2, origPts }) => {
          if (origPts) it.points = origPts.map(([px, py]) => [px + dx, py + dy]);
          else {
            it.x = Math.max(0, Math.min(95, origX + dx));
            let nextY = Math.max(0, Math.min(95, origY + dy));
            if (it.type === 'text' && !e.altKey) {
              const snap = window.getPdfLineHint?.(it.page, (it.x / 100) * _action.rect.width, (nextY / 100) * _action.rect.height);
              if (snap?.snapYPct != null && Math.abs(((snap.snapYPct - nextY) / 100) * _action.rect.height) <= 4) {
                nextY = snap.snapYPct;
                window.BookPdfSnap?.showGuideLine(_action.overlay, nextY);
              }
            }
            it.y = nextY;
            if (typeof it.baselineY === 'number') it.baselineY = it.y;
            if (typeof origX1 === 'number') { it.x1 = origX1 + dx; it.y1 = origY1 + dy; it.x2 = origX2 + dx; it.y2 = origY2 + dy; }
          }
        });
        renderSpread();
      } else if (_action.kind === 'resize') {
        const dx = ((e.clientX - _action.startX) / _action.rect.width) * 100, dy = ((e.clientY - _action.startY) / _action.rect.height) * 100;
        const { item, dir, orig } = _action;
        if (dir.includes('e')) item.w = Math.max(4, orig.w + dx); if (dir.includes('s')) item.h = Math.max(2.5, orig.h + dy);
        if (dir.includes('w')) { item.x = Math.min(orig.x + orig.w - 4, orig.x + dx); item.w = Math.max(4, orig.w - dx); }
        if (dir.includes('n')) { item.y = Math.min(orig.y + orig.h - 2.5, orig.y + dy); item.h = Math.max(2.5, orig.h - dy); }
        if (item.type === 'text') item.maxWidth = item.w;
        if (item.type === 'shape' && (item.shapeType === 'arrow' || item.shapeType === 'line')) { item.x1 = item.x; item.y1 = item.y; item.x2 = item.x + item.w; item.y2 = item.y + item.h; }
        renderSpread();
      } else if (_action.kind === 'rotate') {
        _action.item.rotation = Math.round((Math.atan2(e.clientY - _action.cy, e.clientX - _action.cx) * 180) / Math.PI + 90);
        renderSpread();
      }
      return;
    }
    if (!_drag) return;
    const { rect } = _drag, cx = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100)), cy = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    if (_drag.kind === 'shape') {
      const { startX, startY, g } = _drag, x = Math.min(startX, cx), y = Math.min(startY, cy), w = Math.max(0.5, Math.abs(cx - startX)), h = Math.max(0.5, Math.abs(cy - startY));
      if (_shapeType === 'circle') g.innerHTML = `<ellipse cx="${x + w / 2}" cy="${y + h / 2}" rx="${w / 2}" ry="${h / 2}" />`;
      else if (_shapeType === 'line' || _shapeType === 'arrow') g.innerHTML = `<line x1="${startX}" y1="${startY}" x2="${cx}" y2="${cy}" stroke-linecap="round" />`;
      else g.innerHTML = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="0.6" />`;
    } else if (_drag.kind === 'stroke') {
      const last = _drag.points[_drag.points.length - 1];
      if (Math.hypot(cx - last[0], cy - last[1]) > 0.35) { _drag.points.push([cx, cy]); _drag.path.setAttribute('d', _drag.points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join(' ')); }
    } else {
      const { startX, startY, box } = _drag;
      box.style.left = `${Math.min(startX, cx)}%`; box.style.top = `${Math.min(startY, cy)}%`; box.style.width = `${Math.abs(cx - startX)}%`; box.style.height = `${Math.abs(cy - startY)}%`;
    }
  });

  window.addEventListener('pointerup', async (e) => {
    _erasingDrag = false;
    if (_action) {
      window.BookPdfSnap?.hideGuideLines();
      const mask = _action.kind === 'move' && !_action.moved ? _action.clickedMask : null;
      _action = null;
      if (mask) { mask.revealed = !mask.revealed; S().scheduleSync(); renderSpread(); return; }
      S().scheduleSync(); syncHistoryBtns(); return;
    }
    if (!_drag) return;
    const d = _drag; _drag = null;
    if (d.kind === 'stroke') {
      d.path?.remove(); if (d.points.length < 2) return;
      S().addItem({ id: `a_${Date.now()}`, page: d.page, type: _tool, layer: _layer, points: d.points, color: _color, strokeWidth: _tool === 'highlight' ? _hlWidth : _strokeWidth, opacity: _tool === 'highlight' ? _opacity : 1 });
      return renderSpread();
    }
    if (d.kind === 'shape') {
      d.g?.remove();
      const ex = Math.max(0, Math.min(100, ((e.clientX - d.rect.left) / d.rect.width) * 100)), ey = Math.max(0, Math.min(100, ((e.clientY - d.rect.top) / d.rect.height) * 100));
      const x = Math.min(d.startX, ex), y = Math.min(d.startY, ey), w = Math.max(2, Math.abs(ex - d.startX)), h = Math.max(1.5, Math.abs(ey - d.startY));
      if (w < 2.2 && h < 2.2) return;
      S().addItem({ id: `a_${Date.now()}`, page: d.page, type: 'shape', layer: _layer, shapeType: _shapeType, x, y, w, h, x1: d.startX, y1: d.startY, x2: ex, y2: ey, color: _color, fillColor: _fillColor, strokeWidth: _strokeWidth, opacity: _opacity, cornerRadius: _cornerRadius, lineStyle: _lineStyle, arrowStyle: _arrowStyle });
      S().clearSelection(); return renderSpread();
    }
    if (d.kind === 'text-create') {
      d.box.remove();
      const it = await window.BookPdfSnap.createFromDrag(d, e, { ...txtStyle(), textMode: _textMode });
      if (!it) { showTextPlacementStatus(); return; }
      _focusId = it.id; S().addItem(it); return renderSpread();
    }
    d.box.remove();
    const ex = Math.max(0, Math.min(100, ((e.clientX - d.rect.left) / d.rect.width) * 100)), ey = Math.max(0, Math.min(100, ((e.clientY - d.rect.top) / d.rect.height) * 100));
    const x = Math.min(d.startX, ex), y = Math.min(d.startY, ey), w = Math.max(2.5, Math.abs(ex - d.startX)), h = Math.max(2, Math.abs(ey - d.startY));
    if (_tool === 'snip') {
      const src = document.getElementById(d.canvasId);
      let imgData = '';
      if (src && src.width > 0) {
        const tmp = document.createElement('canvas');
        tmp.width = Math.max(40, (w / 100) * src.width); tmp.height = Math.max(40, (h / 100) * src.height);
        tmp.getContext('2d').drawImage(src, (x / 100) * src.width, (y / 100) * src.height, tmp.width, tmp.height, 0, 0, tmp.width, tmp.height);
        imgData = tmp.toDataURL('image/png');
      }
      const inside = S().getByPage(d.page).filter((a) => a.type === 'text' && (a.text || '').trim() && a.x >= x - 4 && a.x <= x + w + 4 && a.y >= y - 4 && a.y <= y + h + 4).map((a) => a.text.trim()).join(' · ');
      return window.WorkbookFlashcards?.openCreateModal(d.page, imgData, null, inside);
    }
    S().addItem({ id: `a_${Date.now()}`, page: d.page, type: _tool, layer: _layer, x, y, w, h, color: _color, revealed: false, mastery: '' });
    renderSpread();
  });

  function initToolbar() {
    bindOverlay('br-overlay-left', 'br-canvas-left');
    bindOverlay('br-overlay-right', 'br-canvas-current');
    _tbCtx = {
      S, M, getPages, setMode, setTool, syncHistoryBtns, applyPropToSelected, syncPropsBar, renderSpread,
      getTool: () => _tool, getMode: () => _mode, getLayer: () => _layer, setLayer: (l) => { _layer = l; }, getTextStyle: txtStyle,
      getProp: (k) => ({ fontSize: _fontSize, strokeWidth: _strokeWidth, hlWidth: _hlWidth, opacity: _opacity, fontFamily: _fontFamily, bold: _bold, italic: _italic, underline: _underline, align: _align, shapeType: _shapeType, fillColor: _fillColor, cornerRadius: _cornerRadius, lineStyle: _lineStyle, arrowStyle: _arrowStyle, textMode: _textMode, fitMode: _fitMode, color: _color, lineHeightMult: _lineHeightMult, letterSpacing: _letterSpacing, padding: _padding, bgColor: _bgColor, minFontSize: _minFontSize, lineHeightPct: _lineHeightPct })[k],
      setProp: (k, v) => {
        ({ fontSize: (x) => (_fontSize = x), strokeWidth: (x) => (_strokeWidth = x), hlWidth: (x) => (_hlWidth = x), opacity: (x) => (_opacity = x), fontFamily: (x) => (_fontFamily = x), bold: (x) => (_bold = x), italic: (x) => (_italic = x), underline: (x) => (_underline = x), align: (x) => (_align = x), shapeType: (x) => (_shapeType = x), fillColor: (x) => (_fillColor = x), cornerRadius: (x) => (_cornerRadius = x), lineStyle: (x) => (_lineStyle = x), arrowStyle: (x) => (_arrowStyle = x), textMode: (x) => (_textMode = x), fitMode: (x) => (_fitMode = x), color: (x) => (_color = x), lineHeightMult: (x) => (_lineHeightMult = x), letterSpacing: (x) => (_letterSpacing = x), padding: (x) => (_padding = x), bgColor: (x) => (_bgColor = x), minFontSize: (x) => (_minFontSize = x), lineHeightPct: (x) => (_lineHeightPct = x) })[k]?.(v);
      },
    };
    window.WorkbookToolbar?.bind(_tbCtx);
  }

  function showTextPlacementStatus() {
    const status = document.getElementById('br-reader-status');
    if (!status) return;
    status.textContent = 'Nie wykryłem tu pustego pola odpowiedzi. Przeciągnij kursor, aby zaznaczyć obszar tekstu.';
    status.classList.remove('hidden');
    clearTimeout(status._hideTimer);
    status._hideTimer = setTimeout(() => status.classList.add('hidden'), 5000);
  }

  initToolbar();
  window.BookWorkbook = {
    getTool: () => _tool, getMode: () => _mode, setMode,
    loadForBook: (id) => { window.WorkbookLineFit?.clearCache(); return S().loadForBook(id); },
    renderSpreadOverlays: (l, r) => {
      initToolbar();
      const opts = { tool: _tool, mode: _mode, focusId: _focusId, handlers };
      _focusId = null;
      R().renderPageOverlay(document.getElementById('br-overlay-left'), l, opts);
      R().renderPageOverlay(document.getElementById('br-overlay-right'), r, opts);
      syncPropsBar();
    },
    exportCurrentPagePng: () => window.WorkbookToolbar?.exportCurrentPagePng(),
  };
})();
