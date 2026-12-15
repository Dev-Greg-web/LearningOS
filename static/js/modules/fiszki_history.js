/* Fiszki Undo History Helpers (Standard + Shock Triage + Shock Sprint) */
(function () {
  function undoStandard(eng) {
    if (!eng.stdHistory || eng.stdHistory.length === 0) return false;
    const entry = eng.stdHistory.pop();
    if (entry.cardId && eng.stdStatuses) {
      if (entry.prevCardStatus) eng.stdStatuses[entry.cardId] = entry.prevCardStatus;
      else delete eng.stdStatuses[entry.cardId];
    }
    if (entry.previousStatus === 'known') {
      eng.stdKnownCount = Math.max(0, eng.stdKnownCount - 1);
    } else if (entry.previousStatus === 'repeat') {
      eng.stdRepeatCount = Math.max(0, eng.stdRepeatCount - 1);
    }
    eng.stdIndex = entry.cardIndex;
    eng.isFlipped = false;
    eng.showHint = false;
    eng.stdFinished = false;
    return true;
  }

  function undoTriage(eng) {
    if (!eng.triageHistory || eng.triageHistory.length === 0) return false;
    const entry = eng.triageHistory.pop();
    if (entry.previousStatus === 'known') eng.knownWords.pop();
    else if (entry.previousStatus === 'hard') eng.hardWords.pop();
    eng.triageIndex = entry.triageIndex;
    eng.shockStage = 1;
    return true;
  }

  function undoSprint(eng) {
    if (!eng.sprintHistory || eng.sprintHistory.length === 0) return false;
    const entry = eng.sprintHistory.pop();
    if (entry.action === 'miss' && eng.sprintQueue.length > 0) {
      eng.sprintQueue.pop();
    }
    if (entry.card) {
      eng.sprintQueue.unshift(entry.card);
    }
    eng.sprintCleared = entry.prevCleared;
    eng.sprintAttempts = entry.prevAttempts;
    eng.sprintRevealed = false;
    eng.sprintHintOpen = false;
    eng.sprintLastResult = null;
    eng.shockStage = 3;
    return true;
  }

  function shuffleCards(list) {
    const arr = list.slice();
    for (let i = arr.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  function normalizeWord(str) {
    return String(str || '').trim().toLowerCase().replace(/[.,!?;:"'()]/g, '');
  }

  window.FiszkiHistory = {
    shuffleCards,
    normalizeWord,
    undoStandard,
    undoTriage,
    undoSprint,
  };
})();
