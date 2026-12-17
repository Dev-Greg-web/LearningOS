// System zasłon Active Recall (Image Occlusion, po kolei 1->N, auto-zasłanianie, Umiem/Powtórz)
(function () {
  const S = () => window.WorkbookStore;

  function sortMasksReadingOrder(masks, pages) {
    const order = new Map(pages.map((p, i) => [p, i]));
    return [...masks].sort((a, b) => {
      const pa = order.get(a.page) ?? 0, pb = order.get(b.page) ?? 0;
      if (pa !== pb) return pa - pb;
      if (Math.abs((a.y || 0) - (b.y || 0)) > 2) return (a.y || 0) - (b.y || 0);
      return (a.x || 0) - (b.x || 0);
    });
  }

  function renderMaskNode(item, el, orderNum, ctx) {
    const { isStudy, isEraser, tool, sel, overlayEl, handlers } = ctx;
    const rev = !!item.revealed;
    el.className = `wb-mask ${rev ? 'wb-curtain-revealed' : 'wb-curtain-covered'} ${rev && item.mastery === 'known' ? 'wb-mask-known' : ''} ${rev && item.mastery === 'review' ? 'wb-mask-review' : ''} flex items-center justify-center gap-1 rounded-md text-[11px] font-semibold cursor-pointer select-none transition-all duration-150`;
    el.style.width = `${item.w || 14}%`;
    el.style.height = `${item.h || 5}%`;
    el.title = rev ? 'Kliknij w dowolne miejsce, aby zasłonić' : 'Kliknij w dowolne miejsce, aby odsłonić';

    const inner = document.createElement('span');
    inner.className = 'pointer-events-none inline-flex items-center gap-1 opacity-85';
    inner.innerHTML = rev
      ? '<i data-lucide="eye" class="h-3 w-3"></i>'
      : '<i data-lucide="eye-off" class="h-3 w-3"></i><span class="hidden sm:inline">Odsłoń</span>';
    el.appendChild(inner);

    if (!rev && orderNum > 0) {
      const badge = document.createElement('span');
      badge.className = 'wb-mask-order';
      badge.textContent = String(orderNum);
      el.appendChild(badge);
    }

    if (rev && !isEraser) {
      const bar = document.createElement('div');
      bar.className = 'wb-mask-rate-bar';
      bar.onpointerdown = (e) => e.stopPropagation();
      bar.onclick = (e) => e.stopPropagation();

      const mkRate = (val, label, title, activeCls) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.title = title;
        b.textContent = label;
        b.className = `rounded px-1.5 py-0.5 text-[10px] font-bold transition ${item.mastery === val ? activeCls : 'text-slate-300 hover:bg-white/10'}`;
        b.onclick = (e) => {
          e.stopPropagation();
          item.mastery = item.mastery === val ? '' : val;
          S().scheduleSync();
          handlers.onRefresh();
        };
        return b;
      };
      bar.append(
        mkRate('known', '✓ Umiem', 'Oznacz jako opanowane', 'bg-emerald-500/30 text-emerald-200'),
        mkRate('review', '↻ Powtórz', 'Oznacz do powtórki', 'bg-rose-500/30 text-rose-200')
      );
      el.appendChild(bar);
    }

    if (isStudy) {
      el.onpointerdown = (e) => {
        e.stopPropagation();
        item.revealed = !item.revealed;
        S().scheduleSync();
        handlers.onRefresh();
      };
    } else {
      if (sel && !isEraser && tool === 'browse') el.classList.add('wb-selected-ring');
      el.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
    }
  }

  function getSpreadMasks(pages) {
    const valid = pages.filter((p) => p > 0);
    const set = new Set(valid);
    return sortMasksReadingOrder(S().getAll().filter((a) => a.type === 'mask' && set.has(a.page)), valid);
  }

  function toggleAllMasks(pages) {
    const masks = getSpreadMasks(pages);
    if (!masks.length) return false;
    const anyCovered = masks.some((m) => !m.revealed);
    S().pushHistory();
    masks.forEach((m) => { m.revealed = anyCovered; });
    S().scheduleSync();
    return true;
  }

  function revealNextMask(pages) {
    const masks = getSpreadMasks(pages);
    if (!masks.length) return false;
    const next = masks.find((m) => !m.revealed);
    S().pushHistory();
    if (next) next.revealed = true;
    else masks.forEach((m) => { m.revealed = false; });
    S().scheduleSync();
    return true;
  }

  function coverReviewMasks(pages) {
    const masks = getSpreadMasks(pages);
    if (!masks.length) return false;
    S().pushHistory();
    masks.forEach((m) => { m.revealed = m.mastery === 'known'; });
    S().scheduleSync();
    return true;
  }

  function autoMaskTextInputs(pages) {
    const valid = new Set(pages.filter((p) => p > 0));
    const all = S().getAll();
    const existing = new Set(all.filter((a) => a.type === 'mask' && a.sourceTextId).map((a) => a.sourceTextId));
    const texts = all.filter((a) => a.type === 'text' && valid.has(a.page) && (a.text || '').trim() && a.layer !== 'note' && !existing.has(a.id));
    if (!texts.length) return 0;

    S().pushHistory();
    let created = 0;
    texts.forEach((t, idx) => {
      const ov = document.getElementById(t.page === pages[0] ? 'br-overlay-left' : 'br-overlay-right');
      const ovW = ov?.clientWidth || 500, ovH = ov?.clientHeight || 700;
      const layout = window.WorkbookTypography?.fitTextLayout(t, ovW, ovH);
      const wPct = layout ? Math.max(8, Math.min(85, ((layout.width + 12) / ovW) * 100)) : Math.max(10, t.w || 16);
      const hPct = layout ? Math.max(3.4, Math.min(40, ((layout.lines.length * layout.lineHeightPx + layout.descent + 8) / ovH) * 100)) : 4.2;
      const topPct = layout ? Math.max(0, (t.baselineY ?? t.y) - (layout.ascent / ovH) * 100 - 0.5) : Math.max(0, t.y - 0.5);
      S().addItem({
        id: `a_${Date.now()}_${idx}_m`,
        page: t.page,
        type: 'mask',
        sourceTextId: t.id,
        x: Math.max(0, t.x - 0.6),
        y: topPct,
        w: wPct,
        h: hPct,
        revealed: false,
        mastery: '',
      }, false);
      created++;
    });
    S().clearSelection();
    S().scheduleSync();
    return created;
  }

  window.WorkbookMasks = { renderMaskNode, toggleAllMasks, revealNextMask, coverReviewMasks, autoMaskTextInputs };
})();
