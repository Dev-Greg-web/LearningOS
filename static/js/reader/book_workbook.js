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
    }, 600);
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
        if (Array.isArray(data.annotations) && data.annotations.length > _annotations.length) {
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
    const interactive = _tool !== 'browse' && pageNum > 0;
    overlayEl.style.pointerEvents = interactive ? 'auto' : 'none';
    overlayEl.style.cursor = _tool === 'text' ? 'text' : (interactive ? 'crosshair' : 'default');
    if (!pageNum) return;

    _annotations.filter((a) => a.page === pageNum).forEach((item) => {
      const el = document.createElement('div');
      el.style.position = 'absolute';
      el.style.left = `${item.x}%`;
      el.style.top = `${item.y}%`;
      el.style.pointerEvents = 'auto';
      el.style.zIndex = '35';

      if (item.type === 'text') {
        el.className = 'group flex items-center gap-0.5 rounded px-1.5 py-0.5 bg-white/95 shadow border border-slate-300';
        const input = document.createElement('input');
        input.type = 'text';
        input.value = item.text || '';
        input.placeholder = 'Wpisz...';
        input.className = 'bg-transparent outline-none font-bold min-w-[70px]';
        input.style.color = item.color || '#0284c7';
        input.style.fontSize = `${item.fontSize || 16}px`;
        input.style.width = `${Math.max(7, (item.text || '').length + 2)}ch`;
        input.onpointerdown = (e) => e.stopPropagation();
        input.oninput = () => {
          item.text = input.value;
          input.style.width = `${Math.max(7, input.value.length + 2)}ch`;
        };
        input.onblur = () => { item.text = input.value; scheduleSync(); };
        input.onkeydown = (e) => { if (e.key === 'Enter') input.blur(); };
        const del = document.createElement('button');
        del.type = 'button';
        del.textContent = '×';
        del.className = 'text-xs font-bold text-rose-600 px-1 hover:bg-rose-100 rounded';
        del.onpointerdown = (e) => e.stopPropagation();
        del.onclick = (e) => {
          e.stopPropagation();
          _annotations = _annotations.filter((x) => x.id !== item.id);
          scheduleSync();
          renderOverlay(overlayEl, pageNum);
        };
        el.append(input, del);
        if (_focusId === item.id) {
          _focusId = null;
          setTimeout(() => input.focus(), 15);
        }
      } else if (item.type === 'highlight' || item.type === 'mask') {
        el.style.width = `${item.w}%`;
        el.style.height = `${item.h}%`;
        if (item.type === 'highlight') {
          el.style.backgroundColor = item.color || '#facc15';
          el.style.opacity = '0.38';
          el.style.borderRadius = '4px';
          el.title = 'Kliknij dwukrotnie, aby usunąć zakreślenie';
        } else {
          el.className = 'flex items-center justify-center rounded border-2 border-amber-400 bg-slate-900/95 text-[11px] font-bold text-amber-200 cursor-pointer select-none shadow-md';
          el.textContent = '👁️ Odsłoń';
          el.onclick = (e) => {
            e.stopPropagation();
            const revealed = el.dataset.revealed === '1';
            el.dataset.revealed = revealed ? '0' : '1';
            el.style.opacity = revealed ? '1' : '0.12';
          };
        }
        el.onpointerdown = (e) => e.stopPropagation();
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
      const x = Math.max(0, Math.min(96, ((e.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(96, ((e.clientY - rect.top) / rect.height) * 100));
      const page = Number(overlay.dataset.page || 0);
      if (!page) return;

      if (_tool === 'text') {
        e.preventDefault();
        const id = `a_${Date.now()}`;
        _focusId = id;
        _annotations.push({ id, page, type: 'text', x, y, text: '', color: _color, fontSize: _fontSize });
        scheduleSync();
        renderOverlay(overlay, page);
        return;
      }

      e.preventDefault();
      const previewBox = document.createElement('div');
      previewBox.style.cssText = `position:absolute;left:${x}%;top:${y}%;width:0;height:0;border:2px dashed ${_color};background:${_color}33;pointer-events:none;z-index:40;`;
      overlay.appendChild(previewBox);
      _dragState = { overlay, canvasId, page, startX: x, startY: y, rect, previewBox };
    });

    window.addEventListener('pointermove', (e) => {
      if (!_dragState || _dragState.overlay !== overlay) return;
      const { rect, startX, startY, previewBox } = _dragState;
      const curX = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
      const curY = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
      previewBox.style.left = `${Math.min(startX, curX)}%`;
      previewBox.style.top = `${Math.min(startY, curY)}%`;
      previewBox.style.width = `${Math.abs(curX - startX)}%`;
      previewBox.style.height = `${Math.abs(curY - startY)}%`;
    });

    window.addEventListener('pointerup', (e) => {
      if (!_dragState || _dragState.overlay !== overlay) return;
      const { rect, startX, startY, page, canvasId: cid, previewBox } = _dragState;
      previewBox.remove();
      _dragState = null;
      const endX = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
      const endY = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
      const x = Math.min(startX, endX);
      const y = Math.min(startY, endY);
      const w = Math.max(3, Math.abs(endX - startX));
      const h = Math.max(2.5, Math.abs(endY - startY));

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
    if (src && preview && src.width > 0 && src.height > 0) {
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
    if (!src || !src.width) return;
    const out = document.createElement('canvas');
    out.width = src.width;
    out.height = src.height;
    const ctx = out.getContext('2d');
    ctx.drawImage(src, 0, 0);
    const page = Number(document.getElementById('br-overlay-right')?.dataset.page || 1);
    _annotations.filter((a) => a.page === page).forEach((a) => {
      const px = (a.x / 100) * out.width;
      const py = (a.y / 100) * out.height;
      if (a.type === 'highlight') {
        ctx.save(); ctx.globalAlpha = 0.38; ctx.fillStyle = a.color || '#facc15';
        ctx.fillRect(px, py, (a.w / 100) * out.width, (a.h / 100) * out.height); ctx.restore();
      } else if (a.type === 'text') {
        ctx.fillStyle = a.color || '#0284c7';
        ctx.font = `bold ${(a.fontSize || 16) * 1.5}px Inter, sans-serif`;
        ctx.fillText(a.text || '', px, py + 22);
      }
    });
    const link = document.createElement('a');
    link.download = `strona-${page}.png`;
    link.href = out.toDataURL('image/png');
    link.click();
  }

  function resolvePageNum(overlayId, numElId) {
    const ov = document.getElementById(overlayId);
    const cur = Number(ov?.dataset.page || 0);
    if (cur > 0) return cur;
    const raw = document.getElementById(numElId)?.textContent || '';
    const parsed = parseInt(raw.replace(/\D+/g, ''), 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
  }

  function initToolbar() {
    bindOverlayEvents('br-overlay-left', 'br-canvas-left');
    bindOverlayEvents('br-overlay-right', 'br-canvas-current');
    const toolbar = document.getElementById('br-workbook-toolbar');
    if (!toolbar || toolbar.dataset.wbToolbarBound === '1') return;
    toolbar.dataset.wbToolbarBound = '1';

    toolbar.querySelectorAll('.wb-tool-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        _tool = btn.dataset.wbTool || 'browse';
        toolbar.querySelectorAll('.wb-tool-btn').forEach((b) => {
          const active = b === btn;
          b.classList.toggle('bg-amber-500/20', active);
          b.classList.toggle('text-amber-200', active);
          b.classList.toggle('border-amber-400/40', active);
        });
        renderSpreadOverlays(
          resolvePageNum('br-overlay-left', 'br-num-left'),
          resolvePageNum('br-overlay-right', 'br-num-right') || 1
        );
      });
    });
    toolbar.querySelectorAll('.wb-color-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        _color = btn.dataset.wbColor || '#38bdf8';
        toolbar.querySelectorAll('.wb-color-btn').forEach((b) => b.classList.toggle('ring-2', b === btn));
      });
    });
    toolbar.querySelectorAll('.wb-size-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        _fontSize = Number(btn.dataset.wbSize || 16);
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
  }

  initToolbar();
  document.addEventListener('DOMContentLoaded', initToolbar);
  window.BookWorkbook = { loadForBook, renderSpreadOverlays, exportCurrentPagePng };
})();