// Silnik Smart Fit (Fit Width / Fit Area / Fixed Size) oraz presety typograficzne
(function () {
  const PRESETS_KEY = 'wb_text_presets_v1';

  function computeFit(item, pageW, pageH, ctx, buildFontString, wrapLines, measureMetrics) {
    const scale = pageH / 700;
    const fitMode = item.fitMode || (item.lineMode === 'area' ? 'fit-area' : 'fit-width');
    const padPx = (item.padding || 0) * scale;
    const idealPx = item.manualFontSize === false && (item.matchedHeightPct || item.lineHeightPct)
      ? Math.max(9, Math.min(26 * scale, ((item.matchedHeightPct || item.lineHeightPct) / 100) * pageH * 0.86))
      : Math.max(8, (item.fontSize || 13) * scale);

    const rawMaxW = item.w
      ? Math.max(24, (item.w / 100) * pageW)
      : (item.lineMode === 'lines' && item.maxWidth
        ? Math.max(24, (item.maxWidth / 100) * pageW)
        : pageW * 0.85);
    const maxW = Math.max(16, rawMaxW - padPx * 2);

    let fontPx = idealPx;
    const text = String(item.text || '');
    const lhMult = Math.max(0.95, Math.min(2.2, Number(item.lineHeightMult || 1.12)));

    if (fitMode === 'fit-area' && item.h > 0 && text.trim()) {
      const maxH = Math.max(12, (item.h / 100) * pageH - padPx * 2);
      const minPx = Math.max(7 * scale, (item.minFontSize || 8) * scale);
      while (fontPx > minPx) {
        ctx.font = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
        const testLines = wrapLines(ctx, text, maxW);
        if (testLines.length * fontPx * lhMult <= maxH) break;
        fontPx -= Math.max(0.5, 0.5 * scale);
      }
    }

    const fontStr = buildFontString(fontPx, item.fontFamily, item.bold, item.italic);
    ctx.font = fontStr;
    const lines = wrapLines(ctx, text, maxW);
    const metrics = measureMetrics(fontStr, text || 'Hg');
    const lineHeightPx = item.lineMode === 'lines' && item.lineHeightPct
      ? Math.max(fontPx * lhMult, (item.lineHeightPct / 100) * pageH)
      : Math.max(fontPx * lhMult, fontPx * 1.05);
    const totalW = Math.max(18, ...lines.map((l) => ctx.measureText(l).width));
    const contentH = lines.length * lineHeightPx + metrics.descent;
    const overflow = Boolean(item.h > 0 && item.lineMode === 'area' && text.trim() && (contentH + padPx * 2 > (item.h / 100) * pageH + 2));

    return {
      fontPx, fontStr, lines, lineHeightPx,
      ascent: metrics.ascent, descent: metrics.descent,
      width: item.w ? rawMaxW : Math.min(rawMaxW, totalW + padPx * 2),
      maxW, padPx, contentH, overflow,
    };
  }

  function getPresets() {
    try { return JSON.parse(localStorage.getItem(PRESETS_KEY) || '[]'); } catch (_) { return []; }
  }

  function savePreset(name, style) {
    const clean = String(name || '').trim();
    if (!clean) return getPresets();
    const list = getPresets().filter((p) => p.name !== clean);
    list.unshift({
      name: clean,
      fontFamily: style.fontFamily,
      fontSize: style.fontSize,
      color: style.color,
      bold: !!style.bold,
      italic: !!style.italic,
      underline: !!style.underline,
      align: style.align || 'left',
      lineHeightMult: style.lineHeightMult || 1.12,
      letterSpacing: style.letterSpacing || 0,
      opacity: style.opacity ?? 1,
      bgColor: style.bgColor || 'none',
      padding: style.padding || 0,
    });
    try { localStorage.setItem(PRESETS_KEY, JSON.stringify(list.slice(0, 12))); } catch (_) {}
    return list;
  }

  window.WorkbookSmartFit = { computeFit, getPresets, savePreset };
})();
