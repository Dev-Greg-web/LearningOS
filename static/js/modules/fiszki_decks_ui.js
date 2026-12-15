/* Fiszki Deck List, CSV Import & Prompt Modal UI */
(function () {
  function $(id) {
    return document.getElementById(id);
  }

  function showImportFeedback(ok, msg) {
    const el = $('fiszki-import-feedback');
    if (!el) return;
    el.className = ok
      ? 'rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-3 py-2 text-[11px] text-emerald-300 leading-relaxed'
      : 'rounded-lg border border-red-400/40 bg-red-500/10 px-3 py-2 text-[11px] text-red-300 leading-relaxed';
    el.textContent = msg;
    el.classList.remove('hidden');
  }

  async function copyToClipboard(text, btn, originalLabel) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    if (btn) {
      const span = btn.querySelector('span') || btn;
      span.textContent = '✓ Skopiowano!';
      setTimeout(() => { span.textContent = originalLabel; }, 1600);
    }
  }

  function renderDeckList(onSelectOrDelete) {
    const listEl = $('fiszki-deck-list');
    const eng = window.FiszkiEngine;
    if (!listEl || !eng) return;
    listEl.innerHTML = '';

    eng.decks.forEach((deck) => {
      const active = deck.id === eng.activeDeckId;
      const row = document.createElement('div');
      row.className = active
        ? 'flex items-center justify-between gap-2 rounded-xl border border-amber-400/50 bg-amber-500/15 px-3 py-2 cursor-pointer'
        : 'flex items-center justify-between gap-2 rounded-xl border hairline bg-white/[0.03] px-3 py-2 cursor-pointer hover:border-purple-400/40';
      row.innerHTML = `
        <div class="min-w-0 flex-1">
          <div class="text-xs font-semibold text-ink truncate">${escapeHtml(deck.name)}</div>
          <div class="text-[10px] text-muted">${deck.cards.length} słówek${deck.builtin ? ' · Wbudowana' : ''}</div>
        </div>
        ${deck.builtin ? '' : `<button type="button" data-del-deck="${escapeHtml(deck.id)}" title="Usuń talię" class="text-muted hover:text-red-400 p-1"><i data-lucide="trash-2" class="h-3.5 w-3.5"></i></button>`}
      `;
      row.addEventListener('click', (e) => {
        const delBtn = e.target.closest('[data-del-deck]');
        if (delBtn) {
          e.stopPropagation();
          eng.decks = window.FiszkiCsv.deleteDeck(delBtn.dataset.delDeck);
          if (eng.activeDeckId === delBtn.dataset.delDeck) {
            eng.selectDeck(eng.decks[0]?.id || '');
          }
          onSelectOrDelete();
          return;
        }
        eng.selectDeck(deck.id);
        onSelectOrDelete();
      });
      listEl.appendChild(row);
    });
    const activeDeck = eng.getActiveDeck();
    if ($('fiszki-deck-count-pill')) {
      $('fiszki-deck-count-pill').textContent = `${activeDeck ? activeDeck.cards.length : 0} słówek`;
    }
    refreshIcons();
  }

  function bindDeckAndModalEvents(onUpdate) {
    const eng = window.FiszkiEngine;
    if ($('fiszki-ai-prompt-preview')) {
      $('fiszki-ai-prompt-preview').textContent = window.FiszkiCsv.AI_CSV_PROMPT_TEMPLATE;
    }

    $('fiszki-csv-file-input')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const text = await file.text();
      const res = window.FiszkiCsv.addDeckFromCsv(file.name.replace(/\.csv$/i, ''), text);
      e.target.value = '';
      if (!res.ok) return showImportFeedback(false, res.error);
      eng.decks = res.decks;
      eng.selectDeck(res.deck.id);
      showImportFeedback(true, `Zaimportowano talię „${res.deck.name}” (${res.deck.cards.length} fiszek).`);
      onUpdate();
    });

    const openModal = () => $('fiszki-prompt-modal')?.classList.remove('hidden');
    const closeModal = () => $('fiszki-prompt-modal')?.classList.add('hidden');
    $('fiszki-open-prompt-btn')?.addEventListener('click', openModal);
    $('fiszki-paste-csv-btn')?.addEventListener('click', openModal);
    $('fiszki-close-prompt-modal-btn')?.addEventListener('click', closeModal);
    $('fiszki-cancel-paste-btn')?.addEventListener('click', closeModal);
    $('fiszki-copy-ai-prompt-btn')?.addEventListener('click', (e) => {
      copyToClipboard(window.FiszkiCsv.AI_CSV_PROMPT_TEMPLATE, e.currentTarget, 'Kopiuj prompt do AI');
    });

    $('fiszki-import-paste-btn')?.addEventListener('click', () => {
      const errEl = $('fiszki-paste-error');
      const res = window.FiszkiCsv.addDeckFromCsv($('fiszki-paste-deck-name').value, $('fiszki-paste-csv-text').value);
      if (!res.ok) {
        errEl.textContent = res.error;
        errEl.classList.remove('hidden');
        return;
      }
      errEl.classList.add('hidden');
      $('fiszki-paste-deck-name').value = '';
      $('fiszki-paste-csv-text').value = '';
      eng.decks = res.decks;
      eng.selectDeck(res.deck.id);
      closeModal();
      showImportFeedback(true, `Dodano talię „${res.deck.name}” (${res.deck.cards.length} fiszek).`);
      onUpdate();
    });
  }

  window.FiszkiDecksUI = {
    copyToClipboard,
    renderDeckList,
    bindDeckAndModalEvents,
  };
})();
