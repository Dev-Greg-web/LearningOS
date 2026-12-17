// Zdarzenia paska narzędzi Smart Workbook Pro, synchronizacja właściwości i skróty
(function () {
  function syncHistoryBtns(S) {
    const u = document.getElementById('br-wb-undo-btn'), r = document.getElementById('br-wb-redo-btn');
    const d = document.getElementById('br-wb-dup-btn'), del = document.getElementById('br-wb-del-btn');
    if (u) u.disabled = !S().canUndo();
    if (r) r.disabled = !S().canRedo();
    const hasSel = S().getSelectedIds().size > 0;
    if (d) d.disabled = !hasSel;
    if (del) del.disabled = !hasSel;
  }

  function syncPropsBar(ctx) {
    const mode = ctx.getMode(), tool = ctx.getTool(), layer = ctx.getLayer();
    const isEdit = mode === 'edit';
    document.getElementById('br-wb-edit-row')?.classList.toggle('hidden', !isEdit);
    document.getElementById('br-wb-props-bar')?.classList.toggle('hidden', !isEdit);
    document.querySelectorAll('.wb-mode-btn').forEach((b) => {
      const act = b.dataset.wbMode === mode;
      b.classList.toggle('wb-active', act);
      b.classList.toggle('text-muted', !act);
    });
    document.querySelectorAll('.wb-layer-btn').forEach((b) => {
      const act = b.dataset.wbLayer === layer;
      b.classList.toggle('wb-active', act);
      b.classList.toggle('text-muted', !act);
    });
    if (!isEdit) return syncHistoryBtns(ctx.S);

    const sel = ctx.S().getSelectedItems()[0];
    const activeType = sel ? sel.type : tool;
    document.getElementById('br-wb-text-props')?.classList.toggle('hidden', activeType !== 'text');
    document.getElementById('br-wb-shape-props')?.classList.toggle('hidden', activeType !== 'shape');
    document.getElementById('br-wb-mask-props')?.classList.toggle('hidden', activeType !== 'mask');
    document.getElementById('br-wb-note-props')?.classList.toggle('hidden', activeType !== 'note');
    document.getElementById('br-wb-opacity-wrap')?.classList.toggle('hidden', activeType !== 'highlight' && activeType !== 'pen' && activeType !== 'shape');
    document.querySelectorAll('.wb-textmode-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbTextmode === ctx.getProp('textMode')));
    const ls = document.getElementById('br-wb-linestyle'), as = document.getElementById('br-wb-arrowstyle'), rr = document.getElementById('br-wb-radius-range');
    if (ls) ls.value = sel?.lineStyle || ctx.getProp('lineStyle');
    if (as) as.value = sel?.arrowStyle || ctx.getProp('arrowStyle');
    if (rr) rr.value = String(sel?.cornerRadius ?? ctx.getProp('cornerRadius'));
    const c = sel?.color || ctx.getProp('color');
    document.querySelectorAll('#br-workbook-toolbar .wb-color-btn').forEach((b) => b.classList.toggle('wb-active', (b.dataset.wbColor || '').toLowerCase() === c.toLowerCase()));
    const sz = sel?.fontSize || (activeType === 'highlight' ? ctx.getProp('hlWidth') : (activeType === 'pen' || activeType === 'shape' ? ctx.getProp('strokeWidth') : ctx.getProp('fontSize')));
    document.querySelectorAll('#br-workbook-toolbar .wb-size-btn').forEach((b) => b.classList.toggle('wb-active', Number(b.dataset.wbSize) === Number(sz)));
    const range = document.getElementById('br-wb-size-range');
    if (range) range.value = String(sz);
    document.getElementById('br-wb-bold-btn')?.classList.toggle('wb-active', sel ? !!sel.bold : ctx.getProp('bold'));
    document.getElementById('br-wb-italic-btn')?.classList.toggle('wb-active', sel ? !!sel.italic : ctx.getProp('italic'));
    document.getElementById('br-wb-underline-btn')?.classList.toggle('wb-active', sel ? !!sel.underline : ctx.getProp('underline'));
    document.getElementById('br-wb-lock-btn')?.classList.toggle('wb-active', !!sel?.locked);
    const fm = document.getElementById('br-wb-fitmode');
    if (fm) fm.value = sel?.fitMode || ctx.getProp('fitMode');
    document.querySelectorAll('.wb-align-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbAlign === (sel?.align || ctx.getProp('align'))));
    document.querySelectorAll('.wb-shape-btn').forEach((b) => b.classList.toggle('wb-active', b.dataset.wbShape === (sel?.shapeType || ctx.getProp('shapeType'))));
    const fontSel = document.getElementById('br-wb-font-select');
    if (fontSel) fontSel.value = sel?.fontFamily || ctx.getProp('fontFamily');
    syncHistoryBtns(ctx.S);
  }

  function clearSolutionsOnly(ctx) {
    const { left, right } = ctx.getPages(), pages = new Set([left, right].filter((p) => p > 0));
    const ids = ctx.S().getAll().filter((a) => pages.has(a.page) && a.type !== 'note' && a.layer !== 'note').map((a) => a.id);
    if (ids.length && confirm('Wyczyścić tylko rozwiązania ćwiczeń z otwartych stron? (Twoje notatki pozostaną nietknięte)') && ctx.S().removeIds(ids)) ctx.renderSpread();
  }

  function exportCurrentPagePng() {
    const src = document.getElementById('br-canvas-current');
    if (!src || !src.width) return;
    const out = document.createElement('canvas'); out.width = src.width; out.height = src.height;
    const ctx2d = out.getContext('2d'); ctx2d.drawImage(src, 0, 0);
    const page = Number(document.getElementById('br-overlay-right')?.dataset.page || 1);
    window.WorkbookRender?.renderToCanvas(ctx2d, page, out.width, out.height);
    const link = document.createElement('a'); link.download = `strona-${page}.png`; link.href = out.toDataURL('image/png'); link.click();
  }

  function bindWorkbookToolbar(ctx) {
    const tb = document.getElementById('br-workbook-toolbar');
    if (!tb || tb.dataset.wbBound === '1') return;
    tb.dataset.wbBound = '1';
    if (!document.getElementById('wb-eraser-ring')) {
      const r = document.createElement('div');
      r.id = 'wb-eraser-ring';
      r.className = 'wb-eraser-ring';
      document.body.appendChild(r);
    }

    const { S, M, getPages, setMode, setTool, setLayer, setProp, applyPropToSelected, syncPropsBar, renderSpread } = ctx;
    tb.querySelectorAll('.wb-mode-btn').forEach((b) => b.addEventListener('click', () => {
      setMode(b.dataset.wbMode);
      if (b.dataset.wbMode === 'edit' && window.matchMedia('(max-width: 767px)').matches) tb.classList.add('br-mobile-sheet-open');
    }));
    const mobileToggle = document.getElementById('br-wb-mobile-toggle-btn');
    mobileToggle?.addEventListener('click', () => {
      const open = tb.classList.toggle('br-mobile-sheet-open');
      mobileToggle.textContent = open ? 'Zamknij ▲' : 'Narzędzia ▼';
      mobileToggle.setAttribute('aria-expanded', String(open));
    });
    tb.querySelectorAll('.wb-layer-btn').forEach((b) => b.addEventListener('click', () => { setLayer(b.dataset.wbLayer || 'solution'); syncPropsBar(); }));
    tb.querySelectorAll('.wb-tool-btn').forEach((b) => b.addEventListener('click', () => setTool(b.dataset.wbTool)));
    tb.querySelectorAll('.wb-color-btn').forEach((b) => b.addEventListener('click', () => { const c = b.dataset.wbColor || '#1d4ed8'; setProp('color', c); if (!applyPropToSelected((it) => { it.color = c; })) syncPropsBar(); }));
    tb.querySelectorAll('.wb-size-btn').forEach((b) => b.addEventListener('click', () => {
      const v = Number(b.dataset.wbSize || 15), sw = v === 12 ? 2 : (v === 20 ? 5 : 3), hw = v === 12 ? 10 : (v === 20 ? 22 : 14);
      setProp('fontSize', v); setProp('strokeWidth', sw); setProp('hlWidth', hw);
      if (!applyPropToSelected((it) => { if (it.type === 'text') { it.fontSize = v; it.manualFontSize = true; } else it.strokeWidth = it.type === 'highlight' ? hw : sw; })) syncPropsBar();
    }));
    document.getElementById('br-wb-size-range')?.addEventListener('input', (e) => {
      const v = Number(e.target.value), t = ctx.getTool();
      setProp(t === 'text' ? 'fontSize' : (t === 'highlight' ? 'hlWidth' : 'strokeWidth'), v);
      if (!applyPropToSelected((it) => { if (it.type === 'text') { it.fontSize = v; it.manualFontSize = true; } else it.strokeWidth = v; })) syncPropsBar();
    });
    document.getElementById('br-wb-opacity-range')?.addEventListener('input', (e) => { const op = Number(e.target.value) / 100; setProp('opacity', op); if (!applyPropToSelected((it) => { it.opacity = op; })) syncPropsBar(); });
    document.getElementById('br-wb-font-select')?.addEventListener('change', (e) => { setProp('fontFamily', e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'text') it.fontFamily = e.target.value; })) syncPropsBar(); });
    document.getElementById('br-wb-bold-btn')?.addEventListener('click', () => { setProp('bold', !ctx.getProp('bold')); if (!applyPropToSelected((it) => { if (it.type === 'text') it.bold = !it.bold; })) syncPropsBar(); });
    document.getElementById('br-wb-italic-btn')?.addEventListener('click', () => { setProp('italic', !ctx.getProp('italic')); if (!applyPropToSelected((it) => { if (it.type === 'text') it.italic = !it.italic; })) syncPropsBar(); });
    document.getElementById('br-wb-underline-btn')?.addEventListener('click', () => { setProp('underline', !ctx.getProp('underline')); if (!applyPropToSelected((it) => { if (it.type === 'text') it.underline = !it.underline; })) syncPropsBar(); });
    document.getElementById('br-wb-lock-btn')?.addEventListener('click', () => applyPropToSelected((it) => { it.locked = !it.locked; }));
    document.getElementById('br-wb-fitmode')?.addEventListener('change', (e) => { setProp('fitMode', e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'text') it.fitMode = e.target.value; })) syncPropsBar(); });
    document.getElementById('br-wb-adv-text-btn')?.addEventListener('click', (e) => {
      const p = document.getElementById('br-wb-adv-text-panel');
      if (p) e.currentTarget.classList.toggle('wb-active', !p.classList.toggle('hidden'));
    });
    document.getElementById('br-wb-lh-range')?.addEventListener('input', (e) => { const v = Number(e.target.value); setProp('lineHeightMult', v); applyPropToSelected((it) => { if (it.type === 'text') it.lineHeightMult = v; }); });
    document.getElementById('br-wb-ls-range')?.addEventListener('input', (e) => { const v = Number(e.target.value); setProp('letterSpacing', v); applyPropToSelected((it) => { if (it.type === 'text') it.letterSpacing = v; }); });
    document.getElementById('br-wb-linepct-range')?.addEventListener('input', (e) => { const v = Number(e.target.value); setProp('lineHeightPct', v); applyPropToSelected((it) => { if (it.type === 'text') it.lineHeightPct = v; }); });
    document.getElementById('br-wb-pad-range')?.addEventListener('input', (e) => { const v = Number(e.target.value); setProp('padding', v); applyPropToSelected((it) => { if (it.type === 'text') it.padding = v; }); });
    document.getElementById('br-wb-minfont-input')?.addEventListener('input', (e) => { const v = Number(e.target.value); setProp('minFontSize', v); applyPropToSelected((it) => { if (it.type === 'text') it.minFontSize = v; }); });
    document.getElementById('br-wb-text-bg')?.addEventListener('input', (e) => { setProp('bgColor', e.target.value); applyPropToSelected((it) => { if (it.type === 'text') it.bgColor = e.target.value; }); });
    document.getElementById('br-wb-text-bg-none')?.addEventListener('click', () => { setProp('bgColor', 'none'); applyPropToSelected((it) => { if (it.type === 'text') it.bgColor = 'none'; }); });
    const refreshPresets = () => {
      const sel = document.getElementById('br-wb-preset-select');
      if (!sel || !window.WorkbookSmartFit) return;
      sel.innerHTML = '<option value="">Preset...</option>' + window.WorkbookSmartFit.getPresets().map((p) => `<option value="${p.name.replace(/"/g, '&quot;')}">${p.name}</option>`).join('');
    };
    refreshPresets();
    document.getElementById('br-wb-preset-save-btn')?.addEventListener('click', () => {
      const name = prompt('Nazwa presetu typografii:');
      if (!name) return;
      window.WorkbookSmartFit?.savePreset(name, ctx.getTextStyle());
      refreshPresets();
    });
    document.getElementById('br-wb-preset-select')?.addEventListener('change', (e) => {
      const p = window.WorkbookSmartFit?.getPresets().find((x) => x.name === e.target.value);
      if (!p) return;
      ['fontFamily', 'fontSize', 'color', 'bold', 'italic', 'underline', 'align', 'lineHeightMult', 'letterSpacing', 'opacity', 'bgColor', 'padding'].forEach((k) => setProp(k, p[k]));
      applyPropToSelected((it) => { if (it.type === 'text') Object.assign(it, p); });
      syncPropsBar();
    });
    tb.querySelectorAll('.wb-align-btn').forEach((b) => b.addEventListener('click', () => { const a = b.dataset.wbAlign || 'left'; setProp('align', a); if (!applyPropToSelected((it) => { if (it.type === 'text') it.align = a; })) syncPropsBar(); }));
    tb.querySelectorAll('.wb-shape-btn').forEach((b) => b.addEventListener('click', () => { const s = b.dataset.wbShape || 'rect'; setProp('shapeType', s); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.shapeType = s; })) syncPropsBar(); }));
    document.getElementById('br-wb-fill-color')?.addEventListener('input', (e) => { setProp('fillColor', e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.fillColor = e.target.value; })) syncPropsBar(); });
    document.getElementById('br-wb-fill-none')?.addEventListener('click', () => { setProp('fillColor', 'none'); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.fillColor = 'none'; })) syncPropsBar(); });
    document.getElementById('br-wb-radius-range')?.addEventListener('input', (e) => { const r = Number(e.target.value); setProp('cornerRadius', r); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.cornerRadius = r; })) syncPropsBar(); });
    document.getElementById('br-wb-linestyle')?.addEventListener('change', (e) => { setProp('lineStyle', e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.lineStyle = e.target.value; })) syncPropsBar(); });
    document.getElementById('br-wb-arrowstyle')?.addEventListener('change', (e) => { setProp('arrowStyle', e.target.value); if (!applyPropToSelected((it) => { if (it.type === 'shape') it.arrowStyle = e.target.value; })) syncPropsBar(); });
    document.getElementById('br-wb-toggle-notes-vis-btn')?.addEventListener('click', (e) => { e.currentTarget.classList.toggle('wb-active', !!window.WorkbookNotesUI?.toggleHiddenAll()); renderSpread(); });
    tb.querySelectorAll('.wb-textmode-btn').forEach((b) => b.addEventListener('click', () => { setProp('textMode', b.dataset.wbTextmode || 'smart'); syncPropsBar(); }));

    document.getElementById('br-wb-toggle-all-masks-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (M()?.toggleAllMasks([left, right])) renderSpread(); });
    document.getElementById('br-wb-step-mask-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (M()?.revealNextMask([left, right])) renderSpread(); });
    document.getElementById('br-wb-automask-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (M()?.autoMaskTextInputs([left, right]) > 0) setMode('study'); });
    document.getElementById('br-wb-mask-review-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (M()?.coverReviewMasks([left, right])) renderSpread(); });
    document.getElementById('br-wb-clear-masks-btn')?.addEventListener('click', () => {
      const { left, right } = getPages(), pages = new Set([left, right].filter((p) => p > 0)), ids = S().getAll().filter((a) => a.type === 'mask' && pages.has(a.page)).map((a) => a.id);
      if (ids.length && confirm('Usunąć wszystkie zasłony z otwartych stron?') && S().removeIds(ids)) renderSpread();
    });
    document.getElementById('br-wb-clear-solutions-btn')?.addEventListener('click', () => clearSolutionsOnly(ctx));
    document.getElementById('br-wb-undo-btn')?.addEventListener('click', () => { if (S().undo()) renderSpread(); });
    document.getElementById('br-wb-redo-btn')?.addEventListener('click', () => { if (S().redo()) renderSpread(); });
    document.getElementById('br-wb-dup-btn')?.addEventListener('click', () => { if (S().duplicateSelected().length) renderSpread(); });
    document.getElementById('br-wb-del-btn')?.addEventListener('click', () => { if (S().removeIds([...S().getSelectedIds()])) renderSpread(); });
    document.getElementById('br-wb-clear-page-btn')?.addEventListener('click', () => { const { left, right } = getPages(); if (confirm('Wyczyścić wszystkie adnotacje i notatki z otwartych stron?') && S().clearPages([left, right])) renderSpread(); });
    document.getElementById('br-wb-export-btn')?.addEventListener('click', exportCurrentPagePng);
    window.WorkbookFlashcards?.bindEvents();

    window.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName || '') || document.activeElement?.isContentEditable) return;
      if (document.getElementById('os-module-book-reader')?.classList.contains('hidden')) return;
      const { left, right } = getPages(), k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey, m = ctx.getMode();
      if (m === 'study' && e.code === 'Space') { e.preventDefault(); if (M()?.toggleAllMasks([left, right])) renderSpread(); return; }
      if (m === 'study' && e.key === 'ArrowDown') { e.preventDefault(); if (M()?.revealNextMask([left, right])) renderSpread(); return; }
      if (mod && k === 'z') { e.preventDefault(); if (e.shiftKey ? S().redo() : S().undo()) renderSpread(); }
      else if (mod && k === 'y') { e.preventDefault(); if (S().redo()) renderSpread(); }
      else if (m === 'edit' && mod && k === 'c') { if (S().copySelected()) e.preventDefault(); }
      else if (m === 'edit' && mod && k === 'v') { if (S().pasteClipboard(right || left).length) { e.preventDefault(); renderSpread(); } }
      else if (m === 'edit' && mod && k === 'd') { e.preventDefault(); if (S().duplicateSelected().length) renderSpread(); }
      else if (m === 'edit' && (e.key === 'Delete' || e.key === 'Backspace') && S().getSelectedIds().size) { e.preventDefault(); S().removeIds([...S().getSelectedIds()]); renderSpread(); }
      else if (m === 'edit' && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
        const sel = S().getSelectedItems()[0];
        if (sel?.type === 'text' && (e.altKey || !String(sel.text || '').includes('\n'))) {
          e.preventDefault();
          const ovH = document.getElementById('br-overlay-right')?.clientHeight || 700;
          const dPct = ((e.key === 'ArrowUp' ? -1 : 1) / ovH) * 100;
          sel.y = Math.max(0, Math.min(95, (sel.y || 0) + dPct));
          if (typeof sel.baselineY === 'number') sel.baselineY = sel.y;
          S().scheduleSync(); renderSpread();
        }
      }
      else if (e.key === 'Escape') { S().clearSelection(); setTool('browse'); }
      else if (m === 'edit' && !mod) {
        const map = { '1': 'browse', v: 'browse', '2': 'text', t: 'text', '3': 'highlight', h: 'highlight', '4': 'pen', p: 'pen', '5': 'shape', s: 'shape', '6': 'mask', m: 'mask', '7': 'eraser', e: 'eraser', '8': 'note', n: 'note' };
        if (map[k]) setTool(map[k]);
      }
    });
    syncPropsBar();
    if (typeof refreshIcons === 'function') refreshIcons();
  }

  window.WorkbookToolbar = { bind: bindWorkbookToolbar, syncPropsBar, syncHistoryBtns: () => syncHistoryBtns(() => window.WorkbookStore), exportCurrentPagePng };
})();
