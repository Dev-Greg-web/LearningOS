// Inteligentne wykrywanie linijek odpowiedzi (geometria PDF + analiza obrazu skanu)
(function () {
  const _pdfLinesCache = new Map();
  const _scanCache = new Map();

  function inferFontFamily(styleObj) {
    const fam = String(styleObj?.fontFamily || '').toLowerCase();
    if (fam.includes('mono') || fam.includes('courier')) return "'JetBrains Mono', monospace";
    if (fam.includes('sans') || fam.includes('helvetica') || fam.includes('arial')) return "'Inter', system-ui, sans-serif";
    return "Georgia, 'Times New Roman', serif";
  }

  async function extractPdfLines(pageNum) {
    if (_pdfLinesCache.has(pageNum)) return _pdfLinesCache.get(pageNum);
    const doc = window.BookPageFlip3D?.getPdfDoc?.();
    if (!doc || pageNum < 1 || pageNum > doc.numPages) return null;
    try {
      const page = await doc.getPage(pageNum);
      const vp = page.getViewport({ scale: 1 });
      const tc = await page.getTextContent();
      const styles = tc.styles || {};
      const items = (tc.items || []).map((it) => {
        const tx = it.transform || [1, 0, 0, 1, 0, 0];
        const x = (tx[4] / vp.width) * 100;
        const y = ((vp.height - tx[5]) / vp.height) * 100;
        const w = (Math.abs(it.width || 0) / vp.width) * 100;
        const h = (Math.max(Math.abs(it.height || 0), Math.hypot(tx[2], tx[3]) || 10) / vp.height) * 100;
        return { str: it.str || '', x, y, w, h, fontFamily: inferFontFamily(styles[it.fontName]) };
      }).filter((it) => it.str.trim().length > 0);
      _pdfLinesCache.set(pageNum, items);
      return items;
    } catch (_) {
      return null;
    }
  }

  function detectFromCanvas(canvas, pageNum, xPct, yPct) {
    if (!canvas || !canvas.width || !canvas.height) return null;
    const key = `${pageNum}_${canvas.width}x${canvas.height}_${Math.round(xPct)}_${Math.round(yPct)}`;
    if (_scanCache.has(key)) return _scanCache.get(key);
    const ctx = canvas._ctx2d || canvas.getContext('2d', { alpha: false, willReadFrequently: true });
    if (!ctx) return null;
    canvas._ctx2d = ctx;
    const cw = canvas.width, ch = canvas.height;
    const cx = Math.round((xPct / 100) * cw), cy = Math.round((yPct / 100) * ch);
    const winTop = Math.max(0, cy - Math.round(ch * 0.05));
    const winBot = Math.min(ch - 1, cy + Math.round(ch * 0.05));
    const winH = winBot - winTop + 1;
    if (winH < 6) return null;

    const scanL = Math.max(0, cx - Math.round(cw * 0.35));
    const scanR = Math.min(cw - 1, cx + Math.round(cw * 0.45));
    const scanW = scanR - scanL + 1;
    if (scanW < 20) return null;

    const img = ctx.getImageData(scanL, winTop, scanW, winH).data;
    const rowDark = new Float32Array(winH);
    const localW = Math.min(scanW, Math.round(cw * 0.14));
    const localStart = Math.max(0, cx - scanL - Math.floor(localW / 2));

    for (let r = 0; r < winH; r++) {
      let dark = 0;
      for (let c = localStart; c < Math.min(scanW, localStart + localW); c++) {
        const idx = (r * scanW + c) * 4;
        if (img[idx] * 0.3 + img[idx + 1] * 0.59 + img[idx + 2] * 0.11 < 175) dark++;
      }
      rowDark[r] = dark / Math.max(1, localW);
    }

    // Szukaj poziomej linijki poniżej lub w pobliżu kliknięcia
    let bestRow = -1, bestScore = 0.28;
    const clickRow = cy - winTop;
    for (let r = Math.max(2, clickRow - 8); r < Math.min(winH - 1, clickRow + Math.round(ch * 0.035)); r++) {
      if (rowDark[r] > bestScore) { bestScore = rowDark[r]; bestRow = r; }
    }
    if (bestRow < 0) return null;

    // Wyznacz lewą i prawą granicę linijki
    const rowOffset = bestRow * scanW;
    const isDark = (c) => {
      const i = (rowOffset + c) * 4;
      return img[i] * 0.3 + img[i + 1] * 0.59 + img[i + 2] * 0.11 < 185;
    };
    let lx = cx - scanL, rx = cx - scanL;
    let gap = 0;
    while (lx > 0 && gap < 8) { if (isDark(lx - 1)) gap = 0; else gap++; lx--; }
    gap = 0;
    while (rx < scanW - 1 && gap < 8) { if (isDark(rx + 1)) gap = 0; else gap++; rx++; }

    // Szukaj górnej granicy (poprzednia linia lub tekst powyżej)
    let upperRow = Math.max(0, bestRow - Math.round(ch * 0.032));
    for (let r = bestRow - 6; r >= Math.max(0, bestRow - Math.round(ch * 0.045)); r--) {
      if (rowDark[r] > 0.22) { upperRow = r; break; }
    }

    const baselineY = ((winTop + bestRow - 1) / ch) * 100;
    const lineH = Math.max(1.4, Math.min(5.5, ((bestRow - upperRow) / ch) * 100));
    const startX = Math.max(2, ((scanL + lx + 4) / cw) * 100);
    const endX = Math.min(96, ((scanL + rx - 2) / cw) * 100);
    const maxWidth = Math.max(8, endX - startX);
    const res = {
      x: Math.max(startX, Math.min(xPct, endX - 6)),
      baselineY,
      lineHeightPct: lineH,
      matchedHeightPct: Math.max(1.3, Math.min(3.2, lineH * 0.72)),
      maxWidth,
      fontFamily: "Georgia, 'Times New Roman', serif",
      source: 'scan',
    };
    if (_scanCache.size > 200) _scanCache.clear();
    _scanCache.set(key, res);
    return res;
  }

  async function detectLineSlot(pageNum, canvas, xPct, yPct) {
    const pdfItems = await extractPdfLines(pageNum);
    if (pdfItems && pdfItems.length) {
      // 1. Sprawdź czy kliknięto bezpośrednio w lukę (____ / .... / ----)
      const blank = pdfItems.find((it) =>
        /^[_\.\-–—\s]{3,}$/.test(it.str) &&
        xPct >= it.x - 1.5 && xPct <= it.x + it.w + 1.5 &&
        Math.abs(yPct - it.y) <= Math.max(2.2, it.h * 1.6)
      );
      if (blank) {
        const refText = pdfItems.find((it) => !/^[_\.\-–—\s]{3,}$/.test(it.str) && Math.abs(it.y - blank.y) <= Math.max(2.2, blank.h * 1.8));
        return {
          x: blank.x + 0.4,
          baselineY: blank.y - 0.12,
          lineHeightPct: Math.max(1.6, Math.min(4.8, blank.h * 1.28)),
          matchedHeightPct: Math.max(1.3, Math.min(3.5, (refText?.h || blank.h) * 1.08)),
          maxWidth: Math.max(8, blank.w - 0.6),
          fontFamily: refText?.fontFamily || blank.fontFamily,
          source: 'pdf-blank',
        };
      }
      // 2. Sprawdź geometrię sąsiedniego tekstu na tej samej linii
      const sameRow = pdfItems.filter((it) => Math.abs(it.y - yPct) <= Math.max(1.8, it.h * 1.2));
      if (sameRow.length) {
        const ref = sameRow.find((it) => !/^[_\.\-–—\s]{3,}$/.test(it.str)) || sameRow[0];
        const rightNeighbor = sameRow
          .filter((it) => it.x > xPct + 1)
          .sort((a, b) => a.x - b.x)[0];
        const maxWidth = rightNeighbor ? Math.max(8, rightNeighbor.x - xPct - 1) : Math.max(12, 95 - xPct);
        return {
          x: xPct,
          baselineY: ref.y,
          lineHeightPct: Math.max(1.6, Math.min(4.8, ref.h * 1.28)),
          matchedHeightPct: Math.max(1.3, Math.min(3.5, ref.h * 1.08)),
          maxWidth,
          fontFamily: ref.fontFamily,
          source: 'pdf-row',
        };
      }
    }

    const scanSlot = detectFromCanvas(canvas, pageNum, xPct, yPct);
    if (scanSlot) return scanSlot;

    return { x: xPct, baselineY: yPct, lineHeightPct: 2.3, maxWidth: Math.max(15, 95 - xPct), source: 'fallback' };
  }

  function fitElementToLine(ed, overlayH, item) {
    if (!ed || !overlayH) return;
    const basePx = item.manualFontSize
      ? (item.fontSize || 15) * (overlayH / 700)
      : Math.max(9, Math.min(28, ((item.lineHeightPct || 2.3) / 100) * overlayH * 0.78));
    let sz = basePx;
    ed.style.fontSize = `${sz.toFixed(1)}px`;
    const maxW = ed.parentElement?.clientWidth || 0;
    if (maxW > 12) {
      while (ed.scrollWidth > maxW && sz > 8) {
        sz -= 0.75;
        ed.style.fontSize = `${sz.toFixed(1)}px`;
      }
    }
    return Math.round(sz);
  }

  window.WorkbookLineFit = {
    detectLineSlot,
    fitElementToLine,
    clearCache: () => { _pdfLinesCache.clear(); _scanCache.clear(); },
  };
})();
