    const voiceState = {
      voices: [],
      cliVoices: [],
      tab: 'explore',
      category: 'Wszystkie',
      search: '',
      selectedId: null,
      playingId: null,
      audioEl: null,
      objectUrl: null,
      addMode: 'design',
    };

    function stopVoicePreview() {
      if (voiceState.audioEl) {
        try {
          voiceState.audioEl.pause();
          voiceState.audioEl.currentTime = 0;
        } catch {}
        voiceState.audioEl = null;
      }
      if (voiceState.objectUrl) {
        try {
          URL.revokeObjectURL(voiceState.objectUrl);
        } catch {}
        voiceState.objectUrl = null;
      }
      voiceState.playingId = null;
      renderVoiceList();
    }

    async function loadVoiceStudioSelect(showStatus = false) {
      const sel = document.getElementById('vs-voice-select');
      const hint = document.getElementById('vs-voices-source-hint');
      const hiddenVoice = document.getElementById('vs-voice');
      const badge = document.getElementById('vs-summary-voice');
      if (!sel) return;
      if (showStatus && hint) hint.textContent = 'Odświeżanie...';
      let hintText = '';
      try {
        const res = await fetch('/api/voicestudio/voices');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const voices = Array.isArray(data.voices) ? data.voices : [];
        voiceState.cliVoices = voices;
        if (voices.length > 0) {
          const prevVal = (hiddenVoice?.value || sel.value || '').trim();
          sel.innerHTML = '';
          voices.forEach((v) => {
            const opt = document.createElement('option');
            opt.value = v.id;
            opt.textContent = v.label || `${v.name} — ${v.language || 'Polish'} (${v.kind || 'clone'})`;
            sel.appendChild(opt);
          });
          const byId = voices.find((v) => v.id.toLowerCase() === prevVal.toLowerCase());
          const byName = voices.find((v) => (v.name || '').toLowerCase() === prevVal.toLowerCase());
          const edgeDefault = voices.find((v) => v.id === 'pl-PL-MarekNeural') || voices.find((v) => v.id === (data.default_voice_id || '53a45846')) || voices[0];
          const picked = byId || byName || edgeDefault;
          if (picked) {
            sel.value = picked.id;
            if (hiddenVoice) hiddenVoice.value = picked.id;
            if (badge) badge.textContent = `${picked.name} (${picked.id})`;
          }
        }
        hintText = data.source === 'cli'
          ? `VoiceStudio CLI + Edge Neural: ${voices.length} głosów`
          : `Edge Neural + lista lokalna (${voices.length} głosów)`;
      } catch (err) {
        hintText = `Błąd odświeżania: ${err.message}`;
      } finally {
        if (hint) hint.textContent = hintText || 'Gotowy';
        renderVoiceList();
        window.syncComicCastVoiceOptions?.();
      }
    }

    document.getElementById('vs-voice-select')?.addEventListener('change', (ev) => {
      const pickedId = ev.target.value;
      const hiddenVoice = document.getElementById('vs-voice');
      const badge = document.getElementById('vs-summary-voice');
      if (hiddenVoice) hiddenVoice.value = pickedId;
      const matched = (voiceState.cliVoices || []).find((v) => v.id === pickedId);
      if (badge) badge.textContent = matched ? `${matched.name} (${matched.id})` : pickedId;
      renderVoiceList();
    });

    function refreshAllVoices() {
      loadVoiceStudioSelect(true);
      loadVoices();
    }
    document.getElementById('vs-voices-refresh-btn')?.addEventListener('click', refreshAllVoices);
    document.getElementById('refresh-voices-btn')?.addEventListener('click', refreshAllVoices);

    async function loadVoices() {
      const listEl = document.getElementById('voice-library-list');
      const hint = document.getElementById('vs-voices-source-hint');
      try {
        const res = await fetch('/api/voices');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        voiceState.voices = Array.isArray(data.voices) ? data.voices : [];
      } catch (err) {
        if (listEl) {
          listEl.innerHTML = `<div class="px-4 py-3 text-xs text-red-400">Błąd ładowania głosów: ${escapeHtml(err.message)}</div>`;
        }
      } finally {
        if (hint && /Ładowanie listy/i.test(hint.textContent || '')) {
          hint.textContent = voiceState.voices.length ? `Załadowano ${voiceState.voices.length} głosów` : 'Gotowy';
        }
        renderVoiceList();
        window.syncComicCastVoiceOptions?.();
      }
    }

    function _voiceSourceBadge(v) {
      if (v.source === 'edge-tts') {
        return '<span class="inline-flex items-center rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300 border border-cyan-500/30">Edge Neural</span>';
      }
      if (v.source === 'elevenlabs') {
        return '<span class="inline-flex items-center rounded bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-medium text-violet-300 border border-violet-500/30">ElevenLabs</span>';
      }
      if (v.saved) {
        return '<span class="inline-flex items-center rounded bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300 border border-emerald-500/30">VoiceStudio</span>';
      }
      return '';
    }

    function renderVoiceList() {
      const listEl = document.getElementById('voice-library-list');
      if (!listEl) return;

      const q = voiceState.search.trim().toLowerCase();
      const filtered = voiceState.voices.filter((v) => {
        if (voiceState.tab === 'saved' && !v.saved) return false;
        if (voiceState.category !== 'Wszystkie' && (v.category || '').toLowerCase() !== voiceState.category.toLowerCase()) {
          return false;
        }
        if (q) {
          const hay = `${v.name || ''} ${v.subtitle || ''} ${v.category || ''} ${v.description || ''}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      if (filtered.length === 0) {
        listEl.innerHTML = '<div class="px-4 py-4 text-xs text-muted">Brak głosów pasujących do wybranych filtrów.</div>';
        return;
      }

      listEl.innerHTML = '';
      filtered.forEach((v) => {
        const currentVoiceVal = (document.getElementById('vs-voice')?.value || '').toLowerCase();
        const isActive =
          voiceState.selectedId === v.id ||
          (v.voicestudio_id && currentVoiceVal === String(v.voicestudio_id).toLowerCase()) ||
          currentVoiceVal === (v.voicestudio_voice || v.name || '').toLowerCase();
        const isPlaying = voiceState.playingId === v.id;
        const initial = (v.name || '?').trim().charAt(0).toUpperCase();
        const avatarBg = v.avatar_color || '#F59E0B';
        const deleteId = v.source === 'elevenlabs' ? `el_${v.elevenlabs_voice_id}` : (v.voicestudio_id || v.id);
        const showDelete = v.saved && v.source !== 'edge-tts' && Boolean(deleteId) && (voiceState.tab === 'saved' || v.source === 'elevenlabs');

        const row = document.createElement('div');
        row.className = isActive
          ? 'flex items-center justify-between gap-3 px-3.5 py-2.5 bg-amber-500/10 border-l-2 border-amber-400 transition-colors'
          : 'flex items-center justify-between gap-3 px-3.5 py-2.5 hover:bg-surfaceHover/60 transition-colors';

        row.innerHTML = `
          <div class="flex items-center gap-3 min-w-0 flex-1">
            <button type="button" data-preview-id="${escapeHtml(v.id)}" title="Odsłuchaj próbkę głosu"
                    class="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-canvas shadow-sm transition-transform hover:scale-105"
                    style="background-color: ${escapeHtml(avatarBg)}">
              <span>${escapeHtml(initial)}</span>
              <span class="absolute -bottom-0.5 -right-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-canvas text-[9px] text-ink border hairline shadow">${isPlaying ? '⏹' : '▶'}</span>
            </button>
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 min-w-0">
                <span class="text-xs font-bold text-ink truncate">${escapeHtml(v.name)}</span>
                <span class="text-xs text-muted truncate">&ndash; ${escapeHtml(v.subtitle || 'Polski lektor')}</span>
              </div>
              <div class="flex flex-wrap items-center gap-1.5 mt-1">
                <span class="inline-flex items-center rounded bg-canvas px-1.5 py-0.5 text-[10px] font-medium text-ink/90 border hairline">🇵🇱 Polish</span>
                <span class="inline-flex items-center rounded bg-canvas px-1.5 py-0.5 text-[10px] font-medium text-muted border hairline">${escapeHtml(v.category || 'Narracja')}</span>
                ${_voiceSourceBadge(v)}
              </div>
            </div>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" data-select-id="${escapeHtml(v.id)}"
                    class="rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${isActive ? 'bg-amber-400 text-canvas' : 'border hairline bg-canvas text-ink hover:border-amber-400/60 hover:text-amber-300'}">
              ${isActive ? 'Wybrano' : 'Wybierz'}
            </button>
            ${showDelete ? `
              <button type="button" data-delete-id="${escapeHtml(deleteId)}" title="Usuń głos" aria-label="Usuń głos ${escapeHtml(v.name)}"
                      class="flex h-7 w-7 items-center justify-center rounded-lg border hairline bg-canvas text-muted hover:border-red-500/60 hover:bg-red-500/10 hover:text-red-400 transition-colors">
                <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
                  <path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
                </svg>
              </button>
            ` : ''}
          </div>
        `;

        row.querySelector(`[data-preview-id="${v.id}"]`)?.addEventListener('click', () => window.toggleVoicePreview?.(v));
        row.querySelector(`[data-select-id="${v.id}"]`)?.addEventListener('click', () => {
          voiceState.selectedId = v.id;
          const cliMatch = (voiceState.cliVoices || []).find(
            (cv) => cv.id.toLowerCase() === String(v.voicestudio_id || '').toLowerCase()
              || cv.name.toLowerCase() === String(v.voicestudio_voice || v.name || '').toLowerCase()
          );
          const chosen = cliMatch ? cliMatch.id : (v.voicestudio_id || v.voicestudio_voice || v.name);
          const hiddenEl = document.getElementById('vs-voice');
          if (hiddenEl) hiddenEl.value = chosen;
          const sel = document.getElementById('vs-voice-select');
          if (sel) {
            if (!Array.from(sel.options).some((o) => o.value === chosen)) {
              const opt = document.createElement('option');
              opt.value = chosen;
              opt.textContent = v.name;
              sel.appendChild(opt);
            }
            sel.value = chosen;
          }
          const badge = document.getElementById('vs-summary-voice');
          if (badge) badge.textContent = `${v.name} (${chosen})`;
          renderVoiceList();
        });
        row.querySelector('[data-delete-id]')?.addEventListener('click', (ev) => {
          ev.stopPropagation();
          const btn = ev.currentTarget;
          window.deleteVoiceProfile?.(v, btn.getAttribute('data-delete-id') || '', btn);
        });
        listEl.appendChild(row);
      });
    }

    document.querySelectorAll('.voice-tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        voiceState.tab = btn.dataset.voiceTab || 'explore';
        document.querySelectorAll('.voice-tab-btn').forEach((b) => {
          b.className = b === btn
            ? 'voice-tab-btn rounded-md px-2.5 py-1 text-xs font-semibold bg-surface text-ink transition-colors'
            : 'voice-tab-btn rounded-md px-2.5 py-1 text-xs font-medium text-muted hover:text-ink transition-colors';
        });
        renderVoiceList();
      });
    });

    document.querySelectorAll('.voice-cat-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        voiceState.category = pill.dataset.voiceCat || 'Wszystkie';
        document.querySelectorAll('.voice-cat-pill').forEach((p) => {
          p.className = p === pill
            ? 'voice-cat-pill rounded-full border border-amber-400/60 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-300'
            : 'voice-cat-pill rounded-full border hairline bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-muted hover:text-ink';
        });
        renderVoiceList();
      });
    });

    document.getElementById('voice-search-input')?.addEventListener('input', (ev) => {
      voiceState.search = ev.target.value || '';
      renderVoiceList();
    });
