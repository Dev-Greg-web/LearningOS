// Silnik typograficzny V3: metryki czcionek, auto-fit szerokości i High-DPI Canvas Text Layer
(function () {
  let _measureCanvas = null;
  let _measureCtx = null;

  function getMeasureCtx() {
    if (!_measureCtx) {
      _measureCanvas = document.createElement('canvas');
      _measureCtx = _measureCanvas.getContext('2d');
    }
    return _measureCtx;
  }

  function buildFontString(px, family, bold, italic) {
    const w = bold ? '600' : '400';
    const st = italic ? 'italic ' : '';
    const fam = family || "Georgia, 'Times New Roman', serif";
    return `${st}${w} ${px.toFixed(2)}px ${fam}`;
  }

  function measureMetrics(fontStr, sample = 'Hg') {
    const ctx = getMeasureCtx();
    ctx.font = fontStr;
    const m = ctx.measureText(sample);
    const ascent = m.actualBoundingBoxAscent || m.fontBoundingBoxAscent || parseFloat(fontStr) * 0.78 || 12;
    const descent = m.actualBoundingBoxDescent || m.fontBoundingBoxDescent || parseFloat(fontStr) * 0.22 || 3;
    return { ascent, descent, height: ascent + descent, width: m.width };
  }

  function wrapLines(ctx, text, maxW) {
    const rawLines = String(text || '').split('\n');
    const out = [];
    rawLines.forEach((raw) => {
      if (!maxW || maxW <= 12 || ctx.measureText(raw).width <= maxW) {
        out.push(raw);
        return;
      }
      const words = raw.split(/(\s+)/);
      let cur = '';
      words.forEach((tok) => {
        if (!tok) return;
        const test = cur + tok;
        if (cur && ctx.measureText(test).width > maxW) {
          out.push(cur.trimEnd());
          cur = tok.trimStart();
        } else {
          cur = test;
        }
      });
      if (cur) out.push(cur.trimEnd());
    });
    return out.length ? out : [''];
  }

  function fitTextLayout(item, pageW, pageH) {
    const ctx = getMeasureCtx();
    const scale = pageH / 700;
    const idealPx = item.manualFontSize
      ? Math.max(8, (item.fontSize || 14) * scale)
      : Math.max(8.5, Math.min(28 * scale, ((item.matchedHeightPct || item.lineHeightPct || 2.1) / 100) * pageH * 0.86));

    const maxW = item.lineMode === 'normal'
      ? (item.w ? (item.w / 100) * pageW : pageW * 0.85)
      : Math.max(24, ((item.maxWidth || item.w || 40) / 100) * pageW);

    const minPx = Math.max(7.5 * scale, idealPx * 0.64);
    let fontPx = idealPx;
    const text = String(item.text || '');
    const isSingleLine = !text.includes('\n');

    if (isSingleLine && item.lineMode !== 'normal') {
      ctx.font = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
      while (ctx.measureText(text).width > maxW && fontPx > minPx) {
        fontPx -= Math.max(0.4, 0.5 * scale);
        ctx.font = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
      }
    }

    const fontStr = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
    ctx.font = fontStr;
    const lines = wrapLines(ctx, text, maxW);
    const metrics = measureMetrics(fontStr, text || 'Hg');
    const lineHeightPx = Math.max(fontPx * 1.24, ((item.lineHeightPct || 2.2) / 100) * pageH);
    const totalW = Math.max(18, ...lines.map((l) => ctx.measureText(l).width));

    return { fontPx, fontStr, lines, lineHeightPx, ascent: metrics.ascent, descent: metrics.descent, width: Math.min(maxW, totalW), maxW };
  }

  function drawTextItem(ctx, item, pageW, pageH) {
    if (!item.text || !item.text.trim()) return;
    const layout = fitTextLayout(item, pageW, pageH);
    const xPx = (item.x / 100) * pageW;
    const baseYPx = ((item.baselineY ?? item.y) / 100) * pageH;

    ctx.save();
    ctx.font = layout.fontStr;
    ctx.fillStyle = item.color || '#1e293b';
    ctx.textBaseline = 'alphabetic';
    if ('letterSpacing' in ctx && item.letterSpacing) ctx.letterSpacing = `${item.letterSpacing}px`;

    if (item.rotation) {
      const cx = xPx + layout.width / 2;
      const cy = baseYPx - layout.ascent / 2;
      ctx.translate(cx, cy);
      ctx.rotate((item.rotation * Math.PI) / 180);
      ctx.translate(-cx, -cy);
    }

    const align = item.align || 'left';
    ctx.textAlign = align;
    const drawX = align === 'center' ? xPx + layout.maxW / 2 : (align === 'right' ? xPx + layout.maxW : xPx);

    layout.lines.forEach((line, idx) => {
      ctx.fillText(line, drawX, baseYPx + idx * layout.lineHeightPx);
    });
    ctx.restore();
  }

  function renderTextLayer(overlayEl, pdfCanvasId, pageNum, items, editingId) {
    const pdfCanvas = document.getElementById(pdfCanvasId);
    if (!overlayEl || !pdfCanvas || !pdfCanvas.width || !pdfCanvas.height) return;

    let layer = overlayEl.querySelector('.wb-text-canvas');
    if (!layer) {
      layer = document.createElement('canvas');
      layer.className = 'wb-text-canvas';
      layer.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:33;';
      overlayEl.appendChild(layer);
    }

    const cw = pdfCanvas.width, ch = pdfCanvas.height;
    if (layer.width !== cw || layer.height !== ch) {
      layer.width = cw;
      layer.height = ch;
    }
    const ctx = layer.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, cw, ch);

    const dpr = cw / Math.max(1, overlayEl.clientWidth || cw);
    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cssW = cw / dpr, cssH = ch / dpr;

    items.filter((it) => it.type === 'text' && it.id !== editingId).forEach((it) => {
      drawTextItem(ctx, it, cssW, cssH);
    });
    ctx.restore();
  }

  window.WorkbookTypography = {
    buildFontString,
    measureMetrics,
    fitTextLayout,
    drawTextItem,
    renderTextLayer,
  };
})();
