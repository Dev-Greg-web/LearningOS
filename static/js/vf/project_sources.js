    function renderBadge(elId, ok, okLabel, failLabel, warnStyle = false) {
      const el = document.getElementById(elId);
      if (!el) return;
      const dotClass = ok ? 'bg-emerald-400 status-dot-pulse' : (warnStyle ? 'bg-amber-400' : 'bg-red-400');
      const textClass = ok ? 'text-emerald-300 border-emerald-400/25 bg-emerald-500/10' : (warnStyle ? 'text-amber-300 border-amber-400/25 bg-amber-500/10' : 'text-red-300 border-red-400/25 bg-red-500/10');
      el.className = `status-pill inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium truncate ${textClass}`;
      el.innerHTML = `<span class="h-1.5 w-1.5 rounded-full shrink-0 ${dotClass}"></span><span class="truncate">${escapeHtml(ok ? okLabel : failLabel)}</span>`;
    }

    async function loadHealth() {
      try {
        const res = await fetch('/api/health');
        const h = await res.json();
        const gSession = h.google_session || {};
        renderBadge(
          'status-google',
          Boolean(gSession.online),
          gSession.label || 'Gotowy (Auto-sesja)',
          gSession.label || 'Gotowy (Auto-sesja)',
          true
        );

        renderBadge('status-nvenc', Boolean(h.nvenc_available), 'Aktywny', h.active_codec || 'CPU');
        renderBadge('status-voicestudio', Boolean(h.voicestudio_status?.online), h.voicestudio_status?.details?.mode || 'Gotowe', 'Offline');
        renderBadge('status-comfyui', Boolean(h.comfyui_status?.online), 'Online', 'Offline');
        renderBadge('status-canva', Boolean(h.canva_status?.connected), 'Połączono', 'Niepołączono');

        renderBadge('dash-status-voicestudio', Boolean(h.voicestudio_status?.online), h.voicestudio_status?.details?.mode || 'Gotowe', 'Offline');
        renderBadge('dash-status-canva', Boolean(h.canva_status?.connected), 'Połączono', 'Niepołączono');
        if (!state.activeEventSource) {
          renderBadge('dash-status-vf', true, 'Gotowe', 'Gotowe');
        }

        document.getElementById('mobile-nvenc-pill').textContent = h.nvenc_available ? 'NVENC RTX' : (h.active_codec || 'CPU');
        document.getElementById('studio-lan-url').textContent = h.lan_url;
        document.getElementById('settings-lan-url').textContent = h.lan_url;
      } catch {
        // cichy fallback
      }
    }

    // Tematy
    function getParsedTopics() {
      return document.getElementById('topics-input').value
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter((line) => line.length > 0);
    }

    function updateTopicCounter() {
      const count = getParsedTopics().length;
      const suffix = count === 1 ? 'temat' : (count >= 2 && count <= 4 ? 'tematy' : 'tematów');
      document.getElementById('topics-counter').textContent = `${count} ${suffix}`;
    }

    document.getElementById('topics-input').addEventListener('input', updateTopicCounter);

    document.getElementById('fill-sample-topics-btn').addEventListener('click', () => {
      document.getElementById('topics-input').value = [
        'Jak działa akceleracja NVENC na RTX 2060',
        '3 zalety modularnej architektury w Pythonie',
        'Automatyzacja produkcji wideo w domowym studiu',
      ].join('\n');
      updateTopicCounter();
    });

    document.getElementById('topics-file-input').addEventListener('change', async (ev) => {
      const file = ev.target.files?.[0];
      if (!file) return;
      const text = await file.text();
      const lines = text
        .split(/\r?\n/)
        .map((row) => row.split(',')[0].replace(/^"|"$/g, '').trim())
        .filter((row) => row.length > 0 && row.toLowerCase() !== 'topic' && row.toLowerCase() !== 'temat');
      document.getElementById('topics-input').value = lines.join('\n');
      updateTopicCounter();
    });

    // Karty silników wizualnych
    async function loadEngines() {
      const res = await fetch('/api/engines');
      const data = await res.json();
      state.engines = data.visual || [];
      if (state.engines.length > 0 && !state.engines.some((e) => e.engine_id === state.selectedEngineId)) {
        state.selectedEngineId = data.default_visual || state.engines[0].engine_id;
      }
      renderEngineCards();
    }

    function renderEngineCards() {
      const container = document.getElementById('engine-cards');
      container.innerHTML = '';

      state.engines.forEach((eng) => {
        const active = eng.engine_id === state.selectedEngineId;
        const meta = ENGINE_META[eng.engine_id] || { icon: 'cpu', short: eng.display_name, sub: '' };
        const statusOk = eng.status?.online !== false;
        const statusDot = statusOk ? 'bg-emerald-400' : 'bg-slate-500';

        const card = document.createElement('button');
        card.type = 'button';
        card.dataset.engineId = eng.engine_id;
        card.className = active
          ? 'flex flex-col justify-between gap-2.5 rounded-xl border border-accent bg-surface p-3.5 text-left transition-colors duration-150'
          : 'flex flex-col justify-between gap-2.5 rounded-xl border hairline bg-surface/60 p-3.5 text-left hover:bg-surfaceHover transition-colors duration-150';

        card.innerHTML = `
          <div class="flex w-full items-center justify-between">
            <i data-lucide="${escapeHtml(meta.icon)}" class="h-4 w-4 ${active ? 'text-accent' : 'text-muted'}"></i>
            <span class="h-2 w-2 rounded-full ${statusDot}" title="${escapeHtml(eng.status?.label || '')}"></span>
          </div>
          <div>
            <div class="font-display text-sm font-semibold text-ink whitespace-nowrap">${escapeHtml(meta.short)}</div>
            <div class="text-xs text-muted mt-0.5 truncate">${escapeHtml(meta.sub)}</div>
          </div>
        `;
        card.addEventListener('click', () => {
          state.selectedEngineId = eng.engine_id;
          renderEngineCards();
        });
        container.appendChild(card);
      });
      updateNotebookLmExistingVisibility();
      refreshIcons();
    }

    function formatNotebookCacheTime(isoStr) {
      if (!isoStr) return '';
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr);
      const dd = String(d.getDate()).padStart(2, '0');
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const hh = String(d.getHours()).padStart(2, '0');
      const min = String(d.getMinutes()).padStart(2, '0');
      return `${dd}.${mm} ${hh}:${min}`;
    }

    async function loadVfNotebooksList(forceRefresh = false) {
      const btn = document.getElementById('fetch-notebooks-btn');
      const statusEl = document.getElementById('notebooks-status');
      const sel = document.getElementById('existingNotebook');
      if (!sel || !statusEl) return;
      if (btn) btn.disabled = true;
      statusEl.textContent = forceRefresh
        ? 'Łączenie z NotebookLM w Edge i odświeżanie listy z Google...'
        : 'Wczytywanie zapisanej listy notatników...';
      try {
        const url = forceRefresh ? '/api/notebooklm/notebooks?force_refresh=true' : '/api/notebooklm/notebooks';
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd pobierania notatników.');
        const notebooks = data.notebooks || [];
        sel.innerHTML = '';
        if (notebooks.length === 0) {
          sel.innerHTML = '<option value="">Nie znaleziono notatników na koncie</option>';
          statusEl.textContent = 'Brak znalezionych notatników.';
          return;
        }
        const titleCounts = {};
        notebooks.forEach((nb) => {
          const t = (nb.title || 'Notatnik').trim();
          titleCounts[t] = (titleCounts[t] || 0) + 1;
        });

        notebooks.forEach((nb) => {
          const opt = document.createElement('option');
          const cleanTitle = (nb.title || 'Notatnik').trim();
          opt.value = nb.url || '';
          opt.dataset.title = cleanTitle;
          if (titleCounts[cleanTitle] > 1 && nb.url) {
            const shortId = nb.url.replace(/\/+$/, '').split('/').pop().slice(0, 6);
            opt.textContent = `${cleanTitle} (${shortId})`;
          } else {
            opt.textContent = cleanTitle;
          }
          sel.appendChild(opt);
        });
        const ts = formatNotebookCacheTime(data.updated_at);
        if (data.source === 'cache' && ts) {
          statusEl.textContent = `Z cache (ostatnie odświeżenie: ${ts}) — ${notebooks.length} notatników`;
        } else if (ts) {
          statusEl.textContent = `Odświeżono z Google (${ts}) — ${notebooks.length} notatników`;
        } else {
          statusEl.textContent = `Pobrano ${notebooks.length} notatników.`;
        }
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    function updateNotebookLmExistingVisibility() {
      const section = document.getElementById('notebooklm-existing-section');
      const controls = document.getElementById('existing-notebook-controls');
      const useExisting = document.getElementById('use-existing-notebook');
      if (!section || !controls || !useExisting) return;
      if (state.selectedEngineId === 'notebooklm') {
        section.classList.remove('hidden');
        controls.classList.toggle('hidden', !useExisting.checked);
        if (!state.vfNotebooksAutoLoaded) {
          state.vfNotebooksAutoLoaded = true;
          loadVfNotebooksList(false);
        }
      } else {
        section.classList.add('hidden');
      }
    }

    document.getElementById('use-existing-notebook')?.addEventListener('change', updateNotebookLmExistingVisibility);

    document.getElementById('fetch-notebooks-btn')?.addEventListener('click', () => loadVfNotebooksList(true));

    // Tryb źródeł wiedzy: Auto-Research vs Moje źródła (Lokalna Baza Wiedzy)
    state.sourceMode = 'auto_research';
    state.localSourceSessionId = '';
    state.localSources = [];

    function renderLocalSourcesList() {
      const listEl = document.getElementById('local-sources-list');
      const statusEl = document.getElementById('local-sources-status');
      if (!listEl || !statusEl) return;

      const items = state.localSources || [];
      const activeCount = items.filter((it) => it.status === 'ok' && it.enabled).length;
      const errCount = items.filter((it) => it.status !== 'ok').length;
      statusEl.textContent = items.length
        ? `${activeCount} aktywnych / ${items.length} wykrytych${errCount ? ` (${errCount} pominiętych/błędów)` : ''}`
        : 'Brak wczytanych źródeł.';

      if (items.length === 0) {
        listEl.innerHTML = '<div class="px-3 py-2.5 text-xs text-muted">Dodaj pliki, cały folder „Brain” albo wklej linki powyżej.</div>';
        return;
      }

      listEl.innerHTML = '';
      items.forEach((it) => {
        const isOk = it.status === 'ok';
        const row = document.createElement('div');
        row.className = 'flex items-center justify-between gap-2 px-3 py-2 text-xs hover:bg-surfaceHover/50';
        const badgeHtml = isOk
          ? `<span class="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">Przetworzono (${Number(it.char_count || 0).toLocaleString('pl-PL')} zn.)</span>`
          : `<span class="rounded bg-red-500/15 px-1.5 py-0.5 text-[10px] font-medium text-red-300" title="${escapeHtml(it.error || '')}">${it.status === 'error' ? 'Błąd' : 'Pominięto'}: ${escapeHtml((it.error || 'nieobsługiwany').slice(0, 36))}</span>`;

        row.innerHTML = `
          <label class="flex items-center gap-2 min-w-0 flex-1 cursor-pointer">
            <input type="checkbox" data-source-toggle="${escapeHtml(it.id)}"
                   ${isOk && it.enabled ? 'checked' : ''} ${isOk ? '' : 'disabled'}
                   class="h-3.5 w-3.5 rounded border hairline bg-canvas accent-accent shrink-0" />
            <span class="shrink-0">${escapeHtml(it.icon || '📄')}</span>
            <span class="font-medium text-ink truncate">${escapeHtml(it.name)}</span>
          </label>
          <div class="flex items-center gap-1.5 shrink-0">
            ${badgeHtml}
            <button type="button" data-source-remove="${escapeHtml(it.id)}"
                    title="Usuń źródło z listy"
                    class="rounded border hairline px-1.5 py-0.5 text-[10px] text-muted hover:border-red-500/60 hover:text-red-400">✕</button>
          </div>
        `;
        row.querySelector(`[data-source-toggle="${it.id}"]`)?.addEventListener('change', (ev) => {
          it.enabled = Boolean(ev.target.checked);
          renderLocalSourcesList();
        });
        row.querySelector(`[data-source-remove="${it.id}"]`)?.addEventListener('click', () => {
          state.localSources = state.localSources.filter((x) => x.id !== it.id);
          renderLocalSourcesList();
        });
        listEl.appendChild(row);
      });
    }

    async function uploadLocalFiles(fileList) {
      const files = Array.from(fileList || []);
      if (!files.length) return;
      const statusEl = document.getElementById('local-sources-status');
      statusEl.textContent = `Przetwarzanie ${files.length} plików...`;
      const fd = new FormData();
      files.forEach((f) => fd.append('files', f));
      const linksVal = (document.getElementById('local-links-input')?.value || '').trim();
      if (linksVal) fd.append('links', linksVal);
      if (state.localSourceSessionId) fd.append('session_id', state.localSourceSessionId);
      try {
        const res = await fetch('/api/sources/upload', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd wgrywania plików.');
        state.localSourceSessionId = data.session_id || state.localSourceSessionId;
        state.localSources = data.items || [];
        renderLocalSourcesList();
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
      }
    }

    document.querySelectorAll('.source-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const mode = btn.dataset.sourceMode || 'auto_research';
        if (typeof window.setVfSourceMode === 'function') {
          window.setVfSourceMode(mode);
        } else {
          state.sourceMode = mode;
          document.querySelectorAll('.source-mode-btn').forEach((b) => {
            const active = b === btn;
            b.className = active
              ? 'source-mode-btn rounded-md px-3 py-1 text-xs font-semibold bg-surface text-ink transition-colors'
              : 'source-mode-btn rounded-md px-3 py-1 text-xs font-medium text-muted hover:text-ink transition-colors';
          });
          document.getElementById('local-sources-panel')?.classList.toggle('hidden', state.sourceMode !== 'local_sources');
          document.getElementById('comic-source-panel')?.classList.toggle('hidden', state.sourceMode !== 'comic');
          document.getElementById('comic-cast-panel')?.classList.toggle('hidden', state.sourceMode !== 'comic');
        }
      });
    });

    document.getElementById('local-files-input')?.addEventListener('change', (ev) => uploadLocalFiles(ev.target.files));
    document.getElementById('local-folder-input')?.addEventListener('change', (ev) => uploadLocalFiles(ev.target.files));

    const dropZone = document.getElementById('local-drop-zone');
    if (dropZone) {
      dropZone.addEventListener('dragover', (ev) => {
        ev.preventDefault();
        dropZone.classList.add('border-amber-400');
      });
      dropZone.addEventListener('dragleave', () => dropZone.classList.remove('border-amber-400'));
      dropZone.addEventListener('drop', (ev) => {
        ev.preventDefault();
        dropZone.classList.remove('border-amber-400');
        if (ev.dataTransfer?.files?.length) uploadLocalFiles(ev.dataTransfer.files);
      });
    }

    document.getElementById('scan-folder-btn')?.addEventListener('click', async () => {
      const folderPath = (document.getElementById('local-folder-path')?.value || '').trim();
      const statusEl = document.getElementById('local-sources-status');
      if (!folderPath) {
        statusEl.textContent = 'Wpisz ścieżkę lokalnego folderu, np. D:\\Brain';
        return;
      }
      statusEl.textContent = `Skanowanie folderu ${folderPath}...`;
      try {
        const res = await fetch('/api/sources/scan-folder', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            folder_path: folderPath,
            links: (document.getElementById('local-links-input')?.value || '').trim(),
            session_id: state.localSourceSessionId || null,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd skanowania folderu.');
        state.localSourceSessionId = data.session_id || state.localSourceSessionId;
        state.localSources = data.items || [];
        renderLocalSourcesList();
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
      }
    });

    document.getElementById('parse-links-btn')?.addEventListener('click', async () => {
      const links = (document.getElementById('local-links-input')?.value || '').trim();
      const statusEl = document.getElementById('local-sources-status');
      if (!links) {
        statusEl.textContent = 'Wklej co najmniej jeden link http(s):// powyżej.';
        return;
      }
      statusEl.textContent = 'Pobieranie transkrypcji YouTube i tekstów WWW...';
      try {
        const res = await fetch('/api/sources/parse-links', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ links, session_id: state.localSourceSessionId || null }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd pobierania linków.');
        state.localSourceSessionId = data.session_id || state.localSourceSessionId;
        state.localSources = data.items || [];
        renderLocalSourcesList();
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
      }
    });

    // Galeria 26 stylów wizualnych (10 dotychczasowych + 16 nowych z NotebookLM) z dedykowanymi ilustracjami SVG
