// Pływający pasek formatowania tekstu (maksymalnie jeden aktywny przy zaznaczonym polu)
(function () {
  let _activeFmtTarget = null;

  function hideFloatingFmtBar() {
    _activeFmtTarget = null;
    document.getElementById('wb-floating-fmt-bar')?.classList.add('hidden');
  }

  function showFloatingFmtBar(item, el, ed, overlayEl, handlers) {
    const bar = document.getElementById('wb-floating-fmt-bar');
    if (!bar) return;
    _activeFmtTarget = { item, el, ed, overlayEl, handlers };
    bar.classList.remove('hidden');

    bar.querySelector('[data-wb-fmt="bold"]')?.classList.toggle('wb-active', !!item.bold);
    bar.querySelector('[data-wb-fmt="italic"]')?.classList.toggle('wb-active', !!item.italic);
    bar.querySelector('[data-wb-fmt="underline"]')?.classList.toggle('wb-active', !!item.underline);
    bar.querySelector('[data-wb-fmt-lock]')?.classList.toggle('wb-active', !!item.locked);
    bar.querySelectorAll('[data-wb-fmt-align]').forEach((b) => {
      b.classList.toggle('wb-active', b.dataset.wbFmtAlign === (item.align || 'left'));
    });
    const tag = document.getElementById('wb-floating-layer-tag');
    if (tag) {
      const isNote = item.layer === 'note';
      tag.textContent = isNote ? 'Notatka' : 'Rozwiązanie';
      tag.title = isNote ? 'Notatki: Twoje luźne dopiski z lekcji' : 'Rozwiązania: odpowiedzi do zadania (ukrywane w Trybie Nauki)';
      tag.className = `ml-0.5 rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide ${isNote ? 'bg-violet-500/25 text-violet-200' : 'bg-sky-500/20 text-sky-200'}`;
    }

    if (bar.dataset.bound !== '1') {
      bar.dataset.bound = '1';
      bar.addEventListener('pointerdown', (e) => e.preventDefault());
      bar.querySelectorAll('[data-wb-fmt]').forEach((b) => {
        b.addEventListener('click', () => {
          if (!_activeFmtTarget) return;
          const { item: it, ed: inp, overlayEl: ov, handlers: h } = _activeFmtTarget;
          const prop = b.dataset.wbFmt;
          it[prop] = !it[prop];
          if (prop === 'underline') inp.style.textDecoration = it.underline ? 'underline' : 'none';
          if (prop === 'bold') inp.style.fontWeight = it.bold ? '600' : '400';
          if (prop === 'italic') inp.style.fontStyle = it.italic ? 'italic' : 'normal';
          showFloatingFmtBar(it, _activeFmtTarget.el, inp, ov, h);
          h.onSave();
        });
      });
      bar.querySelectorAll('[data-wb-fmt-align]').forEach((b) => {
        b.addEventListener('click', () => {
          if (!_activeFmtTarget) return;
          const { item: it, ed: inp, overlayEl: ov, handlers: h } = _activeFmtTarget;
          it.align = b.dataset.wbFmtAlign;
          inp.style.textAlign = it.align;
          showFloatingFmtBar(it, _activeFmtTarget.el, inp, ov, h);
          h.onSave();
        });
      });
      bar.querySelectorAll('[data-wb-fmt-size]').forEach((b) => {
        b.addEventListener('click', () => {
          if (!_activeFmtTarget) return;
          const { item: it, ed: inp, overlayEl: ov, handlers: h } = _activeFmtTarget;
          it.fontSize = Math.max(9, Math.min(32, (it.fontSize || 15) + Number(b.dataset.wbFmtSize)));
          it.manualFontSize = true;
          const nextL = window.WorkbookTypography?.fitTextLayout(it, ov.clientWidth || 500, ov.clientHeight || 700);
          if (nextL) { inp.style.fontSize = `${nextL.fontPx.toFixed(1)}px`; inp.style.lineHeight = `${nextL.lineHeightPx.toFixed(1)}px`; }
          h.onSave();
        });
      });
      bar.querySelector('[data-wb-fmt-lock]')?.addEventListener('click', () => {
        if (!_activeFmtTarget) return;
        const { item: it, el: wrap, ed: inp, overlayEl: ov, handlers: h } = _activeFmtTarget;
        it.locked = !it.locked;
        showFloatingFmtBar(it, wrap, inp, ov, h);
        h.onSave();
      });
    }

    const r = el.getBoundingClientRect(), ovR = overlayEl.getBoundingClientRect();
    const bw = bar.offsetWidth || 240, bh = bar.offsetHeight || 34;
    const placeBelow = (r.top - ovR.top) < (bh + 18) || r.top < 115;
    bar.style.top = `${Math.round(placeBelow ? Math.min(window.innerHeight - bh - 8, r.bottom + 8) : Math.max(8, r.top - bh - 8))}px`;
    bar.style.left = `${Math.round(Math.max(8, Math.min(window.innerWidth - bw - 8, r.left)))}px`;
  }

  window.WorkbookFmtBar = { show: showFloatingFmtBar, hide: hideFloatingFmtBar };
})();
