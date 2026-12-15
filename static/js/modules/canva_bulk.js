    // =========================================================================
    // MODUŁ AKTYWNY: Canva Bulk Create (Auto-Unzip .zip + Zgoda + Planowanie 18:00)
    // =========================================================================
    const canvaBulkState = {
      step: 1,
      pollTimer: null,
      watchTick: 0,
      foldersDirty: false,
      data: null,
    };

    function switchCanvaBulkStep(stepNum) {
      const target = Math.min(3, Math.max(1, Number(stepNum) || 1));
      canvaBulkState.step = target;
      document.querySelectorAll('.cb-step-panel').forEach((panel) => {
        panel.classList.toggle('hidden', panel.id !== `cb-step-${target}`);
      });
      document.querySelectorAll('.cb-step-btn').forEach((btn) => {
        const active = Number(btn.dataset.cbStep) === target;
        btn.className = active
          ? 'cb-step-btn ui-smooth rounded-full px-3.5 py-1.5 text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-400/40'
          : 'cb-step-btn ui-smooth rounded-full px-3.5 py-1.5 text-xs font-medium text-muted hover:text-ink border border-transparent';
      });
    }

    function stopCanvaBulkPolling() {
      if (canvaBulkState.pollTimer) {
        clearInterval(canvaBulkState.pollTimer);
        canvaBulkState.pollTimer = null;
      }
    }

    function startCanvaBulkPolling() {
      stopCanvaBulkPolling();
      canvaBulkState.pollTimer = setInterval(async () => {
        if (state.activeModule !== 'canva-bulk') {
          stopCanvaBulkPolling();
          return;
        }
        canvaBulkState.watchTick += 1;
        const autoWatch = Boolean(canvaBulkState.data?.folder_config?.auto_watch && canvaBulkState.data?.folder_config?.configured);
        if (autoWatch && canvaBulkState.watchTick % 2 === 0) {
          try {
            const res = await fetch('/api/canva-bulk/scan-zips', { method: 'POST' });
            if (res.ok) {
              renderCanvaBulkState(await res.json());
              return;
            }
          } catch {}
        }
        loadCanvaBulkState(true);
      }, 3000);
    }

    function showCanvaBulkFoldersStatus(ok, msg) {
      const el = document.getElementById('cb-folders-status');
      if (!el) return;
      el.textContent = msg;
      el.className = ok ? 'text-[11px] text-emerald-400 font-medium' : 'text-[11px] text-red-400';
      el.classList.remove('hidden');
    }

    function renderCanvaBulkState(data) {
      canvaBulkState.data = data;
      const clips = Array.isArray(data.clips) ? data.clips : [];
      const pending = Array.isArray(data.pending_move) ? data.pending_move : [];
      const counts = data.counts || {};
      const pub = data.publisher || {};
      const settings = data.settings || {};
      const fcfg = data.folder_config || {};

      const pill = document.getElementById('cb-summary-pill');
      if (pill) pill.textContent = `${clips.length} klipów`;

      const zipBadge = document.getElementById('cb-zip-count-badge');
      if (zipBadge) zipBadge.textContent = `${data.processed_zips_count || 0} .zip`;

      const countsBar = document.getElementById('cb-counts-bar');
      if (countsBar) {
        countsBar.textContent = `Oczekuje zgody: ${counts.pending_move || 0} · Zaplanowano: ${counts.ready || 0} · Wysłano: ${counts.uploaded || 0} · Błąd: ${counts.error || 0}`;
      }

      const pubPill = document.getElementById('cb-pub-state-pill');
      if (pubPill) pubPill.textContent = pub.state || 'idle';

      const promptInput = document.getElementById('cb-prompt-input');
      if (promptInput && !promptInput.matches(':focus') && data.prompt) {
        promptInput.value = data.prompt;
      }

      const dlInput = document.getElementById('cb-downloads-dir-input');
      const targetInput = document.getElementById('cb-target-dir-input');
      const watchChk = document.getElementById('cb-auto-watch-toggle');
      if (!canvaBulkState.foldersDirty) {
        if (dlInput && !dlInput.matches(':focus') && fcfg.downloads_dir !== undefined) dlInput.value = fcfg.downloads_dir;
        if (targetInput && !targetInput.matches(':focus') && fcfg.target_video_dir !== undefined) targetInput.value = fcfg.target_video_dir;
        if (watchChk && fcfg.auto_watch !== undefined) watchChk.checked = Boolean(fcfg.auto_watch);
      }

      const titleInput = document.getElementById('cb-yt-title');
      if (titleInput && !titleInput.matches(':focus') && settings.title_template) titleInput.value = settings.title_template;
      const descInput = document.getElementById('cb-yt-desc');
      if (descInput && !descInput.matches(':focus') && settings.description_template) descInput.value = settings.description_template;
      const tagsInput = document.getElementById('cb-yt-tags');
      if (tagsInput && !tagsInput.matches(':focus') && settings.tags !== undefined) tagsInput.value = settings.tags;
      const privSel = document.getElementById('cb-yt-privacy');
      if (privSel && !privSel.matches(':focus') && settings.privacy) privSel.value = settings.privacy;
      const modeSel = document.getElementById('cb-yt-mode');
      if (modeSel && !modeSel.matches(':focus') && settings.upload_mode) modeSel.value = settings.upload_mode;
      const intInput = document.getElementById('cb-yt-interval');
      if (intInput && !intInput.matches(':focus') && settings.interval_seconds !== undefined) intInput.value = settings.interval_seconds;
      const limInput = document.getElementById('cb-yt-daily-limit');
      if (limInput && !limInput.matches(':focus') && settings.daily_limit !== undefined) limInput.value = settings.daily_limit;

      // Żądanie zgody przed przeniesieniem plików do folderu wideo
      const consentCard = document.getElementById('cb-move-consent-card');
      const targetDirLabel = document.getElementById('cb-pending-target-dir');
      const pendingListEl = document.getElementById('cb-pending-files-list');
      if (consentCard) {
        consentCard.classList.toggle('hidden', pending.length === 0);
        if (targetDirLabel) targetDirLabel.textContent = fcfg.target_video_dir || '';
        if (pendingListEl) {
          pendingListEl.innerHTML = pending.map((p) => `
            <div class="truncate rounded border hairline bg-surface/60 px-2 py-1" title="${escapeHtml(p.filename)}">
              ${escapeHtml(p.filename)} <span class="text-muted">(${escapeHtml(p.source_zip)})</span>
            </div>
          `).join('');
        }
      }

      // Tabela kolejki i harmonogramu 18:00
      const tableBody = document.getElementById('cb-clips-table');
      if (tableBody) {
        if (clips.length === 0) {
          tableBody.innerHTML = '<tr><td colspan="4" class="py-6 text-center text-muted">Brak przeniesionych klipów. Wyeksportuj .zip z Canvy, zeskanuj folder pobierania i potwierdź przeniesienie.</td></tr>';
        } else {
          tableBody.innerHTML = clips.map((c) => {
            const st = c.status || 'Zaplanowano (Gotowy plik)';
            let badgeCls = 'border hairline bg-control text-muted';
            if (st.includes('Gotowy')) badgeCls = 'border-amber-400/40 bg-amber-500/15 text-amber-300';
            if (st === 'Wysłano na YouTube') badgeCls = 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300';
            if (st === 'Błąd') badgeCls = 'border-red-400/40 bg-red-500/15 text-red-300';
            return `
              <tr>
                <td class="py-2.5 pr-3 align-top font-mono text-[11px] font-bold text-amber-300">${escapeHtml(c.clip_id)}</td>
                <td class="py-2.5 pr-3 align-top font-mono text-[11px] text-ink">${escapeHtml(c.filename || '—')}</td>
                <td class="py-2.5 pr-3 align-top font-mono text-[11px] text-cyan-300 whitespace-nowrap">${escapeHtml(c.scheduled_at || '—')}</td>
                <td class="py-2.5 align-top space-y-1">
                  <span class="inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badgeCls}">${escapeHtml(st)}</span>
                  ${c.youtube_url ? `<div><a href="${escapeHtml(c.youtube_url)}" target="_blank" rel="noopener noreferrer" class="text-[10px] text-cyan-300 hover:underline">Otwórz na YouTube</a></div>` : ''}
                  ${c.error ? `<div class="text-[10px] text-red-300 max-w-xs break-words">${escapeHtml(c.error)}</div>` : ''}
                </td>
              </tr>
            `;
          }).join('');
        }
      }

      const logsEl = document.getElementById('cb-pub-logs');
      if (logsEl && Array.isArray(pub.logs) && pub.logs.length > 0) {
        logsEl.innerHTML = pub.logs.map((ln) => `<div class="text-ink/90">${escapeHtml(ln)}</div>`).join('');
        logsEl.scrollTop = logsEl.scrollHeight;
      }

      if (state.activeModule === 'canva-bulk' && (pub.state === 'running' || pub.state === 'paused' || (fcfg.auto_watch && fcfg.configured))) {
        if (!canvaBulkState.pollTimer) startCanvaBulkPolling();
      } else if (pub.state !== 'running' && pub.state !== 'paused') {
        stopCanvaBulkPolling();
      }
    }

    async function loadCanvaBulkState(silent = false) {
      try {
        const res = await fetch('/api/canva-bulk/state');
        if (!res.ok) return;
        const data = await res.json();
        renderCanvaBulkState(data);
        if (!silent && data.folder_config?.auto_watch && data.folder_config?.configured) {
          const zRes = await fetch('/api/canva-bulk/scan-zips', { method: 'POST' });
          if (zRes.ok) renderCanvaBulkState(await zRes.json());
        }
      } catch (err) {
        if (!silent) showCanvaBulkFoldersStatus(false, `Błąd ładowania: ${err.message}`);
      }
    }

    document.querySelectorAll('.cb-step-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchCanvaBulkStep(btn.dataset.cbStep));
    });
    document.querySelectorAll('[data-cb-next]').forEach((btn) => {
      btn.addEventListener('click', () => switchCanvaBulkStep(btn.getAttribute('data-cb-next')));
    });

    document.getElementById('cb-copy-prompt-btn')?.addEventListener('click', async () => {
      const text = document.getElementById('cb-prompt-input')?.value || '';
      const confirmEl = document.getElementById('cb-copy-confirm');
      try {
        await navigator.clipboard.writeText(text);
      } catch {}
      if (confirmEl) {
        confirmEl.classList.remove('hidden');
        setTimeout(() => confirmEl.classList.add('hidden'), 2400);
      }
    });

    ['cb-downloads-dir-input', 'cb-target-dir-input', 'cb-auto-watch-toggle'].forEach((id) => {
      document.getElementById(id)?.addEventListener('input', () => { canvaBulkState.foldersDirty = true; });
      document.getElementById(id)?.addEventListener('change', () => { canvaBulkState.foldersDirty = true; });
    });

    async function saveCanvaBulkFolders() {
      const downloadsDir = (document.getElementById('cb-downloads-dir-input')?.value || '').trim();
      const targetVideoDir = (document.getElementById('cb-target-dir-input')?.value || '').trim();
      const autoWatch = Boolean(document.getElementById('cb-auto-watch-toggle')?.checked);
      const res = await fetch('/api/canva-bulk/folders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          downloads_dir: downloadsDir,
          target_video_dir: targetVideoDir,
          auto_watch: autoWatch,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data));
      canvaBulkState.foldersDirty = false;
      renderCanvaBulkState(data);
      return data;
    }

    document.getElementById('cb-save-folders-btn')?.addEventListener('click', async () => {
      try {
        await saveCanvaBulkFolders();
        showCanvaBulkFoldersStatus(true, 'Zapisano ścieżki na stałe w konfiguracji.');
      } catch (err) {
        showCanvaBulkFoldersStatus(false, `Błąd zapisu ścieżek: ${err.message}`);
      }
    });

    document.getElementById('cb-scan-zips-btn')?.addEventListener('click', async () => {
      try {
        if (canvaBulkState.foldersDirty) {
          await saveCanvaBulkFolders();
        }
        const res = await fetch('/api/canva-bulk/scan-zips', { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        renderCanvaBulkState(data);
        if ((data.newly_unzipped || 0) > 0) {
          showCanvaBulkFoldersStatus(true, `Rozpakowano ${data.newly_unzipped} plików z nowych paczek .zip. Potwierdź przeniesienie powyżej.`);
        } else {
          showCanvaBulkFoldersStatus(true, 'Brak nowych paczek .zip w folderze pobierania.');
        }
      } catch (err) {
        showCanvaBulkFoldersStatus(false, `Błąd skanowania .zip: ${err.message}`);
      }
    });

    document.getElementById('cb-consent-approve-btn')?.addEventListener('click', async () => {
      try {
        const res = await fetch('/api/canva-bulk/move/approve', { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        renderCanvaBulkState(data);
        showCanvaBulkFoldersStatus(true, 'Przeniesiono klipy i wyznaczono najbliższe wolne terminy na 18:00.');
      } catch (err) {
        showCanvaBulkFoldersStatus(false, `Błąd przenoszenia: ${err.message}`);
      }
    });

    document.getElementById('cb-consent-cancel-btn')?.addEventListener('click', async () => {
      try {
        const res = await fetch('/api/canva-bulk/move/cancel', { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        renderCanvaBulkState(data);
        showCanvaBulkFoldersStatus(true, 'Anulowano przenoszenie plików do folderu wideo.');
      } catch (err) {
        showCanvaBulkFoldersStatus(false, `Błąd anulowania: ${err.message}`);
      }
    });

    async function saveCanvaBulkSettings() {
      const payload = {
        prompt: document.getElementById('cb-prompt-input')?.value || '',
        title_template: document.getElementById('cb-yt-title')?.value || 'Zagadka #{index} 🤔 Sprawdź czy zgadniesz! #shorts',
        description_template: document.getElementById('cb-yt-desc')?.value || '',
        tags: document.getElementById('cb-yt-tags')?.value || '',
        privacy: document.getElementById('cb-yt-privacy')?.value || 'unlisted',
        upload_mode: document.getElementById('cb-yt-mode')?.value || 'youtube_studio_bot',
        interval_seconds: parseInt(document.getElementById('cb-yt-interval')?.value || '60', 10),
        daily_limit: parseInt(document.getElementById('cb-yt-daily-limit')?.value || '30', 10),
      };
      const res = await fetch('/api/canva-bulk/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data));
      renderCanvaBulkState(data);
    }

    document.getElementById('cb-yt-save-btn')?.addEventListener('click', () => saveCanvaBulkSettings().catch(() => {}));

    async function callCanvaBulkPublishAction(action) {
      const logsEl = document.getElementById('cb-pub-logs');
      try {
        if (action === 'start') {
          await saveCanvaBulkSettings();
        }
        const res = await fetch(`/api/canva-bulk/publish/${action}`, { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data));
        renderCanvaBulkState(data);
        if (action === 'start' || action === 'resume') {
          startCanvaBulkPolling();
        }
      } catch (err) {
        if (logsEl) logsEl.innerHTML += `<div class="text-red-300">BŁĄD kolejki: ${escapeHtml(err.message)}</div>`;
      }
    }

    document.getElementById('cb-pub-start-btn')?.addEventListener('click', () => callCanvaBulkPublishAction('start'));
    document.getElementById('cb-pub-pause-btn')?.addEventListener('click', () => callCanvaBulkPublishAction('pause'));
    document.getElementById('cb-pub-resume-btn')?.addEventListener('click', () => callCanvaBulkPublishAction('resume'));
    document.getElementById('cb-pub-stop-btn')?.addEventListener('click', () => callCanvaBulkPublishAction('stop'));
    document.getElementById('cb-pub-retry-btn')?.addEventListener('click', () => callCanvaBulkPublishAction('retry-failed'));

