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
    const fam = family || '"Inter", "Helvetica Neue", Arial, sans-serif';
    return `${st}${w} ${px.toFixed(2)}px ${fam}`;
  }

  function measureMetrics(fontStr, sample = 'Hg') {
    const ctx = getMeasureCtx();
    ctx.font = fontStr;
    const m = ctx.measureText(sample);
    const fontPx = Number.parseFloat(fontStr.match(/[\d.]+px/)?.[0]) || 12;
    const ascent = m.actualBoundingBoxAscent || m.fontBoundingBoxAscent || fontPx * 0.82;
    const descent = m.actualBoundingBoxDescent || m.fontBoundingBoxDescent || fontPx * 0.25;
    return { ascent, descent, height: ascent + descent, width: m.width };
  }

  function graphemes(text) {
    if (typeof Intl.Segmenter === 'function') {
      return Array.from(new Intl.Segmenter('pl', { granularity: 'grapheme' }).segment(text), (part) => part.segment);
    }
    return Array.from(text);
  }

  function wrapLines(ctx, text, maxW, letterSpacing = 0) {
    const spacing = Number.isFinite(Number(letterSpacing)) ? Number(letterSpacing) : 0;
    const widthOf = (value) => ctx.measureText(value).width + Math.max(0, graphemes(value).length - 1) * spacing;
    const rawLines = String(text || '').split('\n');
    const out = [];
    rawLines.forEach((raw) => {
      if (widthOf(raw) <= maxW) {
        out.push(raw);
        return;
      }
      const tokens = raw.match(/\s+|[^\s]+/gu) || [];
      let cur = '';
      tokens.forEach((token) => {
        if (/^\s+$/u.test(token)) {
          if (cur && widthOf(cur + token) <= maxW) cur += token;
          return;
        }
        if (widthOf(cur + token) <= maxW) { cur += token; return; }
        if (cur.trim()) out.push(cur.trimEnd());
        cur = '';
        graphemes(token).forEach((part) => {
          if (cur && widthOf(cur + part) > maxW) {
            out.push(cur);
            cur = part;
          } else cur += part;
        });
      });
      if (cur || raw.length === 0) out.push(cur.trimEnd());
    });
    return out.length ? out : [''];
  }

  function fitTextLayout(item, pageW, pageH) {
    if (window.WorkbookSmartFit) {
      return window.WorkbookSmartFit.computeFit(item, pageW, pageH, getMeasureCtx(), buildFontString, wrapLines, measureMetrics);
    }
    const ctx = getMeasureCtx(), scale = pageH / 700;
    const fontPx = Math.max(6, (item.fontSize || 8) * scale);
    const fontStr = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
    ctx.font = fontStr;
    const availW = Math.max(24, pageW * (1 - (item.x || 0) / 100) - 8);
    const maxW = item.w ? Math.min(availW, Math.max(24, (item.w / 100) * pageW)) : availW;
    const lines = wrapLines(ctx, String(item.text || ''), maxW);
    const metrics = measureMetrics(fontStr, item.text || 'Hg');
    const lineHeightPx = Math.max(fontPx * 1.05, ((item.lineHeightPct || 1.55) / 100) * pageH);
    const totalW = Math.max(18, ...lines.map((l) => ctx.measureText(l).width));
    return { fontPx, fontStr, lines, lineHeightPx, ascent: metrics.ascent, descent: metrics.descent, width: item.w ? maxW : Math.min(maxW, totalW), maxW, padPx: 0, overflow: false };
  }

  function drawTextItem(ctx, item, pageW, pageH) {
    if (!item.text || !item.text.trim()) return;
    const layout = fitTextLayout(item, pageW, pageH);
    const pad = layout.padPx || 0;
    const xPx = (Math.max(0, Math.min(100, Number(item.x) || 0)) / 100) * pageW + pad;
    const baseYPx = ((item.baselineY ?? item.y) / 100) * pageH;
    const alignW = item.w || item.lineMode === 'lines' ? layout.maxW : layout.width;

    ctx.save();
    ctx.globalAlpha = item.opacity ?? 1;
    if (item.rotation) {
      const cx = xPx + layout.width / 2;
      const cy = baseYPx - layout.ascent / 2;
      ctx.translate(cx, cy);
      ctx.rotate((item.rotation * Math.PI) / 180);
      ctx.translate(-cx, -cy);
    }
    if (item.bgColor && item.bgColor !== 'none') {
      const boxH = item.h && item.lineMode === 'area'
        ? (item.h / 100) * pageH
        : Math.max(layout.contentH || 18, item.h ? (item.h / 100) * pageH : 0);
      ctx.fillStyle = item.bgColor;
      const boxW = item.w || item.lineMode === 'lines' ? layout.maxW : layout.width;
      ctx.fillRect(xPx - pad, baseYPx - layout.ascent - pad, boxW + pad * 2, boxH + pad * 2);
    }
    ctx.font = layout.fontStr;
    ctx.fillStyle = item.color || '#1b2432';
    ctx.textBaseline = 'alphabetic';
    if ('letterSpacing' in ctx) ctx.letterSpacing = `${Number(item.letterSpacing) || 0}px`;

    const align = item.align || 'left';
    ctx.textAlign = align;
    const drawX = align === 'center' ? xPx + alignW / 2 : (align === 'right' ? xPx + alignW : xPx);

    if (layout.overflow) {
      const clipH = item.lineMode === 'area' && item.h > 0 ? layout.areaH : layout.contentH + pad * 2;
      ctx.beginPath();
      ctx.rect(xPx - pad, baseYPx - layout.ascent - pad, layout.maxW + pad * 2, clipH);
      ctx.clip();
    }

    layout.lines.forEach((line, idx) => {
      const ly = baseYPx + idx * layout.lineHeightPx;
      ctx.fillText(line, drawX, ly);
      if (item.underline && line.trim()) {
        const parts = graphemes(line);
        const lw = ctx.measureText(line).width + Math.max(0, parts.length - 1) * (Number(item.letterSpacing) || 0);
        const ux = align === 'center' ? drawX - lw / 2 : (align === 'right' ? drawX - lw : drawX);
        ctx.fillRect(ux, ly + Math.max(1.5, layout.fontPx * 0.12), lw, Math.max(1, layout.fontPx * 0.07));
      }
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
