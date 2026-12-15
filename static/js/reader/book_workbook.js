// Warstwa interaktywnego zeszytu ćwiczeń (Smart Workbook) dla Book Reader 3D
(function () {
  let _bookId = null;
  let _annotations = [];
  let _tool = 'browse';
  let _color = '#0284c7';
  let _fontSize = 15;
  let _saveTimer = null;
  let _dragBox = null;
  let _moveItem = null;
  let _focusId = null;

  const cacheKey = (id) => `br_ann_${id}`;
  const saveLocal = () => {
    if (!_bookId) return;
    try { localStorage.setItem(cacheKey(_bookId), JSON.stringify(_annotations)); } catch (_) {}
  };

  function scheduleSync() {
    saveLocal();
    if (!_bookId) return;
    clearTimeout(_saveTimer);
    _saveTimer = setTimeout(() => {
      fetch(`/api/books/${encodeURIComponent(_bookId)}/annotations`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ annotations: _annotations }),
      }).catch(() => {});
    }, 500);
  }

  async function loadForBook(bookId) {
    _bookId = bookId;
    try { _annotations = JSON.parse(localStorage.getItem(cacheKey(bookId)) || '[]'); } catch (_) { _annotations = []; }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/annotations`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.annotations) && data.annotations.length > _annotations.length) {
          _annotations = data.annotations;
          saveLocal();
        }
      }
    } catch (_) {}
  }

  function startMovingItem(e, overlay, item, el) {
    e.stopPropagation();
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    _moveItem = {
      overlay,
      item,
      el,
      rect,
      offsetX: ((e.clientX - rect.left) / rect.width) * 100 - item.x,
      offsetY: ((e.clientY - rect.top) / rect.height) * 100 - item.y,
    };
  }

  function renderOverlay(overlayEl, pageNum) {
    if (!overlayEl) return;
    overlayEl.innerHTML = '';
    overlayEl.dataset.page = String(pageNum || 0);
    const active = _tool !== 'browse' && pageNum > 0;
    overlayEl.style.pointerEvents = active ? 'auto' : 'none';
    overlayEl.style.cursor = _tool === 'text' ? 'text' : (active ? 'crosshair' : 'default');
    if (!pageNum) return;

    _annotations.filter((a) => a.page === pageNum).forEach((item) => {
      const el = document.createElement('div');
      el.style.cssText = `position:absolute;left:${item.x}%;top:${item.y}%;pointer-events:auto;z-index:35;`;

      if (item.type === 'text') {
        el.className = 'group inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 bg-white/95 shadow-sm border border-sky-400/50 hover:border-amber-400';
        const grip = document.createElement('span');
        grip.textContent = '⋮⋮';
        grip.title = 'Przeciągnij, aby przesunąć';
        grip.className = 'cursor-grab text-[11px] font-bold text-slate-400 hover:text-slate-700 select-none px-0.5';
        grip.onpointerdown = (e) => startMovingItem(e, overlayEl, item, el);

        const input = document.createElement('input');
        input.type = 'text';
        input.value = item.text || '';
        input.placeholder = 'Wpisz odpowiedź...';
        input.className = 'bg-transparent outline-none font-bold min-w-[65px]';
        input.style.color = item.color || '#0284c7';
        input.style.fontSize = `${item.fontSize || 15}px`;
        input.style.width = `${Math.max(7, (item.text || '').length + 2)}ch`;
        input.onpointerdown = (e) => e.stopPropagation();
        input.oninput = () => {
          item.text = input.value;
          input.style.width = `${Math.max(7, input.value.length + 2)}ch`;
        };
        input.onblur = () => {
          item.text = input.value.trim();
          if (!item.text) {
            _annotations = _annotations.filter((x) => x.id !== item.id);
            renderOverlay(overlayEl, pageNum);
          }
          scheduleSync();
        };
        input.onkeydown = (e) => {
          if (e.key === 'Enter' || e.key === 'Escape') input.blur();
        };

        const del = document.createElement('button');
        del.type = 'button';
        del.textContent = '×';
        del.title = 'Usuń wpis';
        del.className = 'text-xs font-bold text-rose-500 opacity-70 hover:opacity-100 px-1 rounded hover:bg-rose-50';
        del.onpointerdown = (e) => e.stopPropagation();
        del.onclick = (e) => {
          e.stopPropagation();
          _annotations = _annotations.filter((x) => x.id !== item.id);
          scheduleSync();
          renderOverlay(overlayEl, pageNum);
        };

        el.append(grip, input, del);
        if (_focusId === item.id) {
          _focusId = null;
          setTimeout(() => input.focus(), 10);
        }
      } else {
        el.style.width = `${item.w}%`;
        el.style.height = `${item.h}%`;
        if (item.type === 'highlight') {
          el.style.backgroundColor = item.color || '#facc15';
          el.style.opacity = '0.35';
          el.style.borderRadius = '4px';
          el.style.cursor = 'grab';
          el.title = 'Przeciągnij, aby przesunąć · Kliknij dwukrotnie, aby usunąć';
          el.onpointerdown = (e) => startMovingItem(e, overlayEl, item, el);
        } else {
          el.className = 'flex items-center justify-center rounded-md border-2 border-amber-400 bg-slate-900/95 text-[11px] font-bold text-amber-200 cursor-pointer select-none shadow-md';
          el.textContent = 'Odsłoń';
          el.title = 'Kliknij, aby odsłonić/zasłonić · Kliknij dwukrotnie, aby usunąć';
          el.onpointerdown = (e) => e.stopPropagation();
          el.onclick = (e) => {
            e.stopPropagation();
            const revealed = el.dataset.revealed === '1';
            el.dataset.revealed = revealed ? '0' : '1';
            el.style.opacity = revealed ? '1' : '0.12';
          };
        }
        el.ondblclick = (e) => {
          e.stopPropagation();
          _annotations = _annotations.filter((x) => x.id !== item.id);
          scheduleSync();
          renderOverlay(overlayEl, pageNum);
        };
      }
      overlayEl.appendChild(el);
    });
  }

  function setTool(toolName) {
    _tool = toolName || 'browse';
    document.querySelectorAll('#br-workbook-toolbar .wb-tool-btn').forEach((b) => {
      const isAct = b.dataset.wbTool === _tool;
      b.classList.toggle('bg-amber-500/20', isAct);
      b.classList.toggle('text-amber-200', isAct);
      b.classList.toggle('border-amber-400/40', isAct);
    });
    const leftP = Number(document.getElementById('br-overlay-left')?.dataset.page || document.getElementById('br-num-left')?.textContent || 0);
    const rightP = Number(document.getElementById('br-overlay-right')?.dataset.page || document.getElementById('br-num-right')?.textContent || 0);
    renderOverlay(document.getElementById('br-overlay-left'), leftP);
    renderOverlay(document.getElementById('br-overlay-right'), rightP);
  }

  function renderSpreadOverlays(leftPage, rightPage) {
    initToolbar();
    renderOverlay(document.getElementById('br-overlay-left'), leftPage);
    renderOverlay(document.getElementById('br-overlay-right'), rightPage);
  }

  function bindOverlayEvents(overlayId, canvasId) {
    const overlay = document.getElementById(overlayId);
    if (!overlay || overlay.dataset.wbBound === '1') return;
    overlay.dataset.wbBound = '1';

    overlay.addEventListener('pointerdown', (e) => {
      if (_tool === 'browse') return;
      const rect = overlay.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.max(0, Math.min(95, ((e.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(95, ((e.clientY - rect.top) / rect.height) * 100));
      const page = Number(overlay.dataset.page || 0);
      if (!page) return;

      if (_tool === 'text') {
        e.preventDefault();
        const id = `a_${Date.now()}`;
        _focusId = id;
        _annotations.push({ id, page, type: 'text', x, y, text: '', color: _color, fontSize: _fontSize });
        renderOverlay(overlay, page);
        return;
      }

      e.preventDefault();
      const previewBox = document.createElement('div');
      previewBox.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:2px dashed ${_color};background:${_color}33;pointer-events:none;z-index:40;`;
      overlay.appendChild(previewBox);
      _dragBox = { overlay, canvasId, page, startX: x, startY: y, rect, previewBox };
    });
  }

  window.addEventListener('pointermove', (e) => {
    if (_moveItem) {
      const { rect, item, el, offsetX, offsetY } = _moveItem;
      item.x = Math.max(0, Math.min(94, ((e.clientX - rect.left) / rect.width) * 100 - offsetX));
      item.y = Math.max(0, Math.min(95, ((e.clientY - rect.top) / rect.height) * 100 - offsetY));
      el.style.left = `${item.x}%`;
      el.style.top = `${item.y}%`;
      return;
    }
    if (!_dragBox) return;
    const { rect, startX, startY, previewBox } = _dragBox;
    const curX = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const curY = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    previewBox.style.left = `${Math.min(startX, curX)}%`;
    previewBox.style.top = `${Math.min(startY, curY)}%`;
    previewBox.style.width = `${Math.abs(curX - startX)}%`;
    previewBox.style.height = `${Math.abs(curY - startY)}%`;
  });

  window.addEventListener('pointerup', (e) => {
    if (_moveItem) {
      _moveItem = null;
      scheduleSync();
      return;
    }
    if (!_dragBox) return;
    const { overlay, rect, startX, startY, page, canvasId, previewBox } = _dragBox;
    previewBox.remove();
    _dragBox = null;
    const endX = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const endY = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    const x = Math.min(startX, endX), y = Math.min(startY, endY);
    const w = Math.max(3, Math.abs(endX - startX)), h = Math.max(2.5, Math.abs(endY - startY));
    if (_tool === 'snip') {
      const src = document.getElementById(canvasId);
      const preview = document.getElementById('br-snip-preview');
      if (src && preview && src.width > 0) {
        const tmp = document.createElement('canvas');
        tmp.width = Math.max(40, (w / 100) * src.width);
        tmp.height = Math.max(40, (h / 100) * src.height);
        tmp.getContext('2d').drawImage(src, (x / 100) * src.width, (y / 100) * src.height, tmp.width, tmp.height, 0, 0, tmp.width, tmp.height);
        preview.src = tmp.toDataURL('image/png');
        preview.classList.remove('hidden');
      }
      document.getElementById('br-snip-modal')?.classList.remove('hidden');
      return;
    }
    _annotations.push({ id: `a_${Date.now()}`, page, type: _tool, x, y, w, h, color: _color });
    scheduleSync();
    renderOverlay(overlay, page);
  });

  function exportCurrentPagePng() {
    const src = document.getElementById('br-canvas-current');
    if (!src || !src.width) return;
    const out = document.createElement('canvas');
    out.width = src.width;
    out.height = src.height;
    const ctx = out.getContext('2d');
    ctx.drawImage(src, 0, 0);
    const page = Number(document.getElementById('br-overlay-right')?.dataset.page || 1);
    _annotations.filter((a) => a.page === page).forEach((a) => {
      const px = (a.x / 100) * out.width, py = (a.y / 100) * out.height;
      if (a.type === 'highlight') {
        ctx.save(); ctx.globalAlpha = 0.35; ctx.fillStyle = a.color || '#facc15';
        ctx.fillRect(px, py, (a.w / 100) * out.width, (a.h / 100) * out.height); ctx.restore();
      } else if (a.type === 'text') {
        ctx.fillStyle = a.color || '#0284c7';
        ctx.font = `bold ${(a.fontSize || 15) * 1.5}px Inter, sans-serif`;
        ctx.fillText(a.text || '', px, py + 20);
      }
    });
    const link = document.createElement('a');
    link.download = `strona-${page}.png`;
    link.href = out.toDataURL('image/png');
    link.click();
  }

  function initToolbar() {
    bindOverlayEvents('br-overlay-left', 'br-canvas-left');
    bindOverlayEvents('br-overlay-right', 'br-canvas-current');
    const toolbar = document.getElementById('br-workbook-toolbar');
    if (!toolbar || toolbar.dataset.wbToolbarBound === '1') return;
    toolbar.dataset.wbToolbarBound = '1';

    toolbar.querySelectorAll('.wb-tool-btn').forEach((btn) => {
      btn.addEventListener('click', () => setTool(btn.dataset.wbTool || 'browse'));
    });
    toolbar.querySelectorAll('.wb-color-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        _color = btn.dataset.wbColor || '#0284c7';
        toolbar.querySelectorAll('.wb-color-btn').forEach((b) => b.classList.toggle('ring-2', b === btn));
      });
    });
    toolbar.querySelectorAll('.wb-size-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        _fontSize = Number(btn.dataset.wbSize || 15);
        toolbar.querySelectorAll('.wb-size-btn').forEach((b) => b.classList.toggle('bg-white/15', b === btn));
      });
    });
    document.getElementById('br-wb-export-btn')?.addEventListener('click', exportCurrentPagePng);
    document.getElementById('br-snip-close-btn')?.addEventListener('click', () => document.getElementById('br-snip-modal')?.classList.add('hidden'));
    document.getElementById('br-snip-save-btn')?.addEventListener('click', async () => {
      const front = document.getElementById('br-snip-front')?.value.trim();
      const back = document.getElementById('br-snip-back')?.value.trim();
      if (!front || !back) return;
      await fetch('/api/fiszki/decks', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: `br_${Date.now()}`, name: 'Book Reader', cards: [{ front, back }] }),
      }).catch(() => {});
      document.getElementById('br-snip-modal')?.classList.add('hidden');
    });
    window.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName || '')) return;
      if (document.getElementById('os-module-book-reader')?.classList.contains('hidden')) return;
      if (e.key === '1' || e.key.toLowerCase() === 'v') setTool('browse');
      if (e.key === '2' || e.key.toLowerCase() === 't') setTool('text');
      if (e.key === '3' || e.key.toLowerCase() === 'h') setTool('highlight');
      if (e.key === '4' || e.key.toLowerCase() === 'm') setTool('mask');
    });
  }

  initToolbar();
  window.BookWorkbook = { loadForBook, renderSpreadOverlays, exportCurrentPagePng };
})();