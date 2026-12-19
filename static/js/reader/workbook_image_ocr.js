// OCR skanów działa lokalnie w przeglądarce. Wyniki służą wyłącznie do ochrony zajętych miejsc.
(function () {
  const ROOT = '/static/vendor/reader-ocr/v6';
  let workerPromise = null, scriptPromise = null, queue = Promise.resolve();
  let cache = new WeakMap(), imageCache = new WeakMap(), generation = 0;

  function needsOcr(items) {
    const text = (items || []).filter((item) => !item.isBlank && String(item.str || '').trim());
    const chars = text.reduce((n, item) => n + (String(item.str).match(/[\p{L}\p{N}]/gu) || []).length, 0);
    const top = Math.min(...text.map((item) => item.y));
    const bottom = Math.max(...text.map((item) => item.y + item.h));
    return chars < 30 || text.length < 2 || bottom - top < 25;
  }

  async function requiresOcr(page, items) {
    if (needsOcr(items)) return true;
    if (!page?.getOperatorList) return false;
    if (!imageCache.has(page)) {
      const pending = page.getOperatorList().then(({ fnArray }) => {
        const ops = window.pdfjsLib?.OPS;
        if (!ops || !fnArray) return true;
        const imageOps = new Set(Object.entries(ops).filter(([name]) => /^paint.*(Image|Jpeg)/.test(name)).map(([, value]) => value));
        return fnArray.some((op) => imageOps.has(op));
      }).catch((error) => { console.warn('[WorkbookImageOcr] Nie udało się sprawdzić obrazów PDF:', error); return true; });
      imageCache.set(page, pending);
    }
    return imageCache.get(page);
  }

  function loadScript() {
    if (window.Tesseract) return Promise.resolve(window.Tesseract);
    if (!scriptPromise) {
      scriptPromise = new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = ROOT + '/tesseract.min.js';
        script.onload = () => window.Tesseract ? resolve(window.Tesseract) : reject(new Error('Brak biblioteki OCR.'));
        script.onerror = () => { script.remove(); reject(new Error('Nie udało się wczytać biblioteki OCR.')); };
        document.head.appendChild(script);
      }).catch((error) => { scriptPromise = null; throw error; });
    }
    return scriptPromise;
  }

  function getWorker() {
    if (!workerPromise) {
      workerPromise = loadScript().then((tesseract) => tesseract.createWorker(['pol', 'eng'], 1, {
        workerPath: ROOT + '/worker.min.js',
        corePath: ROOT,
        langPath: ROOT,
        workerBlobURL: false,
        errorHandler: (error) => console.warn('[WorkbookImageOcr]', error),
      })).catch((error) => { workerPromise = null; throw error; });
    }
    return workerPromise;
  }

  function prepareImage(source) {
    const width = source.width, height = source.height;
    const canvas = document.createElement('canvas');
    canvas.width = width; canvas.height = height;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(source, 0, 0);
    const image = ctx.getImageData(0, 0, width, height), data = image.data;
    const gray = new Uint8Array(width * height), stride = width + 1;
    const sums = new Uint32Array(stride * (height + 1));
    for (let y = 0; y < height; y++) {
      let row = 0;
      for (let x = 0; x < width; x++) {
        const i = y * width + x, p = i * 4;
        const value = Math.round(data[p] * 0.3 + data[p + 1] * 0.59 + data[p + 2] * 0.11);
        gray[i] = value; row += value;
        sums[(y + 1) * stride + x + 1] = sums[y * stride + x + 1] + row;
      }
    }
    const radius = Math.max(12, Math.round(Math.min(width, height) / 65));
    for (let y = 0; y < height; y++) {
      const top = Math.max(0, y - radius), bottom = Math.min(height, y + radius + 1);
      for (let x = 0; x < width; x++) {
        const left = Math.max(0, x - radius), right = Math.min(width, x + radius + 1);
        const total = sums[bottom * stride + right] - sums[top * stride + right] -
          sums[bottom * stride + left] + sums[top * stride + left];
        const mean = total / ((right - left) * (bottom - top));
        const i = y * width + x, p = i * 4, value = gray[i] < mean - 9 ? 0 : 255;
        data[p] = data[p + 1] = data[p + 2] = value; data[p + 3] = 255;
      }
    }
    ctx.putImageData(image, 0, 0);
    return canvas;
  }

  function rotateCanvas(source, degrees) {
    if (!degrees) return source;
    const canvas = document.createElement('canvas');
    const swapped = degrees === 90 || degrees === 270;
    canvas.width = swapped ? source.height : source.width;
    canvas.height = swapped ? source.width : source.height;
    const ctx = canvas.getContext('2d');
    if (degrees === 90) ctx.translate(source.height, 0);
    else if (degrees === 180) ctx.translate(source.width, source.height);
    else ctx.translate(0, source.width);
    ctx.rotate(degrees * Math.PI / 180);
    ctx.drawImage(source, 0, 0);
    return canvas;
  }

  function mapBox(box, degrees, width, height) {
    const inverse = (x, y) => {
      if (degrees === 90) return [y, height - x];
      if (degrees === 180) return [width - x, height - y];
      if (degrees === 270) return [width - y, x];
      return [x, y];
    };
    const corners = [inverse(box.x0, box.y0), inverse(box.x1, box.y0),
      inverse(box.x0, box.y1), inverse(box.x1, box.y1)];
    const xs = corners.map((p) => Math.max(0, Math.min(width, p[0])));
    const ys = corners.map((p) => Math.max(0, Math.min(height, p[1])));
    const x = Math.min(...xs), y = Math.min(...ys);
    return { x: x / width * 100, y: y / height * 100,
      w: (Math.max(...xs) - x) / width * 100, h: (Math.max(...ys) - y) / height * 100 };
  }

  function collectWords(data, degrees, width, height) {
    const words = [];
    for (const block of data.blocks || []) for (const paragraph of block.paragraphs || []) {
      for (const line of paragraph.lines || []) for (const word of line.words || []) {
        const box = word.bbox, text = String(word.text || '').trim(), confidence = Number(word.confidence);
        if (!text || !box || !Number.isFinite(confidence) || confidence < 20 ||
          ![box.x0, box.y0, box.x1, box.y1].every(Number.isFinite) || box.x1 <= box.x0 || box.y1 <= box.y0) continue;
        const mapped = mapBox(box, degrees, width, height);
        if (mapped.w > 0 && mapped.h > 0) words.push({ ...mapped, str: text, confidence: confidence / 100 });
      }
    }
    return words;
  }

  async function analyze(page, currentGeneration) {
    const base = page.getViewport({ scale: 1 });
    if (!(base.width > 0 && base.height > 0)) throw new Error('Nieprawidłowy rozmiar strony OCR.');
    const scale = Math.min(3, 1800 / Math.max(base.width, base.height), Math.sqrt(2500000 / (base.width * base.height)));
    const viewport = page.getViewport({ scale });
    const raw = document.createElement('canvas');
    raw.width = Math.ceil(viewport.width); raw.height = Math.ceil(viewport.height);
    const ctx = raw.getContext('2d', { willReadFrequently: true });
    await page.render({ canvasContext: ctx, viewport }).promise;
    if (currentGeneration !== generation) return { status: 'stale', words: [] };
    const prepared = prepareImage(raw);
    raw.width = raw.height = 0;
    let best = null;
    try {
      const worker = await getWorker();
      for (const degrees of [0, 90, 180, 270]) {
        if (currentGeneration !== generation) return { status: 'stale', words: [] };
        const image = rotateCanvas(prepared, degrees);
        try {
          const { data } = await worker.recognize(image, { tessedit_pageseg_mode: '3' }, { blocks: true });
          const words = collectWords(data, degrees, prepared.width, prepared.height);
          const score = words.reduce((n, word) => n + Math.max(0, word.confidence * 100 - 25) * Math.min(word.str.length, 12), 0);
          if (!best || score > best.score) best = { words, score, confidence: Number(data.confidence) || 0 };
          if (degrees === 0 && best.confidence >= 55 && words.length >= 3) break;
        } finally { if (image !== prepared) image.width = image.height = 0; }
      }
      return { status: best && best.score >= 20 && best.confidence >= 30 ? 'ready' : 'uncertain', words: best?.words || [] };
    } finally { prepared.width = prepared.height = 0; }
  }

  function getPageWords(page, items, force = false) {
    if (!force && !needsOcr(items)) return Promise.resolve({ status: 'vector', words: [] });
    if (cache.has(page)) return cache.get(page);
    const currentGeneration = generation;
    const pending = queue.then(() => currentGeneration === generation ? analyze(page, currentGeneration) : { status: 'stale', words: [] })
      .catch((error) => {
        console.warn('[WorkbookImageOcr] Analiza skanu nie powiodła się:', error);
        cache.delete(page);
        return { status: 'unavailable', words: [] };
      });
    queue = pending.then(() => undefined);
    cache.set(page, pending);
    return pending;
  }

  function overlapsWords(words, rect) {
    return (words || []).some((word) => word.x < rect.x + rect.w && word.x + word.w > rect.x &&
      word.y < rect.y + rect.h && word.y + word.h > rect.y);
  }

  window.WorkbookImageOcr = { needsOcr, requiresOcr, mapBox, collectWords, overlapsWords, getPageWords,
    clearCache() { generation++; cache = new WeakMap(); imageCache = new WeakMap(); } };
})();
