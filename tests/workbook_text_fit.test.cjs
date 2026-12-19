const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');

function makeBrowser() {
  const ctx = {
    font: '400 12px sans-serif', letterSpacing: '0px',
    measureText(text) {
      const px = Number(this.font.match(/[\d.]+px/)?.[0]) || 12;
      return { width: Array.from(String(text)).length * px * 0.53, actualBoundingBoxAscent: px * 0.76, actualBoundingBoxDescent: px * 0.24 };
    },
  };
  const overlay = { dataset: { page: '1' }, clientWidth: 1000, clientHeight: 700 };
  const document = {
    createElement: () => ({ getContext: () => ctx }),
    getElementById: (id) => id === 'br-overlay-right' ? overlay : null,
    querySelectorAll: () => [],
  };
  const window = {};
  const sandbox = { window, document, console, Intl, setTimeout, clearTimeout };
  vm.createContext(sandbox);
  const load = (file) => vm.runInContext(fs.readFileSync(path.join(root, file), 'utf8'), sandbox, { filename: file });
  load('static/js/reader/workbook_smart_fit.js');
  load('static/js/reader/workbook_typography.js');
  return { window, document, overlay, ctx, load };
}

test('dopasowuje krótką odpowiedź bez niepotrzebnej zmiany rozmiaru', () => {
  const { window } = makeBrowser();
  const item = { text: 'Tak.', x: 8, maxWidth: 35, lineMode: 'lines', fitMode: 'fit-width', fontSize: 18 };
  const layout = window.WorkbookTypography.fitTextLayout(item, 1000, 700);
  assert.equal(layout.fontPx, 18);
  assert.equal(layout.overflow, false);
});

test('dopasowuje długie i wielowierszowe polskie odpowiedzi do szerokości', () => {
  const { window } = makeBrowser();
  const item = { text: 'Zażółć gęślą jaźń — odpowiedź długa\nDrugi wiersz z diakrytykami: ąćęłńóśźż', x: 8, maxWidth: 22, lineMode: 'lines', fitMode: 'fit-width', fontSize: 30, letterSpacing: 0.4 };
  const layout = window.WorkbookTypography.fitTextLayout(item, 1000, 700);
  assert.ok(layout.fontPx < 30);
  assert.ok(layout.lines.length >= 3);
  assert.equal(layout.overflow, false);
});

test('zmniejsza czcionkę, aby wielowierszowy tekst zmieścił się w polu', () => {
  const { window } = makeBrowser();
  const item = { text: 'Pierwsze zdanie, które jest dość długie i zawiera polskie znaki.\nDrugie zdanie. '.repeat(3), x: 10, w: 42, h: 16, lineMode: 'area', fitMode: 'fit-area', fontSize: 28, minFontSize: 8 };
  const layout = window.WorkbookTypography.fitTextLayout(item, 900, 1000);
  assert.ok(layout.fontPx < 28);
  assert.ok(layout.contentH + 2 * layout.padPx <= layout.areaH + 0.6);
  assert.equal(layout.overflow, false);
});

test('sygnalizuje przepełnienie przy minimalnym rozmiarze i obsługuje pusty tekst', () => {
  const { window } = makeBrowser();
  const tooSmall = window.WorkbookTypography.fitTextLayout({ text: 'Odpowiedź '.repeat(120), x: 5, w: 12, h: 2, lineMode: 'area', fitMode: 'fit-area', fontSize: 26, minFontSize: 8 }, 700, 700);
  assert.equal(tooSmall.overflow, true);
  const empty = window.WorkbookTypography.fitTextLayout({ text: '', x: 5, lineMode: 'lines', fontSize: 12 }, 700, 700);
  assert.deepEqual(Array.from(empty.lines), ['']);
  assert.equal(empty.overflow, false);
});

test('odrzuca nieprawidłowe wymiary strony', () => {
  const { window } = makeBrowser();
  assert.throws(() => window.WorkbookTypography.fitTextLayout({ text: 'x' }, 0, 700), { name: 'RangeError' });
});

test('normalizuje rotowane współrzędne PDF do widocznej strony', () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_pdf_geometry.js');
  const result = window.WorkbookPdfGeometry.normalizeTextItems({ items: [{ str: 'tekst', transform: [0, 10, 10, 0, 30, 20], width: 20, height: 10 }] }, { width: 100, height: 200, rotation: 90, transform: [1, 0, 0, 1, 0, 0] });
  assert.equal(result.items[0].x, 30);
  assert.equal(result.items[0].y, 10);
  assert.equal(result.items[0].w, 10);
  assert.equal(result.items[0].h, 10);
});

