// Silnik Smart Fit: stabilne dopasowanie wielowierszowe do geometrii strony i pól.
(function () {
  const PRESETS_KEY = 'wb_text_presets_v1';

  function finite(value, fallback) {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  }

  function computeFit(item, pageW, pageH, ctx, buildFontString, wrapLines, measureMetrics) {
    if (!(Number.isFinite(pageW) && pageW > 0 && Number.isFinite(pageH) && pageH > 0)) {
      throw new RangeError('Wymiary strony muszą być dodatnimi liczbami.');
    }
    const xPct = Math.max(0, Math.min(100, finite(item.x, 0)));
    const xPx = (xPct / 100) * pageW;
    const padPx = Math.max(0, Math.min(24, finite(item.padding, 0) * (pageH / 700)));
    const rightRoom = Math.max(1, pageW - xPx - 4);
    const requestedW = item.w > 0
      ? (Math.max(0, Math.min(100 - xPct, finite(item.w, 0))) / 100) * pageW
      : (item.lineMode === 'lines' && item.maxWidth > 0
        ? (Math.max(0, Math.min(100 - xPct, finite(item.maxWidth, 0))) / 100) * pageW
        : rightRoom);
    const rawMaxW = Math.max(1, Math.min(rightRoom, requestedW || rightRoom));
    const maxW = Math.max(1, rawMaxW - padPx * 2);
    const scale = pageH / 700;
    const size = finite(item.fontSize, 13);
    const matched = finite(item.matchedHeightPct || item.lineHeightPct, 0);
    const idealPx = item.manualFontSize === false && matched > 0
      ? Math.max(8, Math.min(32, (matched / 100) * pageH * 0.86))
      : Math.max(8, Math.min(32, size * scale));
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    const minPx = Math.min(idealPx, Math.max(7, finite(item.minFontSize, 8) * scale));
    const text = String(item.text ?? '');
    const letterSpacing = Math.max(-1, Math.min(4, finite(item.letterSpacing, 0)));
    const lineMult = Math.max(1.05, Math.min(2.2, finite(item.lineHeightMult, 1.12)));
    const mode = item.fitMode || (item.lineMode === 'area' ? 'fit-area' : 'fit-width');
    const widthOf = (value) => {
      const base = ctx.measureText(value).width;
      const graphemes = Array.from(value).length;
      return base + Math.max(0, graphemes - 1) * letterSpacing;
    };
    const linesAt = (fontPx) => {
      ctx.font = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
      return wrapLines(ctx, text, maxW, letterSpacing);
    };
    const metricsAt = (fontPx) => {
      const fontStr = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
      return { fontStr, metrics: measureMetrics(fontStr, 'ĄgÉpq') };
    };

    let fontPx = idealPx;
    if (mode === 'fit-area' && item.h > 0 && text.trim()) {
      const maxH = Math.max(1, (Math.max(0, Math.min(100, finite(item.h, 0))) / 100) * pageH - padPx * 2);
      const fits = (candidate) => {
        const lines = linesAt(candidate);
        const { metrics } = metricsAt(candidate);
        const lineHeight = Math.max(candidate * lineMult, metrics.height);
        return metrics.ascent + metrics.descent + Math.max(0, lines.length - 1) * lineHeight <= maxH;
      };
      if (!fits(idealPx)) {
        if (!fits(minPx)) fontPx = minPx;
        else {
          let low = minPx, high = idealPx;
          for (let i = 0; i < 16; i++) {
            const mid = (low + high) / 2;
            if (fits(mid)) low = mid;
            else high = mid;
          }
          fontPx = low;
        }
      }
    } else if (mode === 'fit-width' && text && Math.max(...text.split('\n').map(widthOf)) > maxW) {
      const fits = (candidate) => {
        ctx.font = buildFontString(candidate, item.fontFamily, item.bold, item.italic);
        return Math.max(...text.split('\n').map(widthOf)) <= maxW;
      };
      if (!fits(idealPx)) {
        if (!fits(minPx)) fontPx = minPx;
        else {
          let low = minPx, high = idealPx;
          for (let i = 0; i < 16; i++) {
            const mid = (low + high) / 2;
            if (fits(mid)) low = mid;
            else high = mid;
          }
          fontPx = low;
        }
      }
    }

    const fontStr = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
    ctx.font = fontStr;
    if ('letterSpacing' in ctx) ctx.letterSpacing = `${letterSpacing}px`;
    const lines = wrapLines(ctx, text, maxW, letterSpacing);
    const metrics = measureMetrics(fontStr, 'ĄgÉpq');
    const lineHeightPx = Math.max(fontPx * lineMult, metrics.height);
    const totalW = Math.max(1, ...lines.map(widthOf));
    const contentH = metrics.ascent + metrics.descent + Math.max(0, lines.length - 1) * lineHeightPx;
    const areaH = item.h > 0 ? (Math.max(0, Math.min(100, finite(item.h, 0))) / 100) * pageH : 0;
    const widthOverflow = lines.some((line) => widthOf(line) > maxW + 0.5);
    const overflow = widthOverflow || Boolean(mode === 'fit-area' && item.h > 0 && text.trim() && contentH + padPx * 2 > areaH + 0.5);

    return {
      fontPx, fontStr, lines, lineHeightPx,
      ascent: metrics.ascent, descent: metrics.descent,
      width: item.w > 0 ? rawMaxW : Math.min(rawMaxW, totalW + padPx * 2),
      maxW, padPx, contentH, areaH, overflow,
    };
  }

  function getPresets() {
    try { return JSON.parse(localStorage.getItem(PRESETS_KEY) || '[]'); }
    catch (err) { console.warn('[WorkbookSmartFit] Nie udało się odczytać presetów:', err); return []; }
  }

  function savePreset(name, style) {
    const clean = String(name || '').trim();
    if (!clean) return getPresets();
    const list = getPresets().filter((preset) => preset.name !== clean);
    list.unshift({
      name: clean, fontFamily: style.fontFamily, fontSize: style.fontSize,
      color: style.color, bold: !!style.bold, italic: !!style.italic,
      underline: !!style.underline, align: style.align || 'left',
      lineHeightMult: style.lineHeightMult || 1.12,
      letterSpacing: style.letterSpacing || 0, opacity: style.opacity ?? 1,
      bgColor: style.bgColor || 'none', padding: style.padding || 0,
    });
    try { localStorage.setItem(PRESETS_KEY, JSON.stringify(list.slice(0, 12))); }
    catch (err) { console.warn('[WorkbookSmartFit] Nie udało się zapisać presetu:', err); }
    return list;
  }

  window.WorkbookSmartFit = { computeFit, getPresets, savePreset };
})();
