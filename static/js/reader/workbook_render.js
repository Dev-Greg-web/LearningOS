// Renderer SVG + HTML dla adnotacji Smart Workbook (skalowanie procentowe 0-100%)
(function () {
  const SVG_NS = 'http://www.w3.org/2000/svg';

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
    if (item.type === 'text') {
      const rot = document.createElement('div');
      rot.className = 'wb-handle-rotate';
      rot.title = 'Obróć tekst';
      rot.onpointerdown = (e) => { e.stopPropagation(); handlers.onRotateStart(e, overlayEl, item, el); };
      el.appendChild(rot);
    }
  }

  function buildSvgNode(item, selected, isEraser, handlers, overlayEl) {
    const svgEl = document.createElementNS(SVG_NS, 'g');
    svgEl.dataset.wbId = item.id;
    const sw = ((item.strokeWidth || 3) * 0.16).toFixed(2);
    const color = item.color || '#1d4ed8';
    const op = item.opacity ?? (item.type === 'highlight' ? 0.36 : 1);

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
      if (item.shapeType === 'circle') {
        shape = document.createElementNS(SVG_NS, 'ellipse');
        shape.setAttribute('cx', x + w / 2); shape.setAttribute('cy', y + h / 2);
        shape.setAttribute('rx', Math.max(0.5, w / 2)); shape.setAttribute('ry', Math.max(0.5, h / 2));
      } else if (item.shapeType === 'line' || item.shapeType === 'arrow') {
        const x1 = item.x1 ?? x, y1 = item.y1 ?? y, x2 = item.x2 ?? (x + w), y2 = item.y2 ?? (y + h);
        shape = document.createElementNS(SVG_NS, 'g');
        const line = document.createElementNS(SVG_NS, 'line');
        line.setAttribute('x1', x1); line.setAttribute('y1', y1); line.setAttribute('x2', x2); line.setAttribute('y2', y2);
        line.setAttribute('stroke', color); line.setAttribute('stroke-width', sw); line.setAttribute('stroke-linecap', 'round');
        shape.appendChild(line);
        if (item.shapeType === 'arrow') {
          const ang = Math.atan2(y2 - y1, x2 - x1), len = 2.4;
          const p1 = `${x2 - len * Math.cos(ang - 0.45)},${y2 - len * Math.sin(ang - 0.45)}`;
          const p2 = `${x2 - len * Math.cos(ang + 0.45)},${y2 - len * Math.sin(ang + 0.45)}`;
          const head = document.createElementNS(SVG_NS, 'polygon');
          head.setAttribute('points', `${x2},${y2} ${p1} ${p2}`);
          head.setAttribute('fill', color);
          shape.appendChild(head);
        }
      } else {
        shape = document.createElementNS(SVG_NS, 'rect');
        shape.setAttribute('x', x); shape.setAttribute('y', y); shape.setAttribute('width', w); shape.setAttribute('height', h);
        shape.setAttribute('rx', '0.6');
      }
      if (item.shapeType !== 'line' && item.shapeType !== 'arrow') {
        shape.setAttribute('fill', item.fill ? color : 'none');
        shape.setAttribute('fill-opacity', item.fill ? '0.14' : '0');
        shape.setAttribute('stroke', color);
        shape.setAttribute('stroke-width', sw);
      }
    }
    if (!shape) return null;

    svgEl.style.pointerEvents = 'auto';
    svgEl.style.cursor = isEraser ? 'not-allowed' : 'move';
    svgEl.appendChild(shape);

    if (selected && !isEraser) {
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

  function buildTextNode(item, selected, isEraser, focusId, handlers, overlayEl, el, tool) {
    el.className = 'wb-text-wrap';
    if (item.w) el.style.width = `${item.w}%`;
    if (item.maxWidth && item.lineMode !== 'normal') el.style.maxWidth = `${item.maxWidth}%`;
    const baseTrans = item.baselineY ? 'translateY(-86%)' : '';
    el.style.transform = `${baseTrans}${item.rotation ? ` rotate(${item.rotation}deg)` : ''}`.trim();

    const ed = document.createElement('div');
    ed.className = 'wb-text-input';
    ed.textContent = item.text || '';
    const ovH = overlayEl.clientHeight || 700;
    const fontFam = item.fontFamily || "Georgia, 'Times New Roman', serif";
    const scaledPx = Math.max(9, (item.fontSize || 15) * (ovH / 700));
    ed.style.cssText = `color:${item.color || '#0f172a'};font-size:${scaledPx.toFixed(1)}px;font-family:${fontFam};font-weight:${item.bold === false ? '400' : '600'};font-style:${item.italic ? 'italic' : 'normal'};text-align:${item.align || 'left'};white-space:pre-wrap;word-break:break-word;overflow:hidden;`;
    el.appendChild(ed);
    if (item.lineMode !== 'normal' && window.WorkbookLineFit) window.WorkbookLineFit.fitElementToLine(ed, ovH, item);

    const startEdit = () => {
      if (isEraser) return;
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
      if (item.lineMode !== 'normal' && window.WorkbookLineFit) window.WorkbookLineFit.fitElementToLine(ed, overlayEl.clientHeight || 700, item);
    };
    ed.onblur = () => {
      ed.contentEditable = 'false';
      el.classList.remove('wb-editing');
      const txt = ed.innerText.trim();
      if (!txt) return handlers.onRemoveEmpty(item.id);
      item.text = ed.innerText;
      handlers.onSave();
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

    const selectedIds = window.WorkbookStore.getSelectedIds();
    window.WorkbookStore.getByPage(pageNum).forEach((item) => {
      const sel = selectedIds.has(item.id);
      if (item.type === 'pen' || item.type === 'shape' || (item.type === 'highlight' && Array.isArray(item.points))) {
        const node = buildSvgNode(item, sel, isEraser, handlers, overlayEl);
        if (node) svg.appendChild(node);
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
        buildTextNode(item, sel, isEraser, focusId, handlers, overlayEl, el, tool);
      } else if (item.type === 'note') {
        el.className = 'wb-sticky-pin inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-bold cursor-pointer select-none';
        el.innerHTML = `<i data-lucide="sticky-note" class="h-3.5 w-3.5"></i><span>${(item.text || 'Notatka').slice(0, 18)}</span>`;
        if (sel && !isEraser) el.classList.add('wb-selected-ring');
        el.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
        el.onclick = (e) => { e.stopPropagation(); if (!isEraser) handlers.onOpenNote(item); };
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
        ctx.strokeStyle = a.color || '#1d4ed8';
        ctx.lineWidth = ((a.strokeWidth || 3) / 100) * w * 0.16;
        const px = (a.x / 100) * w, py = (a.y / 100) * h, pw = (a.w / 100) * w, ph = (a.h / 100) * h;
        if (a.shapeType === 'circle') { ctx.beginPath(); ctx.ellipse(px + pw / 2, py + ph / 2, pw / 2, ph / 2, 0, 0, Math.PI * 2); ctx.stroke(); }
        else if (a.shapeType === 'line' || a.shapeType === 'arrow') {
          ctx.beginPath(); ctx.moveTo(((a.x1 ?? a.x) / 100) * w, ((a.y1 ?? a.y) / 100) * h);
          ctx.lineTo(((a.x2 ?? a.x + a.w) / 100) * w, ((a.y2 ?? a.y + a.h) / 100) * h); ctx.stroke();
        } else ctx.strokeRect(px, py, pw, ph);
      } else if (a.type === 'text') {
        ctx.fillStyle = a.color || '#1d4ed8';
        const pxSize = a.manualFontSize ? (a.fontSize || 15) * (h / 700) : Math.max(9, ((a.lineHeightPct || 2.3) / 100) * h * 0.78);
        ctx.font = `${a.italic ? 'italic ' : ''}${a.bold === false ? '400' : '700'} ${pxSize}px ${a.fontFamily || 'Inter, sans-serif'}`;
        ctx.fillText(a.text || '', (a.x / 100) * w, ((a.baselineY ?? a.y) / 100) * h);
      }
      ctx.restore();
    });
  }

  window.WorkbookRender = { renderPageOverlay, renderToCanvas };
})();
