    async function launchNmStudioGeneration(artType, mode, options = {}) {
      if (!nmState.notebookUrl) return;
      const stBox = document.getElementById('nm-studio-task-status');
      if (stBox) {
        stBox.textContent = `Generowanie (${mode}): ${artType}...`;
        stBox.classList.remove('hidden');
      }
      try {
        const res = await fetch('/api/notebook-manager/studio/generate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_type: artType, mode, options }),
        });
        const task = await res.json();
        if (!res.ok) throw new Error(formatApiError(task));
        if (task.status === 'completed') {
          if (stBox) stBox.textContent = task.message;
          if (task.state) {
            nmState.data = task.state;
            renderNmWorkspace();
          }
          if (artType === 'mind_map') {
            openNmMindMapModal(false);
          } else if ((artType === 'timeline' || artType === 'cause_effect') && task.state?.artifacts?.length) {
            openNmArtifactPlayer(task.state.artifacts[0]);
          }
          return;
        }
        if (nmState.studioTimer) clearInterval(nmState.studioTimer);
        nmState.studioTimer = setInterval(async () => {
          const tRes = await fetch(`/api/notebook-manager/studio/tasks/${encodeURIComponent(task.task_id)}`);
          if (!tRes.ok) return;
          const tData = await tRes.json();
          if (stBox) stBox.textContent = `${tData.message} (${tData.progress || 0}%)`;
          if (tData.status === 'completed' || tData.status === 'failed') {
            clearInterval(nmState.studioTimer);
            nmState.studioTimer = null;
            if (tData.status === 'completed') {
              SoundFX.playSuccess();
              if (tData.state) {
                nmState.data = tData.state;
                renderNmWorkspace();
              }
              if (artType === 'mind_map') openNmMindMapModal(false);
            }
          }
        }, 1500);
      } catch (err) {
        if (stBox) stBox.textContent = `Błąd: ${err.message}`;
      }
    }

    document.getElementById('nm-art-modal-close-btn')?.addEventListener('click', () => {
      document.getElementById('nm-artifact-modal')?.classList.add('hidden');
    });

    document.getElementById('nm-cfg-close-btn')?.addEventListener('click', () => {
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
    });
    document.getElementById('nm-cfg-cancel-btn')?.addEventListener('click', () => {
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
    });
    document.getElementById('nm-cfg-submit-btn')?.addEventListener('click', () => {
      const artType = nmState.cfgArtifactType;
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
      if (artType) launchNmStudioGeneration(artType, nmState.studioMode, nmState.cfgOptions);
    });
    document.querySelectorAll('.nm-cfg-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        nmState.studioMode = btn.getAttribute('data-nm-cfg-mode') || 'notebooklm';
        syncNmCfgModeButtons();
      });
    });

    document.querySelectorAll('.nm-studio-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        nmState.studioMode = btn.getAttribute('data-nm-studio-mode') || 'notebooklm';
        syncNmCfgModeButtons();
      });
    });

    document.querySelectorAll('.nm-chat-chip').forEach((btn) => {
      btn.addEventListener('click', () => {
        const chip = btn.getAttribute('data-nm-chip') || '';
        nmState.chatModeChip = nmState.chatModeChip === chip ? '' : chip;
        document.querySelectorAll('.nm-chat-chip').forEach((b) => {
          const active = b.getAttribute('data-nm-chip') === nmState.chatModeChip;
          b.className = active
            ? 'nm-chat-chip rounded-full border border-amber-400 bg-amber-500/20 px-2.5 py-1 text-[10px] font-semibold text-amber-300'
            : 'nm-chat-chip rounded-full border hairline bg-surface px-2.5 py-1 text-[10px] font-medium text-muted hover:border-amber-400/50 hover:text-amber-300';
        });
      });
    });

    document.getElementById('nm-change-notebook-btn')?.addEventListener('click', () => {
      document.getElementById('nm-workspace-view')?.classList.add('hidden');
      document.getElementById('nm-entry-view')?.classList.remove('hidden');
    });

    function formatNmCacheTime(isoStr) {
      if (!isoStr) return '';
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr);
      const dd = String(d.getDate()).padStart(2, '0');
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const hh = String(d.getHours()).padStart(2, '0');
      const min = String(d.getMinutes()).padStart(2, '0');
      return `${dd}.${mm} ${hh}:${min}`;
    }

    window.loadNmNotebooksList = async function(forceRefresh = false) {
      const infoEl = document.getElementById('nm-notebooks-cache-info');
      const btn = document.getElementById('nm-load-list-btn');
      if (btn) btn.disabled = true;
      if (forceRefresh) {
        showNmEntryStatus(true, 'Odświeżanie listy notatników z Twojego konta Google w NotebookLM...');
      } else if (infoEl) {
        infoEl.textContent = 'Wczytywanie zapisanej listy z cache...';
      }
      try {
        const url = forceRefresh ? '/api/notebook-manager/notebooks?force_refresh=true' : '/api/notebook-manager/notebooks';
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        const sel = document.getElementById('nm-notebooks-select');
        const notebooks = data.notebooks || [];
        if (sel) {
          sel.innerHTML = '<option value="">-- Wybierz notatnik z listy --</option>';
          notebooks.forEach((nb) => {
            const opt = document.createElement('option');
            opt.value = nb.url;
            opt.textContent = nb.title || nb.url;
            sel.appendChild(opt);
          });
        }
        const ts = formatNmCacheTime(data.updated_at);
        const infoText = data.source === 'cache' && ts
          ? `Z cache (ostatnie odświeżenie: ${ts})`
          : (ts ? `Odświeżono z Google (${ts})` : `Załadowano ${notebooks.length} notatników.`);
        if (infoEl) infoEl.textContent = infoText;
        if (forceRefresh) {
          showNmEntryStatus(true, `Załadowano ${notebooks.length} notatników. ${infoText}`);
        }
      } catch (err) {
        if (infoEl) infoEl.textContent = '';
        showNmEntryStatus(false, `Błąd pobierania listy: ${err.message}`);
      } finally {
        if (btn) btn.disabled = false;
      }
    };

    document.getElementById('nm-load-list-btn')?.addEventListener('click', () => window.loadNmNotebooksList(true));

    document.getElementById('nm-create-topic-btn')?.addEventListener('click', async () => {
      const topic = (document.getElementById('nm-topic-input')?.value || '').trim();
      if (!topic) return showNmEntryStatus(false, 'Wpisz temat notatnika.');
      showNmEntryStatus(true, `Tworzenie notatnika w NotebookLM i wyszukiwanie źródeł dla: "${topic}"...`);
      try {
        const res = await fetch('/api/notebook-manager/open-topic', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ topic }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        openNmWorkspace(data);
      } catch (err) {
        showNmEntryStatus(false, `Błąd: ${err.message}`);
      }
    });

    document.getElementById('nm-create-sources-btn')?.addEventListener('click', async () => {
      const fd = new FormData();
      fd.append('title', (document.getElementById('nm-sources-title-input')?.value || '').trim() || 'Moje źródła — Learning OS');
      fd.append('folder_path', (document.getElementById('nm-folder-input')?.value || '').trim());
      fd.append('urls_text', document.getElementById('nm-urls-input')?.value || '');
      const files = Array.from(document.getElementById('nm-files-input')?.files || []);
      files.forEach((f) => fd.append('files', f));
      showNmEntryStatus(true, 'Tworzenie notatnika i dodawanie własnych źródeł w NotebookLM...');
      try {
        const res = await fetch('/api/notebook-manager/open-sources', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        openNmWorkspace(data);
      } catch (err) {
        showNmEntryStatus(false, `Błąd: ${err.message}`);
      }
    });

    document.getElementById('nm-open-existing-btn')?.addEventListener('click', async () => {
      const sel = document.getElementById('nm-notebooks-select');
      const selectedUrl = (sel?.value || '').trim();
      const manualUrl = (document.getElementById('nm-existing-url-input')?.value || '').trim();
      const targetUrl = manualUrl || selectedUrl;
      if (!targetUrl) return showNmEntryStatus(false, 'Wybierz notatnik z listy lub wklej jego URL/ID.');
      const title = sel?.selectedOptions?.[0]?.textContent || '';
      showNmEntryStatus(true, 'Otwieranie wybranego notatnika w NotebookLM...');
      try {
        const res = await fetch('/api/notebook-manager/open-existing', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: targetUrl, title }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        openNmWorkspace(data);
      } catch (err) {
        showNmEntryStatus(false, `Błąd: ${err.message}`);
      }
    });

    document.getElementById('nm-refresh-workspace-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      const res = await fetch('/api/notebook-manager/open-existing', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl }),
      });
      if (res.ok) openNmWorkspace(await res.json());
    });

    document.getElementById('nm-add-source-toggle-btn')?.addEventListener('click', () => {
      document.getElementById('nm-add-source-box')?.classList.toggle('hidden');
    });

    document.getElementById('nm-add-source-submit-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      const sourceType = document.getElementById('nm-add-source-type')?.value || 'text';
      const value = (document.getElementById('nm-add-source-value')?.value || '').trim();
      if (!value) return;
      const res = await fetch('/api/notebook-manager/sources/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, source_type: sourceType, value }),
      });
      if (res.ok) {
        nmState.data = await res.json();
        document.getElementById('nm-add-source-value').value = '';
        document.getElementById('nm-add-source-box')?.classList.add('hidden');
        renderNmWorkspace();
      }
    });

    document.getElementById('nm-chat-form')?.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      if (!nmState.notebookUrl) return;
      const input = document.getElementById('nm-chat-input');
      const prompt = (input?.value || '').trim();
      if (!prompt) return;
      const st = document.getElementById('nm-chat-status');
      if (st) st.textContent = 'Wysyłanie do NotebookLM...';
      input.value = '';
      try {
        const res = await fetch('/api/notebook-manager/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: nmState.notebookUrl, prompt, mode_chip: nmState.chatModeChip || null }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        nmState.data = data;
        renderNmWorkspace();
        if (st) st.textContent = 'Połączony z aktywnym notatnikiem';
      } catch (err) {
        if (st) st.textContent = `Błąd: ${err.message}`;
      }
    });

    document.querySelectorAll('.nm-studio-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (!nmState.notebookUrl) return;
        const artType = btn.getAttribute('data-nm-artifact');
        if (artType === 'comic') {
          document.getElementById('nm-comic-upload-input')?.click();
          return;
        }
        if (artType === 'timeline' || artType === 'cause_effect') {
          launchNmStudioGeneration(artType, 'custom', {});
          return;
        }
        openNmStudioConfigModal(artType);
      });
    });

    document.getElementById('nm-comic-upload-input')?.addEventListener('change', async (ev) => {
      const files = Array.from(ev.target.files || []);
      ev.target.value = '';
      if (!files.length || !nmState.notebookUrl) return;
      const stBox = document.getElementById('nm-studio-task-status');
      if (stBox) {
        stBox.textContent = `Przetwarzanie komiksu (${files.length} plików) przez OpenCV...`;
        stBox.classList.remove('hidden');
      }
      const fd = new FormData();
      fd.append('notebook_url', nmState.notebookUrl);
      files.forEach((f) => fd.append('files', f));
      try {
        const res = await fetch('/api/notebook-manager/comics/import', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        nmState.data = data.state;
        renderNmWorkspace();
        if (stBox) stBox.textContent = `Zaimportowano komiks: ${data.artifact?.title || ''}`;
        if (data.artifact) openNmArtifactPlayer(data.artifact);
      } catch (err) {
        if (stBox) stBox.textContent = `Błąd importu komiksu: ${err.message}`;
      }
    });

