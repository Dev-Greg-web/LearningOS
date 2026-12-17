// Synchronizacja edytora HTML z układem canvas bez przebudowy strony przy wpisywaniu.
(function () {
  function applyLayout(item, wrapper, editor, layout, overlay) {
    editor.style.fontFamily = item.fontFamily || '"Inter", "Segoe UI", system-ui, sans-serif';
    editor.style.fontSize = `${layout.fontPx.toFixed(1)}px`;
    editor.style.fontWeight = item.bold ? '600' : '400';
    editor.style.fontStyle = item.italic ? 'italic' : 'normal';
    editor.style.lineHeight = `${layout.lineHeightPx.toFixed(1)}px`;
    editor.style.letterSpacing = `${Number(item.letterSpacing) || 0}px`;
    editor.style.textAlign = item.align || 'left';
    editor.style.textDecoration = item.underline ? 'underline' : 'none';
    wrapper.style.fontSize = `${layout.fontPx.toFixed(1)}px`;
    wrapper.style.lineHeight = `${layout.lineHeightPx.toFixed(1)}px`;
    if (overlay?.clientHeight) wrapper.style.top = `calc(${item.baselineY ?? item.y}% - ${layout.ascent.toFixed(1)}px)`;
    const requiredH = layout.contentH + 4;
    wrapper.style.minHeight = `${Math.max(14, layout.areaH ? Math.min(layout.areaH, requiredH) : requiredH).toFixed(1)}px`;
    if (item.w) wrapper.style.width = `${layout.maxW + layout.padPx * 2}px`;
    else if (item.lineMode === 'lines') wrapper.style.width = `${layout.maxW + layout.padPx * 2}px`;
    else wrapper.style.width = 'auto';
    if (item.lineMode === 'area' && layout.areaH > 0) {
      wrapper.style.height = `${layout.areaH}px`;
      editor.style.overflowY = layout.overflow ? 'auto' : 'hidden';
    } else {
      wrapper.style.height = '';
      editor.style.overflowY = 'hidden';
    }
  }

  function bind({ item, wrapper, editor, overlay, onOverflow, onSave }) {
    return (persist = false) => {
      item.text = editor.value;
      const layout = window.WorkbookTypography.fitTextLayout(
        item, overlay.clientWidth || 500, overlay.clientHeight || 700,
      );
      applyLayout(item, wrapper, editor, layout, overlay);
      editor.style.height = 'auto';
      const maxHeight = item.lineMode === 'area' && layout.areaH > 0 ? layout.areaH : Infinity;
      editor.style.height = `${Math.max(24, Math.min(maxHeight, editor.scrollHeight))}px`;
      onOverflow(layout);
      if (persist) onSave?.();
      return layout;
    };
  }

  window.WorkbookTextEditor = { applyLayout, bind };
})();
