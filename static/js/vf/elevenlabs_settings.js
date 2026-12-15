    window.loadElevenLabsSettings = function(cfg) {
      const elCfg = cfg?.audio?.elevenlabs || {};
      const keyInput = document.getElementById('elevenlabs-api-key');
      const modelSelect = document.getElementById('elevenlabs-model-id');
      const statusEl = document.getElementById('elevenlabs-status');
      if (keyInput) {
        keyInput.value = '';
        keyInput.placeholder = elCfg.api_key ? '•••••••• (zapisany w config.json)' : 'sk_...';
      }
      if (modelSelect) {
        modelSelect.value = elCfg.model_id || 'eleven_flash_v2_5';
      }
      if (statusEl) {
        const count = Array.isArray(elCfg.custom_voices) ? elCfg.custom_voices.length : 0;
        statusEl.className = elCfg.api_key ? 'text-xs font-medium text-emerald-400' : 'text-xs font-medium text-muted';
        statusEl.textContent = elCfg.api_key ? `Klucz zapisany (${count} własnych głosów)` : `Brak klucza (${count} własnych głosów)`;
      }
      renderElevenLabsVoicesList(elCfg.custom_voices || []);
    };

    function renderElevenLabsVoicesList(voices) {
      const listEl = document.getElementById('elevenlabs-voices-list');
      if (!listEl) return;
      if (!Array.isArray(voices) || voices.length === 0) {
        listEl.innerHTML = '<div class="text-[11px] text-muted">Brak ręcznie dodanych głosów (darmowe głosy konta ładują się automatycznie po zapisaniu klucza).</div>';
        return;
      }
      listEl.innerHTML = voices.map((v) => {
        const vid = String(v.voice_id || '').trim();
        const name = String(v.name || vid).trim();
        return `
          <div class="flex items-center justify-between gap-2 rounded-lg border hairline bg-canvas/80 px-3 py-2">
            <div class="min-w-0 flex items-center gap-2">
              <button type="button" data-el-preview="${escapeHtml(vid)}" data-el-name="${escapeHtml(name)}" title="Odsłuchaj próbkę"
                      class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border hairline bg-surface text-[10px] text-ink hover:border-violet-400/60">▶</button>
              <span class="font-semibold text-ink truncate">${escapeHtml(name)}</span>
              <span class="rounded bg-surface px-1.5 py-0.5 text-[10px] font-mono text-violet-300">${escapeHtml(vid)}</span>
            </div>
            <button type="button" data-el-delete="${escapeHtml(vid)}"
                    class="rounded border hairline bg-surface px-2 py-0.5 text-[11px] text-muted hover:border-red-500/60 hover:text-red-400">Usuń</button>
          </div>
        `;
      }).join('');

      listEl.querySelectorAll('[data-el-preview]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const vid = btn.getAttribute('data-el-preview') || '';
          const name = btn.getAttribute('data-el-name') || vid;
          window.toggleVoicePreview?.({ id: `el_${vid}`, name, preview_cached: false });
        });
      });
      listEl.querySelectorAll('[data-el-delete]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const vid = btn.getAttribute('data-el-delete') || '';
          const statusEl = document.getElementById('elevenlabs-status');
          try {
            const res = await fetch('/api/voices/elevenlabs/' + encodeURIComponent(vid), { method: 'DELETE' });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
            if (statusEl) {
              statusEl.className = 'text-xs font-medium text-emerald-400';
              statusEl.textContent = `Usunięto głos ${vid}`;
            }
            const cfgRes = await fetch('/api/config');
            if (cfgRes.ok) window.loadElevenLabsSettings(await cfgRes.json());
            await Promise.all([loadVoices(), loadVoiceStudioSelect(false)]);
          } catch (err) {
            if (statusEl) {
              statusEl.className = 'text-xs font-medium text-red-400';
              statusEl.textContent = `Błąd: ${err.message}`;
            }
          }
        });
      });
    }

    async function saveElevenLabsConfig(includeApiKey = true) {
      const apiKey = (document.getElementById('elevenlabs-api-key')?.value || '').trim();
      const modelId = document.getElementById('elevenlabs-model-id')?.value || 'eleven_flash_v2_5';
      const statusEl = document.getElementById('elevenlabs-status');
      const elPayload = { model_id: modelId };
      if (includeApiKey) elPayload.api_key = apiKey;
      try {
        const res = await fetch('/api/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ audio: { elevenlabs: elPayload } }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        window.loadElevenLabsSettings(data.config || {});
        if (statusEl) {
          statusEl.className = 'text-xs font-medium text-emerald-400';
          statusEl.textContent = includeApiKey ? 'Zapisano klucz i model ElevenLabs' : `Zapisano model: ${modelId}`;
        }
        await Promise.all([loadVoices(), loadVoiceStudioSelect(false)]);
      } catch (err) {
        if (statusEl) {
          statusEl.className = 'text-xs font-medium text-red-400';
          statusEl.textContent = `Błąd zapisu: ${err.message}`;
        }
      }
    }

    document.getElementById('elevenlabs-save-key-btn')?.addEventListener('click', () => saveElevenLabsConfig(true));
    document.getElementById('elevenlabs-model-id')?.addEventListener('change', () => saveElevenLabsConfig(false));

    document.getElementById('elevenlabs-check-credits-btn')?.addEventListener('click', async () => {
      const infoEl = document.getElementById('elevenlabs-credits-info');
      if (infoEl) {
        infoEl.className = 'text-xs text-muted';
        infoEl.textContent = 'Sprawdzanie kredytów...';
      }
      try {
        const res = await fetch('/api/voices/elevenlabs/subscription');
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        if (infoEl) {
          infoEl.className = 'text-xs font-semibold text-emerald-400';
          infoEl.textContent = `${data.label} (plan: ${data.tier})`;
        }
      } catch (err) {
        if (infoEl) {
          infoEl.className = 'text-xs font-medium text-red-400';
          infoEl.textContent = `Błąd: ${err.message}`;
        }
      }
    });

    document.getElementById('elevenlabs-add-voice-btn')?.addEventListener('click', async () => {
      const nameEl = document.getElementById('elevenlabs-voice-name');
      const idEl = document.getElementById('elevenlabs-voice-id');
      const statusEl = document.getElementById('elevenlabs-status');
      const name = (nameEl?.value || '').trim();
      const voiceId = (idEl?.value || '').trim();
      if (!name || !voiceId) {
        if (statusEl) {
          statusEl.className = 'text-xs font-medium text-red-400';
          statusEl.textContent = 'Podaj nazwę własną oraz Voice ID.';
        }
        return;
      }
      try {
        const res = await fetch('/api/voices/elevenlabs', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, voice_id: voiceId }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        if (nameEl) nameEl.value = '';
        if (idEl) idEl.value = '';
        renderElevenLabsVoicesList(data.custom_voices || []);
        if (statusEl) {
          statusEl.className = 'text-xs font-medium text-emerald-400';
          statusEl.textContent = `Dodano głos „${name}” (${voiceId})`;
        }
        await Promise.all([loadVoices(), loadVoiceStudioSelect(false)]);
      } catch (err) {
        if (statusEl) {
          statusEl.className = 'text-xs font-medium text-red-400';
          statusEl.textContent = `Błąd: ${err.message}`;
        }
      }
    });
