    // Kolorowe logi SSE
    function renderColoredLogs(logs) {
      const term = document.getElementById('live-terminal');
      term.innerHTML = '';
      logs.forEach((line) => {
        const row = document.createElement('div');
        if (line.includes('BŁĄD') || line.includes('ERROR')) {
          row.className = 'text-red-400';
        } else if (line.includes('[Resume]')) {
          row.className = 'text-cyan-300';
        } else if (line.includes('[Gemini')) {
          row.className = 'text-amber-300';
        } else if (line.includes('[NotebookLM]')) {
          row.className = 'text-sky-300';
        } else if (line.includes('[FFmpeg]') || line.includes('Film gotowy')) {
          row.className = 'text-emerald-400';
        } else {
          row.className = 'text-slate-300';
        }
        row.textContent = line;
        term.appendChild(row);
      });
      term.scrollTop = term.scrollHeight;
    }

    document.getElementById('clear-logs-btn').addEventListener('click', () => {
      document.getElementById('live-terminal').innerHTML = '<div class="text-muted">Dziennik wyczyszczony.</div>';
    });

    // Zwijany prawy panel Render & Logi SSE (Drawer)
    function setRenderDrawerOpen(open) {
      const drawer = document.getElementById('render-drawer');
      const backdropEl = document.getElementById('render-drawer-backdrop');
      if (!drawer) return;
      if (open) {
        drawer.classList.remove('hidden');
        drawer.classList.add('flex');
        backdropEl?.classList.remove('hidden');
        requestAnimationFrame(() => drawer.classList.remove('translate-x-full'));
      } else {
        drawer.classList.add('translate-x-full');
        backdropEl?.classList.add('hidden');
        setTimeout(() => {
          if (drawer.classList.contains('translate-x-full')) {
            drawer.classList.add('hidden');
            drawer.classList.remove('flex');
          }
        }, 200);
      }
    }

    document.getElementById('toggle-render-drawer-btn')?.addEventListener('click', () => {
      const drawer = document.getElementById('render-drawer');
      const isClosed = !drawer || drawer.classList.contains('hidden') || drawer.classList.contains('translate-x-full');
      setRenderDrawerOpen(isClosed);
    });
    document.getElementById('close-render-drawer-btn')?.addEventListener('click', () => setRenderDrawerOpen(false));
    document.getElementById('render-drawer-backdrop')?.addEventListener('click', () => setRenderDrawerOpen(false));

    // Silnik dźwiękowy UI Sound FX (100% Web Audio API + powiadomienia systemowe)

    function subscribeToJob(jobId) {
      setRenderDrawerOpen(true);
      const resumeBtn = document.getElementById('resume-job-btn');
      resumeBtn?.classList.add('hidden');
      state.lastFailedJobId = null;
      if (state.activeEventSource) state.activeEventSource.close();
      const es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`);
      state.activeEventSource = es;
      let seenLogCount = 0;
      let lastStepStage = '';
      let completionHandled = false;
      let errorHandled = false;

      es.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.heartbeat) return;

        document.getElementById('live-stage').textContent = data.stage || 'Przetwarzanie';
        document.getElementById('live-current-topic').textContent = data.current_topic || 'Przetwarzanie kolejki';
        document.getElementById('live-topics-progress').textContent = `${data.completed_topics || 0} / ${data.total_topics || 0} tematów`;
        const pct = Number(data.progress || 0);
        document.getElementById('live-percent').textContent = `${pct}%`;
        const pill = document.getElementById('drawer-progress-pill');
        if (pill) pill.textContent = `${pct}%`;
        document.getElementById('live-progress-bar').style.width = `${pct}%`;

        const dashJobPct = document.getElementById('dash-job-progress-pill');
        if (dashJobPct) dashJobPct.textContent = `${pct}%`;
        const dashJobText = document.getElementById('dash-job-status-text');
        if (dashJobText) {
          dashJobText.textContent = `${data.stage || 'Przetwarzanie'}${data.current_topic ? ' — ' + data.current_topic : ''}`;
        }
        if (data.status === 'failed' || Boolean(data.error)) {
          renderBadge('dash-status-vf', false, 'Błąd', 'Błąd');
        } else if (data.status === 'completed' || pct >= 100) {
          renderBadge('dash-status-vf', true, 'Ukończono', 'Ukończono');
        } else {
          renderBadge('dash-status-vf', false, 'Renderowanie', `Render ${pct}%`, true);
        }

        if (data.preview_image_url) {
          const img = document.getElementById('live-preview-img');
          const ph = document.getElementById('live-preview-placeholder');
          img.src = `${data.preview_image_url}?t=${Date.now()}`;
          img.classList.remove('hidden');
          ph.classList.add('hidden');
        }

        const canvaBox = document.getElementById('live-canva-summary');
        if (canvaBox && data.canva_thumbnail_url) {
          canvaBox.classList.remove('hidden');
          const thumbEl = document.getElementById('live-canva-thumb-img');
          const editLink = document.getElementById('live-canva-edit-link');
          if (thumbEl) thumbEl.src = `${data.canva_thumbnail_url}?t=${Date.now()}`;
          if (editLink) editLink.href = data.canva_edit_url || 'https://www.canva.com';
        }

        const logs = Array.isArray(data.logs) ? data.logs : [];
        const newLogs = logs.slice(seenLogCount);
        seenLogCount = logs.length;
        if (logs.length > 0) {
          renderColoredLogs(logs);
        }

        const stageStr = String(data.stage || '');
        const hasErrorLog = newLogs.some((l) => l.includes('BŁĄD:') || l.includes('ERROR:'));
        const hasSuccessLog = newLogs.some(
          (l) => l.includes('Film gotowy') || l.includes('Plik gotowy') || l.includes('Ukończono całą kolejkę')
        );
        const hasMilestoneLog = newLogs.some(
          (l) =>
            l.includes('Wygenerowano') ||
            l.includes('Start syntezy mowy') ||
            l.includes('Montaż wideo MP4') ||
            l.includes('Dodano ostry slajd PNG z Canvy')
        );

        if ((data.status === 'failed' || Boolean(data.error) || hasErrorLog) && !errorHandled) {
          errorHandled = true;
          SoundFX.playError();
          SoundFX.notifyIfHidden('AI Video Factory — Błąd', 'Sprawdź dziennik renderowania.');
        } else if (
          (data.status === 'completed' || pct >= 100 || hasSuccessLog) &&
          !completionHandled &&
          !errorHandled
        ) {
          completionHandled = true;
          SoundFX.playSuccess();
          SoundFX.notifyIfHidden('AI Video Factory — Gotowe!', 'Film został wyrenderowany.');
        } else if (!completionHandled && !errorHandled) {
          const stageMilestone =
            stageStr !== lastStepStage &&
            (stageStr.includes('Synteza mowy') || stageStr.includes('Montaż FFmpeg'));
          if (stageMilestone || hasMilestoneLog) {
            lastStepStage = stageStr;
            SoundFX.playStep();
          }
        }

        if (data.status === 'completed' || data.status === 'failed') {
          if (data.status === 'failed') {
            state.lastFailedJobId = jobId;
            document.getElementById('resume-job-btn')?.classList.remove('hidden');
          } else {
            state.lastFailedJobId = null;
            document.getElementById('resume-job-btn')?.classList.add('hidden');
          }
          es.close();
          state.activeEventSource = null;
          loadGallery();
          loadHealth();
        }
      };
    }

    // Inspektor DaVinci Resolve + Drag & Snap + Playback Bar + Pro HTML5/ASS Presety

    document.getElementById('resume-job-btn')?.addEventListener('click', async () => {
      if (!state.lastFailedJobId) return;
      const resumeBtn = document.getElementById('resume-job-btn');
      const errEl = document.getElementById('studio-error');
      resumeBtn.disabled = true;
      errEl?.classList.add('hidden');
      try {
        SoundFX.playStart();
        const res = await fetch(`/api/jobs/${encodeURIComponent(state.lastFailedJobId)}/resume`, {
          method: 'POST',
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data, 'Nie udało się wznowić zadania.'));
        subscribeToJob(data.job_id);
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove('hidden');
        }
      } finally {
        resumeBtn.disabled = false;
      }
    });


    // Start automatycznej produkcji
    document.getElementById('factory-form').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const errEl = document.getElementById('studio-error');
      errEl.classList.add('hidden');

      const useExistingChecked =
        state.selectedEngineId === 'notebooklm' &&
        document.getElementById('use-existing-notebook')?.checked;

      const selNotebook = document.getElementById('existingNotebook');
      const selectedOpt = selNotebook?.selectedOptions?.[0];
      const notebookUrl = useExistingChecked ? (selectedOpt?.value || '').trim() : '';
      const notebookTitle = useExistingChecked ? (selectedOpt?.dataset?.title || selectedOpt?.textContent || '').trim() : '';

      if (useExistingChecked && !notebookUrl && (!notebookTitle || notebookTitle.startsWith('--'))) {
        errEl.textContent = 'Pobierz i wybierz istniejący notatnik z listy albo odznacz opcję „Użyj gotowego notatnika”.';
        errEl.classList.remove('hidden');
        return;
      }

      let topics = getParsedTopics();
      if (state.sourceMode === 'local_sources') {
        const selectedIds = (state.localSources || [])
          .filter((it) => it.status === 'ok' && it.enabled)
          .map((it) => it.id);
        if (!state.localSourceSessionId || selectedIds.length === 0) {
          errEl.textContent = 'W trybie „Moje źródła” wgraj pliki/folder lub dodaj linki i zaznacz co najmniej jedno przetworzone źródło.';
          errEl.classList.remove('hidden');
          return;
        }
        if (topics.length === 0) {
          topics = [notebookTitle || 'Lokalna Baza Wiedzy'];
        }
      }
      if (state.sourceMode === 'comic') {
        if (!window.vfComicProject || !(window.vfComicProject.panels || []).length) {
          errEl.textContent = 'W trybie „Komiks” wgraj najpierw plik PDF lub plansze komiksu.';
          errEl.classList.remove('hidden');
          return;
        }
        if (topics.length === 0) {
          topics = [window.vfComicProject.title || 'Komiks edukacyjny'];
        }
      }
      if (useExistingChecked && topics.length === 0) {
        topics = [notebookTitle || 'Notatnik NotebookLM'];
      }
      if (topics.length === 0) {
        errEl.textContent = 'Wpisz co najmniej jeden temat filmu albo kliknij "Wstaw przykłady".';
        errEl.classList.remove('hidden');
        return;
      }

      const btn = document.getElementById('start-factory-btn');
      btn.disabled = true;
      SoundFX.playStart();
      SoundFX.requestNotificationPermission();

      const selectedSourceIds = state.sourceMode === 'local_sources'
        ? (state.localSources || []).filter((it) => it.status === 'ok' && it.enabled).map((it) => it.id)
        : null;

      try {
        const payload = {
          topics,
          visual_engine: state.selectedEngineId,
          audio_engine: 'voicestudio',
          aspect_ratio: document.querySelector('input[name="aspect_ratio"]:checked')?.value || '16:9',
          burn_subtitles: document.getElementById('burn-subtitles').checked,
          music_track: document.getElementById('music-select').value || null,
          audio_ducking: Boolean(document.getElementById('audio-ducking-enabled')?.checked ?? true),
          ducking_level_pct: parseInt(document.getElementById('audio-ducking-level')?.value || '20', 10),
          gemini_model: document.getElementById('geminiModel').value || 'Domyślny',
          notebook_url: notebookUrl || null,
          notebook_title: notebookTitle || null,
          nlm_style: state.selectedNlmStyleId || 'casino_emerald_gold',
          nlm_brief: (document.getElementById('nlmBriefText')?.value || '').trim() || null,
          slide_transitions: window.vfSlideDeckTransitions || null,
          slide_deck_slides: Array.isArray(window.vfSlideDeckSlides)
            ? window.vfSlideDeckSlides.filter((sl) => sl.selected !== false)
            : null,
          comic_project: state.sourceMode === 'comic' ? (window.vfComicProject || null) : null,
          comic_voice_cast: state.sourceMode === 'comic' && typeof window.getComicVoiceCast === 'function'
            ? window.getComicVoiceCast()
            : null,
          nlm_format: document.getElementById('nlmFormat')?.value || 'Presenter Slides',
          nlm_length: document.getElementById('nlmLength')?.value || 'Default',
          nlm_language: document.getElementById('nlmLanguage')?.value || 'polski',
          source_mode: state.sourceMode || 'auto_research',
          local_source_session_id: state.localSourceSessionId || null,
          selected_source_ids: selectedSourceIds,
          use_user_images_as_slides: Boolean(document.getElementById('use-user-images-broll')?.checked),
          use_canva_assets: Boolean(document.getElementById('use-canva-assets')?.checked),
          resume_from_cache: Boolean(document.getElementById('resume-from-cache')?.checked ?? true),
          subtitle_style: { ...subtitleState.cfg },
          voicestudio: {
            mode: document.getElementById('vs-mode').value,
            voice: document.getElementById('vs-voice-select')?.value || document.getElementById('vs-voice').value,
            speed: parseFloat(document.getElementById('vs-speed').value || '1.0'),
            api_url: document.getElementById('vs-url').value,
          },
        };

        const res = await fetch('/api/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data, 'Błąd uruchomienia.'));
        subscribeToJob(data.job_id);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove('hidden');
      } finally {
        btn.disabled = false;
      }
    });

