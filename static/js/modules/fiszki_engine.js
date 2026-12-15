/* Fiszki & 3-Stage Shock Learning State Machine */
(function () {
  const engine = {
    decks: [],
    activeDeckId: '',
    mode: 'standard', // 'standard' | 'shock'
    direction: 'en-pl', // 'en-pl' | 'pl-en'

    // Tryb Standardowy
    stdQueue: [],
    stdIndex: 0,
    stdHistory: [],
    stdStatuses: {},
    stdShuffle: false,
    isFlipped: false,
    showHint: false,
    stdKnownCount: 0,
    stdRepeatCount: 0,
    stdFinished: false,

    // Shock Learning (3 Etapy)
    shockStage: 1, // 1 | 2 | 3 | 'done'
    triageCards: [],
    triageIndex: 0,
    triageHistory: [],
    knownWords: [],
    hardWords: [],
    storyText: '',

    // Etap 3: Odwrócony Sprint (PL -> EN Boss Fight)
    sprintQueue: [],
    sprintHistory: [],
    sprintCleared: 0,
    sprintAttempts: 0,
    sprintRevealed: false,
    sprintHintOpen: false,
    sprintLastResult: null, // null | 'correct' | 'wrong'

    // Timer sesji
    timerMode: 'countdown', // 'countdown' | 'stopwatch'
    timerSeconds: 1200, // 20:00
    timerRunning: false,

    init() {
      this.decks = window.FiszkiCsv.loadDecks();
      if (!this.activeDeckId || !this.decks.some((d) => d.id === this.activeDeckId)) {
        this.activeDeckId = this.decks[0]?.id || '';
      }
      this.initStandard();
      this.initShock();
    },

    getActiveDeck() {
      return this.decks.find((d) => d.id === this.activeDeckId) || this.decks[0] || null;
    },

    selectDeck(deckId) {
      if (!this.decks.some((d) => d.id === deckId)) return;
      this.activeDeckId = deckId;
      this.initStandard();
      this.initShock();
    },

    setMode(mode) {
      this.mode = mode === 'shock' ? 'shock' : 'standard';
    },

    setDirection(dir) {
      this.direction = dir === 'pl-en' ? 'pl-en' : 'en-pl';
      this.isFlipped = false;
    },

    // --- Standard Mode ---
    initStandard(customCards = null) {
      const deck = this.getActiveDeck();
      const base = Array.isArray(customCards) ? customCards.slice() : (deck ? deck.cards.slice() : []);
      this.stdQueue = this.stdShuffle ? window.FiszkiHistory.shuffleCards(base) : base;
      this.stdIndex = 0;
      this.stdHistory = [];
      this.stdStatuses = {};
      this.isFlipped = false;
      this.showHint = false;
      this.stdKnownCount = 0;
      this.stdRepeatCount = 0;
      this.stdFinished = this.stdQueue.length === 0;
    },

    getCurrentStandardCard() {
      return this.stdQueue[this.stdIndex] || null;
    },

    flipCard() {
      if (this.stdFinished) return;
      this.isFlipped = !this.isFlipped;
    },

    toggleHint() {
      this.showHint = !this.showHint;
    },

    markStandardKnown() { this._markStandard(true); },
    markStandardRepeat() { this._markStandard(false); },

    _markStandard(isKnown) {
      if (this.stdFinished) return;
      const card = this.getCurrentStandardCard();
      const cid = card?.id || String(this.stdIndex);
      const prevStatus = this.stdStatuses[cid] || null;
      this.stdHistory.push({ cardIndex: this.stdIndex, cardId: cid, prevCardStatus: prevStatus, previousStatus: isKnown ? 'known' : 'repeat', wasFlipped: this.isFlipped });
      this.stdStatuses[cid] = isKnown ? 'mastered' : 'needs_review';
      if (isKnown) this.stdKnownCount += 1;
      else this.stdRepeatCount += 1;
      this._advanceStandard();
    },

    getStandardReviewCards() {
      return this.stdQueue.filter((c, i) => this.stdStatuses[c.id || String(i)] === 'needs_review');
    },

    restartStandardNeedsReview() {
      const review = this.getStandardReviewCards();
      this.initStandard(review.length > 0 ? review : null);
    },

    flipDirectionAndRestart() {
      this.setDirection(this.direction === 'en-pl' ? 'pl-en' : 'en-pl');
      this.initStandard();
    },

    undoStandard() { return Boolean(window.FiszkiHistory?.undoStandard(this)); },

    _advanceStandard() {
      this.stdIndex += 1;
      this.isFlipped = false;
      this.showHint = false;
      if (this.stdIndex >= this.stdQueue.length) {
        this.stdFinished = true;
      }
    },

    // --- Shock Learning Mode ---
    initShock() {
      const deck = this.getActiveDeck();
      this.shockStage = 1;
      this.triageCards = deck ? deck.cards.slice() : [];
      this.triageIndex = 0;
      this.triageHistory = [];
      this.knownWords = [];
      this.hardWords = [];
      this.storyText = '';
      this.sprintQueue = [];
      this.sprintHistory = [];
      this.sprintCleared = 0;
      this.sprintAttempts = 0;
      this.sprintRevealed = false;
      this.sprintHintOpen = false;
      this.sprintLastResult = null;
      this.resetTimer();
    },

    getCurrentTriageCard() {
      return this.triageCards[this.triageIndex] || null;
    },

    triageMarkKnown() {
      const card = this.getCurrentTriageCard();
      if (!card) return;
      this.triageHistory.push({ triageIndex: this.triageIndex, previousStatus: 'known' });
      this.knownWords.push(card);
      this._advanceTriage();
    },

    triageMarkHard() {
      const card = this.getCurrentTriageCard();
      if (!card) return;
      this.triageHistory.push({ triageIndex: this.triageIndex, previousStatus: 'hard' });
      this.hardWords.push(card);
      this._advanceTriage();
    },

    undoTriage() { return Boolean(window.FiszkiHistory?.undoTriage(this)); },

    _advanceTriage() {
      this.triageIndex += 1;
      if (this.triageIndex >= this.triageCards.length) {
        if (this.hardWords.length === 0) {
          this.shockStage = 'done';
        } else {
          this.shockStage = 2;
        }
      }
    },

    setStoryText(text) {
      this.storyText = String(text || '');
    },

    startReverseSprint() {
      const source = this.hardWords.length > 0 ? this.hardWords : (this.getActiveDeck()?.cards || []);
      if (source.length === 0) {
        this.shockStage = 'done';
        return;
      }
      this.hardWords = source.slice();
      this.sprintQueue = window.FiszkiHistory.shuffleCards(source);
      this.sprintHistory = [];
      this.sprintCleared = 0;
      this.sprintAttempts = 0;
      this.sprintRevealed = false;
      this.sprintHintOpen = false;
      this.sprintLastResult = null;
      this.shockStage = 3;
    },

    getCurrentSprintCard() {
      return this.sprintQueue[0] || null;
    },

    revealSprintAnswer() {
      this.sprintRevealed = true;
    },

    toggleSprintHint() {
      this.sprintHintOpen = !this.sprintHintOpen;
    },

    checkSprintTypedAnswer(rawInput) {
      const card = this.getCurrentSprintCard();
      if (!card) return false;
      const typed = window.FiszkiHistory.normalizeWord(rawInput);
      const target = window.FiszkiHistory.normalizeWord(card.word);
      this.sprintAttempts += 1;
      if (typed && typed === target) {
        this.sprintLastResult = 'correct';
        this.sprintMarkPass();
        return true;
      }
      this.sprintLastResult = 'wrong';
      this.sprintRevealed = true;
      return false;
    },

    sprintMarkPass() {
      if (this.sprintQueue.length === 0) return;
      const card = this.sprintQueue.shift();
      this.sprintHistory.push({ action: 'pass', card, prevCleared: this.sprintCleared, prevAttempts: this.sprintAttempts });
      this.sprintCleared += 1;
      this.sprintRevealed = false;
      this.sprintHintOpen = false;
      this.sprintLastResult = null;
      if (this.sprintQueue.length === 0) {
        this.shockStage = 'done';
        this.timerRunning = false;
      }
    },

    sprintMarkMiss() {
      if (this.sprintQueue.length === 0) return;
      const missed = this.sprintQueue.shift();
      this.sprintHistory.push({ action: 'miss', card: missed, prevCleared: this.sprintCleared, prevAttempts: this.sprintAttempts });
      this.sprintAttempts += 1;
      this.sprintQueue.push(missed);
      this.sprintRevealed = false;
      this.sprintHintOpen = false;
      this.sprintLastResult = null;
    },

    undoSprint() { return Boolean(window.FiszkiHistory?.undoSprint(this)); },
    setTimerMode(mode) { this.timerMode = mode === 'stopwatch' ? 'stopwatch' : 'countdown'; this.resetTimer(); },
    resetTimer() { this.timerRunning = false; this.timerSeconds = this.timerMode === 'countdown' ? 1200 : 0; },
    toggleTimer() { this.timerRunning = !this.timerRunning; },

    tickTimer() {
      if (!this.timerRunning) return;
      if (this.timerMode === 'countdown') {
        if (this.timerSeconds > 0) this.timerSeconds -= 1;
        else this.timerRunning = false;
      } else {
        this.timerSeconds += 1;
      }
    },
  };

  window.FiszkiEngine = engine;
})();
