// System Fiszek 3D z powtórkami interwałowymi (Spaced Repetition) dla Book Reader 3D
(function () {
  let _bookId = null, _bookTitle = 'Book Reader', _cards = [], _deck = [], _idx = 0;
  let _flipped = false, _hardOnly = false, _editingId = null, _pendingImg = '';
  let _reviewed = 0;

  const THEMES = {
    amber: 'from-amber-500/20 to-orange-500/10 border-amber-400/40',
    sky: 'from-sky-500/20 to-indigo-500/10 border-sky-400/40',
    emerald: 'from-emerald-500/20 to-teal-500/10 border-emerald-400/40',
    violet: 'from-violet-500/20 to-fuchsia-500/10 border-violet-400/40',
  };

  const storageKey = (id) => `br_flashcards_${id || 'default'}`;

  function saveCards() {
    try { localStorage.setItem(storageKey(_bookId), JSON.stringify(_cards)); } catch (_) {}
    const cnt = document.getElementById('br-fc-count');
    if (cnt) cnt.textContent = String(_cards.length);
  }

  function loadForBook(bookId, title) {
    _bookId = bookId || 'default';
    _bookTitle = title || 'Book Reader';
    try { _cards = JSON.parse(localStorage.getItem(storageKey(_bookId)) || '[]'); } catch (_) { _cards = []; }
    if (!Array.isArray(_cards)) _cards = [];
    saveCards();
  }

  function buildDeck() {
    _deck = _hardOnly ? _cards.filter((c) => c.lastRating === 'again' || c.lastRating === 'hard') : [..._cards];
    _idx = Math.min(_idx, Math.max(0, _deck.length - 1));
    _flipped = false;
  }

  function renderStudyCard() {
    const cardEl = document.getElementById('br-fc-card-3d');
    const frontEl = document.getElementById('br-fc-front-body');
    const backEl = document.getElementById('br-fc-back-body');
    const imgEl = document.getElementById('br-fc-card-img');
    const metaEl = document.getElementById('br-fc-card-meta');
    const progEl = document.getElementById('br-fc-progress');
    const statsEl = document.getElementById('br-fc-stats');
    const emptyEl = document.getElementById('br-fc-empty');
    const stageEl = document.getElementById('br-fc-stage');

    const hardCount = _cards.filter((c) => c.lastRating === 'again' || c.lastRating === 'hard').length;
    const mastered = _cards.filter((c) => (c.reps || 0) >= 2 && (c.lastRating === 'good' || c.lastRating === 'easy')).length;
    if (statsEl) statsEl.textContent = `Przejrzane: ${_reviewed} · Opanowane: ${mastered} · Trudne: ${hardCount}`;

    if (!_deck.length) {
      emptyEl?.classList.remove('hidden');
      stageEl?.classList.add('hidden');
      if (progEl) progEl.textContent = '0 / 0';
      return;
    }
    emptyEl?.classList.add('hidden');
    stageEl?.classList.remove('hidden');

    const c = _deck[_idx];
    if (cardEl) cardEl.classList.toggle('is-flipped', _flipped);
    const themeCls = THEMES[c.theme || 'amber'] || THEMES.amber;
    document.querySelectorAll('#br-fc-card-3d .wb-fc-face').forEach((f) => {
      f.className = `wb-fc-face ${f.classList.contains('wb-fc-back') ? 'wb-fc-back' : ''} rounded-2xl border bg-gradient-to-br ${themeCls} p-5 flex flex-col justify-between`;
    });
    if (frontEl) frontEl.innerHTML = c.frontHtml || c.front || '';
    if (backEl) backEl.innerHTML = c.backHtml || c.back || '';
    if (imgEl) {
      if (c.image) { imgEl.src = c.image; imgEl.classList.remove('hidden'); }
      else { imgEl.src = ''; imgEl.classList.add('hidden'); }
    }
    if (metaEl) metaEl.textContent = `${_bookTitle} · Str. ${c.page || 1} · Powtórki: ${c.reps || 0}`;
    if (progEl) progEl.textContent = `${_idx + 1} / ${_deck.length}`;
  }

  function rateCard(rating) {
    const c = _deck[_idx];
    if (!c) return;
    _reviewed++;
    c.lastRating = rating;
    c.ease = c.ease || 2.5;
    c.reps = c.reps || 0;
    if (rating === 'again') { c.reps = 0; c.intervalDays = 0; }
    else if (rating === 'hard') { c.reps += 1; c.intervalDays = 1; c.ease = Math.max(1.3, c.ease - 0.15); }
    else if (rating === 'good') { c.reps += 1; c.intervalDays = c.reps === 1 ? 1 : Math.round((c.intervalDays || 1) * c.ease); }
    else { c.reps += 1; c.ease = Math.min(3.0, c.ease + 0.15); c.intervalDays = Math.round(Math.max(2, c.intervalDays || 2) * c.ease * 1.3); }
    c.history = [...(c.history || []).slice(-9), { at: Date.now(), rating }];
    saveCards();
    _flipped = false;
    _idx = (_idx + 1) % _deck.length;
    renderStudyCard();
  }

  async function refreshDeckOptions(selectedId = '') {
    const sel = document.getElementById('br-snip-deck-select');
    if (!sel) return;
    const bookDeckId = `br_${_bookId || 'default'}`;
    let decks = [];
    try {
      const res = await fetch('/api/fiszki/decks');
      if (res.ok) decks = (await res.json()).decks || [];
    } catch (_) {}
    const opts = [`<option value="${bookDeckId}">Book: ${_bookTitle}</option>`];
    decks.forEach((d) => {
      if (d?.id && d.id !== bookDeckId) {
        opts.push(`<option value="${String(d.id).replace(/"/g, '&quot;')}">${String(d.name || d.id).replace(/</g, '&lt;')}</option>`);
      }
    });
    sel.innerHTML = opts.join('');
    if (selectedId && [...sel.options].some((o) => o.value === selectedId)) sel.value = selectedId;
  }

  function openCreateModal(page = 1, imageData = '', existing = null, prefillBack = '') {
    _editingId = existing?.id || null;
    _pendingImg = existing?.image || imageData || '';
    const preview = document.getElementById('br-snip-preview');
    const fInp = document.getElementById('br-snip-front');
    const bInp = document.getElementById('br-snip-back');
    const pageInp = document.getElementById('br-snip-page');
    const themeSel = document.getElementById('br-snip-theme');
    if (preview) {
      if (_pendingImg) { preview.src = _pendingImg; preview.classList.remove('hidden'); }
      else { preview.src = ''; preview.classList.add('hidden'); }
    }
    if (fInp) fInp.innerHTML = existing?.frontHtml || existing?.front || '';
    if (bInp) bInp.innerHTML = existing?.backHtml || existing?.back || prefillBack || '';
    if (pageInp) pageInp.value = String(existing?.page || page || 1);
    if (themeSel) themeSel.value = existing?.theme || 'amber';
    document.getElementById('br-snip-status')?.classList.add('hidden');
    refreshDeckOptions(existing?.deckId || '');
    document.getElementById('br-snip-modal')?.classList.remove('hidden');
  }

  async function saveFromModal() {
    const fEl = document.getElementById('br-snip-front'), bEl = document.getElementById('br-snip-back');
    const front = fEl?.innerText?.trim() || '', back = bEl?.innerText?.trim() || '';
    if (!front || !back) return;
    const page = Number(document.getElementById('br-snip-page')?.value || 1);
    const theme = document.getElementById('br-snip-theme')?.value || 'amber';
    const deckSel = document.getElementById('br-snip-deck-select');
    const deckId = deckSel?.value || `br_${_bookId}`;
    const deckName = deckSel?.selectedOptions?.[0]?.textContent || `Book: ${_bookTitle}`;
    const payload = {
      id: _editingId || `fc_${Date.now()}`, bookId: _bookId, deckId, page, theme, image: _pendingImg,
      front, back, frontHtml: fEl.innerHTML, backHtml: bEl.innerHTML,
      reps: 0, ease: 2.5, intervalDays: 0, lastRating: '', history: [],
    };
    const existingIdx = _cards.findIndex((c) => c.id === payload.id);
    if (existingIdx >= 0) _cards[existingIdx] = { ..._cards[existingIdx], ...payload };
    else _cards.push(payload);
    saveCards();
    await fetch('/api/fiszki/decks', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: deckId, name: deckName, cards: [{ front, back }] }),
    }).catch(() => {});
    document.getElementById('br-snip-modal')?.classList.add('hidden');
    if (!document.getElementById('br-fc-study-modal')?.classList.contains('hidden')) { buildDeck(); renderStudyCard(); }
  }

  function bindEvents() {
    const modal = document.getElementById('br-fc-study-modal');
    if (!modal || modal.dataset.fcBound === '1') return;
    modal.dataset.fcBound = '1';

    document.getElementById('br-fc-open-btn')?.addEventListener('click', () => { buildDeck(); renderStudyCard(); modal.classList.remove('hidden'); });
    document.getElementById('br-fc-close-btn')?.addEventListener('click', () => modal.classList.add('hidden'));
    document.getElementById('br-fc-new-btn')?.addEventListener('click', () => {
      const p = Number(document.getElementById('br-overlay-right')?.dataset.page || document.getElementById('br-overlay-left')?.dataset.page || 1);
      openCreateModal(p, '');
    });
    document.getElementById('br-fc-edit-btn')?.addEventListener('click', () => { if (_deck[_idx]) openCreateModal(_deck[_idx].page, '', _deck[_idx]); });
    document.getElementById('br-fc-del-btn')?.addEventListener('click', () => {
      const cur = _deck[_idx];
      if (!cur || !confirm('Usunąć tę fiszkę?')) return;
      _cards = _cards.filter((c) => c.id !== cur.id);
      saveCards(); buildDeck(); renderStudyCard();
    });
    document.getElementById('br-fc-flip-btn')?.addEventListener('click', () => { _flipped = !_flipped; renderStudyCard(); });
    document.getElementById('br-fc-card-3d')?.addEventListener('click', () => { _flipped = !_flipped; renderStudyCard(); });
    document.getElementById('br-fc-prev-btn')?.addEventListener('click', () => { if (_deck.length) { _idx = (_idx - 1 + _deck.length) % _deck.length; _flipped = false; renderStudyCard(); } });
    document.getElementById('br-fc-next-btn')?.addEventListener('click', () => { if (_deck.length) { _idx = (_idx + 1) % _deck.length; _flipped = false; renderStudyCard(); } });
    document.getElementById('br-fc-shuffle-btn')?.addEventListener('click', () => { _deck.sort(() => Math.random() - 0.5); _idx = 0; _flipped = false; renderStudyCard(); });
    document.getElementById('br-fc-hard-btn')?.addEventListener('click', (e) => {
      _hardOnly = !_hardOnly;
      e.currentTarget.classList.toggle('wb-active', _hardOnly);
      buildDeck(); renderStudyCard();
    });
    modal.querySelectorAll('[data-fc-rate]').forEach((b) => b.addEventListener('click', () => rateCard(b.dataset.fcRate)));
    document.getElementById('br-snip-img-input')?.addEventListener('change', (e) => {
      const f = e.target.files?.[0]; if (!f) return;
      const r = new FileReader();
      r.onload = () => { _pendingImg = String(r.result || ''); const p = document.getElementById('br-snip-preview'); if (p) { p.src = _pendingImg; p.classList.remove('hidden'); } };
      r.readAsDataURL(f);
    });
    document.querySelectorAll('[data-snip-cmd]').forEach((b) => b.addEventListener('click', () => { try { document.execCommand(b.dataset.snipCmd, false, null); } catch (_) {} }));
    document.getElementById('br-snip-save-btn')?.addEventListener('click', saveFromModal);
    document.getElementById('br-snip-close-btn')?.addEventListener('click', () => document.getElementById('br-snip-modal')?.classList.add('hidden'));
  }

  window.WorkbookFlashcards = { loadForBook, openCreateModal, bindEvents, rateCard, getCards: () => _cards };
})();