test('nie umieszcza odpowiedzi na istniejącym tekście PDF', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/book_pdf_snap.js');
  const page = {
    getViewport: () => ({ width: 1000, height: 700, rotation: 0, transform: [1, 0, 0, -1, 0, 700] }),
    getTextContent: async () => ({ items: [{ str: 'Wydrukowany tekst', transform: [1, 0, 0, 12, 100, 100], width: 160, height: 12 }] }),
  };
  const doc = { numPages: 1, getPage: async () => page };
  window.BookPageFlip3D = { getPdfDoc: () => doc };
  const item = await window.BookPdfSnap.createSmartTextItem({ id: 'test', page: 1, canvasId: 'missing', rect: { left: 0, top: 0, width: 1000, height: 700 }, clientX: 150, clientY: 599, x: 15, y: 85, textMode: 'lines', fontSize: 14, color: '#111', layer: 'solution' });
  assert.equal(item, null);
});

test('wykrywa puste pole z PDF.js, a istniejący tekst traktuje jako zajęty', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/workbook_line_fit.js');
  const page = {
    getViewport: () => ({ width: 1000, height: 700, transform: [1, 0, 0, -1, 0, 700] }),
    getTextContent: async () => ({ items: [
      { str: '___________', transform: [1, 0, 0, 12, 100, 100], width: 420, height: 12 },
      { str: 'Treść zadania', transform: [1, 0, 0, 12, 100, 180], width: 120, height: 12 },
    ] }),
  };
  const doc = { numPages: 1, getPage: async () => page };
  window.BookPageFlip3D = { getPdfDoc: () => doc };
  const blank = await window.WorkbookLineFit.detectLineSlot(1, null, 15, 85.5);
  const text = await window.WorkbookLineFit.detectLineSlot(1, null, 12, 74);
  assert.equal(blank.source, 'pdf-blank');
  assert.ok(blank.confidence >= 0.9);
  assert.equal(text, null);
});

test('wykrywa lekko przekrzywioną linię na obrazie strony', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  window.WorkbookImageOcr.getPageWords = async () => ({ status: 'ready', words: [] });
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/workbook_line_fit.js');
  const page = { getViewport: () => ({ width: 500, height: 700, transform: [1, 0, 0, -1, 0, 700] }), getTextContent: async () => ({ items: [] }) };
  window.BookPageFlip3D = { getPdfDoc: () => ({ numPages: 1, getPage: async () => page }) };
  const canvas = {
    width: 500, height: 700,
    getContext: () => ({ getImageData(left, top, width, height) {
      const data = new Uint8ClampedArray(width * height * 4).fill(255);
      for (let y = top; y < top + height; y++) for (let x = left; x < left + width; x++) {
        if (x > 60 && x < 440 && Math.abs(y - (350 + 0.04 * (x - 250))) <= 1) data.fill(0, ((y - top) * width + x - left) * 4, ((y - top) * width + x - left) * 4 + 3);
      }
      return { data };
    } }),
  };
  const result = await window.WorkbookLineFit.detectLineSlot(1, canvas, 50, 50);
  assert.equal(result.source, 'scan-line');
  assert.ok(result.confidence >= 0.62);
  assert.ok(Math.abs(result.rotation) <= 6);
});

test('nie uznaje krótkich kresek drukowanych liter za puste pole', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  window.WorkbookImageOcr.getPageWords = async () => ({ status: 'ready', words: [] });
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/workbook_line_fit.js');
  const page = { getViewport: () => ({ width: 500, height: 700, transform: [1, 0, 0, -1, 0, 700] }), getTextContent: async () => ({ items: [] }) };
  window.BookPageFlip3D = { getPdfDoc: () => ({ numPages: 1, getPage: async () => page }) };
  const canvas = {
    width: 500, height: 700,
    getContext: () => ({ getImageData(left, top, width, height) {
      const data = new Uint8ClampedArray(width * height * 4).fill(255);
      for (let letter = 0; letter < 7; letter++) for (let dx = 0; dx < 6; dx++) for (let dy = 0; dy < 2; dy++) {
        const x = 218 + letter * 10 + dx, y = 349 + dy;
        if (x >= left && x < left + width && y >= top && y < top + height) data.fill(0, ((y - top) * width + x - left) * 4, ((y - top) * width + x - left) * 4 + 3);
      }
      return { data };
    } }),
  };
  const result = await window.WorkbookLineFit.detectLineSlot(1, canvas, 50, 50);
  assert.notEqual(result.source, 'scan-line');
  assert.ok(result.confidence < 0.62);
});

