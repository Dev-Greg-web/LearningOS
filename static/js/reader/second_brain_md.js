// Helper Second Brain (.md): YAML frontmatter, ekstrakcja [[wikilinków]], eksport .md i .zip dla Obsidiana
(function () {
  function extractWikilinks(text) {
    const links = [];
    const seen = new Set();
    const re = /\[\[([^\]\r\n]+)\]\]/g;
    let m;
    while ((m = re.exec(String(text || ''))) !== null) {
      const target = m[1].split('|')[0].split('#')[0].trim();
      if (target && !seen.has(target)) {
        seen.add(target);
        links.push(target);
      }
    }
    return links;
  }

  function parseTags(raw) {
    if (Array.isArray(raw)) {
      return [...new Set(raw.map((t) => String(t).replace(/^#+/, '').trim()).filter(Boolean))];
    }
    return [...new Set(
      String(raw || '')
        .split(/[\s,]+/)
        .map((t) => t.replace(/^#+/, '').trim())
        .filter(Boolean)
    )];
  }

  function yamlStr(val) {
    return `"${String(val ?? '').replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r?\n/g, ' ')}"`;
  }

  function buildFrontmatter(note) {
    const type = note.type === 'ciekawostka' ? 'ciekawostka' : 'ksiazka';
    const tags = parseTags(note.tags);
    const links = Array.isArray(note.links) ? note.links : extractWikilinks(note.body || note.note_text || '');
    const pageVal = type === 'ksiazka' && Number(note.page) >= 1 ? Number(note.page) : null;
    const lines = [
      '---',
      `id: ${yamlStr(note.id || `sb_${Date.now()}`)}`,
      `type: ${type}`,
      `source: ${yamlStr(note.source || '')}`,
      `page: ${pageVal === null ? 'null' : pageVal}`,
      tags.length ? 'tags:\n' + tags.map((t) => `  - ${yamlStr(t)}`).join('\n') : 'tags: []',
      links.length ? 'links:\n' + links.map((l) => `  - ${yamlStr(l)}`).join('\n') : 'links: []',
      `created: ${yamlStr(note.created || new Date().toISOString())}`,
      '---',
    ];
    return lines.join('\n');
  }

  function toMarkdown(note) {
    const body = String(note.body || note.note_text || '').trim();
    const quote = String(note.quote || note.highlight_quote || '').trim();
    const sections = [buildFrontmatter(note), ''];
    if (quote) sections.push(`> ${quote.replace(/\r?\n/g, '\n> ')}`, '');
    if (body) sections.push(body, '');
    return sections.join('\n');
  }

  function safeFilename(note, ext = 'md') {
    const base = (note.source || (note.type === 'ciekawostka' ? 'ciekawostka' : 'notatka'))
      .replace(/\.pdf$/i, '')
      .replace(/[^a-zA-Z0-9._-]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 48) || 'notatka';
    const pagePart = note.type === 'ksiazka' && Number(note.page) >= 1 ? `_str${Number(note.page)}` : '';
    const idPart = String(note.id || Date.now()).slice(-6);
    return `${base}${pagePart}_${idPart}.${ext}`;
  }

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadMarkdownFile(note) {
    const md = toMarkdown(note);
    triggerDownload(new Blob([md], { type: 'text/markdown;charset=utf-8' }), safeFilename(note, 'md'));
  }

  // Lekki generator archiwum ZIP (STORE, bez zależności zewnętrznych) dla paczki notatek Obsidiana
  const _crcTable = (() => {
    const t = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      t[i] = c >>> 0;
    }
    return t;
  })();

  function crc32(bytes) {
    let crc = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) crc = _crcTable[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
    return (crc ^ 0xffffffff) >>> 0;
  }

  function buildZipBlob(files) {
    const enc = new TextEncoder();
    const parts = [];
    const central = [];
    let offset = 0;
    for (const f of files) {
      const nameBytes = enc.encode(f.name);
      const dataBytes = typeof f.content === 'string' ? enc.encode(f.content) : new Uint8Array(f.content);
      const crc = crc32(dataBytes);
      const lh = new DataView(new ArrayBuffer(30));
      lh.setUint32(0, 0x04034b50, true);
      lh.setUint16(4, 20, true);
      lh.setUint16(8, 0, true);
      lh.setUint32(14, crc, true);
      lh.setUint32(18, dataBytes.length, true);
      lh.setUint32(22, dataBytes.length, true);
      lh.setUint16(26, nameBytes.length, true);
      parts.push(new Uint8Array(lh.buffer), nameBytes, dataBytes);

      const ch = new DataView(new ArrayBuffer(46));
      ch.setUint32(0, 0x02014b50, true);
      ch.setUint16(4, 20, true);
      ch.setUint16(6, 20, true);
      ch.setUint32(16, crc, true);
      ch.setUint32(20, dataBytes.length, true);
      ch.setUint32(24, dataBytes.length, true);
      ch.setUint16(28, nameBytes.length, true);
      ch.setUint32(42, offset, true);
      central.push(new Uint8Array(ch.buffer), nameBytes);
      offset += 30 + nameBytes.length + dataBytes.length;
    }
    const centralSize = central.reduce((s, b) => s + b.length, 0);
    const eocd = new DataView(new ArrayBuffer(22));
    eocd.setUint32(0, 0x06054b50, true);
    eocd.setUint16(8, files.length, true);
    eocd.setUint16(10, files.length, true);
    eocd.setUint32(12, centralSize, true);
    eocd.setUint32(16, offset, true);
    return new Blob([...parts, ...central, new Uint8Array(eocd.buffer)], { type: 'application/zip' });
  }

  function downloadNotesZip(notes, zipName = 'second_brain_notes.zip') {
    const entries = (notes || []).map((n) => ({
      name: `SecondBrain/${safeFilename(n, 'md')}`,
      content: toMarkdown(n),
    }));
    if (!entries.length) return false;
    triggerDownload(buildZipBlob(entries), zipName);
    return true;
  }

  window.SecondBrainMd = {
    extractWikilinks,
    parseTags,
    buildFrontmatter,
    toMarkdown,
    safeFilename,
    downloadMarkdownFile,
    buildZipBlob,
    downloadNotesZip,
  };
})();
