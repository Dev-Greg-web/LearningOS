// Warstwa interaktywnego zeszytu ćwiczeń (Smart Workbook) dla Book Reader 3D
(function () {
  let _bookId = null, _annotations = [], _tool = 'browse', _color = '#1d4ed8', _fontSize = 15;
  let _saveTimer = null, _dragBox = null, _moveItem = null, _focusId = null, _selectedId = null;

  const cacheKey = (id) => `br_ann_${id}`;
  const saveLocal = () => { if (_bookId) try { localStorage.setItem(cacheKey(_bookId), JSON.stringify(_annotations)); } catch (_) {} };
  const getOpenPages = () => ({
    left: Number(document.getElementById('br-overlay-left')?.dataset.page || 0),
    right: Number(document.getElementById('br-overlay-right')?.dataset.page || 0),
  });

  function scheduleSync() {
    saveLocal(); if (!_bookId) return; clearTimeout(_saveTimer);
    _saveTimer = setTimeout(() => {
      fetch(`/api/books/${encodeURIComponent(_bookId)}/annotations`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ annotations: _annotations }) }).catch(() => {});
    }, 500);
  }
  async function loadForBook(bookId) {
    _bookId = bookId; _selectedId = null;
    try { _annotations = JSON.parse(localStorage.getItem(cacheKey(bookId)) || '[]'); } catch (_) { _annotations = []; }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/annotations`);
      if (res.ok) { const d = await res.json(); if (Array.isArray(d.annotations) && d.annotations.length > _annotations.length) { _annotations = d.annotations; saveLocal(); } }
    } catch (_) {}
  }
  function renderCurrentSpread() {
    const { left, right } = getOpenPages();
    renderOverlay(document.getElementById('br-overlay-left'), left); renderOverlay(document.getElementById('br-overlay-right'), right);
  }
  function removeAnnotation(id) {
    _annotations = _annotations.filter((x) => x.id !== id); if (_selectedId === id) _selectedId = null;
    scheduleSync(); renderCurrentSpread();
  }

  function startMovingItem(e, overlay, item, el) {
    e.stopPropagation();
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    _moveItem = {
      overlay, item, el, rect, moved: false, startClientX: e.clientX, startClientY: e.clientY,
      offsetX: ((e.clientX - rect.left) / rect.width) * 100 - item.x,
      offsetY: ((e.clientY - rect.top) / rect.height) * 100 - item.y,
    };
  }

  function attachEraser(el, item) {
    el.style.cursor = 'not-allowed'; el.title = 'Kliknij, aby usunąć';
    el.onmouseenter = () => { el.style.outline = '2px solid #f43f5e'; };
    el.onmouseleave = () => { el.style.outline = ''; };
    el.onpointerdown = (e) => { e.stopPropagation(); e.preventDefault(); removeAnnotation(item.id); };
  }

  function setPaperState(el, grip, del, active) {
    el.style.background = active ? 'rgba(255, 255, 255, 0.88)' : 'transparent';
    el.style.border = 'none';
    if (active) el.style.borderBottom = '2px solid #0ea5e9';
    grip.style.opacity = del.style.opacity = active ? '1' : '0';
  }

  function buildTextItem(overlayEl, item, el) {
    el.className = 'inline-flex items-center gap-1 rounded px-1 py-0.5 transition-colors';
    const grip = document.createElement('span');
    grip.textContent = '⋮⋮'; grip.title = 'Przeciągnij (lub z Alt)';
    grip.className = 'cursor-grab text-[11px] font-bold text-slate-400 hover:text-slate-700 select-none px-0.5 transition-opacity';
    const input = document.createElement('input');
    input.type = 'text'; input.value = item.text || ''; input.placeholder = 'Wpisz...';
    input.className = 'bg-transparent outline-none font-bold min-w-[55px]';
    input.style.cssText = `color:${item.color || '#1d4ed8'};font-size:${item.fontSize || 15}px;width:${Math.max(6, (item.text || '').length + 2)}ch;`;
    const del = document.createElement('button');
    del.type = 'button'; del.textContent = '×'; del.title = 'Usuń wpis';
    del.className = 'text-xs font-bold text-rose-500 hover:text-rose-700 px-1 rounded hover:bg-rose-50 transition-opacity';

    setPaperState(el, grip, del, false);
    el.append(grip, input, del);
    if (_tool === 'eraser') {
      input.style.pointerEvents = grip.style.pointerEvents = del.style.pointerEvents = 'none';
      return attachEraser(el, item);
    }
    el.onmouseenter = () => setPaperState(el, grip, del, true);
    el.onmouseleave = () => { if (document.activeElement !== input) setPaperState(el, grip, del, false); };
    grip.onpointerdown = (e) => { _selectedId = item.id; startMovingItem(e, overlayEl, item, el); };
    input.onpointerdown = (e) => {
      _selectedId = item.id;
      if (e.altKey) { e.preventDefault(); startMovingItem(e, overlayEl, item, el); } else e.stopPropagation();
    };
    input.onfocus = () => { _selectedId = item.id; setPaperState(el, grip, del, true); };
    input.oninput = () => { item.text = input.value; input.style.width = `${Math.max(6, input.value.length + 2)}ch`; };
    input.onblur = () => {
      item.text = input.value.trim();
      if (!item.text) return removeAnnotation(item.id);
      setPaperState(el, grip, del, false); scheduleSync();
    };
    input.onkeydown = (e) => { if (e.key === 'Enter' || e.key === 'Escape') input.blur(); };
    del.onpointerdown = (e) => e.stopPropagation();
    del.onclick = (e) => { e.stopPropagation(); removeAnnotation(item.id); };
    if (_focusId === item.id) { _focusId = null; setTimeout(() => input.focus(), 10); }
  }

  function renderOverlay(overlayEl, pageNum) {
    if (!overlayEl) return;
    overlayEl.innerHTML = ''; overlayEl.dataset.page = String(pageNum || 0);
    const active = _tool !== 'browse' && pageNum > 0;
    overlayEl.style.pointerEvents = active ? 'auto' : 'none';
    overlayEl.style.cursor = _tool === 'text' ? 'text' : (_tool === 'eraser' ? 'not-allowed' : (active ? 'crosshair' : 'default'));
    if (!pageNum) return;

    _annotations.filter((a) => a.page === pageNum).forEach((item) => {
      const el = document.createElement('div'); el.dataset.wbId = item.id;
      el.style.cssText = `position:absolute;left:${item.x}%;top:${item.y}%;pointer-events:auto;z-index:35;`;
      if (item.type === 'text') buildTextItem(overlayEl, item, el);
      else {
        el.style.width = `${item.w}%`; el.style.height = `${item.h}%`;
        if (item.type === 'highlight') {
          el.style.cssText += `background:${item.color || '#facc15'};opacity:0.35;border-radius:4px;`;
          if (_selectedId === item.id && _tool !== 'eraser') el.style.outline = '1.5px dashed rgba(245,158,11,0.85)';
          if (_tool === 'eraser') attachEraser(el, item);
          else { el.style.cursor = 'grab'; el.title = 'Przeciągnij lub kliknij dwukrotnie, aby usunąć'; el.onpointerdown = (e) => { _selectedId = item.id; startMovingItem(e, overlayEl, item, el); }; el.ondblclick = (e) => { e.stopPropagation(); removeAnnotation(item.id); }; }
        } else {
          el.className = 'flex items-center justify-center rounded-md border-2 border-amber-400 bg-slate-900/95 text-[11px] font-bold text-amber-200 cursor-pointer select-none shadow-md';
          el.textContent = 'Odsłoń';
          if (_tool === 'eraser') attachEraser(el, item);
          else {
            el.title = 'Kliknij, aby odsłonić · Przeciągnij lub kliknij dwukrotnie, aby usunąć';
            el.onpointerdown = (e) => { _selectedId = item.id; startMovingItem(e, overlayEl, item, el); };
            el.onclick = (e) => { e.stopPropagation(); if (el.dataset.justMoved === '1') { el.dataset.justMoved = '0'; return; } const rev = el.dataset.revealed === '1'; el.dataset.revealed = rev ? '0' : '1'; el.style.opacity = rev ? '1' : '0.12'; };
            el.ondblclick = (e) => { e.stopPropagation(); removeAnnotation(item.id); };
          }
        }
      }
      overlayEl.appendChild(el);
    });
  }

  function setColor(color) {
    _color = color || '#1d4ed8';
    document.querySelectorAll('#br-workbook-toolbar .wb-color-btn').forEach((b) => {
      const act = (b.dataset.wbColor || '').toLowerCase() === _color.toLowerCase();
      ['ring-2', 'ring-amber-400', 'scale-110'].forEach((c) => b.classList.toggle(c, act));
    });
    const item = _selectedId && _annotations.find((a) => a.id === _selectedId);
    if (!item || (item.type !== 'text' && item.type !== 'highlight')) return;
    item.color = _color;
    const dom = document.querySelector(`[data-wb-id="${_selectedId}"]`);
    if (dom) {
      if (item.type === 'text') { const inp = dom.querySelector('input'); if (inp) inp.style.color = _color; }
      else dom.style.backgroundColor = _color;
    }
    scheduleSync();
  }
  function setFontSize(size) {
    _fontSize = Number(size) || 15;
    document.querySelectorAll('#br-workbook-toolbar .wb-size-btn').forEach((b) => {
      const act = Number(b.dataset.wbSize) === _fontSize;
      ['bg-amber-500/25', 'text-amber-200', 'border-amber-400/40', 'font-bold'].forEach((c) => b.classList.toggle(c, act));
      ['text-muted', 'border-transparent'].forEach((c) => b.classList.toggle(c, !act));
    });
    const item = _selectedId && _annotations.find((a) => a.id === _selectedId);
    if (!item || item.type !== 'text') return;
    item.fontSize = _fontSize;
    const inp = document.querySelector(`[data-wb-id="${_selectedId}"] input`);
    if (inp) inp.style.fontSize = `${_fontSize}px`;
    scheduleSync();
  }
  function setTool(toolName) {
    _tool = toolName || 'browse';
    if (_tool === 'text' && _color.toLowerCase() === '#facc15') setColor('#1d4ed8');
    document.querySelectorAll('#br-workbook-toolbar .wb-tool-btn').forEach((b) => {
      const act = b.dataset.wbTool === _tool;
      ['bg-amber-500/20', 'text-amber-200', 'border-amber-400/40'].forEach((c) => b.classList.toggle(c, act));
      ['text-muted', 'border-transparent'].forEach((c) => b.classList.toggle(c, !act));
    });
    renderCurrentSpread();
  }
  function clearCurrentPages() {
    const { left, right } = getOpenPages(), pages = new Set([left, right].filter((p) => p > 0));
    if (!pages.size || !_annotations.some((a) => pages.has(a.page))) return;
    if (!confirm('Wyczyścić wszystkie adnotacje z aktualnie otwartych stron?')) return;
    _annotations = _annotations.filter((a) => !pages.has(a.page));
    _selectedId = null; scheduleSync(); renderCurrentSpread();
  }

  function bindOverlayEvents(overlayId, canvasId) {
    const overlay = document.getElementById(overlayId);
    if (!overlay || overlay.dataset.wbBound === '1') return;
    overlay.dataset.wbBound = '1';
    overlay.addEventListener('pointerdown', (e) => {
      if (_tool === 'browse' || _tool === 'eraser') return;
      const rect = overlay.getBoundingClientRect(), page = Number(overlay.dataset.page || 0);
      if (!rect.width || !rect.height || !page) return;
      const x = Math.max(0, Math.min(95, ((e.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(95, ((e.clientY - rect.top) / rect.height) * 100));
      e.preventDefault();
      if (_tool === 'text') {
        const id = `a_${Date.now()}`; _focusId = _selectedId = id;
        _annotations.push({ id, page, type: 'text', x, y, text: '', color: _color, fontSize: _fontSize });
        return renderOverlay(overlay, page);
      }
      const previewBox = document.createElement('div');
      previewBox.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:2px dashed ${_color};background:${_color}33;pointer-events:none;z-index:40;`;
      overlay.appendChild(previewBox);
      _dragBox = { overlay, canvasId, page, startX: x, startY: y, rect, previewBox };
    });
  }

  window.addEventListener('pointermove', (e) => {
    if (_moveItem) {
      const { rect, item, el, offsetX, offsetY, startClientX, startClientY } = _moveItem;
      if (Math.hypot(e.clientX - startClientX, e.clientY - startClientY) > 4) _moveItem.moved = true;
      item.x = Math.max(0, Math.min(94, ((e.clientX - rect.left) / rect.width) * 100 - offsetX));
      item.y = Math.max(0, Math.min(95, ((e.clientY - rect.top) / rect.height) * 100 - offsetY));
      el.style.left = `${item.x}%`; el.style.top = `${item.y}%`;
      return;
    }
    if (!_dragBox) return;
    const { rect, startX, startY, previewBox } = _dragBox;
    const cx = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const cy = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    previewBox.style.left = `${Math.min(startX, cx)}%`; previewBox.style.top = `${Math.min(startY, cy)}%`;
    previewBox.style.width = `${Math.abs(cx - startX)}%`; previewBox.style.height = `${Math.abs(cy - startY)}%`;
  });

  window.addEventListener('pointerup', (e) => {
    if (_moveItem) {
      if (_moveItem.moved && _moveItem.item.type === 'mask') _moveItem.el.dataset.justMoved = '1';
      const didMove = _moveItem.moved; _moveItem = null;
      if (didMove) scheduleSync();
      return;
    }
    if (!_dragBox) return;
    const { overlay, rect, startX, startY, page, canvasId, previewBox } = _dragBox;
    previewBox.remove(); _dragBox = null;
    const ex = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const ey = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    const x = Math.min(startX, ex), y = Math.min(startY, ey), w = Math.max(3, Math.abs(ex - startX)), h = Math.max(2.5, Math.abs(ey - startY));
    if (_tool === 'snip') {
      const src = document.getElementById(canvasId), preview = document.getElementById('br-snip-preview');
      if (src && preview && src.width > 0) {
        const tmp = document.createElement('canvas');
        tmp.width = Math.max(40, (w / 100) * src.width); tmp.height = Math.max(40, (h / 100) * src.height);
        tmp.getContext('2d').drawImage(src, (x / 100) * src.width, (y / 100) * src.height, tmp.width, tmp.height, 0, 0, tmp.width, tmp.height);
        preview.src = tmp.toDataURL('image/png'); preview.classList.remove('hidden');
      }
      return document.getElementById('br-snip-modal')?.classList.remove('hidden');
    }
    const id = `a_${Date.now()}`; _selectedId = id;
    _annotations.push({ id, page, type: _tool, x, y, w, h, color: _color });
    scheduleSync(); renderOverlay(overlay, page);
  });

  function exportCurrentPagePng() {
    const src = document.getElementById('br-canvas-current');
    if (!src || !src.width) return;
    const out = document.createElement('canvas'); out.width = src.width; out.height = src.height;
    const ctx = out.getContext('2d'); ctx.drawImage(src, 0, 0);
    const page = Number(document.getElementById('br-overlay-right')?.dataset.page || 1);
    _annotations.filter((a) => a.page === page).forEach((a) => {
      const px = (a.x / 100) * out.width, py = (a.y / 100) * out.height;
      if (a.type === 'highlight') { ctx.save(); ctx.globalAlpha = 0.35; ctx.fillStyle = a.color || '#facc15'; ctx.fillRect(px, py, (a.w / 100) * out.width, (a.h / 100) * out.height); ctx.restore(); }
      else if (a.type === 'text') { ctx.fillStyle = a.color || '#1d4ed8'; ctx.font = `bold ${(a.fontSize || 15) * 1.5}px Inter, sans-serif`; ctx.fillText(a.text || '', px, py + 20); }
    });
    const link = document.createElement('a'); link.download = `strona-${page}.png`; link.href = out.toDataURL('image/png'); link.click();
  }

  function initToolbar() {
    bindOverlayEvents('br-overlay-left', 'br-canvas-left'); bindOverlayEvents('br-overlay-right', 'br-canvas-current');
    const toolbar = document.getElementById('br-workbook-toolbar');
    if (!toolbar || toolbar.dataset.wbToolbarBound === '1') return;
    toolbar.dataset.wbToolbarBound = '1';
    toolbar.querySelectorAll('.wb-tool-btn').forEach((b) => b.addEventListener('click', () => setTool(b.dataset.wbTool || 'browse')));
    toolbar.querySelectorAll('.wb-color-btn').forEach((b) => b.addEventListener('click', () => setColor(b.dataset.wbColor || '#1d4ed8')));
    toolbar.querySelectorAll('.wb-size-btn').forEach((b) => b.addEventListener('click', () => setFontSize(b.dataset.wbSize || 15)));
    document.getElementById('br-wb-export-btn')?.addEventListener('click', exportCurrentPagePng);
    document.getElementById('br-wb-clear-page-btn')?.addEventListener('click', clearCurrentPages);
    document.getElementById('br-snip-close-btn')?.addEventListener('click', () => document.getElementById('br-snip-modal')?.classList.add('hidden'));
    document.getElementById('br-snip-save-btn')?.addEventListener('click', async () => {
      const front = document.getElementById('br-snip-front')?.value.trim(), back = document.getElementById('br-snip-back')?.value.trim();
      if (!front || !back) return;
      await fetch('/api/fiszki/decks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: `br_${Date.now()}`, name: 'Book Reader', cards: [{ front, back }] }) }).catch(() => {});
      document.getElementById('br-snip-modal')?.classList.add('hidden');
    });
    window.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName || '')) return;
      if (document.getElementById('os-module-book-reader')?.classList.contains('hidden')) return;
      const k = e.key.toLowerCase(), map = { '1': 'browse', v: 'browse', '2': 'text', t: 'text', '3': 'highlight', h: 'highlight', '4': 'mask', m: 'mask', '5': 'eraser', e: 'eraser' };
      if (map[k]) setTool(map[k]);
      else if ((e.key === 'Delete' || e.key === 'Backspace') && _selectedId) { e.preventDefault(); removeAnnotation(_selectedId); }
    });
    if (typeof refreshIcons === 'function') refreshIcons();
  }

  initToolbar();
  window.BookWorkbook = { loadForBook, renderSpreadOverlays: (l, r) => { initToolbar(); renderOverlay(document.getElementById('br-overlay-left'), l); renderOverlay(document.getElementById('br-overlay-right'), r); }, exportCurrentPagePng };
})();
