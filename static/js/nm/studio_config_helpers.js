    // -------------------------------------------------------------------------
    // Konfigurator Studio 1:1 jak w NotebookLM + wybór NotebookLM vs Wersja własna
    // -------------------------------------------------------------------------
    const NM_CFG_META = {
      audio_overview: { title: 'Customize Audio Overview', subtitle: 'Skonfiguruj format, długość, język oraz źródła odcinka.' },
      video_overview: { title: 'Customize Video Overview', subtitle: 'Wybierz format wideo (Cinematic/Short/Explainer) oraz styl wizualny.' },
      report: { title: 'Create report', subtitle: 'Wybierz format Interactive lub Document oraz szablon raportu.' },
      quiz: { title: 'Customize Quiz', subtitle: 'Ustaw liczbę pytań, poziom trudności, grafiki i typy pytań.' },
      slide_deck: { title: 'Customize Slide Deck', subtitle: 'Wybierz układ slajdów (Detailed / Presenter), długość i język.' },
      mind_map: { title: 'Customize Mind Map', subtitle: 'Wygeneruj mapę myśli (tryb hybrydowy z grafiką v2 + opisy TapNote).' },
      flashcards: { title: 'Customize Flashcards', subtitle: 'Dobierz język, liczbę fiszek oraz wybrane źródła.' },
      infographic: { title: 'Customize Infographic', subtitle: 'Określ język, szczegółowość oraz temat przewodni infografiki.' },
    };

    const NM_VISUAL_STYLES = ['Auto-select', 'Custom', 'Classic', 'Whiteboard', 'Kawaii', 'Anime', 'Watercolor', 'Retro Print', 'Heritage', 'Papercraft'];
    const NM_REPORT_DOC_TPLS = [
      { id: 'Create Your Own', title: 'Create Your Own', desc: 'Zbuduj raport od zera według własnych wytycznych.' },
      { id: 'Briefing Doc', title: 'Briefing Doc', desc: 'Kluczowe wnioski, podsumowanie i cytaty ze źródeł.' },
      { id: 'Study Guide', title: 'Study Guide', desc: 'Zagadnienia egzaminacyjne, pytania otwarte i słownik pojęć.' },
      { id: 'Blog Post', title: 'Blog Post', desc: 'Przystępny artykuł z wyraźną narracją i podtytułami.' },
    ];

    function syncNmCfgModeButtons() {
      document.querySelectorAll('.nm-cfg-mode-btn').forEach((b) => {
        const active = b.getAttribute('data-nm-cfg-mode') === nmState.studioMode;
        b.className = active
          ? 'nm-cfg-mode-btn rounded-full px-2.5 py-1 font-semibold bg-amber-500/20 text-amber-300'
          : 'nm-cfg-mode-btn rounded-full px-2.5 py-1 font-medium text-muted hover:text-ink';
      });
      document.querySelectorAll('.nm-studio-mode-btn').forEach((b) => {
        const active = b.getAttribute('data-nm-studio-mode') === nmState.studioMode;
        b.className = active
          ? 'nm-studio-mode-btn rounded-full px-2.5 py-0.5 font-semibold bg-amber-500/20 text-amber-300'
          : 'nm-studio-mode-btn rounded-full px-2.5 py-0.5 font-medium text-muted hover:text-ink';
      });
    }

    function renderNmCfgSourcesHtml() {
      const sources = Array.isArray(nmState.data?.sources) ? nmState.data.sources : [];
      if (!sources.length) {
        return '<div class="text-[11px] text-muted">Brak wczytanych źródeł — zostaną użyte wszystkie dostępne w notatniku.</div>';
      }
      const chosen = new Set(nmState.cfgOptions.selected_sources || []);
      return `
        <div class="space-y-1.5">
          <div class="font-semibold text-ink">Sources (${chosen.size || sources.length}/${sources.length})</div>
          <div class="max-h-28 overflow-y-auto rounded-xl border hairline bg-canvas/70 p-2.5 space-y-1.5">
            ${sources.map((s) => `
              <label class="flex items-center gap-2 text-[11px] text-ink cursor-pointer">
                <input type="checkbox" class="nm-cfg-src-chk accent-amber-500" value="${escapeHtml(s.id)}" ${chosen.size === 0 || chosen.has(s.id) ? 'checked' : ''} />
                <span class="truncate">${escapeHtml(s.title || s.id)}</span>
              </label>
            `).join('')}
          </div>
        </div>
      `;
    }