test('mapuje prostokąty OCR po obrocie do oryginalnej strony', () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  const { mapBox } = window.WorkbookImageOcr;
  const box = { x0: 10, y0: 20, x1: 30, y1: 40 };
  assert.deepEqual({ ...mapBox(box, 0, 100, 200) }, { x: 10, y: 10, w: 20, h: 10 });
  assert.deepEqual({ ...mapBox(box, 90, 100, 200) }, { x: 20, y: 85, w: 20, h: 10 });
  assert.deepEqual({ ...mapBox(box, 180, 100, 200) }, { x: 70, y: 80, w: 20, h: 10 });
  assert.deepEqual({ ...mapBox(box, 270, 100, 200) }, { x: 60, y: 5, w: 20, h: 10 });
});

test('odrzuca niepewne OCR i chroni rozpoznane słowa', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/workbook_line_fit.js');
  const page = { getViewport: () => ({ width: 500, height: 700, transform: [1, 0, 0, -1, 0, 700] }), getTextContent: async () => ({ items: [] }) };
  const doc = { numPages: 1, getPage: async () => page };
  window.BookPageFlip3D = { getPdfDoc: () => doc };
  window.WorkbookImageOcr.getPageWords = async () => ({ status: 'uncertain', words: [] });
  assert.equal((await window.WorkbookLineFit.detectLineSlot(1, null, 20, 30)).source, 'ocr-unavailable');
  window.WorkbookImageOcr.getPageWords = async () => ({ status: 'ready', words: [{ x: 10, y: 20, w: 30, h: 20 }] });
  assert.equal(await window.WorkbookLineFit.detectLineSlot(1, null, 20, 30), null);
});

test('sprawdza obrazy w mieszanym PDF mimo obecności tekstu wektorowego', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  window.pdfjsLib = { OPS: { paintImageXObject: 85, showText: 44 } };
  const items = [{ str: 'Długi nagłówek dokumentu z opisem', y: 5, h: 3 }, { str: 'Numer zadania', y: 35, h: 3 }];
  assert.equal(window.WorkbookImageOcr.needsOcr(items), false);
  assert.equal(await window.WorkbookImageOcr.requiresOcr({ getOperatorList: async () => ({ fnArray: [44, 85] }) }, items), true);
  assert.equal(await window.WorkbookImageOcr.requiresOcr({ getOperatorList: async () => ({ fnArray: [44] }) }, items), false);
});

test('nie przyciąga odpowiedzi do wektorowej linii zasłaniającej słowo ze skanu', async () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/workbook_image_ocr.js');
  load('static/js/reader/workbook_pdf_geometry.js');
  load('static/js/reader/workbook_line_fit.js');
  const page = {
    getViewport: () => ({ width: 1000, height: 700, transform: [1, 0, 0, -1, 0, 700] }),
    getTextContent: async () => ({ items: [{ str: '___________', transform: [1, 0, 0, 12, 100, 100], width: 420, height: 12 }] }),
  };
  const doc = { numPages: 1, getPage: async () => page };
  window.BookPageFlip3D = { getPdfDoc: () => doc };
  window.WorkbookImageOcr.getPageWords = async () => ({ status: 'ready', words: [{ x: 25, y: 84, w: 5, h: 2 }] });
  assert.notEqual((await window.WorkbookLineFit.detectLineSlot(1, null, 15, 85.5))?.source, 'pdf-blank');
});

test('wersjonuje cache PDF po pliku, a nie po zmienianym postępie czytania', () => {
  const { window, load } = makeBrowser();
  load('static/js/reader/pdf_bridge.js');
  const first = window.BookPdfBridge.getCacheKey({ id: 'b1', file_url: '/api/books/b1/file', file_hash: 'sha-a', file_size: 40, updated_at: 'page-1' });
  const afterProgress = window.BookPdfBridge.getCacheKey({ id: 'b1', file_url: '/api/books/b1/file', file_hash: 'sha-a', file_size: 40, updated_at: 'page-2' });
  const replacement = window.BookPdfBridge.getCacheKey({ id: 'b1', file_url: '/api/books/b1/file', file_hash: 'sha-b', file_size: 40, updated_at: 'page-2' });
  assert.equal(first, afterProgress);
  assert.notEqual(first, replacement);
});
