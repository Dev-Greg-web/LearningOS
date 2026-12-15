    window.toggleVoicePreview = async function(v) {
      if (!v || !v.id) return;
      if (voiceState.playingId === v.id) {
        stopVoicePreview();
        return;
      }
      stopVoicePreview();
      const statusEl = document.getElementById('voice-preview-status');
      if (statusEl) {
        statusEl.className = 'text-[11px] text-muted truncate';
        statusEl.textContent = v.preview_cached ? `Pobieranie próbki: ${v.name}...` : `Generowanie próbki dla ${v.name}...`;
      }
      try {
        const res = await fetch('/api/voices/preview/' + encodeURIComponent(v.id));
        if (!res.ok) {
          const rawErr = await res.text();
          let errMsg = rawErr;
          try {
            const parsed = JSON.parse(rawErr);
            if (parsed && parsed.detail) errMsg = parsed.detail;
          } catch {}
          throw new Error(errMsg || `HTTP ${res.status}`);
        }
        const ct = (res.headers.get('content-type') || '').toLowerCase();
        if (!ct.startsWith('audio/')) {
          throw new Error(`Nieprawidłowy Content-Type (${ct || 'brak'}): ${(await res.text()).slice(0, 160)}`);
        }
        const blob = await res.blob();
        const blobUrl = URL.createObjectURL(blob);
        const audio = new Audio(blobUrl);
        voiceState.objectUrl = blobUrl;
        voiceState.audioEl = audio;
        voiceState.playingId = v.id;
        if (statusEl) statusEl.textContent = `Odtwarzanie: ${v.name}`;
        renderVoiceList();

        audio.addEventListener('ended', () => {
          if (statusEl) statusEl.textContent = '';
          stopVoicePreview();
        });
        audio.addEventListener('error', () => {
          if (statusEl) {
            statusEl.className = 'text-[11px] text-red-400 truncate';
            statusEl.textContent = `Błąd dekodowania audio dla ${v.name} (${ct}).`;
          }
          stopVoicePreview();
        });
        await audio.play();
      } catch (err) {
        if (statusEl) {
          statusEl.className = 'text-[11px] text-red-400 truncate';
          statusEl.textContent = `Błąd próbki (${v.name}): ${err.message}`;
        }
        stopVoicePreview();
      }
    };

    window.deleteVoiceProfile = async function(v, delId, deleteBtn) {
      if (!delId) return;
      if (voiceState.playingId === v.id) stopVoicePreview();
      const statusEl = document.getElementById('voice-preview-status');
      if (deleteBtn) deleteBtn.disabled = true;
      if (statusEl) {
        statusEl.className = 'text-[11px] text-muted truncate';
        statusEl.textContent = `Usuwanie głosu: ${v.name}...`;
      }
      try {
        const res = await fetch('/api/voices/' + encodeURIComponent(delId), { method: 'DELETE' });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        const currentChosen = (document.getElementById('vs-voice')?.value || '').toLowerCase();
        if (voiceState.selectedId === v.id || currentChosen === (v.voicestudio_voice || v.name || '').toLowerCase()) {
          voiceState.selectedId = '';
          if (document.getElementById('vs-voice')) document.getElementById('vs-voice').value = 'pl-PL-MarekNeural';
          if (document.getElementById('vs-summary-voice')) document.getElementById('vs-summary-voice').textContent = 'Marek (Edge Neural)';
        }
        if (statusEl) statusEl.textContent = `Usunięto głos: ${v.name}`;
        await Promise.all([loadVoices(), loadVoiceStudioSelect(false)]);
      } catch (err) {
        if (deleteBtn) deleteBtn.disabled = false;
        if (statusEl) {
          statusEl.className = 'text-[11px] text-red-400 truncate';
          statusEl.textContent = `Błąd usuwania (${v.name}): ${err.message}`;
        }
      }
    };

    document.getElementById('vs-export-btn')?.addEventListener('click', async () => {
      const status = document.getElementById('vs-export-status');
      const text = document.getElementById('vs-export-text')?.value?.trim();
      if (!text) { status.textContent = 'Wpisz tekst do syntezy.'; return; }
      const button = document.getElementById('vs-export-btn');
      button.disabled = true; status.textContent = 'Generuję plik audio...';
      try {
        const res = await fetch('/api/voices/export', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text, voice: document.getElementById('vs-voice-select')?.value || document.getElementById('vs-voice')?.value || 'pl-PL-MarekNeural', speed: Number(document.getElementById('vs-speed')?.value || 1), format: document.getElementById('vs-export-format')?.value || 'wav' }) });
        if (!res.ok) { const data = await res.json().catch(() => ({})); throw new Error(data.detail || `HTTP ${res.status}`); }
        const blob = await res.blob(); const url = URL.createObjectURL(blob); const a = document.createElement('a');
        a.href = url; a.download = (res.headers.get('content-disposition')?.match(/filename="?([^";]+)"?/) || [])[1] || `voicestudio.${document.getElementById('vs-export-format').value}`;
        a.click(); setTimeout(() => URL.revokeObjectURL(url), 1500); status.textContent = 'Plik pobrany.';
      } catch (err) { status.textContent = `Błąd eksportu: ${err.message}`; }
      finally { button.disabled = false; }
    });

    document.getElementById('toggle-add-voice-btn')?.addEventListener('click', () => {
      document.getElementById('add-voice-drawer')?.classList.toggle('hidden');
    });

    document.querySelectorAll('.add-voice-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        voiceState.addMode = btn.dataset.addMode || 'design';
        document.querySelectorAll('.add-voice-mode-btn').forEach((b) => {
          b.className = b === btn
            ? 'add-voice-mode-btn rounded px-2 py-0.5 text-[11px] font-semibold bg-surface text-ink'
            : 'add-voice-mode-btn rounded px-2 py-0.5 text-[11px] font-medium text-muted hover:text-ink';
        });
        document.getElementById('add-voice-design-fields')?.classList.toggle('hidden', voiceState.addMode !== 'design');
        document.getElementById('add-voice-clone-fields')?.classList.toggle('hidden', voiceState.addMode !== 'clone');
      });
    });

    document.getElementById('submit-add-voice-btn')?.addEventListener('click', async () => {
      const btn = document.getElementById('submit-add-voice-btn');
      const statusEl = document.getElementById('add-voice-status');
      const name = (document.getElementById('new-voice-name')?.value || '').trim();
      const lang = document.getElementById('new-voice-lang')?.value || 'pl';
      if (!name) {
        statusEl.textContent = 'Podaj nazwę głosu.';
        return;
      }
      btn.disabled = true;
      statusEl.textContent = 'Zapisywanie głosu w VoiceStudio...';
      try {
        let res;
        if (voiceState.addMode === 'design') {
          const desc = (document.getElementById('new-voice-desc')?.value || '').trim();
          res = await fetch('/api/voices/design', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, description: desc, language: lang }),
          });
        } else {
          const file = document.getElementById('new-voice-file')?.files?.[0];
          if (!file) throw new Error('Wybierz plik audio do sklonowania.');
          const fd = new FormData();
          fd.append('name', name);
          fd.append('language', lang);
          fd.append('ref_text', document.getElementById('new-voice-reftext')?.value || '');
          fd.append('audio_file', file);
          res = await fetch('/api/voices/clone', { method: 'POST', body: fd });
        }
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd dodawania głosu.');
        statusEl.textContent = `Dodano głos "${name}"!`;
        await Promise.all([loadVoices(), loadVoiceStudioSelect(false)]);
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
      } finally {
        btn.disabled = false;
      }
    });
