// Kontroler Smart Workbook Pro (GoodNotes / Notability / Acrobat UX)
(function () {
  const S = () => window.WorkbookStore;
  const R = () => window.WorkbookRender;
  let _tool = 'browse', _color = '#0f172a', _fontSize = 15, _fontFamily = "Georgia, 'Times New Roman', serif";
  let _bold = false, _italic = false, _align = 'left', _strokeWidth = 3, _hlWidth = 14, _opacity = 0.36;
  let _shapeType = 'rect', _textMode = 'smart', _eraserSize = 24, _focusId = null;
  let _fillColor = 'none', _cornerRadius = 0.6, _lineStyle = 'solid', _arrowStyle = 'triangle';
  let _drag = null, _action = null, _erasingDrag = false;

  const getPages = () => ({
    left: Number(document.getElementById('br-overlay-left')?.dataset.page || 0),
    right: Number(document.getElementById('br-overlay-right')?.dataset.page || 0),
  });

  function syncHistoryBtns() {
    const u = document.getElementById('br-wb-undo-btn'), r = document.getElementById('br-wb-redo-btn');
    const d = document.getElementById('br-wb-dup-btn'), del = document.getElementById('br-wb-del-btn');
    if (u) u.disabled = !S().canUndo();
    if (r) r.disabled = !S().canRedo();
    const hasSel = S().getSelectedIds().size > 0;
    if (d) d.disabled = !hasSel;
    if (del) del.disabled = !hasSel;
  }

  function syncPropsBar() {
    const sel = S().getSelectedItems()[0];
    const mode = sel ? sel.type : _tool;
    document.getElementById('br-wb-text-props')?.classList.toggle('hidden', mode !== 'text');
    document.getElementById('br-wb-shape-props')?.classList.toggle('hidden', mode !== 'shape');
    document.getElementById('br-wb-mask-props')?.classList.toggle('hidden', mode !== 'mask');
    document.getElementById('br-wb-note-props')?.classList.toggle('hidden', mode !== 'note');
    document.getElementById('br-wb-opacity-wrap')?.classList.toggle('hidden', mode !== 'highlight' && mode !== 'pen' && mode !== 'shape');
    document.querySelectorAll('.wb-textmode-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbTextmode === _textMode));
    const ls = document.getElementById('br-wb-linestyle'), as = document.getElementById('br-wb-arrowstyle'), rr = document.getElementById('br-wb-radius-range');
    if (ls) ls.value = sel?.lineStyle || _lineStyle;
    if (as) as.value = sel?.arrowStyle || _arrowStyle;
    if (rr) rr.value = String(sel?.cornerRadius ?? _cornerRadius);
    const c = sel?.color || _color;
    document.querySelectorAll('#br-workbook-toolbar .wb-color-btn').forEach((b) => {
      b.classList.toggle('wb-active', (b.dataset.wbColor || '').toLowerCase() === c.toLowerCase());
    });
    const sz = sel?.fontSize || (mode === 'highlight' ? _hlWidth : (mode === 'pen' || mode === 'shape' ? _strokeWidth : _fontSize));
    document.querySelectorAll('#br-workbook-toolbar .wb-size-btn').forEach((b) => {
      b.classList.toggle('wb-active', Number(b.dataset.wbSize) === Number(sz));
    });
    const range = document.getElementById('br-wb-size-range');
    if (range) range.value = String(sz);
    document.getElementById('br-wb-bold-btn')?.classList.toggle('wb-active', sel ? !!sel.bold : _bold);
    document.getElementById('br-wb-italic-btn')?.classList.toggle('wb-active', sel ? !!sel.italic : _italic);
    document.querySelectorAll('.wb-align-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbAlign === (sel?.align || _align)));
    document.querySelectorAll('.wb-shape-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbShape === (sel?.shapeType || _shapeType)));
    const fontSel = document.getElementById('br-wb-font-select');
    if (fontSel) fontSel.value = sel?.fontFamily || _fontFamily;
    syncHistoryBtns();
  }

  function renderSpread() {
    const { left, right } = getPages();
    const opts = { tool: _tool, focusId: _focusId, handlers };
    _focusId = null;
    R().renderPageOverlay(document.getElementById('br-overlay-left'), left, opts);
    R().renderPageOverlay(document.getElementById('br-overlay-right'), right, opts);
    syncPropsBar();
  }

  const handlers = {
    onSave: () => { S().scheduleSync(); syncHistoryBtns(); },
    onRefresh: () => renderSpread(),
    onDuplicate: (id) => { S().select(id, false); if (S().duplicateSelected().length) renderSpread(); },
    onRemoveEmpty: (id) => { S().removeIds([id]); renderSpread(); },
    onOpenNote: (item) => {
      const next = prompt('Treść notatki (Zapisz lub wyślij do Fiszek):', item.text || '');
      if (next === null) return;
      S().pushHistory(); item.text = next.trim(); S().scheduleSync(); renderSpread();
    },
    onItemPointerDown: (e, overlay, item, el) => {
      e.stopPropagation();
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
      _action = { kind: 'move', rect, startX: e.clientX, startY: e.clientY, moved: false, items, el, clickedMask: item.type === 'mask' ? item : null };
      if (selChanged) renderSpread();
    },
    onResizeStart: (e, overlay, item, dir) => {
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
    S().pushHistory();
    items.forEach(mutator);
    S().scheduleSync();
    renderSpread();
    return true;
  }

  function setTool(name) {
    _tool = name || 'browse';
    if (_tool === 'text' && _color.toLowerCase() === '#facc15') _color = '#1d4ed8';
    if (_tool === 'highlight' && _color.toLowerCase() === '#0f172a') _color = '#facc15';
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
    overlay.addEventListener('click', (e) => { if (_tool !== 'browse') e.stopPropagation(); });

    overlay.addEventListener('pointerdown', async (e) => {
      const page = Number(overlay.dataset.page || 0);
      if (!page || _tool === 'browse') {
        if (_tool === 'browse' && S().getSelectedIds().size) { S().clearSelection(); renderSpread(); }
        return;
      }
      if (_tool === 'eraser') { _erasingDrag = true; eraseAtPoint(e.clientX, e.clientY); return; }
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.max(0, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100));
      e.preventDefault(); e.stopPropagation();

      if (_tool === 'text') {
        const id = `a_${Date.now()}`; _focusId = id;
        if (_textMode === 'smart' && window.WorkbookLineFit) {
          const slot = await window.WorkbookLineFit.detectLineSlot(page, document.getElementById(canvasId), x, y);
          const autoPx = Math.max(9, Math.min(28, Math.round(((slot.matchedHeightPct || slot.lineHeightPct) / 100) * (rect.height || 700) * 0.86)));
          S().addItem({
            id, page, type: 'text', lineMode: 'smart', x: slot.x, y: slot.baselineY, baselineY: slot.baselineY,
            lineHeightPct: slot.lineHeightPct, matchedHeightPct: slot.matchedHeightPct, maxWidth: slot.maxWidth, text: '',
            color: _color, fontSize: autoPx, manualFontSize: false, fontFamily: slot.fontFamily || _fontFamily, bold: _bold, italic: _italic, align: _align,
          });
        } else {
          S().addItem({
            id, page, type: 'text', lineMode: 'normal', x, y, text: '', color: _color,
            fontSize: _fontSize, manualFontSize: true, fontFamily: _fontFamily, bold: _bold, italic: _italic, align: _align,
          });
        }
        return renderSpread();
      }
      if (_tool === 'note') {
        S().addItem({
          id: `a_${Date.now()}`, page, type: 'note', x, y, w: 24,
          title: 'Notatka', text: '', bgColor: '#fef9c3', textColor: '#0f172a', collapsed: false,
        });
        return renderSpread();
      }
      if (_tool === 'pen' || _tool === 'highlight') {
        const svg = overlay.querySelector('svg');
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        const sw = _tool === 'highlight' ? (_hlWidth * 0.18).toFixed(2) : (_strokeWidth * 0.16).toFixed(2);
        path.setAttribute('fill', 'none'); path.setAttribute('stroke', _color);
        path.setAttribute('stroke-width', sw); path.setAttribute('stroke-linecap', 'round');
        path.setAttribute('stroke-opacity', _tool === 'highlight' ? String(_opacity) : '1');
        svg?.appendChild(path);
        _drag = { kind: 'stroke', overlay, page, points: [[x, y]], path, rect };
        return;
      }
      if (_tool === 'shape') {
        const svg = overlay.querySelector('svg');
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('stroke', _color); g.setAttribute('stroke-width', (_strokeWidth * 0.16).toFixed(2));
        g.setAttribute('fill', 'none');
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
    if (ring && _tool === 'eraser') {
      const over = e.target?.closest?.('.br-wb-overlay');
      ring.style.display = over ? 'block' : 'none';
      ring.style.left = `${e.clientX}px`; ring.style.top = `${e.clientY}px`;
      ring.style.width = `${_eraserSize}px`; ring.style.height = `${_eraserSize}px`;
      if (_erasingDrag && over) eraseAtPoint(e.clientX, e.clientY);
    }
    if (_action) {
      if (_action.kind === 'move') {
        const dx = ((e.clientX - _action.startX) / _action.rect.width) * 100;
        const dy = ((e.clientY - _action.startY) / _action.rect.height) * 100;
        if (Math.hypot(e.clientX - _action.startX, e.clientY - _action.startY) > 3) _action.moved = true;
        _action.items.forEach(({ it, origX, origY, origX1, origY1, origX2, origY2, origPts }) => {
          if (origPts) it.points = origPts.map(([px, py]) => [px + dx, py + dy]);
          else {
            it.x = Math.max(0, Math.min(95, origX + dx)); it.y = Math.max(0, Math.min(95, origY + dy));
            if (typeof it.baselineY === 'number') it.baselineY = it.y;
            if (typeof origX1 === 'number') { it.x1 = origX1 + dx; it.y1 = origY1 + dy; it.x2 = origX2 + dx; it.y2 = origY2 + dy; }
          }
        });
        renderSpread();
      } else if (_action.kind === 'resize') {
        const dx = ((e.clientX - _action.startX) / _action.rect.width) * 100;
        const dy = ((e.clientY - _action.startY) / _action.rect.height) * 100;
        const { item, dir, orig } = _action;
        if (dir.includes('e')) item.w = Math.max(4, orig.w + dx);
        if (dir.includes('s')) item.h = Math.max(2.5, orig.h + dy);
        if (dir.includes('w')) { item.x = Math.min(orig.x + orig.w - 4, orig.x + dx); item.w = Math.max(4, orig.w - dx); }
        if (dir.includes('n')) { item.y = Math.min(orig.y + orig.h - 2.5, orig.y + dy); item.h = Math.max(2.5, orig.h - dy); }
        if (item.type === 'shape' && (item.shapeType === 'arrow' || item.shapeType === 'line')) {
          item.x1 = item.x; item.y1 = item.y; item.x2 = item.x + item.w; item.y2 = item.y + item.h;
        }
        renderSpread();
      } else if (_action.kind === 'rotate') {
        _action.item.rotation = Math.round((Math.atan2(e.clientY - _action.cy, e.clientX - _action.cx) * 180) / Math.PI + 90);
        renderSpread();
      }
      return;
    }
    if (!_drag) return;
    const { rect } = _drag;
    const cx = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const cy = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    if (_drag.kind === 'shape') {
      const { startX, startY, g } = _drag;
      const x = Math.min(startX, cx), y = Math.min(startY, cy), w = Math.max(0.5, Math.abs(cx - startX)), h = Math.max(0.5, Math.abs(cy - startY));
      if (_shapeType === 'circle') g.innerHTML = `<ellipse cx="${x + w / 2}" cy="${y + h / 2}" rx="${w / 2}" ry="${h / 2}" />`;
      else if (_shapeType === 'line' || _shapeType === 'arrow') g.innerHTML = `<line x1="${startX}" y1="${startY}" x2="${cx}" y2="${cy}" stroke-linecap="round" />`;
      else g.innerHTML = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="0.6" />`;
    } else if (_drag.kind === 'stroke') {
      const last = _drag.points[_drag.points.length - 1];
      if (Math.hypot(cx - last[0], cy - last[1]) > 0.35) {
        _drag.points.push([cx, cy]);
        _drag.path.setAttribute('d', _drag.points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join(' '));
      }
    } else {
      const { startX, startY, box } = _drag;
      box.style.left = `${Math.min(startX, cx)}%`; box.style.top = `${Math.min(startY, cy)}%`;
      box.style.width = `${Math.abs(cx - startX)}%`; box.style.height = `${Math.abs(cy - startY)}%`;
    }
  });

  window.addEventListener('pointerup', (e) => {
    _erasingDrag = false;
    if (_action) {
      const mask = _action.kind === 'move' && !_action.moved ? _action.clickedMask : null;
      _action = null;
      if (mask) { mask.revealed = !mask.revealed; S().scheduleSync(); renderSpread(); return; }
      S().scheduleSync(); syncHistoryBtns();
      return;
    }
    if (!_drag) return;
    const d = _drag; _drag = null;
    if (d.kind === 'stroke') {
      d.path?.remove();
      if (d.points.length < 2) return;
      S().addItem({
        id: `a_${Date.now()}`, page: d.page, type: _tool, points: d.points, color: _color,
        strokeWidth: _tool === 'highlight' ? _hlWidth : _strokeWidth, opacity: _tool === 'highlight' ? _opacity : 1,
      });
      return renderSpread();
    }
    if (d.kind === 'shape') {
      d.g?.remove();
      const ex = Math.max(0, Math.min(100, ((e.clientX - d.rect.left) / d.rect.width) * 100));
      const ey = Math.max(0, Math.min(100, ((e.clientY - d.rect.top) / d.rect.height) * 100));
      const x = Math.min(d.startX, ex), y = Math.min(d.startY, ey), w = Math.max(2, Math.abs(ex - d.startX)), h = Math.max(1.5, Math.abs(ey - d.startY));
      if (w < 2.2 && h < 2.2) return;
      S().addItem({ id: `a_${Date.now()}`, page: d.page, type: 'shape', shapeType: _shapeType, x, y, w, h, x1: d.startX, y1: d.startY, x2: ex, y2: ey, color: _color, strokeWidth: _strokeWidth });
      S().clearSelection();
      return renderSpread();
    }
    d.box.remove();
    const ex = Math.max(0, Math.min(100, ((e.clientX - d.rect.left) / d.rect.width) * 100));
    const ey = Math.max(0, Math.min(100, ((e.clientY - d.rect.top) / d.rect.height) * 100));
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
      return window.WorkbookFlashcards?.openCreateModal(d.page, imgData);
    }
    if (d.kind === 'shape') {
      const id = `a_${Date.now()}`;
      S().addItem({ id, page: d.page, type: 'shape', shapeType: _shapeType, x, y, w, h, x1: d.startX, y1: d.startY, x2: ex, y2: ey, color: _color, fillColor: _fillColor, strokeWidth: _strokeWidth, opacity: _opacity, cornerRadius: _cornerRadius, lineStyle: _lineStyle, arrowStyle: _arrowStyle });
      S().clearSelection();
      return renderSpread();
    }
    S().addItem({ id: `a_${Date.now()}`, page: d.page, type: _tool, x, y, w, h, color: _color });
    renderSpread();
  });

  function exportCurrentPagePng() {
    const src = document.getElementById('br-canvas-current');
    if (!src || !src.width) return;
    const out = document.createElement('canvas'); out.width = src.width; out.height = src.height;
    const ctx = out.getContext('2d'); ctx.drawImage(src, 0, 0);
    const page = Number(document.getElementById('br-overlay-right')?.dataset.page || 1);
    R().renderToCanvas(ctx, page, out.width, out.height);
    const link = document.createElement('a'); link.download = `strona-${page}.png`; link.href = out.toDataURL('image/png'); link.click();
  }

  function initToolbar() {
    bindOverlay('br-overlay-left', 'br-canvas-left'); bindOverlay('br-overlay-right', 'br-canvas-current');
    const tb = document.getElementById('br-workbook-toolbar');
    if (!tb || tb.dataset.wbBound === '1') return;
    tb.dataset.wbBound = '1';
    if (!document.getElementById('wb-eraser-ring')) {
      const ring = document.createElement('div'); ring.id = 'wb-eraser-ring'; ring.className = 'wb-eraser-ring'; document.body.appendChild(ring);
    }
    tb.querySelectorAll('.wb-tool-btn').forEach((b) => b.addEventListener('click', () => setTool(b.dataset.wbTool)));
    tb.querySelectorAll('.wb-color-btn').forEach((b) => b.addEventListener('click', () => { _color = b.dataset.wbColor || '#1d4ed8'; if (!applyPropToSelected((it) => { it.color = _color; })) syncPropsBar(); }));
    tb.querySelectorAll('.wb-size-btn').forEach((b) => b.addEventListener('click', () => {
      const v = Number(b.dataset.wbSize || 15);
      _fontSize = v; _strokeWidth = v === 12 ? 2 : (v === 20 ? 5 : 3); _hlWidth = v === 12 ? 10 : (v === 20 ? 22 : 14);
      if (!applyPropToSelected((it) => { if (it.type === 'text') { it.fontSize = v; it.manualFontSize = true; } else it.strokeWidth = it.type === 'highlight' ? _hlWidth : _strokeWidth; })) syncPropsBar();
    }));
    document.getElementById('br-wb-size-range')?.addEventListener('input', (e) => {
      const v = Number(e.target.value);
      if (_tool === 'text') _fontSize = v; else if (_tool === 'highlight') _hlWidth = v; else _strokeWidth = v;
      if (!applyPropToSelected((it) => { if (it.type === 'text') { it.fontSize = v; it.manualFontSize = true; } else it.strokeWidth = v; })) syncPropsBar();
    });
    document.getElementById('br-wb-opacity-range')?.addEventListener('input', (e) => { _opacity = Number(e.target.value) / 100; if (!applyPropToSelected((it) => { it.opacity = _opacity; })) syncPropsBar(); });
    document.getElementById('br-wb-font-select')?.addEventListener('change', (e) => { _fontFamily = e.target.value; if (!applyPropToSelected((it) => { if (it.type === 'text') it.fontFamily = _fontFamily; })) syncPropsBar(); });
    document.getElementById('br-wb-bold-btn')?.addEventListener('click', () => { _bold = !_bold; if (!applyPropToSelected((it) => { if (it.type === 'text') it.bold = !it.bold; })) syncPropsBar(); });
    document.getElementById('br-wb-italic-btn')?.addEventListener('click', () => { _italic = !_italic; if (!applyPropToSelected((it) => { if (it.type === 'text') it.italic = !it.italic; })) syncPropsBar(); });
    tb.querySelectorAll('.wb-align-btn').forEach((b) => b.addEventListener('click', () => { _align = b.dataset.wbAlign || 'left'; if (!applyPropToSelected((it) => { if (it.type === 'text') it.align = _align; })) syncPropsBar(); }));
    tb.querySelectorAll('.wb-shape-btn').forEach((b) => b.addEventListener('click', () => { _shapeType = b.dataset.wbShape || 'rect'; if (!applyPropToSelected((it) => { if (it.type === 'shape') it.shapeType = _shapeType; })) syncPropsBar(); }));
    document.getElementById('br-wb-fill-color')?.addEventListener('input', (e) => { _fillColor = e.target.value; if (!applyPropToSelected((it) => { if (it.type === 'shape') it.fillColor = _fillColor; })) syncPropsBar(); });
    document.getElementById('br-wb-fill-none')?.addEventListener('click', () => { _fillColor = 'none'; if (!applyPropToSelected((it) => { if (it.type === 'shape') it.fillColor = 'none'; })) syncPropsBar(); });
    document.getElementById('br-wb-radius-range')?.addEventListener('input', (e) => { _cornerRadius = Number(e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.cornerRadius = _cornerRadius; })) syncPropsBar(); });
    document.getElementById('br-wb-linestyle')?.addEventListener('change', (e) => { _lineStyle = e.target.value; if (!applyPropToSelected((it) => { if (it.type === 'shape') it.lineStyle = _lineStyle; })) syncPropsBar(); });
    document.getElementById('br-wb-arrowstyle')?.addEventListener('change', (e) => { _arrowStyle = e.target.value; if (!applyPropToSelected((it) => { if (it.type === 'shape') it.arrowStyle = _arrowStyle; })) syncPropsBar(); });
    document.getElementById('br-wb-toggle-notes-vis-btn')?.addEventListener('click', (e) => {
      const hidden = window.WorkbookNotesUI?.toggleHiddenAll();
      e.currentTarget.classList.toggle('wb-active', !!hidden);
      renderSpread();
    });
    window.WorkbookFlashcards?.bindEvents();
    tb.querySelectorAll('.wb-textmode-btn').forEach((b) => b.addEventListener('click', () => { _textMode = b.dataset.wbTextmode || 'smart'; syncPropsBar(); }));
    document.getElementById('br-wb-clear-masks-btn')?.addEventListener('click', () => {
      const { left, right } = getPages(), pages = new Set([left, right].filter((p) => p > 0));
      const maskIds = S().getAll().filter((a) => a.type === 'mask' && pages.has(a.page)).map((a) => a.id);
      if (maskIds.length && confirm('Usunąć wszystkie zasłony z otwartych stron?') && S().removeIds(maskIds)) renderSpread();
    });
    document.getElementById('br-wb-undo-btn')?.addEventListener('click', () => { if (S().undo()) renderSpread(); });
    document.getElementById('br-wb-redo-btn')?.addEventListener('click', () => { if (S().redo()) renderSpread(); });
    document.getElementById('br-wb-dup-btn')?.addEventListener('click', () => { if (S().duplicateSelected().length) renderSpread(); });
    document.getElementById('br-wb-del-btn')?.addEventListener('click', () => { if (S().removeIds([...S().getSelectedIds()])) renderSpread(); });
    document.getElementById('br-wb-clear-page-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (confirm('Wyczyścić wszystkie adnotacje z aktualnie otwartych stron?') && S().clearPages([left, right])) renderSpread(); });
    document.getElementById('br-wb-export-btn')?.addEventListener('click', exportCurrentPagePng);
    document.getElementById('br-snip-close-btn')?.addEventListener('click', () => document.getElementById('br-snip-modal')?.classList.add('hidden'));
    document.getElementById('br-snip-save-btn')?.addEventListener('click', async () => {
      const front = document.getElementById('br-snip-front')?.value.trim(), back = document.getElementById('br-snip-back')?.value.trim();
      if (!front || !back) return;
      await fetch('/api/fiszki/decks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: `br_${Date.now()}`, name: 'Book Reader', cards: [{ front, back }] }) }).catch(() => {});
      document.getElementById('br-snip-modal')?.classList.add('hidden');
    });
    window.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName || '') || document.activeElement?.isContentEditable) return;
      if (document.getElementById('os-module-book-reader')?.classList.contains('hidden')) return;
      const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
      if (mod && k === 'z') { e.preventDefault(); if (e.shiftKey ? S().redo() : S().undo()) renderSpread(); }
      else if (mod && k === 'y') { e.preventDefault(); if (S().redo()) renderSpread(); }
      else if (mod && k === 'c') { if (S().copySelected()) e.preventDefault(); }
      else if (mod && k === 'v') { if (S().pasteClipboard(getPages().right || getPages().left).length) { e.preventDefault(); renderSpread(); } }
      else if (mod && k === 'd') { e.preventDefault(); if (S().duplicateSelected().length) renderSpread(); }
      else if ((e.key === 'Delete' || e.key === 'Backspace') && S().getSelectedIds().size) { e.preventDefault(); S().removeIds([...S().getSelectedIds()]); renderSpread(); }
      else if (e.key === 'Escape') { S().clearSelection(); setTool('browse'); }
      else if (!mod) { const map = { '1': 'browse', v: 'browse', '2': 'text', t: 'text', '3': 'highlight', h: 'highlight', '4': 'pen', p: 'pen', '5': 'shape', s: 'shape', '6': 'mask', m: 'mask', '7': 'eraser', e: 'eraser', '8': 'note', n: 'note' }; if (map[k]) setTool(map[k]); }
    });
    syncPropsBar();
    if (typeof refreshIcons === 'function') refreshIcons();
  }

  initToolbar();
  window.BookWorkbook = {
    getTool: () => _tool,
    loadForBook: (id) => { window.WorkbookLineFit?.clearCache(); return S().loadForBook(id); },
    renderSpreadOverlays: (l, r) => {
      initToolbar();
      const opts = { tool: _tool, focusId: _focusId, handlers };
      _focusId = null;
      R().renderPageOverlay(document.getElementById('br-overlay-left'), l, opts);
      R().renderPageOverlay(document.getElementById('br-overlay-right'), r, opts);
      syncPropsBar();
    },
    exportCurrentPagePng,
  };
})();
