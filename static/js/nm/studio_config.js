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

    function renderNmStudioConfigForm() {
      const kind = nmState.cfgArtifactType;
      const body = document.getElementById('nm-cfg-body');
      const o = nmState.cfgOptions;
      if (!body || !kind) return;

      const isEnglish = String(o.language || '').toLowerCase().startsWith('en');
      const langSelectHtml = (disabled = false) => `
        <div class="space-y-1.5">
          <label class="block font-semibold text-ink">Choose language</label>
          <select id="nm-cfg-language" ${disabled ? 'disabled' : ''} class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink disabled:opacity-60">
            <option value="polski" ${o.language === 'polski' ? 'selected' : ''}>polski</option>
            <option value="English" ${o.language === 'English' ? 'selected' : ''}>English</option>
            <option value="Deutsch" ${o.language === 'Deutsch' ? 'selected' : ''}>Deutsch</option>
            <option value="Español" ${o.language === 'Español' ? 'selected' : ''}>Español</option>
          </select>
        </div>
      `;

      const pillGroup = (name, vals, current) => `
        <div class="flex flex-wrap gap-1.5">
          ${vals.map((v) => `
            <button type="button" data-nm-cfg-pill="${escapeHtml(name)}" data-nm-cfg-val="${escapeHtml(v)}"
                    class="rounded-full border px-3 py-1 text-[11px] transition-colors ${current === v ? 'border-amber-400 bg-amber-500/20 font-semibold text-amber-200' : 'hairline bg-surface text-muted hover:text-ink'}">
              ${escapeHtml(v)}
            </button>
          `).join('')}
        </div>
      `;

      let html = '';

      if (kind === 'audio_overview') {
        const showLength = o.format !== 'Brief';
        const lengthChoices = isEnglish ? ['Short', 'Default', 'Long'] : ['Short', 'Default'];
        if (showLength && !lengthChoices.includes(o.length)) o.length = 'Default';
        html = `
          <div class="space-y-1.5">
            <div class="font-semibold text-ink">Format</div>
            ${pillGroup('format', ['Deep Dive', 'Brief', 'Critique', 'Debate'], o.format)}
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            ${langSelectHtml(false)}
            ${showLength ? `<div id="nm-cfg-length-wrap" class="space-y-1.5"><div class="font-semibold text-ink">Length ${!isEnglish ? '<span class="text-[10px] text-muted">(Long tylko dla English)</span>' : ''}</div>${pillGroup('length', lengthChoices, o.length)}</div>` : '<div id="nm-cfg-length-hidden-note" class="rounded-xl border hairline bg-surface/60 px-3 py-2 text-[11px] text-muted self-end">Format <b>Brief</b> automatycznie ustala długość.</div>'}
          </div>
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">What should the AI hosts focus on in this episode?</label>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Np. skup się na przyczynach oraz praktycznych przykładach..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
        `;
      } else if (kind === 'video_overview') {
        const isCin = o.format === 'Cinematic';
        if (isCin) o.language = 'English';
        const isExplainer = o.format === 'Explainer';
        html = `
          <div class="space-y-1.5">
            <div class="font-semibold text-ink">Format</div>
            ${pillGroup('format', ['Cinematic', 'Short', 'Explainer'], o.format)}
          </div>
          ${langSelectHtml(isCin)}
          ${isCin ? '<div class="rounded-xl border border-amber-400/40 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">Cinematic Video jest dostępne tylko po angielsku (język został zablokowany na English).</div>' : ''}
          ${isExplainer ? `
            <div id="nm-cfg-visual-style-wrap" class="space-y-1.5">
              <div class="font-semibold text-ink">Choose visual style</div>
              ${pillGroup('visual_style', NM_VISUAL_STYLES, o.visual_style)}
            </div>
          ` : ''}
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">What should the video focus on?</label>
            <div class="flex flex-wrap gap-1.5 pb-1">
              <button type="button" data-nm-cfg-topic-chip="Najważniejsze wnioski i definicje ze źródeł" class="rounded-full border hairline bg-surface px-2.5 py-0.5 text-[10px] text-muted hover:text-amber-300">Najważniejsze wnioski</button>
              <button type="button" data-nm-cfg-topic-chip="Praktyczne przykłady i zastosowania" class="rounded-full border hairline bg-surface px-2.5 py-0.5 text-[10px] text-muted hover:text-amber-300">Praktyczne przykłady</button>
              <button type="button" data-nm-cfg-topic-chip="" class="rounded-full border border-cyan-400/35 bg-cyan-500/10 px-2.5 py-0.5 text-[10px] text-cyan-200">Custom topic (Describe your own)</button>
            </div>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Describe your own..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
          <label class="flex items-center gap-2 text-xs text-ink cursor-pointer">
            <input type="checkbox" id="nm-cfg-producer-notes" class="accent-amber-500" ${o.review_producer_notes ? 'checked' : ''} />
            <span>Review producer notes przed wygenerowaniem wideo</span>
          </label>
        `;
      } else if (kind === 'report') {
        const isInter = o.report_format === 'Interactive';
        const cards = isInter
          ? [{ id: 'Learning Overview', title: 'Learning Overview', desc: 'Interaktywne podsumowanie tematów i pytań sprawdzających.' }]
          : NM_REPORT_DOC_TPLS;
        const suggested = Array.isArray(nmState.cfgSuggestedTemplates) ? nmState.cfgSuggestedTemplates : [];
        html = `
          <div class="space-y-1.5">
            <div class="font-semibold text-ink">Format</div>
            ${pillGroup('report_format', ['Interactive', 'Document'], o.report_format)}
          </div>
          <div class="space-y-2">
            <div class="font-semibold text-ink">${isInter ? 'Interactive template' : 'Szablony bazowe'}</div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
              ${cards.map((c) => `
                <div class="rounded-xl border p-2.5 flex items-start justify-between gap-2 ${o.template === c.id ? 'border-amber-400 bg-amber-500/10' : 'hairline bg-surface/80'}">
                  <button type="button" data-nm-cfg-tpl="${escapeHtml(c.id)}" data-nm-cfg-edit="0" class="text-left flex-1 min-w-0">
                    <div class="font-bold text-ink">${escapeHtml(c.title)}</div>
                    <div class="text-[10px] text-muted mt-0.5">${escapeHtml(c.desc)}</div>
                  </button>
                  <button type="button" data-nm-cfg-tpl="${escapeHtml(c.id)}" data-nm-cfg-edit="1" title="Edytuj konfigurację szablonu"
                          class="shrink-0 rounded-lg border hairline bg-canvas px-2 py-1 text-[11px] hover:border-amber-400">✏️</button>
                </div>
              `).join('')}
            </div>
          </div>
          ${!isInter && suggested.length ? `
            <div class="space-y-2">
              <div class="font-semibold text-cyan-200">Suggested Templates (dla tego notatnika)</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                ${suggested.map((c) => `
                  <div class="rounded-xl border p-2.5 flex items-start justify-between gap-2 ${o.template === c.title ? 'border-amber-400 bg-amber-500/10' : 'hairline bg-surface/60'}">
                    <button type="button" data-nm-cfg-tpl="${escapeHtml(c.title)}" data-nm-cfg-edit="0" data-nm-cfg-prompt="${escapeHtml(c.prompt || '')}" class="text-left flex-1 min-w-0">
                      <div class="font-bold text-ink">${escapeHtml(c.title)}</div>
                      <div class="text-[10px] text-muted mt-0.5">${escapeHtml(c.description || '')}</div>
                    </button>
                    <button type="button" data-nm-cfg-tpl="${escapeHtml(c.title)}" data-nm-cfg-edit="1" data-nm-cfg-prompt="${escapeHtml(c.prompt || '')}" title="Edytuj szablon"
                            class="shrink-0 rounded-lg border hairline bg-canvas px-2 py-1 text-[11px] hover:border-amber-400">✏️</button>
                  </div>
                `).join('')}
              </div>
            </div>
          ` : ''}
          ${(nmState.cfgReportEditing || o.template === 'Create Your Own') ? `
            <div id="nm-cfg-report-editor" class="rounded-xl border border-amber-400/35 bg-amber-500/5 p-3.5 space-y-3">
              <div class="text-[11px] font-bold text-amber-300">Konfiguracja szablonu: ${escapeHtml(o.template)}</div>
              ${langSelectHtml(false)}
              ${renderNmCfgSourcesHtml()}
              <div class="space-y-1.5">
                <label class="block font-semibold text-ink">Describe the report you want to create</label>
                <textarea id="nm-cfg-focus" rows="2" placeholder="Opisz strukturę raportu..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
              </div>
            </div>
          ` : ''}
        `;
      } else if (kind === 'quiz') {
        const qTypesAll = ['Multiple Choice', 'Multiple Select', 'Fill in the Blank', 'Short Answer'];
        const chosenQt = new Set(o.question_types || ['Multiple Choice']);
        html = `
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="space-y-1.5"><div class="font-semibold text-ink">Number of Questions</div>${pillGroup('num_questions', ['Fewer', 'Standard', 'More'], o.num_questions)}</div>
            <div class="space-y-1.5"><div class="font-semibold text-ink">Level of Difficulty</div>${pillGroup('difficulty', ['Easy', 'Medium', 'Hard'], o.difficulty)}</div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="space-y-1.5"><div class="font-semibold text-ink">Include Images</div>${pillGroup('include_images', ['Include', 'Text Only'], o.include_images)}</div>
            ${langSelectHtml(false)}
          </div>
          <div class="space-y-1.5">
            <div class="font-semibold text-ink">Question Types (wielokrotny wybór)</div>
            <div class="flex flex-wrap gap-2">
              ${qTypesAll.map((qt) => `
                <label class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] cursor-pointer ${chosenQt.has(qt) ? 'border-amber-400 bg-amber-500/15 text-amber-200' : 'hairline bg-surface text-muted'}">
                  <input type="checkbox" class="nm-cfg-qtype-chk accent-amber-500" value="${escapeHtml(qt)}" ${chosenQt.has(qt) ? 'checked' : ''} />
                  <span>${escapeHtml(qt)}</span>
                </label>
              `).join('')}
            </div>
          </div>
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">What should the topic be?</label>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Np. skup się na rozdziałach 2-4..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
        `;
      } else if (kind === 'slide_deck') {
        html = `
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="space-y-1.5"><div class="font-semibold text-ink">Format</div>${pillGroup('format', ['Detailed Deck', 'Presenter Slides'], o.format)}</div>
            <div class="space-y-1.5"><div class="font-semibold text-ink">Length</div>${pillGroup('length', ['Short', 'Default'], o.length)}</div>
          </div>
          ${langSelectHtml(false)}
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">Describe the slide deck you want to create</label>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Opisz styl slajdów oraz grupę docelową..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
          <label class="flex items-center gap-2 text-xs text-ink cursor-pointer">
            <input type="checkbox" id="nm-cfg-slide-outline" class="accent-amber-500" ${o.review_outline ? 'checked' : ''} />
            <span>Review slide outline przed wygenerowaniem</span>
          </label>
        `;
      } else if (kind === 'mind_map') {
        html = `
          <div class="rounded-xl border border-amber-400/35 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
            Tryb hybrydowy: po wygenerowaniu w NotebookLM mapa otworzy się w grafie poziomym v2, gdzie możesz ją wzbogacić o opisy 2–3 zdaniowe i własne kafelki.
          </div>
          ${langSelectHtml(false)}
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">What should the topic be?</label>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Główny temat lub oś mapy myśli..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
        `;
      } else {
        // flashcards / infographic
        const lengthChoices = isEnglish ? ['Short', 'Default', 'Long'] : ['Short', 'Default'];
        if (!lengthChoices.includes(o.length)) o.length = 'Default';
        html = `
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            ${langSelectHtml(false)}
            <div class="space-y-1.5">
              <div class="font-semibold text-ink">Length ${!isEnglish ? '<span class="text-[10px] text-muted">(Long tylko dla English)</span>' : ''}</div>
              ${pillGroup('length', lengthChoices, o.length)}
            </div>
          </div>
          ${renderNmCfgSourcesHtml()}
          <div class="space-y-1.5">
            <label class="block font-semibold text-ink">What should the topic be?</label>
            <textarea id="nm-cfg-focus" rows="2" placeholder="Dodatkowe wytyczne lub fokus..." class="w-full rounded-xl border hairline bg-canvas px-3 py-2 text-xs text-ink">${escapeHtml(o.focus_prompt || '')}</textarea>
          </div>
        `;
      }

      body.innerHTML = html;

      // Wire interactive controls inside modal body
      body.querySelector('#nm-cfg-language')?.addEventListener('change', (e) => {
        nmState.cfgOptions.language = e.target.value;
        renderNmStudioConfigForm();
      });
      body.querySelector('#nm-cfg-focus')?.addEventListener('input', (e) => {
        nmState.cfgOptions.focus_prompt = e.target.value;
      });
      body.querySelector('#nm-cfg-producer-notes')?.addEventListener('change', (e) => {
        nmState.cfgOptions.review_producer_notes = Boolean(e.target.checked);
      });
      body.querySelector('#nm-cfg-slide-outline')?.addEventListener('change', (e) => {
        nmState.cfgOptions.review_outline = Boolean(e.target.checked);
      });
      body.querySelectorAll('.nm-cfg-src-chk').forEach((chk) => {
        chk.addEventListener('change', () => {
          nmState.cfgOptions.selected_sources = Array.from(body.querySelectorAll('.nm-cfg-src-chk:checked')).map((c) => c.value);
        });
      });
      body.querySelectorAll('.nm-cfg-qtype-chk').forEach((chk) => {
        chk.addEventListener('change', () => {
          const picked = Array.from(body.querySelectorAll('.nm-cfg-qtype-chk:checked')).map((c) => c.value);
          nmState.cfgOptions.question_types = picked.length ? picked : ['Multiple Choice'];
          renderNmStudioConfigForm();
        });
      });
      body.querySelectorAll('[data-nm-cfg-pill]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const prop = btn.getAttribute('data-nm-cfg-pill');
          const val = btn.getAttribute('data-nm-cfg-val');
          if (!prop) return;
          nmState.cfgOptions[prop] = val;
          if (prop === 'report_format') {
            nmState.cfgOptions.template = val === 'Interactive' ? 'Learning Overview' : 'Briefing Doc';
            nmState.cfgReportEditing = false;
          }
          renderNmStudioConfigForm();
        });
      });
      body.querySelectorAll('[data-nm-cfg-topic-chip]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const val = btn.getAttribute('data-nm-cfg-topic-chip') || '';
          nmState.cfgOptions.focus_prompt = val;
          const area = body.querySelector('#nm-cfg-focus');
          if (area) {
            area.value = val;
            area.focus();
          }
        });
      });
      body.querySelectorAll('[data-nm-cfg-tpl]').forEach((btn) => {
        btn.addEventListener('click', () => {
          nmState.cfgOptions.template = btn.getAttribute('data-nm-cfg-tpl') || 'Briefing Doc';
          const customPrompt = btn.getAttribute('data-nm-cfg-prompt');
          if (customPrompt) nmState.cfgOptions.focus_prompt = customPrompt;
          if (btn.getAttribute('data-nm-cfg-edit') === '1' || nmState.cfgOptions.template === 'Create Your Own') {
            nmState.cfgReportEditing = true;
          }
          renderNmStudioConfigForm();
        });
      });
    }

    async function openNmStudioConfigModal(artifactType) {
      const meta = NM_CFG_META[artifactType] || { title: artifactType, subtitle: '' };
      nmState.cfgArtifactType = artifactType;
      nmState.cfgReportEditing = false;

      // Wyłącznie Mind Map ma wybór (NotebookLM vs Mind Map v2 Wersja własna); 7 pozostałych działa przez NotebookLM
      const modeWrap = document.getElementById('nm-cfg-mode-wrap');
      const nlmBadge = document.getElementById('nm-cfg-nlm-only-badge');
      if (artifactType === 'mind_map') {
        modeWrap?.classList.remove('hidden');
        nlmBadge?.classList.add('hidden');
      } else {
        modeWrap?.classList.add('hidden');
        nlmBadge?.classList.remove('hidden');
        nmState.studioMode = 'notebooklm';
      }

      nmState.cfgOptions = {
        language: 'polski',
        format: artifactType === 'audio_overview' ? 'Deep Dive' : (artifactType === 'video_overview' ? 'Explainer' : (artifactType === 'slide_deck' ? 'Detailed Deck' : undefined)),
        visual_style: artifactType === 'video_overview' ? 'Auto-select' : undefined,
        report_format: artifactType === 'report' ? 'Document' : undefined,
        template: artifactType === 'report' ? 'Briefing Doc' : undefined,
        num_questions: artifactType === 'quiz' ? 'Standard' : undefined,
        difficulty: artifactType === 'quiz' ? 'Medium' : undefined,
        include_images: artifactType === 'quiz' ? 'Include' : undefined,
        question_types: artifactType === 'quiz' ? ['Multiple Choice'] : undefined,
        length: 'Default',
        selected_sources: [],
        focus_prompt: '',
      };

      document.getElementById('nm-cfg-title').textContent = meta.title;
      document.getElementById('nm-cfg-subtitle').textContent = meta.subtitle;
      syncNmCfgModeButtons();
      renderNmStudioConfigForm();
      document.getElementById('nm-studio-config-modal')?.classList.remove('hidden');

      if (artifactType === 'report' && nmState.notebookUrl) {
        try {
          const r = await fetch(`/api/notebook-manager/reports/suggested-templates?notebook_url=${encodeURIComponent(nmState.notebookUrl)}`);
          if (r.ok) {
            const payload = await r.json();
            nmState.cfgSuggestedTemplates = payload.templates || [];
            if (nmState.cfgArtifactType === 'report') renderNmStudioConfigForm();
          }
        } catch {}
      }
    }

