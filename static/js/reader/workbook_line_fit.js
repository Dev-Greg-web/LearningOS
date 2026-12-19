// Wykrywanie pewnych pól odpowiedzi z geometrii PDF.js i obrazu strony.
(function () {
  const _pdfLinesCache = new Map(), _pdfPending = new Map(), _scanCache = new Map();
  let _generation = 0;

  function inferFontFamily(styleObj) {
    const fam = String(styleObj?.fontFamily || '').toLowerCase();
    if (fam.includes('mono') || fam.includes('courier')) return "'JetBrains Mono', monospace";
    if (fam.includes('sans') || fam.includes('helvetica') || fam.includes('arial')) return '"Inter", system-ui, sans-serif';
    return "Georgia, 'Times New Roman', serif";
  }

  async function extractPdfLines(pageNum) {
    if (_pdfLinesCache.has(pageNum)) return _pdfLinesCache.get(pageNum);
    if (_pdfPending.has(pageNum)) return _pdfPending.get(pageNum);
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    if (!doc || !Number.isInteger(pageNum) || pageNum < 1 || pageNum > doc.numPages) return null;
    const generation = _generation;
    const pending = (async () => {
      try {
        const page = await doc.getPage(pageNum);
        const geometry = await window.WorkbookPdfGeometry.extractPage(page);
        if (generation !== _generation || doc !== window.BookPageFlip3D?.getPdfDoc?.()) return null;
        const items = geometry.items.map((item) => ({
          str: item.str, x: item.x, y: item.y, w: item.w, h: item.h,
          angle: item.angle, confidence: item.confidence, isBlank: item.isBlank,
          fontFamily: inferFontFamily(geometry.styles[item.fontName]),
        }));
        _pdfLinesCache.set(pageNum, items);
        return items;
      } catch (err) {
        console.warn('[WorkbookLineFit] Nie udało się odczytać tekstu PDF:', err);
        return null;
      } finally {
        if (_pdfPending.get(pageNum) === pending) _pdfPending.delete(pageNum);
      }
    })();
    _pdfPending.set(pageNum, pending);
    return pending;
  }

  function findBlankSlot(items, xPct, yPct) {
    const blank = items.filter((item) => item.isBlank &&
      xPct >= item.x - 1.5 && xPct <= item.x + item.w + 1.5 &&
      Math.abs(yPct - (item.y + item.h * 0.9)) <= Math.max(2.2, item.h * 1.6))
      .sort((a, b) => Math.abs(yPct - a.y) - Math.abs(yPct - b.y))[0];
    if (!blank) return null;
    const baselineY = blank.y + blank.h * 0.9;
    return {
      x: Math.max(1, blank.x + 0.4), baselineY,
      lineHeightPct: Math.max(1.6, Math.min(4.8, blank.h * 1.5)),
      matchedHeightPct: Math.max(1.3, Math.min(3.5, blank.h * 1.2)),
      maxWidth: Math.max(1, blank.w - 0.6), fontFamily: blank.fontFamily,
      rotation: blank.angle || 0, source: 'pdf-blank', confidence: 0.99,
    };
  }

  function findPdfGap(items, xPct, yPct) {
    const row = items.filter((item) => Math.abs((item.y + item.h / 2) - yPct) <= Math.max(1.8, item.h * 1.2));
    if (!row.length || row.some((item) => !item.isBlank && xPct >= item.x - 0.6 && xPct <= item.x + item.w + 0.6)) return null;
    const text = row.filter((item) => !item.isBlank);
    const left = text.filter((item) => item.x + item.w <= xPct).sort((a, b) => (b.x + b.w) - (a.x + a.w))[0];
    const right = text.filter((item) => item.x > xPct).sort((a, b) => a.x - b.x)[0];
    const startX = Math.max(xPct, left ? left.x + left.w + 0.8 : 1.5);
    const endX = Math.min(98, right ? right.x - 0.8 : 98);
    if (endX - startX < 7) return null;
    const ref = [...row].sort((a, b) => Math.abs((a.y + a.h * 0.9) - yPct) - Math.abs((b.y + b.h * 0.9) - yPct))[0];
    return {
      x: startX, baselineY: ref.y + ref.h * 0.9,
      lineHeightPct: Math.max(1.6, Math.min(4.8, ref.h * 1.35)),
      matchedHeightPct: Math.max(1.3, Math.min(3.5, ref.h * 1.08)),
      maxWidth: endX - startX, fontFamily: ref.fontFamily,
      rotation: ref.angle || 0, source: 'pdf-gap', confidence: 0.82,
    };
  }

  function detectFromCanvas(canvas, pageNum, xPct, yPct) {
    if (!canvas || !canvas.width || !canvas.height || !Number.isFinite(xPct) || !Number.isFinite(yPct)) return null;
    const key = `${pageNum}_${canvas.width}x${canvas.height}_${Math.round(xPct)}_${Math.round(yPct)}`;
    if (_scanCache.has(key)) return _scanCache.get(key);
    const ctx = canvas._ctx2d || canvas.getContext('2d', { alpha: false, willReadFrequently: true });
    if (!ctx) return null;
    canvas._ctx2d = ctx;
    const cw = canvas.width, ch = canvas.height;
    const cx = Math.max(0, Math.min(cw - 1, Math.round((xPct / 100) * cw)));
    const cy = Math.max(0, Math.min(ch - 1, Math.round((yPct / 100) * ch)));
    const top = Math.max(0, cy - Math.round(ch * 0.06));
    const bottom = Math.min(ch - 1, cy + Math.round(ch * 0.06));
    const left = Math.max(0, cx - Math.round(cw * 0.38));
    const right = Math.min(cw - 1, cx + Math.round(cw * 0.46));
    const width = right - left + 1, height = bottom - top + 1;
    if (width < 24 || height < 8) return null;

    let data;
    try { data = ctx.getImageData(left, top, width, height).data; }
    catch (err) { console.warn('[WorkbookLineFit] Nie można analizować pikseli strony PDF:', err); return null; }
    const gray = new Uint8Array(width * height), hist = new Uint32Array(256);
    for (let i = 0; i < gray.length; i++) {
      const k = i * 4;
      gray[i] = Math.round(data[k] * 0.30 + data[k + 1] * 0.59 + data[k + 2] * 0.11);
      hist[gray[i]]++;
    }
    let accumulated = 0, background = 220;
    for (let i = 0; i < hist.length; i++) {
      accumulated += hist[i];
      if (accumulated >= gray.length * 0.72) { background = i; break; }
    }
    const threshold = Math.max(75, Math.min(225, background - 20));
    const isDark = (x, y) => {
      const ix = x - left, iy = y - top;
      return ix >= 0 && ix < width && iy >= 0 && iy < height && gray[iy * width + ix] < threshold;
    };
    const halfSpan = Math.min(Math.round(cw * 0.07), Math.floor(width / 2) - 1);
    const x0 = Math.max(left, cx - halfSpan), x1 = Math.min(right, cx + halfSpan);
    const supportWidth = x1 - x0 + 1;
    let best = null;
    for (let slopeStep = -10; slopeStep <= 10; slopeStep++) {
      const slope = slopeStep * 0.015;
      for (let y0 = Math.max(top + 2, cy - Math.round(ch * 0.045)); y0 <= Math.min(bottom - 2, cy + Math.round(ch * 0.045)); y0++) {
        let hits = 0, gap = 0, maxGap = 0;
        for (let x = x0; x <= x1; x++) {
          const y = Math.round(y0 + slope * (x - cx));
          if (isDark(x, y)) { hits++; gap = 0; }
          else { gap++; maxGap = Math.max(maxGap, gap); }
        }
        const score = hits / supportWidth;
        const maxAllowedGap = Math.max(3, Math.min(8, Math.round(supportWidth * 0.08)));
        if (score >= 0.65 && maxGap <= maxAllowedGap && (!best || score > best.score || (score === best.score && Math.abs(y0 - cy) < Math.abs(best.y0 - cy)))) {
          best = { slope, y0, score, maxGap };
        }
      }
    }
    if (!best) return null;

    let lx = cx, rx = cx, gap = 0;
    while (lx > left && gap < 12) {
      lx--;
      if (isDark(lx, Math.round(best.y0 + best.slope * (lx - cx)))) gap = 0;
      else gap++;
    }
    gap = 0;
    while (rx < right && gap < 12) {
      rx++;
      if (isDark(rx, Math.round(best.y0 + best.slope * (rx - cx)))) gap = 0;
      else gap++;
    }
    if (rx - lx < Math.max(30, cw * 0.06)) return null;
    const startX = Math.max(1, ((lx + 3) / cw) * 100);
    const endX = Math.min(99, ((rx - 2) / cw) * 100);
    const textX = Math.max(startX, Math.min(xPct, endX - 2));
    const result = {
      x: textX,
      baselineY: ((best.y0 + best.slope * ((xPct / 100) * cw - cx)) / ch) * 100,
      lineHeightPct: 2.3, matchedHeightPct: 1.75,
      maxWidth: Math.max(1, endX - textX),
      rotation: Math.atan(best.slope) * (180 / Math.PI),
      fontFamily: "Georgia, 'Times New Roman', serif",
      source: 'scan-line', confidence: Math.min(0.99, 0.68 + Math.max(0, best.score - 0.65) * 0.75),
    };
    if (_scanCache.size > 200) _scanCache.clear();
    _scanCache.set(key, result);
    return result;
  }

  async function detectLineSlot(pageNum, canvas, xPct, yPct) {
    if (!Number.isInteger(pageNum) || pageNum < 1 || !Number.isFinite(xPct) || !Number.isFinite(yPct)) return null;
    const items = await extractPdfLines(pageNum);
    const ocr = window.WorkbookImageOcr, doc = window.BookPageFlip3D?.getPdfDoc?.();
    const page = doc && pageNum <= doc.numPages ? await doc.getPage(pageNum) : null;
    const needsImage = ocr && page ? await ocr.requiresOcr(page, items || []) : !(items || []).length;
    let words = [];
    if (needsImage) {
      if (!ocr || !page) return { source: 'ocr-unavailable', confidence: 0 };
      const result = await ocr.getPageWords(page, items || [], true);
      if (result.status !== 'ready') return { source: 'ocr-unavailable', confidence: 0 };
      words = result.words;
      if (ocr.overlapsWords(words, { x: xPct - 0.4, y: yPct - 0.4, w: 0.8, h: 0.8 })) return null;
    }
    if (items?.length) {
      const blank = findBlankSlot(items, xPct, yPct);
      if (blank && (!words.length || !ocr.overlapsWords(words, {
        x: blank.x, y: blank.baselineY - blank.matchedHeightPct, w: blank.maxWidth, h: blank.matchedHeightPct,
      }))) return blank;
      const gap = !needsImage ? findPdfGap(items, xPct, yPct) : null;
      if (gap) return gap;
      const printedText = items.some((item) => !item.isBlank && xPct >= item.x - 0.4 && xPct <= item.x + item.w + 0.4 && yPct >= item.y - 0.5 && yPct <= item.y + item.h + 0.5);
      if (printedText) return null;
    }
    const slot = detectFromCanvas(canvas, pageNum, xPct, yPct);
    if (slot && words.length && window.WorkbookImageOcr.overlapsWords(words, {
      x: slot.x, y: slot.baselineY - slot.matchedHeightPct, w: slot.maxWidth, h: slot.matchedHeightPct,
    })) return null;
    return slot || {
      x: Math.max(0, Math.min(100, xPct)), baselineY: Math.max(0, Math.min(100, yPct)),
      lineHeightPct: 2.3, maxWidth: Math.max(1, 98 - xPct), source: 'fallback', confidence: 0,
    };
  }

  function fitElementToLine(ed, overlayH, item) {
    if (!ed || !(overlayH > 0) || !item) return null;
    const parentW = ed.parentElement?.clientWidth || 0;
    if (!(parentW > 0)) return null;
    const layout = window.WorkbookTypography?.fitTextLayout(item, parentW, overlayH);
    if (!layout) return null;
    ed.style.fontSize = `${layout.fontPx.toFixed(1)}px`;
    ed.style.lineHeight = `${layout.lineHeightPx.toFixed(1)}px`;
    return Math.round(layout.fontPx);
  }

  window.WorkbookLineFit = {
    detectLineSlot, fitElementToLine,
    clearCache: () => { _generation++; _pdfLinesCache.clear(); _pdfPending.clear(); _scanCache.clear(); },
  };
})();
