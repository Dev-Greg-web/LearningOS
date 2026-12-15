    // Zakładka 5. Muzyka & Audio: Audio Ducking, odtwarzacz podglądu oraz generator WAV bez AI
    let vfMusicPreviewAudio = null;

    function updateAudioDuckingBadge() {
      const lvlEl = document.getElementById('audio-ducking-level');
      const valEl = document.getElementById('audio-ducking-level-val');
      if (!lvlEl || !valEl) return;
      const pct = Math.max(5, Math.min(60, Number(lvlEl.value || 20)));
      const db = Math.round(20 * Math.log10(pct / 100));
      valEl.textContent = `${pct}% (${db} dB)`;
    }

    function stopVfMusicPreview(statusText = null) {
      if (vfMusicPreviewAudio) {
        vfMusicPreviewAudio.pause();
        vfMusicPreviewAudio.currentTime = 0;
        vfMusicPreviewAudio = null;
      }
      const playBtn = document.getElementById('vf-music-play-btn');
      if (playBtn) playBtn.textContent = '▶ Odsłuchaj';
      if (statusText !== null) {
        const stEl = document.getElementById('vf-music-preview-status');
        if (stEl) stEl.textContent = statusText;
      }
    }

    function toggleVfMusicPreview() {
      const sel = document.getElementById('music-select');
      const playBtn = document.getElementById('vf-music-play-btn');
      const stEl = document.getElementById('vf-music-preview-status');
      const filename = sel?.value || '';

      if (vfMusicPreviewAudio) {
        stopVfMusicPreview(filename ? `Zatrzymano podgląd: ${filename}` : 'Wybierz plik muzyczny, aby odsłuchać podgląd przed montażem.');
        return;
      }
      if (!filename) {
        if (stEl) stEl.textContent = 'Najpierw wybierz utwór z listy (lub wygeneruj preset po prawej).';
        return;
      }

      const audio = new Audio(`/api/music/file/${encodeURIComponent(filename)}`);
      vfMusicPreviewAudio = audio;
      if (playBtn) playBtn.textContent = '⏹ Stop';
      if (stEl) stEl.textContent = `Odtwarzanie: ${filename}...`;

      audio.addEventListener('ended', () => {
        stopVfMusicPreview(`Zakończono odsłuch: ${filename}`);
      });
      audio.addEventListener('error', () => {
        stopVfMusicPreview(`Nie udało się odtworzyć pliku: ${filename}`);
      });
      audio.play().catch(() => {
        stopVfMusicPreview(`Przeglądarka zablokowała odtwarzanie pliku: ${filename}`);
      });
    }

    async function generateMusicPresetTrack(presetId, btn) {
      const stEl = document.getElementById('vf-music-gen-status');
      const sel = document.getElementById('music-select');
      const allBtns = document.querySelectorAll('[data-music-preset]');
      allBtns.forEach((b) => { b.disabled = true; });
      if (stEl) {
        stEl.className = 'rounded-lg border border-amber-400/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-200';
        stEl.textContent = `Syntetyzuję podkład WAV (${presetId})...`;
      }

      try {
        const res = await fetch('/api/music/generate-preset', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ preset_id: presetId }),
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || 'Błąd generowania podkładu.');
        }

        if (sel && Array.isArray(data.tracks)) {
          const prevVal = sel.value;
          sel.innerHTML = '<option value="">Bez podkładu</option>';
          data.tracks.forEach((t) => {
            const opt = document.createElement('option');
            opt.value = t.filename;
            opt.textContent = t.filename;
            sel.appendChild(opt);
          });
          const targetFile = presetId === 'all'
            ? (prevVal || data.track?.filename || '')
            : (data.track?.filename || '');
          if (targetFile) {
            sel.value = targetFile;
            stopVfMusicPreview(`Gotowy do odsłuchu: ${targetFile}`);
          }
        }

        if (stEl) {
          stEl.className = 'rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200';
          if (presetId === 'all') {
            const files = Array.isArray(data.generated_files) ? data.generated_files : [];
            stEl.textContent = `Wygenerowano ${files.length} presetów WAV (48 kHz Stereo, 32s) do music/: ${files.join(', ')}.`;
          } else {
            stEl.textContent = `Wygenerowano ${data.track?.filename || presetId} (${data.track?.size_kb || '?'} KB, 48 kHz Stereo) i ustawiono jako aktywny podkład.`;
          }
        }
      } catch (err) {
        if (stEl) {
          stEl.className = 'rounded-lg border border-red-400/40 bg-red-500/10 px-3 py-2 text-xs text-red-200';
          stEl.textContent = `Błąd: ${err.message || err}`;
        }
      } finally {
        allBtns.forEach((b) => { b.disabled = false; });
        if (btn) btn.blur();
      }
    }

    document.getElementById('audio-ducking-level')?.addEventListener('input', updateAudioDuckingBadge);
    document.getElementById('vf-music-play-btn')?.addEventListener('click', toggleVfMusicPreview);
    document.getElementById('music-select')?.addEventListener('change', (ev) => {
      const val = ev.target.value;
      stopVfMusicPreview(val ? `Wybrano utwór: ${val}` : 'Wybierz plik muzyczny, aby odsłuchać podgląd przed montażem.');
    });
    document.querySelectorAll('[data-music-preset]').forEach((btn) => {
      btn.addEventListener('click', () => generateMusicPresetTrack(btn.dataset.musicPreset, btn));
    });
    updateAudioDuckingBadge();
