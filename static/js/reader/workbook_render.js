// Renderer SVG + HTML + High-DPI Text Layer dla adnotacji Smart Workbook
(function () {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  let _editingId = null;

  function hideFloatingFmtBar() {
    window.WorkbookFmtBar?.hide();
  }

  function smoothPath(pts) {
    if (!pts || pts.length < 2) return '';
    let d = `M ${pts[0][0].toFixed(2)} ${pts[0][1].toFixed(2)}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const mx = (pts[i][0] + pts[i + 1][0]) / 2, my = (pts[i][1] + pts[i + 1][1]) / 2;
      d += ` Q ${pts[i][0].toFixed(2)} ${pts[i][1].toFixed(2)} ${mx.toFixed(2)} ${my.toFixed(2)}`;
    }
    const last = pts[pts.length - 1];
    return `${d} L ${last[0].toFixed(2)} ${last[1].toFixed(2)}`;
  }

  function getBounds(item) {
    if (Array.isArray(item.points) && item.points.length) {
      let minX = 100, minY = 100, maxX = 0, maxY = 0;
      item.points.forEach(([x, y]) => { minX = Math.min(minX, x); minY = Math.min(minY, y); maxX = Math.max(maxX, x); maxY = Math.max(maxY, y); });
      return { x: minX, y: minY, w: Math.max(2, maxX - minX), h: Math.max(2, maxY - minY) };
    }
    return { x: item.x || 0, y: item.y || 0, w: item.w || 10, h: item.h || 5 };
  }

  function addResizeHandles(el, item, overlayEl, handlers) {
    ['nw', 'ne', 'sw', 'se'].forEach((dir) => {
      const h = document.createElement('div');
      h.className = 'wb-handle';
      h.style.cursor = `${dir}-resize`;
      h.style.top = dir.includes('n') ? '-5px' : 'auto'; h.style.bottom = dir.includes('s') ? '-5px' : 'auto';
      h.style.left = dir.includes('w') ? '-5px' : 'auto'; h.style.right = dir.includes('e') ? '-5px' : 'auto';
      h.onpointerdown = (e) => { e.stopPropagation(); handlers.onResizeStart(e, overlayEl, item, dir); };
      el.appendChild(h);
    });
    if (item.type === 'text' || item.type === 'shape') {
      const rot = document.createElement('div');
      rot.className = 'wb-handle-rotate'; rot.title = 'Obróć element';
      rot.onpointerdown = (e) => { e.stopPropagation(); handlers.onRotateStart(e, overlayEl, item, el); };
      el.appendChild(rot);
    }
  }

  function drawArrowHead(g, x1, y1, x2, y2, color, sw, style) {
    const ang = Math.atan2(y2 - y1, x2 - x1), len = Math.max(1.8, Number(sw) * 3.5);
    const p1 = [x2 - len * Math.cos(ang - 0.45), y2 - len * Math.sin(ang - 0.45)];
    const p2 = [x2 - len * Math.cos(ang + 0.45), y2 - len * Math.sin(ang + 0.45)];
    const el = document.createElementNS(SVG_NS, style === 'open' ? 'polyline' : 'polygon');
    el.setAttribute('points', style === 'open' ? `${p1[0]},${p1[1]} ${x2},${y2} ${p2[0]},${p2[1]}` : `${x2},${y2} ${p1[0]},${p1[1]} ${p2[0]},${p2[1]}`);
    if (style === 'open') { el.setAttribute('fill', 'none'); el.setAttribute('stroke', color); el.setAttribute('stroke-width', sw); el.setAttribute('stroke-linecap', 'round'); }
    else el.setAttribute('fill', color);
    g.appendChild(el);
  }

  function buildSvgNode(item, selected, isEraser, isStudy, handlers, overlayEl) {
    const svgEl = document.createElementNS(SVG_NS, 'g');
    svgEl.dataset.wbId = item.id;
    const sw = ((item.strokeWidth || 3) * 0.16).toFixed(2), color = item.color || '#1d4ed8';
    const op = item.opacity ?? (item.type === 'highlight' ? 0.36 : 1);
    const dash = item.lineStyle === 'dashed' ? '1.8 1.2' : (item.lineStyle === 'dotted' ? '0.5 0.9' : '');
    let shape;
    if (item.type === 'pen' || (item.type === 'highlight' && Array.isArray(item.points))) {
      shape = document.createElementNS(SVG_NS, 'path');
      shape.setAttribute('d', smoothPath(item.points)); shape.setAttribute('fill', 'none'); shape.setAttribute('stroke', color);
      shape.setAttribute('stroke-width', item.type === 'highlight' ? ((item.strokeWidth || 14) * 0.18).toFixed(2) : sw);
      shape.setAttribute('stroke-linecap', 'round'); shape.setAttribute('stroke-linejoin', 'round'); shape.setAttribute('stroke-opacity', String(op));
      if (item.type === 'highlight') shape.style.mixBlendMode = 'multiply';
    } else if (item.type === 'shape') {
      const { x, y, w, h } = item, cx = x + w / 2, cy = y + h / 2;
      if (item.rotation) svgEl.setAttribute('transform', `rotate(${item.rotation} ${cx} ${cy})`);
      if (item.shapeType === 'circle') {
        shape = document.createElementNS(SVG_NS, 'ellipse');
        shape.setAttribute('cx', cx); shape.setAttribute('cy', cy); shape.setAttribute('rx', Math.max(0.5, w / 2)); shape.setAttribute('ry', Math.max(0.5, h / 2));
      } else if (item.shapeType === 'line' || item.shapeType === 'arrow') {
        const x1 = item.x1 ?? x, y1 = item.y1 ?? y, x2 = item.x2 ?? (x + w), y2 = item.y2 ?? (y + h);
        shape = document.createElementNS(SVG_NS, 'g');
        const line = document.createElementNS(SVG_NS, 'line');
        line.setAttribute('x1', x1); line.setAttribute('y1', y1); line.setAttribute('x2', x2); line.setAttribute('y2', y2);
        line.setAttribute('stroke', color); line.setAttribute('stroke-width', sw); line.setAttribute('stroke-linecap', 'round');
        if (dash) line.setAttribute('stroke-dasharray', dash);
        shape.appendChild(line);
        if (item.shapeType === 'arrow') { drawArrowHead(shape, x1, y1, x2, y2, color, sw, item.arrowStyle); if (item.arrowStyle === 'double') drawArrowHead(shape, x2, y2, x1, y1, color, sw, 'triangle'); }
      } else {
        shape = document.createElementNS(SVG_NS, 'rect');
        shape.setAttribute('x', x); shape.setAttribute('y', y); shape.setAttribute('width', w); shape.setAttribute('height', h); shape.setAttribute('rx', String(item.cornerRadius ?? 0.6));
      }
      if (item.shapeType !== 'line' && item.shapeType !== 'arrow') {
        const fillCol = item.fillColor && item.fillColor !== 'none' ? item.fillColor : 'none';
        shape.setAttribute('fill', fillCol); shape.setAttribute('fill-opacity', fillCol === 'none' ? '0' : String(Math.min(0.85, op * 0.45)));
        shape.setAttribute('stroke', color); shape.setAttribute('stroke-width', sw); if (dash) shape.setAttribute('stroke-dasharray', dash);
      }
      svgEl.setAttribute('opacity', String(op));
    }
    if (!shape) return null;
    svgEl.style.pointerEvents = isStudy ? 'none' : 'auto';
    svgEl.style.cursor = isEraser ? 'not-allowed' : 'move';
    svgEl.appendChild(shape);
    if (selected && !isEraser && !isStudy && item.type !== 'shape') {
      const b = getBounds(item), box = document.createElementNS(SVG_NS, 'rect');
      box.setAttribute('x', b.x - 0.6); box.setAttribute('y', b.y - 0.6); box.setAttribute('width', b.w + 1.2); box.setAttribute('height', b.h + 1.2);
      box.setAttribute('fill', 'none'); box.setAttribute('stroke', '#0ea5e9'); box.setAttribute('stroke-width', '0.35'); box.setAttribute('stroke-dasharray', '1 0.8');
      svgEl.appendChild(box);
    }
    if (!isStudy) {
      svgEl.onmouseenter = () => { if (isEraser) svgEl.style.opacity = '0.45'; };
      svgEl.onmouseleave = () => { if (isEraser) svgEl.style.opacity = '1'; };
      svgEl.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, svgEl);
    }
    return svgEl;
  }

  function buildTextNode(item, selected, isEraser, isStudy, focusId, handlers, overlayEl, el, tool, pdfCanvasId, pageNum) {
    const ovW = overlayEl.clientWidth || 500, ovH = overlayEl.clientHeight || 700, T = window.WorkbookTypography;
    const layout = T ? T.fitTextLayout(item, ovW, ovH) : { fontPx: 14, fontStr: '400 14px Georgia, serif', lines: [''], lineHeightPx: 18, ascent: 11, descent: 3, width: 60, maxW: 200 };
    el.className = 'wb-text-wrap wb-text-item';
    el.style.boxSizing = 'border-box';
    el.style.padding = '0';
    el.style.fontSize = `${layout.fontPx.toFixed(1)}px`;
    el.style.lineHeight = `${layout.lineHeightPx.toFixed(1)}px`;
    el.style.minHeight = `${Math.max(14, layout.contentH + 4).toFixed(1)}px`;
    el.style.top = `calc(${item.baselineY ?? item.y}% - ${layout.ascent.toFixed(1)}px)`;
    if (item.w) el.style.width = `${item.w}%`;
    else if (item.lineMode === 'lines') el.style.width = `${layout.maxW + layout.padPx * 2}px`;
    else el.style.minWidth = `${Math.max(24, Math.min(layout.width, layout.maxW)).toFixed(1)}px`;
    const edgeMax = `calc(100% - ${(item.x || 0).toFixed(2)}% - 8px)`;
    el.style.maxWidth = item.w ? `min(${item.w}%, ${edgeMax})` : edgeMax;
    if (item.h && item.lineMode === 'area') el.style.height = `${item.h}%`;
    if (item.bgColor && item.bgColor !== 'none') el.style.background = item.bgColor;
    if (item.opacity != null) el.style.opacity = String(item.opacity);
    if (item.rotation) el.style.transform = `rotate(${item.rotation}deg)`;

    const ed = document.createElement('textarea');
    ed.className = 'wb-text-input hidden';
    ed.value = item.text || '';
    ed.rows = 1;
    const padPx = layout.padPx || 0;
    ed.style.cssText = `box-sizing:border-box;max-width:100%;color:${item.color || '#1d4ed8'};font-family:${item.fontFamily || '"Inter","Segoe UI",system-ui,sans-serif'};font-weight:${item.bold ? '600' : '400'};font-style:${item.italic ? 'italic' : 'normal'};font-size:${layout.fontPx.toFixed(1)}px;line-height:${layout.lineHeightPx.toFixed(1)}px;text-align:${item.align || 'left'};text-decoration:${item.underline ? 'underline' : 'none'};letter-spacing:${Number(item.letterSpacing) || 0}px;padding:0 ${padPx}px;white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;background:transparent;border:none;outline:none;resize:none;overflow:hidden;min-width:48px;width:100%;`;
    el.dataset.wbLayer = item.layer === 'note' ? 'note' : 'solution';
    el.appendChild(ed);

    const syncOverflowUi = (curLayout) => {
      const ovf = Boolean(curLayout?.overflow);
      el.classList.toggle('wb-text-overflow', ovf);
      let badge = el.querySelector('.wb-overflow-badge');
      if (ovf && !badge) {
        badge = document.createElement('span');
        badge.className = 'wb-overflow-badge';
        badge.textContent = '! Przepełnienie';
        el.appendChild(badge);
      } else if (!ovf && badge) badge.remove();
    };
    syncOverflowUi(layout);

    const liveFit = window.WorkbookTextEditor?.bind({ item, wrapper: el, editor: ed, overlay: overlayEl, onOverflow: syncOverflowUi, onSave: handlers.onSave });
    window.WorkbookTextEditor?.applyLayout(item, el, ed, layout, overlayEl);
    const syncTaHeight = () => { ed.style.height = 'auto'; ed.style.height = `${Math.max(24, ed.scrollHeight)}px`; };
    const startEdit = () => {
      if (isEraser || isStudy) return;
      _editingId = item.id;
      T?.renderTextLayer(overlayEl, pdfCanvasId, pageNum, window.WorkbookStore.getByPage(pageNum), _editingId);
      ed.classList.remove('hidden');
      el.classList.add('wb-editing'); el.classList.remove('wb-selected-ring');
      el.style.outline = item.layer === 'note' ? '1.5px solid rgba(167, 139, 250, 0.85)' : '1.5px solid rgba(56, 189, 248, 0.85)';
      if (liveFit) liveFit(false); else syncTaHeight();
      ed.focus();
      const len = ed.value.length;
      ed.setSelectionRange(len, len);
      window.WorkbookFmtBar?.show(item, el, ed, overlayEl, handlers);
    };
    ed.oninput = () => { if (liveFit) liveFit(true); else { item.text = ed.value; syncTaHeight(); handlers.onSave?.(); } };
    ed.onblur = () => {
      _editingId = null; hideFloatingFmtBar(); ed.classList.add('hidden'); el.classList.remove('wb-editing');
      el.style.outline = '';
      if (!ed.value.trim()) return handlers.onRemoveEmpty(item.id);
      item.text = ed.value; handlers.onSave(); handlers.onRefresh();
    };
    ed.onkeydown = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); ed.blur(); return; }
      if (e.key === 'Tab') {
        e.preventDefault();
        ed.blur();
        handlers.onAdvanceLine?.(item, overlayEl);
      }
    };
    if (selected && !isEraser && !isStudy) {
      el.classList.add(item.locked ? 'wb-locked-ring' : 'wb-selected-ring');
      if (!item.locked) addResizeHandles(el, item, overlayEl, handlers);
      const del = document.createElement('button');
      del.type = 'button'; del.className = 'wb-micro-del'; del.textContent = '×'; del.title = 'Usuń wpis';
      del.onpointerdown = (e) => e.stopPropagation();
      del.onclick = (e) => { e.stopPropagation(); handlers.onRemoveEmpty(item.id); };
      el.appendChild(del);
    }
    if (!isStudy && !isEraser) {
      const grip = document.createElement('span');
      grip.className = 'wb-drag-grip'; grip.textContent = '⠿'; grip.title = 'Przeciągnij wpis';
      grip.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
      el.appendChild(grip);
      el.ondblclick = (e) => { e.stopPropagation(); startEdit(); };
      el.onpointerdown = (e) => { if (e.target === el || e.target === grip) handlers.onItemPointerDown(e, overlayEl, item, el); };
    }
    if (focusId === item.id && !isStudy) setTimeout(startEdit, 10);
  }

  function renderPageOverlay(overlayEl, pageNum, opts) {
    if (!overlayEl) return;
    const { tool, mode, focusId, handlers } = opts;
    const isStudy = mode === 'study', isEraser = !isStudy && tool === 'eraser';
    overlayEl.innerHTML = ''; overlayEl.dataset.page = String(pageNum || 0);
    overlayEl.style.pointerEvents = (!isStudy && tool !== 'browse' && pageNum > 0) ? 'auto' : 'none';
    overlayEl.style.cursor = isStudy ? 'default' : (({ text: 'text', eraser: 'none', browse: 'default' })[tool] || 'crosshair');
    if (!pageNum) return;

    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 100 100'); svg.setAttribute('preserveAspectRatio', 'none');
    svg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:32;overflow:visible;';
    overlayEl.appendChild(svg);

    const pdfCanvasId = overlayEl.id === 'br-overlay-left' ? 'br-canvas-left' : 'br-canvas-current';
    const pageItems = window.WorkbookStore.getByPage(pageNum);
    window.WorkbookTypography?.renderTextLayer(overlayEl, pdfCanvasId, pageNum, pageItems, _editingId);

    if (!isStudy && tool === 'text') {
      (window.BookPdfSnap?.getDetectedBlanks(pageNum) || []).forEach((b) => {
        const slot = document.createElement('div');
        slot.className = 'wb-blank-slot';
        slot.style.cssText = `left:${b.xPct}%;top:calc(${b.yPct}% - 1.1em);width:${Math.max(4, b.wPct)}%;height:1.35em;`;
        slot.onpointerdown = (e) => { e.stopPropagation(); e.preventDefault(); handlers.onSelectBlank?.(pageNum, b); };
        overlayEl.appendChild(slot);
      });
    }

    const selectedIds = window.WorkbookStore.getSelectedIds();
    let maskOrder = 0;
    pageItems.forEach((item) => {
      const sel = !isStudy && selectedIds.has(item.id);
      if (item.type === 'pen' || item.type === 'shape' || (item.type === 'highlight' && Array.isArray(item.points))) {
        const node = buildSvgNode(item, sel, isEraser, isStudy, handlers, overlayEl);
        if (node) svg.appendChild(node);
        if (item.type === 'shape' && sel && !isEraser && tool === 'browse') {
          const b = getBounds(item), box = document.createElement('div');
          box.className = 'wb-selected-ring';
          box.style.cssText = `position:absolute;left:${b.x}%;top:${b.y}%;width:${b.w}%;height:${b.h}%;pointer-events:none;z-index:34;${item.rotation ? `transform:rotate(${item.rotation}deg);` : ''}`;
          addResizeHandles(box, item, overlayEl, handlers);
          box.querySelectorAll('.wb-handle, .wb-handle-rotate').forEach((h) => { h.style.pointerEvents = 'auto'; });
          overlayEl.appendChild(box);
        }
        return;
      }
      const el = document.createElement('div');
      el.dataset.wbId = item.id;
      el.style.cssText = `position:absolute;left:${item.x}%;top:${item.y}%;pointer-events:${isStudy && item.type !== 'mask' ? 'none' : 'auto'};z-index:${item.type === 'mask' ? 37 : 35};`;
      if (isEraser) { el.onmouseenter = () => el.classList.add('wb-eraser-target'); el.onmouseleave = () => el.classList.remove('wb-eraser-target'); }
      if (item.type === 'text') buildTextNode(item, sel, isEraser, isStudy, focusId, handlers, overlayEl, el, tool, pdfCanvasId, pageNum);
      else if (item.type === 'note') {
        window.WorkbookNotesUI?.buildNoteCard(item, sel, isEraser, tool, overlayEl, el, handlers);
        if (sel && !isEraser && tool === 'browse' && !item.collapsed) addResizeHandles(el, item, overlayEl, handlers);
      } else if (item.type === 'mask') {
        maskOrder += 1;
        window.WorkbookMasks?.renderMaskNode(item, el, maskOrder, { isStudy, isEraser, tool, sel, overlayEl, handlers });
        if (sel && !isEraser && tool === 'browse') addResizeHandles(el, item, overlayEl, handlers);
      } else {
        el.style.width = `${item.w}%`; el.style.height = `${item.h}%`;
        el.style.cssText += `background:${item.color || '#facc15'};opacity:${item.opacity ?? 0.35};border-radius:4px;mix-blend-mode:multiply;cursor:${isEraser ? 'none' : 'move'};`;
        if (sel && !isEraser && tool === 'browse') { el.classList.add('wb-selected-ring'); addResizeHandles(el, item, overlayEl, handlers); }
        if (!isStudy) el.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
      }
      overlayEl.appendChild(el);
    });
    if (typeof refreshIcons === 'function') refreshIcons();
  }

  function renderToCanvas(ctx, page, w, h) {
    window.WorkbookStore.getByPage(page).forEach((a) => {
      ctx.save();
      if (a.type === 'highlight' && !Array.isArray(a.points)) { ctx.globalAlpha = a.opacity ?? 0.35; ctx.fillStyle = a.color || '#facc15'; ctx.fillRect((a.x / 100) * w, (a.y / 100) * h, (a.w / 100) * w, (a.h / 100) * h); }
      else if ((a.type === 'pen' || (a.type === 'highlight' && Array.isArray(a.points))) && a.points?.length > 1) {
        ctx.globalAlpha = a.opacity ?? (a.type === 'highlight' ? 0.36 : 1); ctx.strokeStyle = a.color || '#1d4ed8';
        ctx.lineWidth = ((a.strokeWidth || (a.type === 'highlight' ? 14 : 3)) / 100) * w * 0.18; ctx.lineCap = ctx.lineJoin = 'round';
        ctx.beginPath(); a.points.forEach(([px, py], i) => (i === 0 ? ctx.moveTo((px / 100) * w, (py / 100) * h) : ctx.lineTo((px / 100) * w, (py / 100) * h))); ctx.stroke();
      } else if (a.type === 'shape') {
        ctx.globalAlpha = a.opacity ?? 1; ctx.strokeStyle = a.color || '#1d4ed8'; ctx.lineWidth = ((a.strokeWidth || 3) / 100) * w * 0.16;
        const px = (a.x / 100) * w, py = (a.y / 100) * h, pw = (a.w / 100) * w, ph = (a.h / 100) * h;
        if (a.shapeType === 'circle') { ctx.beginPath(); ctx.ellipse(px + pw / 2, py + ph / 2, pw / 2, ph / 2, 0, 0, Math.PI * 2); ctx.stroke(); }
        else if (a.shapeType === 'line' || a.shapeType === 'arrow') { ctx.beginPath(); ctx.moveTo(((a.x1 ?? a.x) / 100) * w, ((a.y1 ?? a.y) / 100) * h); ctx.lineTo(((a.x2 ?? a.x + a.w) / 100) * w, ((a.y2 ?? a.y + a.h) / 100) * h); ctx.stroke(); }
        else ctx.strokeRect(px, py, pw, ph);
      } else if (a.type === 'text') window.WorkbookTypography?.drawTextItem(ctx, a, w, h);
      ctx.restore();
    });
  }

  window.WorkbookRender = { renderPageOverlay, renderToCanvas, hideFloatingFmtBar };
})();
