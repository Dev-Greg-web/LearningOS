/* Fiszki Standard 3D Flip UI, TTS Integration & Keyboard Controller */
(function () {
  let bound = false;
  let timerInterval = null;
  let lastAutoKey = '';

  function $(id) {
    return document.getElementById(id);
  }

  function speakCurrentWord(speed = 1.0) {
    const eng = window.FiszkiEngine;
    let card = null;
    if (eng.mode === 'standard') card = eng.getCurrentStandardCard();
    else if (eng.shockStage === 1) card = eng.getCurrentTriageCard();
    else if (eng.shockStage === 3) card = eng.getCurrentSprintCard();
    if (card) window.FiszkiTts?.speak(card.word, speed);
  }

  function renderTopToggles() {
    const eng = window.FiszkiEngine;
    const tts = window.FiszkiTts;
    document.querySelectorAll('.fiszki-voice-btn').forEach((btn) => {
      const active = tts && btn.dataset.fiszkiVoice === tts.getVoice();
      btn.className = active
        ? 'fiszki-voice-btn ui-smooth rounded-full px-2.5 py-1 text-[11px] font-semibold bg-amber-500/20 text-amber-300 border border-amber-400/40'
        : 'fiszki-voice-btn ui-smooth rounded-full px-2.5 py-1 text-[11px] font-medium text-muted hover:text-ink border border-transparent';
    });
    const autoBtn = $('fiszki-autoplay-btn');
    if (autoBtn && tts) {
      const on = tts.getAutoPlay();
      autoBtn.className = on
        ? 'rounded-full px-3 py-1.5 text-[11px] font-semibold inline-flex items-center gap-1.5 bg-emerald-500/20 text-emerald-300 border border-emerald-400/45'
        : 'cosmic-btn-glass rounded-full px-3 py-1.5 text-[11px] font-semibold inline-flex items-center gap-1.5';
      autoBtn.innerHTML = `<span>🔊 Auto-wymowa: ${on ? 'ON' : 'OFF'}</span>`;
    }
    document.querySelectorAll('.fiszki-dir-btn').forEach((btn) => {
      const active = btn.dataset.fiszkiDir === eng.direction;
      btn.className = active
        ? 'fiszki-dir-btn ui-smooth rounded-full px-3 py-1 text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-400/40'
        : 'fiszki-dir-btn ui-smooth rounded-full px-3 py-1 text-xs font-medium text-muted hover:text-ink border border-transparent';
    });
    document.querySelectorAll('.fiszki-mode-btn').forEach((btn) => {
      const active = btn.dataset.fiszkiMode === eng.mode;
      btn.className = active
        ? 'fiszki-mode-btn ui-smooth rounded-full px-3.5 py-1.5 text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-400/40 inline-flex items-center gap-1.5'
        : 'fiszki-mode-btn ui-smooth rounded-full px-3.5 py-1.5 text-xs font-medium text-muted hover:text-ink border border-transparent inline-flex items-center gap-1.5';
    });
    $('fiszki-standard-view')?.classList.toggle('hidden', eng.mode !== 'standard');
    $('fiszki-shock-view')?.classList.toggle('hidden', eng.mode !== 'shock');
  }

  function renderStandardMode() {
    const eng = window.FiszkiEngine;
    const card = eng.getCurrentStandardCard();
    const isEnPl = eng.direction === 'en-pl';

    $('std-direction-badge').textContent = isEnPl ? 'EN → PL' : 'PL → EN';
    $('std-known-count').textContent = String(eng.stdKnownCount);
    $('std-repeat-count').textContent = String(eng.stdRepeatCount);
    if ($('std-undo-btn')) $('std-undo-btn').disabled = eng.stdHistory.length === 0;

    const finished = eng.stdFinished || !card;
    $('std-card-stage')?.classList.toggle('hidden', finished);
    $('std-controls-row')?.classList.toggle('hidden', finished);
    $('std-summary-card')?.classList.toggle('hidden', !finished);

    if (finished) {
      const total = eng.stdQueue.length;
      const reviewCards = eng.getStandardReviewCards();
      const fullCount = eng.getActiveDeck()?.cards.length || total;
      const pct = total > 0 ? Math.round((eng.stdKnownCount / total) * 100) : 100;

      $('std-progress-badge').textContent = `${total} / ${total}`;
      $('std-summary-stats').textContent = `Umiem: ${eng.stdKnownCount} · Do powtórki: ${reviewCards.length} · Przerobione: ${total}`;
      if ($('std-summary-pct-label')) $('std-summary-pct-label').textContent = `${pct}% opanowanych`;
      if ($('std-summary-total-label')) $('std-summary-total-label').textContent = `${total} kart w rundzie`;
      if ($('std-summary-bar')) $('std-summary-bar').style.width = `${pct}%`;

      const badge = $('std-summary-badge');
      const title = $('std-summary-title');
      if (reviewCards.length === 0) {
        if (badge) badge.innerHTML = '<span>Wszystko opanowane! 🎉</span>';
        if (title) title.textContent = 'Zestaw opanowany w 100%';
      } else {
        if (badge) badge.innerHTML = '<span>Podsumowanie rundy</span>';
        if (title) title.textContent = `Zostało ${reviewCards.length} do powtórki`;
      }

      const missedWrap = $('std-missed-wrap');
      const missedList = $('std-missed-list');
      if (missedWrap && missedList) {
        missedWrap.classList.toggle('hidden', reviewCards.length === 0);
        missedList.innerHTML = reviewCards
          .map((c) => `<span class="val-badge text-[11px] text-amber-200">${escapeHtml(c.word)} — ${escapeHtml(c.translation_pl)}</span>`)
          .join('');
      }

      const repeatBtn = $('std-repeat-review-btn');
      if (repeatBtn) {
        repeatBtn.classList.toggle('hidden', reviewCards.length === 0);
        repeatBtn.textContent = `Powtórz tylko zaznaczone do powtórki (${reviewCards.length})`;
      }
      if ($('std-summary-restart-btn')) {
        $('std-summary-restart-btn').textContent = `Powtórz całość od nowa (${fullCount})`;
      }
      if ($('std-shuffle-toggle')) $('std-shuffle-toggle').checked = eng.stdShuffle;
      return;
    }

    $('std-progress-badge').textContent = `${Math.min(eng.stdIndex + 1, eng.stdQueue.length)} / ${eng.stdQueue.length}`;
    $('std-flip-card')?.classList.toggle('is-flipped', eng.isFlipped);
    if ($('std-flip-btn')) $('std-flip-btn').disabled = false;

    if (isEnPl) {
      $('std-front-tag').textContent = 'Słówko EN';
      $('std-front-main').textContent = card.word;
      $('std-front-sub').textContent = card.phonetic || '';
      $('fiszki-tts-btn')?.classList.remove('hidden');
      $('fiszki-tts-slow-btn')?.classList.remove('hidden');
      $('std-back-tag').textContent = 'Tłumaczenie PL';
      $('std-back-main').textContent = card.translation_pl;
      $('std-back-phonetic').textContent = card.phonetic || '';
    } else {
      $('std-front-tag').textContent = 'Znaczenie PL (Active Recall)';
      $('std-front-main').textContent = card.translation_pl;
      $('std-front-sub').textContent = card.usage_tip_pl ? `Kiedy użyć: ${card.usage_tip_pl}` : '';
      $('fiszki-tts-btn')?.classList.add('hidden');
      $('fiszki-tts-slow-btn')?.classList.add('hidden');
      $('std-back-tag').textContent = 'Słówko EN';
      $('std-back-main').textContent = card.word;
      $('std-back-phonetic').textContent = card.phonetic || '';
    }

    $('std-back-tip').textContent = card.usage_tip_pl ? `Kiedy użyć: ${card.usage_tip_pl}` : 'Brak dodatkowej wskazówki.';
    $('std-back-ex-en').textContent = card.example_en || '';
    $('std-back-ex-pl').textContent = card.example_pl || '';
    $('std-back-hint').textContent = card.hint_pl ? `💡 Skojarzenie: ${card.hint_pl}` : '';

    const hintBox = $('std-hint-box');
    if (hintBox) {
      hintBox.textContent = card.hint_pl ? `💡 ${card.hint_pl}` : 'Brak podpowiedzi dla tej fiszki.';
      hintBox.classList.toggle('hidden', !eng.showHint);
    }

    if (window.FiszkiTts?.getAutoPlay() && eng.mode === 'standard') {
      const key = `${eng.activeDeckId}:${eng.stdIndex}:${eng.direction}:${eng.isFlipped ? 'B' : 'F'}`;
      if (key !== lastAutoKey) {
        const shouldSpeak = (isEnPl && !eng.isFlipped) || (!isEnPl && eng.isFlipped);
        if (shouldSpeak) {
          lastAutoKey = key;
          window.FiszkiTts.speak(card.word, 1.0);
        }
      }
    }
  }

  function snapRenderStandard() {
    const cardEl = $('std-flip-card');
    if (cardEl && cardEl.classList.contains('is-flipped')) {
      cardEl.style.transition = 'none';
      cardEl.classList.remove('is-flipped');
      void cardEl.offsetWidth;
      renderStandardMode();
      requestAnimationFrame(() => { cardEl.style.transition = ''; });
    } else {
      renderStandardMode();
    }
  }

  function renderAll() {
    window.FiszkiDecksUI?.renderDeckList(renderAll);
    renderTopToggles();
    renderStandardMode();
    window.FiszkiShockUI?.renderShockMode();
  }

  function bindEvents() {
    if (bound) return;
    bound = true;
    const eng = window.FiszkiEngine;

    window.FiszkiDecksUI?.bindDeckAndModalEvents(renderAll);

    document.querySelectorAll('.fiszki-voice-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        window.FiszkiTts?.setVoice(btn.dataset.fiszkiVoice);
        renderTopToggles();
        speakCurrentWord(1.0);
      });
    });
    $('fiszki-autoplay-btn')?.addEventListener('click', () => {
      window.FiszkiTts?.toggleAutoPlay();
      lastAutoKey = '';
      renderTopToggles();
    });
    document.querySelectorAll('.fiszki-dir-btn').forEach((btn) => {
      btn.addEventListener('click', () => { eng.setDirection(btn.dataset.fiszkiDir); snapRenderStandard(); renderTopToggles(); });
    });
    document.querySelectorAll('.fiszki-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => { eng.setMode(btn.dataset.fiszkiMode); renderAll(); });
    });

    $('std-flip-card')?.addEventListener('click', (e) => {
      if (e.target.closest('button')) return;
      eng.flipCard();
      renderStandardMode();
    });
    $('std-flip-btn')?.addEventListener('click', () => { eng.flipCard(); renderStandardMode(); });
    $('std-hint-btn')?.addEventListener('click', (e) => { e.stopPropagation(); eng.toggleHint(); renderStandardMode(); });
    $('fiszki-tts-btn')?.addEventListener('click', (e) => { e.stopPropagation(); speakCurrentWord(1.0); });
    $('fiszki-tts-slow-btn')?.addEventListener('click', (e) => { e.stopPropagation(); speakCurrentWord(0.75); });
    $('fiszki-tts-back-word-btn')?.addEventListener('click', (e) => { e.stopPropagation(); speakCurrentWord(1.0); });
    $('fiszki-tts-back-slow-btn')?.addEventListener('click', (e) => { e.stopPropagation(); speakCurrentWord(0.75); });
    $('fiszki-tts-example-btn')?.addEventListener('click', (e) => {
      e.stopPropagation();
      const c = eng.getCurrentStandardCard();
      if (c?.example_en) window.FiszkiTts?.speak(c.example_en, 1.0);
    });
    $('std-undo-btn')?.addEventListener('click', () => { if (eng.undoStandard()) snapRenderStandard(); });
    $('std-known-btn')?.addEventListener('click', () => { eng.markStandardKnown(); snapRenderStandard(); });
    $('std-repeat-btn')?.addEventListener('click', () => { eng.markStandardRepeat(); snapRenderStandard(); });
    $('std-restart-btn')?.addEventListener('click', () => { eng.initStandard(); snapRenderStandard(); });
    $('std-repeat-review-btn')?.addEventListener('click', () => { eng.restartStandardNeedsReview(); snapRenderStandard(); });
    $('std-summary-restart-btn')?.addEventListener('click', () => { eng.initStandard(); snapRenderStandard(); });
    $('std-flip-restart-btn')?.addEventListener('click', () => { eng.flipDirectionAndRestart(); snapRenderStandard(); renderTopToggles(); });
    $('std-shuffle-toggle')?.addEventListener('change', (e) => { eng.stdShuffle = Boolean(e.target.checked); });
    $('std-summary-shock-btn')?.addEventListener('click', () => { eng.setMode('shock'); eng.initShock(); renderAll(); });

    window.FiszkiShockUI?.bindShockEvents(window.FiszkiDecksUI?.copyToClipboard);

    if (!timerInterval) {
      timerInterval = setInterval(() => {
        if (eng.timerRunning) {
          eng.tickTimer();
          if ($('shock-timer-display') && window.FiszkiShockUI) {
            $('shock-timer-display').textContent = window.FiszkiShockUI.formatTimer(eng.timerSeconds);
          }
        }
      }, 1000);
    }

    document.addEventListener('keydown', (e) => {
      const container = $('os-module-fiszki');
      if (!container || container.classList.contains('hidden')) return;
      if (!$('fiszki-prompt-modal')?.classList.contains('hidden')) return;
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;

      if (e.key.toLowerCase() === 'r') {
        e.preventDefault();
        speakCurrentWord(1.0);
        return;
      }

      if (e.key === 'Backspace' || e.key.toLowerCase() === 'z' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (eng.mode === 'standard' && eng.undoStandard()) snapRenderStandard();
        else if (eng.mode === 'shock' && eng.shockStage === 1 && eng.undoTriage()) window.FiszkiShockUI?.renderShockMode();
        else if (eng.mode === 'shock' && eng.shockStage === 3 && eng.undoSprint()) window.FiszkiShockUI?.renderShockMode();
        return;
      }

      if (eng.mode === 'standard' && !eng.stdFinished) {
        if (e.code === 'Space') { e.preventDefault(); eng.flipCard(); renderStandardMode(); }
        else if (e.key === '1' || e.key === 'ArrowLeft') { e.preventDefault(); eng.markStandardRepeat(); snapRenderStandard(); }
        else if (e.key === '2' || e.key === 'ArrowRight') { e.preventDefault(); eng.markStandardKnown(); snapRenderStandard(); }
        else if (e.key.toLowerCase() === 'h') { e.preventDefault(); eng.toggleHint(); renderStandardMode(); }
      } else if (eng.mode === 'shock' && eng.shockStage === 1) {
        if (e.key === '1' || e.key === 'ArrowLeft') { e.preventDefault(); eng.triageMarkHard(); window.FiszkiShockUI?.renderShockMode(); }
        else if (e.key === '2' || e.key === 'ArrowRight') { e.preventDefault(); eng.triageMarkKnown(); window.FiszkiShockUI?.renderShockMode(); }
      }
    });
  }

  window.loadFiszkiModule = function () {
    if (!bound) {
      window.FiszkiEngine.init();
      bindEvents();
    }
    renderAll();
  };
})();
