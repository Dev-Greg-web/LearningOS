(function () {
  function stripDiacritics(str) {
    return (str || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l').replace(/Ł/g, 'L');
  }

  function normalizeText(str, ignoreDiacritics) {
    let s = (str || '').trim().toLowerCase().replace(/\s+/g, ' ');
    if (ignoreDiacritics) s = stripDiacritics(s);
    return s;
  }

  function diffAnswer(expected, actual, ignoreDiacritics) {
    const expNorm = normalizeText(expected, ignoreDiacritics);
    const actNorm = normalizeText(actual, ignoreDiacritics);
    if (expNorm === actNorm) {
      return { exact: true, html: `<span class="text-emerald-300 font-semibold">${expected}</span>` };
    }
    const maxLen = Math.max(expected.length, actual.length);
    let out = '';
    for (let i = 0; i < maxLen; i++) {
      const eCh = expected[i] || '';
      const aCh = actual[i] || '';
      const same = normalizeText(eCh, ignoreDiacritics) === normalizeText(aCh, ignoreDiacritics);
      if (aCh) {
        out += same
          ? `<span class="text-emerald-300">${aCh}</span>`
          : `<span class="bg-red-500/30 text-red-200 underline">${aCh}</span>`;
      }
    }
    return {
      exact: false,
      html: `<div>Twoja: ${out || '<em class="text-gray-500">(pusto)</em>'}</div><div class="text-emerald-300 mt-1">Poprawna: <strong>${expected}</strong></div>`
    };
  }

  window.FlashcardsTyping = { normalizeText, diffAnswer };
})();
