// Analiza metadanych linii i czcionki z PDF.js (getTextContent) + magnetyczne przyciąganie (Adobe Fill & Sign)
(function () {
  const _pageMap = new Map(); // pageNum -> { vpW, vpH, items: [{ str, xPct, yPct, wPct, hPct, isBlank }] }
  const BLANK_RE = /^[_\.\-–—\u2026\s]{3,}$/;
  let _generation = 0;

  function findOverlayForPage(pageNum) {
    const r = document.getElementById('br-overlay-right');
    if (r && Number(r.dataset.page) === pageNum) return r;
    const l = document.getElementById('br-overlay-left');
    if (l && Number(l.dataset.page) === pageNum) return l;
    return r || l;
  }

  async function indexPage(page, pageNum) {
    if (!page || !pageNum) return null;
    if (_pageMap.has(pageNum)) return _pageMap.get(pageNum);
    const generation = _generation;
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    try {
      const geometry = await window.WorkbookPdfGeometry.extractPage(page);
      if (generation !== _generation || (doc && doc !== window.BookPageFlip3D?.getPdfDoc?.())) return null;
      const items = geometry.items.map((it) => ({
        str: it.str, xPct: it.x, yPct: it.y, wPct: it.w, hPct: it.h,
        angle: it.angle, isBlank: BLANK_RE.test(it.str), confidence: it.confidence,
      }));
      const nonBlanks = items.filter((it) => !it.isBlank && it.hPct > 0.4 && it.hPct < 6).map((it) => it.hPct).sort((a, b) => a - b);
      const medianHPct = nonBlanks.length ? nonBlanks[Math.floor(nonBlanks.length / 2)] : 1.75;
      const entry = { vpW: geometry.width, vpH: geometry.height, items, medianHPct, rotation: geometry.rotation };
      if (generation === _generation) _pageMap.set(pageNum, entry);
      return entry;
    } catch (err) {
      console.warn('[BookPdfSnap] Nie udało się odczytać geometrii PDF.js:', err);
      return null;
    }
  }

  async function ensureIndexed(pageNum) {
    if (_pageMap.has(pageNum)) return _pageMap.get(pageNum);
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    if (!doc || pageNum < 1 || pageNum > doc.numPages) return null;
    const page = await doc.getPage(pageNum);
    return indexPage(page, pageNum);
  }

  function getPageMedianFontSize(entry) {
    if (!entry) return 8;
    const raw = (entry.medianHPct / 100) * 700;
    return Math.max(7, Math.min(32, Math.round(raw * 2) / 2));
  }

  function getPdfLineHint(pageNumber, clickX, clickY) {
    const entry = _pageMap.get(Number(pageNumber));
    const ov = findOverlayForPage(Number(pageNumber));
    const ovW = ov?.clientWidth || 500;
    const ovH = ov?.clientHeight || 700;
    if (!entry || !entry.items.length) return { matchedFontSize: null, snapBaselineY: null, isBlank: false };

    const pageMedianFontSize = getPageMedianFontSize(entry);
    let nearestSnap = null, minSnapDist = 16;

    entry.items.forEach((it) => {
      const ix = (it.xPct / 100) * ovW;
      const iw = (it.wPct / 100) * ovW;
      const top = (it.yPct / 100) * ovH;
      const ih = (it.hPct / 100) * ovH;
      const baseline = top + ih * 0.9;
      const dy = Math.abs(baseline - clickY);
      if (dy <= 16) {
        const insideX = clickX >= ix - 10 && clickX <= ix + iw + 10;
        const score = insideX && it.isBlank ? dy * 0.5 : Infinity;
        if (score < minSnapDist) {
          minSnapDist = score;
          nearestSnap = {
            yPx: baseline,
            isBlank: it.isBlank,
            xPct: it.xPct + 0.3,
            maxWidth: Math.max(1, it.wPct - 0.5),
            matchedHeightPct: Math.max(0.7, it.hPct),
            lineHeightPct: Math.max(1.6, Math.min(4.8, it.hPct * 1.5)),
            angle: it.angle,
            confidence: it.confidence || 0.98,
          };
        }
      }
    });

    return {
      matchedFontSize: pageMedianFontSize,
      pageMedianFontSize,
      snapBaselineY: nearestSnap ? nearestSnap.yPx : null,
      snapYPct: nearestSnap ? (nearestSnap.yPx / ovH) * 100 : null,
      isBlank: Boolean(nearestSnap?.isBlank),
      xPct: nearestSnap?.xPct ?? null,
      maxWidth: nearestSnap?.maxWidth ?? null,
      angle: nearestSnap?.angle || 0,
      confidence: nearestSnap?.confidence || 0,
    };
  }

  function findNextBlank(pageNumber, currentItem, overlayEl) {
    const entry = _pageMap.get(Number(pageNumber));
    if (!entry || !entry.items.length) return null;
    const ov = overlayEl || findOverlayForPage(Number(pageNumber));
    const ovW = ov?.clientWidth || 500, ovH = ov?.clientHeight || 700;
    const curX = ((currentItem.x || 0) / 100) * ovW;
    const curY = (((currentItem.baselineY ?? currentItem.y) || 0) / 100) * ovH;
    const blanks = entry.items.filter((it) => it.isBlank).map((it) => ({
      it, ix: (it.xPct / 100) * ovW, iw: (it.wPct / 100) * ovW, iy: (it.yPct / 100) * ovH,
    }));

    const sameCol = blanks
      .filter((b) => {
        const dy = b.iy - curY;
        const nearX = Math.abs(b.ix - curX) <= 80 || (curX >= b.ix - 20 && curX <= b.ix + b.iw + 20);
        return dy >= 10 && dy <= 40 && nearX;
      })
      .sort((a, b) => a.iy - b.iy)[0];

    const nextCol = !sameCol
      ? blanks.filter((b) => b.ix > curX + 40).sort((a, b) => (a.ix - b.ix) || (a.iy - b.iy))[0]
      : null;

    const target = sameCol || nextCol;
    if (!target) return null;
    return {
      xPct: target.it.xPct + 0.3,
      snapYPct: ((target.iy - 1.5) / ovH) * 100,
      maxWidth: Math.max(8, target.it.wPct - 0.5),
      matchedFontSize: getPageMedianFontSize(entry),
    };
  }

  function showGuideLine(overlayEl, yPct) {
    if (!overlayEl) return;
    let g = overlayEl.querySelector('.wb-snap-guide');
    if (!g) {
      g = document.createElement('div');
      g.className = 'wb-snap-guide';
      overlayEl.appendChild(g);
    }
    g.style.top = `${yPct}%`;
    g.style.display = 'block';
  }

  function hideGuideLines() {
    document.querySelectorAll('.wb-snap-guide').forEach((g) => { g.style.display = 'none'; });
  }

  async function createSmartTextItem({ id, page, canvasId, rect, clientX, clientY, x, y, textMode, layer, color, fontSize, fontFamily, bold, italic, align, fitMode, lineHeightMult, letterSpacing, padding, bgColor, opacity, minFontSize, lineHeightPct }) {
    const base = { id, page, type: 'text', layer, text: '', color: layer === 'note' && color === '#1d4ed8' ? '#0f766e' : color, fontSize, manualFontSize: true, fontFamily, bold, italic, align, fitMode: fitMode || 'fit-width', lineHeightMult: lineHeightMult || 1.25, letterSpacing: letterSpacing || 0, padding: padding || 0, bgColor: bgColor || 'none', opacity: opacity ?? 1, minFontSize: minFontSize || 8 };
    if (textMode === 'free') { const bY = Math.max(2, y - 0.3); return { ...base, lineMode: 'free', x, y: bY, baselineY: bY, lineHeightPct: lineHeightPct || 1.9 }; }
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    const generation = _generation;
    const overlay = findOverlayForPage(page);
    const px = ((clientX - rect.left) / Math.max(1, rect.width)) * (overlay?.clientWidth || rect.width);
    const py = ((clientY - rect.top) / Math.max(1, rect.height)) * (overlay?.clientHeight || rect.height);
    await ensureIndexed(page);
    if (generation !== _generation || (doc && doc !== window.BookPageFlip3D?.getPdfDoc?.())) return null;
    const hint = getPdfLineHint(page, px, py);
    if (!window.WorkbookLineFit && hint?.isBlank && hint.confidence >= 0.9 && hint.snapYPct != null) {
      const fPx = hint.matchedFontSize || fontSize;
      const pageH = overlay?.clientHeight || rect.height || 700;
      return {
        ...base, lineMode: 'lines', x: hint.xPct ?? x, y: hint.snapYPct, baselineY: hint.snapYPct,
        lineHeightPct: lineHeightPct || hint.lineHeightPct || ((fPx / 700) * 1.15),
        matchedHeightPct: hint.matchedHeightPct || (fPx / 700) * 100,
        maxWidth: hint.maxWidth, rotation: hint.angle, fontSize: fPx, manualFontSize: false,
      };
    }
    if (window.WorkbookLineFit) {
      if (!_pageMap.get(Number(page))?.items.some((item) => !item.isBlank)) {
        showStatus('Analizuję skan strony...');
      }
      const timeoutPromise = new Promise((resolve) => setTimeout(() => resolve({ source: 'timeout', confidence: 0 }), 3500));
      const slot = await Promise.race([
        window.WorkbookLineFit.detectLineSlot(page, document.getElementById(canvasId), x, y),
        timeoutPromise,
      ]);
      if (generation !== _generation || (doc && doc !== window.BookPageFlip3D?.getPdfDoc?.())) return null;
      if (!slot || slot.source === 'ocr-unavailable' || slot.source === 'timeout' || slot.confidence < 0.62 || slot.source === 'fallback') {
        const bY = Math.max(2, y - 0.3);
        return { ...base, lineMode: 'free', x, y: bY, baselineY: bY, lineHeightPct: lineHeightPct || 1.9 };
      }
      const pageH = overlay?.clientHeight || rect.height || 700;
      const autoPx = Math.max(7, Math.min(32, Math.round(((slot.matchedHeightPct || slot.lineHeightPct) / 100) * 700 * 0.86)));
      return {
        ...base, lineMode: 'lines', x: slot.x, y: slot.baselineY, baselineY: slot.baselineY,
        lineHeightPct: lineHeightPct || slot.lineHeightPct, matchedHeightPct: slot.matchedHeightPct,
        maxWidth: slot.maxWidth, rotation: slot.rotation || 0, fontSize: autoPx, manualFontSize: false,
      };
    }
    return null;
  }

  function getDetectedBlanks(pageNum) {
    const entry = _pageMap.get(Number(pageNum));
    return entry ? entry.items.filter((it) => it.isBlank) : [];
  }

  function createFromBlank(page, b, style) {
    const entry = _pageMap.get(Number(page));
    const occupied = isAnnotationSlotOccupied(page, b);
    if (occupied) { showStatus('Ta linijka ma już wpis. Wybierz inne pole odpowiedzi.'); return null; }
    const baselineY = Number(b.yPct ?? b.snapYPct) + Math.max(0, Number(b.hPct) || 0) * 0.9;
    const widthPct = Math.max(1, Number(b.maxWidth || b.wPct || 8) - (b.wPct ? 0.5 : 0));
    return {
      id: `a_${Date.now()}`, page, type: 'text', layer: style.layer, lineMode: 'lines', fitMode: 'fit-width',
      x: (b.xPct ?? 0) + 0.3, y: baselineY, baselineY,
      lineHeightPct: Math.max(1.6, Number(b.hPct) * 1.5 || 2.0), matchedHeightPct: Math.max(0.7, Number(b.hPct) || 1.75),
      w: widthPct, maxWidth: widthPct, text: '',
      color: style.color, fontSize: getPageMedianFontSize(entry), manualFontSize: false,
      fontFamily: style.fontFamily, bold: style.bold, italic: style.italic, align: style.align,
    };
  }

  function showStatus(message) {
    const status = document.getElementById('br-reader-status');
    if (!status) { console.info('[BookPdfSnap]', message); return; }
    status.textContent = message;
    status.classList.remove('hidden');
    clearTimeout(status._hideTimer);
    status._hideTimer = setTimeout(() => status.classList.add('hidden'), 5000);
  }

  function isAnnotationSlotOccupied(page, slot) {
    const annotations = window.WorkbookStore?.getByPage?.(Number(page)) || [];
    const x = Number(slot.xPct ?? slot.x) || 0;
    const y = Number(slot.yPct ?? slot.y) || 0;
    const w = Number(slot.wPct ?? slot.maxWidth) || 0;
    const h = Math.max(Number(slot.hPct) || 0.8, 0.8);
    return annotations.some((item) => {
      if (!Number.isFinite(item.x) || !Number.isFinite(item.y)) return false;
      const ix = item.x, iy = item.y - (item.type === 'text' ? 1 : 0);
      const iw = Number(item.w || item.maxWidth || 0), ih = Number(item.h || (item.type === 'text' ? 4 : 0));
      return iw > 0 && ih > 0 && x < ix + iw && x + w > ix && y < iy + ih && y + h > iy;
    });
  }

  async function createFromDrag(d, e, style) {
    const id = `a_${Date.now()}`;
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    const generation = _generation;
    const dist = Math.hypot(e.clientX - d.startClientX, e.clientY - d.startClientY);
    if (dist >= 8) {
      const ex = Math.max(0, Math.min(100, ((e.clientX - d.rect.left) / d.rect.width) * 100));
      const ey = Math.max(0, Math.min(100, ((e.clientY - d.rect.top) / d.rect.height) * 100));
      const x = Math.min(d.startX, ex), y = Math.min(d.startY, ey), w = Math.max(8, Math.abs(ex - d.startX)), h = Math.max(2.0, Math.abs(ey - d.startY));
      const isLines = style.textMode === 'lines';
      await ensureIndexed(d.page);
      if (generation !== _generation || (doc && doc !== window.BookPageFlip3D?.getPdfDoc?.())) return null;
      const overlay = findOverlayForPage(d.page);
      const hint = getPdfLineHint(d.page, (x / 100) * (overlay?.clientWidth || d.rect.width), (y / 100) * (overlay?.clientHeight || d.rect.height));
      const snapToBlank = isLines && hint?.isBlank && hint.confidence >= 0.9 && hint.snapYPct != null;
      const baselineY = snapToBlank ? hint.snapYPct : y + Math.min(h, 2.2) * 0.85;
      return {
        id, page: d.page, type: 'text', layer: style.layer, lineMode: 'area',
        fitMode: style.fitMode || 'fit-area',
        x: snapToBlank ? hint.xPct : x, y: baselineY, baselineY,
        w: snapToBlank ? Math.min(w, hint.maxWidth) : w, h, maxWidth: snapToBlank ? hint.maxWidth : w,
        rotation: snapToBlank ? hint.angle : 0, text: '',
        color: style.color, fontSize: isLines && hint?.pageMedianFontSize ? hint.pageMedianFontSize : style.fontSize,
        manualFontSize: true, fontFamily: style.fontFamily, bold: style.bold, italic: style.italic, align: style.align,
        lineHeightMult: style.lineHeightMult || 1.12, lineHeightPct: style.lineHeightPct || 2.0,
        letterSpacing: style.letterSpacing || 0, padding: style.padding || 0, bgColor: style.bgColor || 'none',
        opacity: style.opacity ?? 1, minFontSize: style.minFontSize || 8,
      };
    }
    return createSmartTextItem({
      id, page: d.page, canvasId: d.canvasId, rect: d.rect, clientX: d.startClientX, clientY: d.startClientY, x: d.startX, y: d.startY, ...style,
    });
  }

  window.getPdfLineHint = getPdfLineHint;
  window.BookPdfSnap = {
    indexPage,
    ensureIndexed,
    getPdfLineHint,
    getDetectedBlanks,
    createFromBlank,
    createFromDrag,
    findNextBlank,
    createSmartTextItem,
    showGuideLine,
    hideGuideLines,
    clearCache: () => { _generation++; _pageMap.clear(); window.WorkbookImageOcr?.clearCache?.(); },
  };
})();
