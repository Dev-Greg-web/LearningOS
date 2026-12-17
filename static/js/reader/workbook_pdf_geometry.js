// Wspólna geometria tekstu PDF.js w przestrzeni widocznej strony, także po obrocie.
(function () {
  const BLANK_RE = /^[_\.\-–—\u2026\s]{3,}$/u;

  function multiply(a, b) {
    return [
      a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
      a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
      a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5],
    ];
  }

  function normalizeTextItems(textContent, viewport) {
    if (!viewport || !(viewport.width > 0) || !(viewport.height > 0)) {
      throw new RangeError('PDF.js zwrócił nieprawidłowe wymiary strony.');
    }
    const vpTransform = viewport.transform || [1, 0, 0, -1, 0, viewport.height];
    const styles = textContent.styles || {};
    const items = (textContent.items || []).map((item) => {
      const source = item.transform || [1, 0, 0, 1, 0, 0];
      const tx = multiply(vpTransform, source);
      const ux = Math.hypot(tx[0], tx[1]) || 1;
      const vx = Math.hypot(tx[2], tx[3]) || 1;
      const width = Math.abs(Number(item.width) || 0);
      const height = Math.max(Math.abs(Number(item.height) || 0), vx);
      const dirX = tx[0] / ux, dirY = tx[1] / ux;
      const upX = tx[2] / vx, upY = tx[3] / vx;
      const corners = [
        [tx[4], tx[5]],
        [tx[4] + dirX * width, tx[5] + dirY * width],
        [tx[4] + dirX * width + upX * height, tx[5] + dirY * width + upY * height],
        [tx[4] + upX * height, tx[5] + upY * height],
      ];
      const xs = corners.map((point) => point[0]), ys = corners.map((point) => point[1]);
      const str = String(item.str || '');
      return {
        str, x: (Math.min(...xs) / viewport.width) * 100,
        y: (Math.min(...ys) / viewport.height) * 100,
        w: ((Math.max(...xs) - Math.min(...xs)) / viewport.width) * 100,
        h: ((Math.max(...ys) - Math.min(...ys)) / viewport.height) * 100,
        angle: Math.atan2(dirY, dirX) * (180 / Math.PI),
        fontName: item.fontName || '', isBlank: BLANK_RE.test(str),
        confidence: str.trim() ? 0.98 : 0,
      };
    }).filter((item) => item.str.trim().length > 0);

    items.sort((a, b) => {
      const rowTolerance = Math.max(0.45, Math.min(a.h, b.h) * 0.45);
      return Math.abs(a.y - b.y) <= rowTolerance ? a.x - b.x : a.y - b.y;
    });
    return { width: viewport.width, height: viewport.height, rotation: viewport.rotation || 0, items, styles };
  }

  async function extractPage(page) {
    const viewport = page.getViewport({ scale: 1 });
    const textContent = await page.getTextContent();
    return normalizeTextItems(textContent, viewport);
  }

  window.WorkbookPdfGeometry = { normalizeTextItems, extractPage };
})();
