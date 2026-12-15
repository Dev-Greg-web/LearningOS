// Renderer SVG + HTML + High-DPI Text Layer dla adnotacji Smart Workbook
(function () {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  let _editingId = null;

  function smoothPath(pts) {
    if (!pts || pts.length < 2) return '';
    let d = `M ${pts[0][0].toFixed(2)} ${pts[0][1].toFixed(2)}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const mx = (pts[i][0] + pts[i + 1][0]) / 2;
      const my = (pts[i][1] + pts[i + 1][1]) / 2;
      d += ` Q ${pts[i][0].toFixed(2)} ${pts[i][1].toFixed(2)} ${mx.toFixed(2)} ${my.toFixed(2)}`;
    }
    const last = pts[pts.length - 1];
    return `${d} L ${last[0].toFixed(2)} ${last[1].toFixed(2)}`;
  }

  function getBounds(item) {
    if (Array.isArray(item.points) && item.points.length) {
      let minX = 100, minY = 100, maxX = 0, maxY = 0;
      item.points.forEach(([x, y]) => {
        if (x < minX) minX = x; if (y < minY) minY = y;
        if (x > maxX) maxX = x; if (y > maxY) maxY = y;
      });
      return { x: minX, y: minY, w: Math.max(2, maxX - minX), h: Math.max(2, maxY - minY) };
    }
    return { x: item.x || 0, y: item.y || 0, w: item.w || 10, h: item.h || 5 };
  }

  function addResizeHandles(el, item, overlayEl, handlers) {
    ['nw', 'ne', 'sw', 'se'].forEach((dir) => {
      const h = document.createElement('div');
      h.className = 'wb-handle';
      h.style.cursor = `${dir}-resize`;
      h.style.top = dir.includes('n') ? '-5px' : 'auto';
      h.style.bottom = dir.includes('s') ? '-5px' : 'auto';
      h.style.left = dir.includes('w') ? '-5px' : 'auto';
      h.style.right = dir.includes('e') ? '-5px' : 'auto';
      h.onpointerdown = (e) => { e.stopPropagation(); handlers.onResizeStart(e, overlayEl, item, dir); };
      el.appendChild(h);
    });
    if (item.type === 'text' || item.type === 'shape') {
      const rot = document.createElement('div');
      rot.className = 'wb-handle-rotate';
      rot.title = 'Obróć element';
      rot.onpointerdown = (e) => { e.stopPropagation(); handlers.onRotateStart(e, overlayEl, item, el); };
      el.appendChild(rot);
    }
  }

  function dashAttr(style) {
    if (style === 'dashed') return '1.8 1.2';
    if (style === 'dotted') return '0.5 0.9';
    return '';
  }

  function drawArrowHead(g, x1, y1, x2, y2, color, sw, style) {
    const ang = Math.atan2(y2 - y1, x2 - x1), len = Math.max(1.8, Number(sw) * 3.5);
    const p1 = [x2 - len * Math.cos(ang - 0.45), y2 - len * Math.sin(ang - 0.45)];
    const p2 = [x2 - len * Math.cos(ang + 0.45), y2 - len * Math.sin(ang + 0.45)];
    if (style === 'open') {
      const p = document.createElementNS(SVG_NS, 'polyline');
      p.setAttribute('points', `${p1[0]},${p1[1]} ${x2},${y2} ${p2[0]},${p2[1]}`);
      p.setAttribute('fill', 'none'); p.setAttribute('stroke', color);
      p.setAttribute('stroke-width', sw); p.setAttribute('stroke-linecap', 'round');
      g.appendChild(p);
    } else {
      const head = document.createElementNS(SVG_NS, 'polygon');
      head.setAttribute('points', `${x2},${y2} ${p1[0]},${p1[1]} ${p2[0]},${p2[1]}`);
      head.setAttribute('fill', color);
      g.appendChild(head);
    }
  }

  function buildSvgNode(item, selected, isEraser, handlers, overlayEl) {
    const svgEl = document.createElementNS(SVG_NS, 'g');
    svgEl.dataset.wbId = item.id;
    const sw = ((item.strokeWidth || 3) * 0.16).toFixed(2);
    const color = item.color || '#1d4ed8';
    const op = item.opacity ?? (item.type === 'highlight' ? 0.36 : 1);
    const dash = dashAttr(item.lineStyle);

    let shape;
    if (item.type === 'pen' || (item.type === 'highlight' && Array.isArray(item.points))) {
      shape = document.createElementNS(SVG_NS, 'path');
      shape.setAttribute('d', smoothPath(item.points));
      shape.setAttribute('fill', 'none');
      shape.setAttribute('stroke', color);
      shape.setAttribute('stroke-width', item.type === 'highlight' ? ((item.strokeWidth || 14) * 0.18).toFixed(2) : sw);
      shape.setAttribute('stroke-linecap', 'round');
      shape.setAttribute('stroke-linejoin', 'round');
      shape.setAttribute('stroke-opacity', String(op));
      if (item.type === 'highlight') shape.style.mixBlendMode = 'multiply';
    } else if (item.type === 'shape') {
      const { x, y, w, h } = item;
      const cx = x + w / 2, cy = y + h / 2;
      if (item.rotation) svgEl.setAttribute('transform', `rotate(${item.rotation} ${cx} ${cy})`);
      if (item.shapeType === 'circle') {
        shape = document.createElementNS(SVG_NS, 'ellipse');
        shape.setAttribute('cx', cx); shape.setAttribute('cy', cy);
        shape.setAttribute('rx', Math.max(0.5, w / 2)); shape.setAttribute('ry', Math.max(0.5, h / 2));
      } else if (item.shapeType === 'line' || item.shapeType === 'arrow') {
        const x1 = item.x1 ?? x, y1 = item.y1 ?? y, x2 = item.x2 ?? (x + w), y2 = item.y2 ?? (y + h);
        shape = document.createElementNS(SVG_NS, 'g');
        const line = document.createElementNS(SVG_NS, 'line');
        line.setAttribute('x1', x1); line.setAttribute('y1', y1); line.setAttribute('x2', x2); line.setAttribute('y2', y2);
        line.setAttribute('stroke', color); line.setAttribute('stroke-width', sw); line.setAttribute('stroke-linecap', 'round');
        if (dash) line.setAttribute('stroke-dasharray', dash);
        shape.appendChild(line);
        if (item.shapeType === 'arrow') {
          drawArrowHead(shape, x1, y1, x2, y2, color, sw, item.arrowStyle);
          if (item.arrowStyle === 'double') drawArrowHead(shape, x2, y2, x1, y1, color, sw, 'triangle');
        }
      } else {
        shape = document.createElementNS(SVG_NS, 'rect');
        shape.setAttribute('x', x); shape.setAttribute('y', y); shape.setAttribute('width', w); shape.setAttribute('height', h);
        shape.setAttribute('rx', String(item.cornerRadius ?? 0.6));
      }
      if (item.shapeType !== 'line' && item.shapeType !== 'arrow') {
        const fillCol = item.fillColor && item.fillColor !== 'none' ? item.fillColor : 'none';
        shape.setAttribute('fill', fillCol);
        shape.setAttribute('fill-opacity', fillCol === 'none' ? '0' : String(Math.min(0.85, op * 0.45)));
        shape.setAttribute('stroke', color);
        shape.setAttribute('stroke-width', sw);
        if (dash) shape.setAttribute('stroke-dasharray', dash);
      }
      svgEl.setAttribute('opacity', String(op));
    }
    if (!shape) return null;

    svgEl.style.pointerEvents = 'auto';
    svgEl.style.cursor = isEraser ? 'not-allowed' : 'move';
    svgEl.appendChild(shape);

    if (selected && !isEraser && item.type !== 'shape') {
      const b = getBounds(item);
      const box = document.createElementNS(SVG_NS, 'rect');
      box.setAttribute('x', b.x - 0.6); box.setAttribute('y', b.y - 0.6);
      box.setAttribute('width', b.w + 1.2); box.setAttribute('height', b.h + 1.2);
      box.setAttribute('fill', 'none'); box.setAttribute('stroke', '#0ea5e9');
      box.setAttribute('stroke-width', '0.35'); box.setAttribute('stroke-dasharray', '1 0.8');
      svgEl.appendChild(box);
    }

    svgEl.onmouseenter = () => { if (isEraser) svgEl.style.opacity = '0.45'; };
    svgEl.onmouseleave = () => { if (isEraser) svgEl.style.opacity = '1'; };
    svgEl.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, svgEl);
    return svgEl;
  }

  function buildTextNode(item, selected, isEraser, focusId, handlers, overlayEl, el, tool, pdfCanvasId, pageNum) {
    const ovW = overlayEl.clientWidth || 500, ovH = overlayEl.clientHeight || 700;
    const T = window.WorkbookTypography;
    const layout = T ? T.fitTextLayout(item, ovW, ovH) : { fontPx: 14, fontStr: '400 14px Georgia, serif', lines: [''], lineHeightPx: 18, ascent: 11, descent: 3, width: 60, maxW: 200 };
    el.className = 'wb-text-wrap';
    el.style.top = `calc(${item.baselineY ?? item.y}% - ${layout.ascent.toFixed(1)}px)`;
    el.style.minWidth = `${Math.max(24, layout.width).toFixed(1)}px`;
    el.style.minHeight = `${Math.max(16, layout.lines.length * layout.lineHeightPx + layout.descent).toFixed(1)}px`;
    if (item.lineMode !== 'normal' && item.maxWidth) el.style.maxWidth = `${item.maxWidth}%`;
    if (item.rotation) el.style.transform = `rotate(${item.rotation}deg)`;

    const ed = document.createElement('div');
    ed.className = 'wb-text-input hidden';
    ed.textContent = item.text || '';
    ed.style.cssText = `color:${item.color || '#1e293b'};font:${layout.fontStr};line-height:${layout.lineHeightPx.toFixed(1)}px;text-align:${item.align || 'left'};white-space:pre-wrap;word-break:break-word;`;
    if (item.letterSpacing) ed.style.letterSpacing = `${item.letterSpacing}px`;
    el.appendChild(ed);

    const startEdit = () => {
      if (isEraser) return;
      _editingId = item.id;
      T?.renderTextLayer(overlayEl, pdfCanvasId, pageNum, window.WorkbookStore.getByPage(pageNum), _editingId);
      ed.classList.remove('hidden');
      ed.contentEditable = 'true';
      el.classList.add('wb-editing');
      el.classList.remove('wb-selected-ring');
      ed.focus();
      const sel = window.getSelection();
      if (sel && document.createRange) {
        const r = document.createRange(); r.selectNodeContents(ed); r.collapse(false);
        sel.removeAllRanges(); sel.addRange(r);
      }
    };

    ed.oninput = () => {
      item.text = ed.innerText;
      if (T) {
        const nextL = T.fitTextLayout(item, overlayEl.clientWidth || 500, overlayEl.clientHeight || 700);
        ed.style.fontSize = `${nextL.fontPx.toFixed(1)}px`;
        ed.style.lineHeight = `${nextL.lineHeightPx.toFixed(1)}px`;
      }
    };
    ed.onblur = () => {
      _editingId = null;
      ed.contentEditable = 'false';
      ed.classList.add('hidden');
      el.classList.remove('wb-editing');
      const txt = ed.innerText.trim();
      if (!txt) return handlers.onRemoveEmpty(item.id);
      item.text = ed.innerText;
      handlers.onSave();
      handlers.onRefresh();
    };
    ed.onkeydown = (e) => {
      if (e.key === 'Escape' || (e.key === 'Enter' && !e.shiftKey)) { e.preventDefault(); ed.blur(); }
    };

    if (selected && !isEraser && tool === 'browse') {
      el.classList.add('wb-selected-ring');
      addResizeHandles(el, item, overlayEl, handlers);
    }
    el.ondblclick = (e) => { e.stopPropagation(); startEdit(); };
    el.onpointerdown = (e) => {
      if (ed.isContentEditable) { e.stopPropagation(); return; }
      handlers.onItemPointerDown(e, overlayEl, item, el);
    };
    if (focusId === item.id) setTimeout(startEdit, 10);
  }

  function renderPageOverlay(overlayEl, pageNum, opts) {
    if (!overlayEl) return;
    const { tool, focusId, handlers } = opts;
    const isEraser = tool === 'eraser';
    overlayEl.innerHTML = '';
    overlayEl.dataset.page = String(pageNum || 0);
    const active = tool !== 'browse' && pageNum > 0;
    overlayEl.style.pointerEvents = active ? 'auto' : 'none';
    const cursors = { text: 'text', eraser: 'none', browse: 'default' };
    overlayEl.style.cursor = cursors[tool] || 'crosshair';
    if (!pageNum) return;

    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 100 100');
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:32;overflow:visible;';
    overlayEl.appendChild(svg);

    const pdfCanvasId = overlayEl.id === 'br-overlay-left' ? 'br-canvas-left' : 'br-canvas-current';
    const pageItems = window.WorkbookStore.getByPage(pageNum);
    window.WorkbookTypography?.renderTextLayer(overlayEl, pdfCanvasId, pageNum, pageItems, _editingId);

    const selectedIds = window.WorkbookStore.getSelectedIds();
    pageItems.forEach((item) => {
      const sel = selectedIds.has(item.id);
      if (item.type === 'pen' || item.type === 'shape' || (item.type === 'highlight' && Array.isArray(item.points))) {
        const node = buildSvgNode(item, sel, isEraser, handlers, overlayEl);
        if (node) svg.appendChild(node);
        if (item.type === 'shape' && sel && !isEraser && tool === 'browse') {
          const b = getBounds(item);
          const box = document.createElement('div');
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
      el.style.cssText = `position:absolute;left:${item.x}%;top:${item.y}%;pointer-events:auto;z-index:35;`;
      if (isEraser) {
        el.onmouseenter = () => el.classList.add('wb-eraser-target');
        el.onmouseleave = () => el.classList.remove('wb-eraser-target');
      }

      if (item.type === 'text') {
        buildTextNode(item, sel, isEraser, focusId, handlers, overlayEl, el, tool, pdfCanvasId, pageNum);
      } else if (item.type === 'note') {
        if (window.WorkbookNotesUI) window.WorkbookNotesUI.buildNoteCard(item, sel, isEraser, tool, overlayEl, el, handlers);
        if (sel && !isEraser && tool === 'browse' && !item.collapsed) addResizeHandles(el, item, overlayEl, handlers);
      } else {
        el.style.width = `${item.w}%`; el.style.height = `${item.h}%`;
        if (item.type === 'highlight') {
          el.style.cssText += `background:${item.color || '#facc15'};opacity:${item.opacity ?? 0.35};border-radius:4px;mix-blend-mode:multiply;cursor:${isEraser ? 'none' : 'move'};`;
        } else {
          const rev = !!item.revealed;
          el.className = `${rev ? 'wb-curtain-revealed' : 'wb-curtain-covered'} flex items-center justify-center gap-1 rounded-md text-[11px] font-semibold cursor-pointer select-none transition-all duration-150`;
          el.innerHTML = rev ? '<i data-lucide="eye" class="h-3.5 w-3.5"></i>' : '<i data-lucide="eye-off" class="h-3.5 w-3.5"></i><span>Odsłoń</span>';
          el.title = rev ? 'Kliknij, aby ponownie zasłonić' : 'Kliknij, aby odsłonić';
        }
        if (sel && !isEraser && tool === 'browse') { el.classList.add('wb-selected-ring'); addResizeHandles(el, item, overlayEl, handlers); }
        el.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
      }
      overlayEl.appendChild(el);
    });
    if (typeof refreshIcons === 'function') refreshIcons();
  }

  function renderToCanvas(ctx, page, w, h) {
    window.WorkbookStore.getByPage(page).forEach((a) => {
      ctx.save();
      if (a.type === 'highlight' && !Array.isArray(a.points)) {
        ctx.globalAlpha = a.opacity ?? 0.35; ctx.fillStyle = a.color || '#facc15';
        ctx.fillRect((a.x / 100) * w, (a.y / 100) * h, (a.w / 100) * w, (a.h / 100) * h);
      } else if (a.type === 'pen' || (a.type === 'highlight' && Array.isArray(a.points))) {
        if (a.points?.length > 1) {
          ctx.globalAlpha = a.opacity ?? (a.type === 'highlight' ? 0.36 : 1);
          ctx.strokeStyle = a.color || '#1d4ed8';
          ctx.lineWidth = ((a.strokeWidth || (a.type === 'highlight' ? 14 : 3)) / 100) * w * 0.18;
          ctx.lineCap = ctx.lineJoin = 'round';
          ctx.beginPath();
          a.points.forEach(([px, py], i) => (i === 0 ? ctx.moveTo((px / 100) * w, (py / 100) * h) : ctx.lineTo((px / 100) * w, (py / 100) * h)));
          ctx.stroke();
        }
      } else if (a.type === 'shape') {
        ctx.globalAlpha = a.opacity ?? 1;
        ctx.strokeStyle = a.color || '#1d4ed8';
        ctx.lineWidth = ((a.strokeWidth || 3) / 100) * w * 0.16;
        if (a.lineStyle === 'dashed') ctx.setLineDash([8, 6]);
        else if (a.lineStyle === 'dotted') ctx.setLineDash([2, 4]);
        const px = (a.x / 100) * w, py = (a.y / 100) * h, pw = (a.w / 100) * w, ph = (a.h / 100) * h;
        if (a.rotation) { ctx.translate(px + pw / 2, py + ph / 2); ctx.rotate((a.rotation * Math.PI) / 180); ctx.translate(-(px + pw / 2), -(py + ph / 2)); }
        if (a.shapeType === 'circle') { ctx.beginPath(); ctx.ellipse(px + pw / 2, py + ph / 2, pw / 2, ph / 2, 0, 0, Math.PI * 2); if (a.fillColor && a.fillColor !== 'none') { ctx.save(); ctx.globalAlpha *= 0.4; ctx.fillStyle = a.fillColor; ctx.fill(); ctx.restore(); } ctx.stroke(); }
        else if (a.shapeType === 'line' || a.shapeType === 'arrow') {
          ctx.beginPath(); ctx.moveTo(((a.x1 ?? a.x) / 100) * w, ((a.y1 ?? a.y) / 100) * h);
          ctx.lineTo(((a.x2 ?? a.x + a.w) / 100) * w, ((a.y2 ?? a.y + a.h) / 100) * h); ctx.stroke();
        } else {
          if (a.fillColor && a.fillColor !== 'none') { ctx.save(); ctx.globalAlpha *= 0.4; ctx.fillStyle = a.fillColor; ctx.fillRect(px, py, pw, ph); ctx.restore(); }
          ctx.strokeRect(px, py, pw, ph);
        }
      } else if (a.type === 'text') {
        if (window.WorkbookTypography) window.WorkbookTypography.drawTextItem(ctx, a, w, h);
      }
      ctx.restore();
    });
  }

  window.WorkbookRender = { renderPageOverlay, renderToCanvas };
})();
