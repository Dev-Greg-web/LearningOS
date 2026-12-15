/* Fiszki CSV Parser, AI Prompt Templates, Built-in C1 Starter Deck & Storage */
(function () {
  const FISZKI_STORAGE_KEY = 'learning_os_flashcards_decks_v1';
  const FISZKI_CSV_COLUMNS = [
    'word',
    'phonetic',
    'translation_pl',
    'usage_tip_pl',
    'example_en',
    'example_pl',
    'hint_pl',
  ];

  const AI_CSV_PROMPT_TEMPLATE = `Wygeneruj dokładnie 20 fiszek do nauki języka angielskiego na temat: [WPISZ TEMAT / POZIOM, np. C1 Business & Tech].

ZWRÓĆ WYŁĄCZNIE SUROWY CSV (UTF-8), BEZ znaczników markdown (\`\`\`), BEZ komentarzy i bez wstępu.
Pierwszy wiersz musi zawierać dokładnie te 7 kolumn:
word,phonetic,translation_pl,usage_tip_pl,example_en,example_pl,hint_pl

Zasady:
- Jeśli pole zawiera przecinek, obejmij je cudzysłowem "...".
- phonetic: transkrypcja IPA lub prosty zapis wymowy, np. /juːˈbɪk.wɪ.təs/.
- usage_tip_pl: krótka wskazówka po polsku „kiedy użyć” (max 10 słów).
- hint_pl: skojarzenie lub podpowiedź pamięciowa po polsku.`;

  const STARTER_C1_DECK = {
    id: 'starter-c1-adjectives',
    name: 'Starter: C1 Adjectives (5 słówek)',
    builtin: true,
    createdAt: '2026-12-10T00:00:00Z',
    cards: [
      {
        id: 'c1-1',
        word: 'ubiquitous',
        phonetic: '/juːˈbɪk.wɪ.təs/',
        translation_pl: 'wszechobecny',
        usage_tip_pl: 'Gdy coś jest dosłownie wszędzie (np. smartfony, AI).',
        example_en: 'Smartphones have become ubiquitous in modern classrooms.',
        example_pl: 'Smartfony stały się wszechobecne we współczesnych klasach.',
        hint_pl: 'Skojarz: „U-bi” (jak Ubi-Soft) — gry są wszędzie.',
      },
      {
        id: 'c1-2',
        word: 'meticulous',
        phonetic: '/məˈtɪk.jə.ləs/',
        translation_pl: 'skrupulatny, drobiazgowy',
        usage_tip_pl: 'Gdy ktoś dba o każdy najmniejszy szczegół.',
        example_en: 'She kept meticulous notes before every exam.',
        example_pl: 'Prowadziła skrupulatne notatki przed każdym egzaminem.',
        hint_pl: 'Skojarz z „metką” — sprawdzasz każdą metkę dokładnie.',
      },
      {
        id: 'c1-3',
        word: 'pragmatic',
        phonetic: '/præɡˈmæt.ɪk/',
        translation_pl: 'pragmatyczny, praktyczny',
        usage_tip_pl: 'Podejście skupione na realnych efektach zamiast teorii.',
        example_en: 'We need a pragmatic solution that works today.',
        example_pl: 'Potrzebujemy pragmatycznego rozwiązania, które zadziała dziś.',
        hint_pl: 'Brzmi podobnie do polskiego „pragmatyczny”.',
      },
      {
        id: 'c1-4',
        word: 'ephemeral',
        phonetic: '/ɪˈfem.ər.əl/',
        translation_pl: 'ulotny, krótkotrwały',
        usage_tip_pl: 'O trendach, chwilach lub rzeczach, które szybko znikają.',
        example_en: 'Fame on social media is often ephemeral.',
        example_pl: 'Sława w mediach społecznościowych bywa ulotna.',
        hint_pl: 'Skojarz z „efemerydą” — coś trwającego jeden dzień.',
      },
      {
        id: 'c1-5',
        word: 'resilient',
        phonetic: '/rɪˈzɪl.jənt/',
        translation_pl: 'odporny, elastyczny psychicznie',
        usage_tip_pl: 'Ktoś lub system, który szybko podnosi się po porażce.',
        example_en: 'Resilient learners treat mistakes as fast feedback.',
        example_pl: 'Odporni uczniowie traktują błędy jako szybki feedback.',
        hint_pl: 'Skojarz z „sprężyną” — odbija się po upadku.',
      },
    ],
  };

  function stripBom(text) {
    return String(text || '').replace(/^\uFEFF/, '');
  }

  function detectDelimiter(sampleLine) {
    let commas = 0;
    let semis = 0;
    let inQuotes = false;
    for (let i = 0; i < sampleLine.length; i += 1) {
      const ch = sampleLine[i];
      if (ch === '"') inQuotes = !inQuotes;
      else if (!inQuotes) {
        if (ch === ',') commas += 1;
        else if (ch === ';') semis += 1;
      }
    }
    return semis > commas ? ';' : ',';
  }

  function parseCsvRows(text, delimiter) {
    const rows = [];
    let row = [];
    let field = '';
    let inQuotes = false;
    const src = stripBom(text).replace(/\r\n/g, '\n').replace(/\r/g, '\n');

    for (let i = 0; i < src.length; i += 1) {
      const ch = src[i];
      if (inQuotes) {
        if (ch === '"') {
          if (src[i + 1] === '"') {
            field += '"';
            i += 1;
          } else {
            inQuotes = false;
          }
        } else {
          field += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === delimiter) {
        row.push(field.trim());
        field = '';
      } else if (ch === '\n') {
        row.push(field.trim());
        if (row.some((cell) => cell.length > 0)) rows.push(row);
        row = [];
        field = '';
      } else {
        field += ch;
      }
    }
    row.push(field.trim());
    if (row.some((cell) => cell.length > 0)) rows.push(row);
    return rows;
  }

  function parseFiszkiCsv(rawText) {
    const cleaned = stripBom(rawText).trim();
    if (!cleaned) return { cards: [], errors: ['Plik CSV jest pusty.'], delimiter: ',' };

    const firstLine = cleaned.split(/\r?\n/)[0] || '';
    const delimiter = detectDelimiter(firstLine);
    const rows = parseCsvRows(cleaned, delimiter);
    if (rows.length === 0) return { cards: [], errors: ['Brak wierszy danych w CSV.'], delimiter };

    let startIdx = 0;
    const headerNorm = rows[0].map((c) => c.toLowerCase().trim());
    if (headerNorm[0] === 'word' || headerNorm.includes('translation_pl')) {
      startIdx = 1;
    }

    const cards = [];
    const errors = [];
    for (let i = startIdx; i < rows.length; i += 1) {
      const r = rows[i];
      const word = (r[0] || '').trim();
      const translation = (r[2] || '').trim();
      if (!word && !translation) continue;
      if (!word || !translation) {
        errors.push(`Wiersz ${i + 1}: brak wymaganego słowa (word) lub tłumaczenia (translation_pl).`);
        continue;
      }
      cards.push({
        id: `card-${Date.now()}-${i}`,
        word,
        phonetic: (r[1] || '').trim(),
        translation_pl: translation,
        usage_tip_pl: (r[3] || '').trim(),
        example_en: (r[4] || '').trim(),
        example_pl: (r[5] || '').trim(),
        hint_pl: (r[6] || '').trim(),
      });
    }
    return { cards, errors, delimiter };
  }

  function buildShockStoryPrompt(hardWords) {
    const list = (hardWords || [])
      .map((c, idx) => `${idx + 1}. ${c.word} (${c.translation_pl})`)
      .join('\n');
    return `Napisz krótką, absurdalną i bardzo obrazową historyjkę po polsku (dokładnie 4 zdania), w której wpleciesz następujące angielskie słówka w ich oryginalnej formie:\n\n${list}\n\nZasady:\n- Pogrub każde użyte angielskie słówko.\n- Im bardziej dziwaczna i śmieszna scena, tym lepiej (łatwiejsze zapamiętanie).`;
  }

  function loadDecks() {
    try {
      const raw = localStorage.getItem(FISZKI_STORAGE_KEY);
      if (!raw) return [STARTER_C1_DECK];
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed) || parsed.length === 0) return [STARTER_C1_DECK];
      const hasStarter = parsed.some((d) => d && d.id === STARTER_C1_DECK.id);
      return hasStarter ? parsed : [STARTER_C1_DECK, ...parsed];
    } catch {
      return [STARTER_C1_DECK];
    }
  }

  function saveDecks(decks) {
    try {
      localStorage.setItem(FISZKI_STORAGE_KEY, JSON.stringify(decks));
    } catch {
      // Ignore quota errors cleanly
    }
  }

  function addDeckFromCsv(name, rawText) {
    const parsed = parseFiszkiCsv(rawText);
    if (parsed.cards.length === 0) {
      return { ok: false, error: parsed.errors[0] || 'Nie znaleziono poprawnych fiszek w CSV.', errors: parsed.errors };
    }
    const cleanName = String(name || '').trim() || `Talia CSV (${parsed.cards.length} słówek)`;
    const deck = {
      id: `deck-${Date.now()}`,
      name: cleanName,
      builtin: false,
      createdAt: new Date().toISOString(),
      cards: parsed.cards,
    };
    const decks = loadDecks();
    decks.unshift(deck);
    saveDecks(decks);
    return { ok: true, deck, decks, warnings: parsed.errors };
  }

  function deleteDeck(deckId) {
    const decks = loadDecks().filter((d) => d.builtin || d.id !== deckId);
    saveDecks(decks);
    return decks;
  }

  window.FiszkiCsv = {
    FISZKI_CSV_COLUMNS,
    AI_CSV_PROMPT_TEMPLATE,
    STARTER_C1_DECK,
    parseFiszkiCsv,
    buildShockStoryPrompt,
    loadDecks,
    saveDecks,
    addDeckFromCsv,
    deleteDeck,
  };
})();
