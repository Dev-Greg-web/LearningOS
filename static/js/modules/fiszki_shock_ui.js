/* Fiszki Shock Learning UI Renderer & Event Bindings */
(function () {
  function $(id) {
    return document.getElementById(id);
  }

  function formatTimer(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function renderShockMode() {
    const eng = window.FiszkiEngine;
    if (!eng) return;
    const st = eng.shockStage;

    [1, 2, 3].forEach((n) => {
      const ind = $(`shock-step-ind-${n}`);
      if (!ind) return;
      ind.classList.remove('shock-step-active', 'shock-step-done');
      if (st === 'done' || (typeof st === 'number' && n < st)) ind.classList.add('shock-step-done');
      else if (st === n) ind.classList.add('shock-step-active');
    });

    $('shock-stage-1')?.classList.toggle('hidden', st !== 1);
    $('shock-stage-2')?.classList.toggle('hidden', st !== 2);
    $('shock-stage-3')?.classList.toggle('hidden', st !== 3);
    $('shock-stage-done')?.classList.toggle('hidden', st !== 'done');

    if ($('shock-timer-display')) $('shock-timer-display').textContent = formatTimer(eng.timerSeconds);
    if ($('shock-timer-mode-btn')) $('shock-timer-mode-btn').textContent = eng.timerMode === 'countdown' ? '20:00' : 'Stoper';
    if ($('shock-timer-toggle-btn')) $('shock-timer-toggle-btn').textContent = eng.timerRunning ? 'Pauza' : 'Start';

    if (st === 1) {
      const c = eng.getCurrentTriageCard();
      $('shock-known-count').textContent = String(eng.knownWords.length);
      $('shock-hard-count').textContent = String(eng.hardWords.length);
      $('shock-triage-progress').textContent = `${Math.min(eng.triageIndex + 1, eng.triageCards.length)} / ${eng.triageCards.length}`;
      if ($('shock-triage-undo-btn')) $('shock-triage-undo-btn').disabled = eng.triageHistory.length === 0;
      if (c) {
        $('shock-triage-word').textContent = c.word;
        $('shock-triage-phonetic').textContent = c.phonetic || '';
        $('shock-triage-pl').textContent = c.translation_pl;
        $('shock-triage-tip').textContent = c.usage_tip_pl || '';
      }
    } else if (st === 2) {
      const grid = $('shock-hard-words-grid');
      if (grid) {
        grid.innerHTML = eng.hardWords.map((c) => `
          <div class="fiszki-hard-chip rounded-xl p-3 space-y-1">
            <div class="flex items-center justify-between gap-2">
              <span class="font-display text-sm font-bold text-white">${escapeHtml(c.word)}</span>
              <span class="font-mono text-[10px] text-amber-300">${escapeHtml(c.phonetic || '')}</span>
            </div>
            <div class="text-xs font-medium text-emerald-300">${escapeHtml(c.translation_pl)}</div>
            <div class="text-[11px] text-muted">${escapeHtml(c.usage_tip_pl || '')}</div>
          </div>
        `).join('');
      }
      if ($('shock-story-textarea')) $('shock-story-textarea').value = eng.storyText;
    } else if (st === 3) {
      const c = eng.getCurrentSprintCard();
      $('shock-sprint-cleared').textContent = String(eng.sprintCleared);
      $('shock-sprint-remaining').textContent = `Pozostało: ${eng.sprintQueue.length}`;
      if ($('shock-sprint-undo-btn')) $('shock-sprint-undo-btn').disabled = eng.sprintHistory.length === 0;
      if (c) {
        $('shock-sprint-pl').textContent = c.translation_pl;
        $('shock-sprint-tip').textContent = c.usage_tip_pl ? `Kiedy użyć: ${c.usage_tip_pl}` : '';
        $('shock-sprint-en').textContent = c.word;
        $('shock-sprint-phonetic').textContent = c.phonetic || '';
        $('shock-sprint-answer-box')?.classList.toggle('hidden', !eng.sprintRevealed);
      }
    } else if (st === 'done') {
      $('shock-done-stats').textContent =
        `Odfiltrowane pewniaki: ${eng.knownWords.length} · Opanowane w sprincie: ${eng.sprintCleared} · Próby: ${eng.sprintAttempts}`;
    }
    refreshIcons();
  }

  function bindShockEvents(copyFn) {
    const eng = window.FiszkiEngine;
    $('shock-triage-undo-btn')?.addEventListener('click', () => { if (eng.undoTriage()) renderShockMode(); });
    $('shock-triage-hard-btn')?.addEventListener('click', () => { eng.triageMarkHard(); renderShockMode(); });
    $('shock-triage-known-btn')?.addEventListener('click', () => { eng.triageMarkKnown(); renderShockMode(); });
    $('shock-triage-tts-btn')?.addEventListener('click', () => {
      const c = eng.getCurrentTriageCard();
      if (c) window.FiszkiTts?.speak(c.word, 1.0);
    });
    $('shock-triage-tts-slow-btn')?.addEventListener('click', () => {
      const c = eng.getCurrentTriageCard();
      if (c) window.FiszkiTts?.speak(c.word, 0.75);
    });
    $('shock-sprint-tts-btn')?.addEventListener('click', () => {
      const c = eng.getCurrentSprintCard();
      if (c) window.FiszkiTts?.speak(c.word, 1.0);
    });
    $('shock-sprint-tts-slow-btn')?.addEventListener('click', () => {
      const c = eng.getCurrentSprintCard();
      if (c) window.FiszkiTts?.speak(c.word, 0.75);
    });
    $('shock-story-textarea')?.addEventListener('input', (e) => eng.setStoryText(e.target.value));
    $('shock-copy-story-prompt-btn')?.addEventListener('click', (e) => {
      copyFn(window.FiszkiCsv.buildShockStoryPrompt(eng.hardWords), e.currentTarget, 'Kopiuj mini-prompt na scenkę (4 zdania)');
    });
    $('shock-start-sprint-btn')?.addEventListener('click', () => {
      eng.startReverseSprint();
      renderShockMode();
      $('shock-sprint-input')?.focus();
    });

    $('shock-sprint-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = $('shock-sprint-input');
      const ok = eng.checkSprintTypedAnswer(inp.value);
      if (ok) {
        inp.value = '';
      } else {
        const cardEl = $('shock-sprint-card');
        cardEl?.classList.remove('fiszki-shake');
        void cardEl?.offsetWidth;
        cardEl?.classList.add('fiszki-shake');
      }
      renderShockMode();
    });
    $('shock-sprint-reveal-btn')?.addEventListener('click', () => {
      eng.revealSprintAnswer();
      renderShockMode();
      const c = eng.getCurrentSprintCard();
      if (c && window.FiszkiTts?.getAutoPlay()) window.FiszkiTts.speak(c.word, 1.0);
    });
    $('shock-sprint-pass-btn')?.addEventListener('click', () => {
      $('shock-sprint-input').value = '';
      eng.sprintMarkPass();
      renderShockMode();
      $('shock-sprint-input')?.focus();
    });
    $('shock-sprint-undo-btn')?.addEventListener('click', () => {
      if (eng.undoSprint()) {
        $('shock-sprint-input').value = '';
        renderShockMode();
      }
    });
    $('shock-sprint-miss-btn')?.addEventListener('click', () => {
      $('shock-sprint-input').value = '';
      eng.sprintMarkMiss();
      renderShockMode();
      $('shock-sprint-input')?.focus();
    });
    $('shock-done-restart-btn')?.addEventListener('click', () => { eng.initShock(); renderShockMode(); });
    $('shock-reset-btn')?.addEventListener('click', () => { eng.initShock(); renderShockMode(); });
    $('shock-timer-mode-btn')?.addEventListener('click', () => {
      eng.setTimerMode(eng.timerMode === 'countdown' ? 'stopwatch' : 'countdown');
      renderShockMode();
    });
    $('shock-timer-toggle-btn')?.addEventListener('click', () => { eng.toggleTimer(); renderShockMode(); });
  }

  window.FiszkiShockUI = {
    renderShockMode,
    bindShockEvents,
    formatTimer,
  };
})();
