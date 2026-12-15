// Warstwa interaktywnego zeszytu ćwiczeń (Smart Workbook) dla Book Reader 3D
(function () {
  let _bookId = null;
  let _annotations = [];
  let _tool = 'browse';
  let _color = '#38bdf8';
  let _fontSize = 16;
  let _saveTimer = null;
  let _dragState = null;
  let _focusId = null;

  function cacheKey(id) {
    return `br_ann_${id}`;
  }

  function saveLocal() {
    if (!_bookId) return;
    try { localStorage.setItem(cacheKey(_bookId), JSON.stringify(_annotations)); } catch (_) {}
  }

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
    try {
      _annotations = JSON.parse(localStorage.getItem(cacheKey(bookId)) || '[]');
    } catch (_) {
      _annotations = [];
    }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/annotations`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.annotations) && data.annotations.length >= _annotations.length) {
          _annotations = data.annotations;
          saveLocal();
        }
      }
    } catch (_) {}
  }

  function renderOverlay(overlayEl, pageNum) {
    if (!overlayEl) return;
    overlayEl.innerHTML = '';
    overlayEl.dataset.page = String(pageNum || 0);
    overlayEl.style.pointerEvents = _tool === 'browse' ? 'none' : 'auto';
    overlayEl.style.cursor = _tool === 'text' ? 'text' : (_tool === 'browse' ? 'default' : 'crosshair');
    if (!pageNum) return;

    _annotations.filter((a) => a.page === pageNum).forEach((item) => {
      const el = document.createElement('div');
      el.style.position = 'absolute';
      el.style.left = `${item.x}%`;
      el.style.top = `${item.y}%`;
      el.style.pointerEvents = 'auto';

      if (item.type === 'text') {
        el.className = 'group flex items-center gap-0.5 rounded px-1 py-0.5 bg-white/85 shadow-sm';
        const input = document.createElement('input');
        input.type = 'text';
        input.value = item.text || '';
        input.placeholder = 'Wpisz...';
        input.className = 'bg-transparent outline-none font-semibold min-w-[60px]';
        input.style.color = item.color || '#38bdf8';
        input.style.fontSize = `${item.fontSize || 16}px`;
        input.style.width = `${Math.max(6, (item.text || '').length + 2)}ch`;
        input.oninput = () => {
          item.text = input.value;
          input.style.width = `${Math.max(6, input.value.length + 2)}ch`;
        };
        input.onblur = () => { item.text = input.value; scheduleSync(); };
        input.onkeydown = (e) => { if (e.key === 'Enter') { input.blur(); } };
        const del = document.createElement('button');
        del.type = 'button';
        del.textContent = '×';
        del.className = 'text-xs text-rose-500 opacity-0 group-hover:opacity-100 px-0.5';
        del.onclick = (e) => { e.stopPropagation(); _annotations = _annotations.filter((x) => x.id !== item.id); scheduleSync(); renderOverlay(overlayEl, pageNum); };
        el.append(input, del);
        if (_focusId === item.id) {
          _focusId = null;
          setTimeout(() => input.focus(), 10);
        }
      } else if (item.type === 'highlight' || item.type === 'mask') {
        el.style.width = `${item.w}%`;
        el.style.height = `${item.h}%`;
        if (item.type === 'highlight') {
          el.style.backgroundColor = item.color || '#facc15';
          el.style.opacity = '0.35';
          el.style.borderRadius = '4px';
        } else {
          el.className = 'flex items-center justify-center rounded border border-amber-400/60 bg-slate-900/95 text-[10px] text-amber-200 cursor-pointer select-none transition-opacity';
          el.textContent = '👁️ Kliknij';
          el.onclick = (e) => { e.stopPropagation(); el.style.opacity = el.style.opacity === '0.12' ? '1' : '0.12'; };
        }
        el.ondblclick = () => { _annotations = _annotations.filter((x) => x.id !== item.id); scheduleSync(); renderOverlay(overlayEl, pageNum); };
      }
      overlayEl.appendChild(el);
    });
  }

  function renderSpreadOverlays(leftPage, rightPage) {
    renderOverlay(document.getElementById('br-overlay-left'), leftPage);
    renderOverlay(document.getElementById('br-overlay-right'), rightPage);
  }

  function bindOverlayEvents(overlayId, canvasId) {
    const overlay = document.getElementById(overlayId);
    if (!overlay || overlay.dataset.wbBound) return;
    overlay.dataset.wbBound = '1';

    overlay.addEventListener('pointerdown', (e) => {
      if (_tool === 'browse' || e.target !== overlay) return;
      const rect = overlay.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 100;
      const y = ((e.clientY - rect.top) / rect.height) * 100;
      const page = Number(overlay.dataset.page || 0);
      if (!page) return;

      if (_tool === 'text') {
        const id = `a_${Date.now()}`;
        _focusId = id;
        _annotations.push({ id, page, type: 'text', x, y, text: '', color: _color, fontSize: _fontSize });
        scheduleSync();
        renderOverlay(overlay, page);
        return;
      }
      const previewBox = document.createElement('div');
      previewBox.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:2px dashed ${_color};background:${_color}33;pointer-events:none;`;
      overlay.appendChild(previewBox);
      _dragState = { overlay, canvasId, page, startX: x, startY: y, rect, previewBox };
    });

    overlay.addEventListener('pointermove', (e) => {
      if (!_dragState || _dragState.overlay !== overlay) return;
      const { rect, startX, startY, previewBox } = _dragState;
      const curX = ((e.clientX - rect.left) / rect.width) * 100;
      const curY = ((e.clientY - rect.top) / rect.height) * 100;
      previewBox.style.left = `${Math.min(startX, curX)}%`;
      previewBox.style.top = `${Math.min(startY, curY)}%`;
      previewBox.style.width = `${Math.abs(curX - startX)}%`;
      previewBox.style.height = `${Math.abs(curY - startY)}%`;
    });

    overlay.addEventListener('pointerup', (e) => {
      if (!_dragState || _dragState.overlay !== overlay) return;
      const { rect, startX, startY, page, canvasId: cid, previewBox } = _dragState;
      previewBox.remove();
      _dragState = null;
      const endX = ((e.clientX - rect.left) / rect.width) * 100;
      const endY = ((e.clientY - rect.top) / rect.height) * 100;
      const x = Math.min(startX, endX), y = Math.min(startY, endY);
      const w = Math.max(2, Math.abs(endX - startX)), h = Math.max(2, Math.abs(endY - startY));

      if (_tool === 'snip') {
        openSnipModal(cid, x, y, w, h);
        return;
      }
      _annotations.push({ id: `a_${Date.now()}`, page, type: _tool, x, y, w, h, color: _color });
      scheduleSync();
      renderOverlay(overlay, page);
    });
  }

  function openSnipModal(canvasId, x, y, w, h) {
    const src = document.getElementById(canvasId);
    const modal = document.getElementById('br-snip-modal');
    const preview = document.getElementById('br-snip-preview');
    if (src && preview) {
      const tmp = document.createElement('canvas');
      tmp.width = Math.max(40, (w / 100) * src.width);
      tmp.height = Math.max(40, (h / 100) * src.height);
      tmp.getContext('2d').drawImage(src, (x / 100) * src.width, (y / 100) * src.height, tmp.width, tmp.height, 0, 0, tmp.width, tmp.height);
      preview.src = tmp.toDataURL('image/png');
      preview.classList.remove('hidden');
    }
    modal?.classList.remove('hidden');
  }

  function exportCurrentPagePng() {
    const src = document.getElementById('br-canvas-current');
    if (!src) return;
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
        ctx.fillStyle = a.color || '#38bdf8';
        ctx.font = `bold ${(a.fontSize || 16) * 1.5}px Inter, sans-serif`;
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
    document.querySelectorAll('.wb-tool-btn').forEach((btn) => {
      btn.onclick = () => {
        _tool = btn.dataset.wbTool || 'browse';
        document.querySelectorAll('.wb-tool-btn').forEach((b) => b.classList.toggle('bg-amber-500/20', b === btn));
        renderSpreadOverlays(Number(document.getElementById('br-overlay-left')?.dataset.page || 0), Number(document.getElementById('br-overlay-right')?.dataset.page || 0));
      };
    });
    document.querySelectorAll('.wb-color-btn').forEach((btn) => { btn.onclick = () => { _color = btn.dataset.wbColor || '#38bdf8'; }; });
    document.querySelectorAll('.wb-size-btn').forEach((btn) => { btn.onclick = () => { _fontSize = Number(btn.dataset.wbSize || 16); }; });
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
  }

  initToolbar();
  window.BookWorkbook = { loadForBook, renderSpreadOverlays, exportCurrentPagePng };
})();
