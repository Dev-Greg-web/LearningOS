window.vfComicProject = window.vfComicProject || null;

function _comicAvailableVoicesList() {
  const seen = new Set();
  const list = [];
  const add = (id, label) => {
    const cleanId = String(id || '').trim();
    if (!cleanId || seen.has(cleanId.toLowerCase())) return;
    seen.add(cleanId.toLowerCase());
    list.push({ id: cleanId, label: String(label || cleanId) });
  };

  add('pl-PL-MarekNeural', 'Marek (Edge Neural — Naturalny)');
  add('pl-PL-ZofiaNeural', 'Zofia (Edge Neural — Naturalny)');

  if (typeof voiceState !== 'undefined') {
    (voiceState.voices || []).forEach((v) => {
      if (v.source === 'edge-tts') {
        add(v.edge_voice_id || v.voicestudio_id || v.id, `${v.name} (Edge Neural)`);
      } else if (v.source === 'elevenlabs' && v.elevenlabs_voice_id) {
        add(`elevenlabs:${v.elevenlabs_voice_id}`, `${v.name} (ElevenLabs)`);
      }
    });
    (voiceState.cliVoices || []).forEach((v) => {
      add(v.id, v.label || `${v.name} (VoiceStudio ${v.kind || 'local'})`);
    });
    (voiceState.voices || []).forEach((v) => {
      if (v.source !== 'edge-tts' && v.source !== 'elevenlabs' && v.saved) {
        add(v.voicestudio_id || v.voicestudio_voice || v.name, `${v.name} (VoiceStudio)`);
      }
    });
  }

  add('91f28acb', 'Polish Narrator (VoiceStudio design)');
  add('04279f83', 'Polish Explainer (VoiceStudio design)');
  add('ebe9e232', 'Bartek (VoiceStudio clone)');
  add('ac40cdf6', 'Natalia (VoiceStudio clone)');
  add('53a45846', 'Marek (VoiceStudio clone)');
  return list;
}

function _pickDefaultVoiceForRole(voices, role) {
  if (role === 'speaker_f') {
    return voices.find((v) => v.id === 'pl-PL-ZofiaNeural')?.id || 'pl-PL-ZofiaNeural';
  }
  return voices.find((v) => v.id === 'pl-PL-MarekNeural')?.id || 'pl-PL-MarekNeural';
}

window.syncComicCastVoiceOptions = function() {
  const voices = _comicAvailableVoicesList();
  const roles = [
    { elId: 'comic-voice-narrator', role: 'narrator' },
    { elId: 'comic-voice-speaker-m', role: 'speaker_m' },
    { elId: 'comic-voice-speaker-f', role: 'speaker_f' },
  ];
  const cast = window.vfComicProject?.voice_cast || {};
  roles.forEach(({ elId, role }) => {
    const sel = document.getElementById(elId);
    if (!sel) return;
    const prev = sel.value || cast[role] || '';
    sel.innerHTML = '';
    voices.forEach((v) => {
      const opt = document.createElement('option');
      opt.value = v.id;
      opt.textContent = v.label;
      sel.appendChild(opt);
    });
    const matched = voices.find((v) => v.id === prev);
    sel.value = matched ? matched.id : _pickDefaultVoiceForRole(voices, role);
  });
  if (window.vfComicProject) renderComicStoryboard();
};

window.getComicVoiceCast = function() {
  return {
    narrator: document.getElementById('comic-voice-narrator')?.value || 'pl-PL-MarekNeural',
    speaker_m: document.getElementById('comic-voice-speaker-m')?.value || 'pl-PL-MarekNeural',
    speaker_f: document.getElementById('comic-voice-speaker-f')?.value || 'pl-PL-ZofiaNeural',
  };
};

window.setVfSourceMode = function(mode) {
  state.sourceMode = mode || 'auto_research';
  document.querySelectorAll('.source-mode-btn').forEach((b) => {
    const active = (b.dataset.sourceMode || '') === state.sourceMode;
    b.className = active
      ? 'source-mode-btn rounded-md px-2.5 py-1 text-xs font-semibold bg-surface text-ink transition-colors'
      : 'source-mode-btn rounded-md px-2.5 py-1 text-xs font-medium text-muted hover:text-ink transition-colors';
  });
  document.getElementById('local-sources-panel')?.classList.toggle('hidden', state.sourceMode !== 'local_sources');
  document.getElementById('comic-source-panel')?.classList.toggle('hidden', state.sourceMode !== 'comic');
  document.getElementById('comic-cast-panel')?.classList.toggle('hidden', state.sourceMode !== 'comic');
};

function _ensureComicActionBar(listEl) {
  if (!listEl || !listEl.parentElement) return;
  let bar = document.getElementById('comic-cast-submit-bar');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'comic-cast-submit-bar';
    bar.className = 'mt-3 pt-3 border-t hairline flex flex-wrap items-center justify-between gap-2';
    bar.innerHTML = `
      <span id="comic-cast-saved-hint" class="text-[11px] text-muted">
        Obsada ról zapisuje się automatycznie — możesz od razu przejść dalej lub uruchomić wideo.
      </span>
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" id="comic-cast-confirm-btn" class="rounded-lg border hairline bg-surface hover:bg-white/10 px-3 py-1.5 text-xs font-semibold text-ink transition-colors">
          Zatwierdź obsadę → 3. Napisy
        </button>
        <button type="button" id="comic-cast-render-now-btn" class="rounded-lg bg-indigo-500 hover:bg-indigo-400 px-3.5 py-1.5 text-xs font-semibold text-white shadow transition-colors">
          Generuj film z komiksu
        </button>
      </div>
    `;
    listEl.parentElement.appendChild(bar);

    document.getElementById('comic-cast-confirm-btn')?.addEventListener('click', () => {
      if (window.vfComicProject) {
        window.vfComicProject.voice_cast = window.getComicVoiceCast();
      }
      const hint = document.getElementById('comic-cast-saved-hint');
      if (hint) hint.textContent = 'Zapisano obsadę głosową komiksu!';
      if (typeof switchStudioTab === 'function') switchStudioTab('subtitles');
    });

    document.getElementById('comic-cast-render-now-btn')?.addEventListener('click', () => {
      if (window.vfComicProject) {
        window.vfComicProject.voice_cast = window.getComicVoiceCast();
      }
      if (typeof window.setVfSourceMode === 'function') {
        window.setVfSourceMode('comic');
      }
      const topInp = document.getElementById('topics-input');
      if (topInp && !topInp.value.trim()) {
        topInp.value = window.vfComicProject?.title || 'Komiks edukacyjny';
        if (typeof updateTopicCounter === 'function') updateTopicCounter();
      }
      const form = document.getElementById('factory-form');
      if (form && typeof form.requestSubmit === 'function') {
        form.requestSubmit();
      } else {
        document.getElementById('start-factory-btn')?.click();
      }
    });
  }
}

function renderComicStoryboard() {
  const listEl = document.getElementById('comic-storyboard-list');
  const countEl = document.getElementById('comic-storyboard-count');
  const summaryEl = document.getElementById('comic-cast-summary');
  const proj = window.vfComicProject;
  if (!listEl) return;

  if (!proj || !(proj.panels || []).length) {
    listEl.innerHTML = '<div class="text-xs text-muted">Wgraj komiks w zakładce „1. Projekt &amp; Źródła”, aby zobaczyć pocięte kadry i kwestie.</div>';
    if (countEl) countEl.textContent = '0 kadrów';
    return;
  }

  _ensureComicActionBar(listEl);

  const panels = proj.panels || [];
  const totalDlgs = panels.reduce((acc, p) => acc + (p.dialogues || []).length, 0);
  if (countEl) countEl.textContent = `${panels.length} kadrów · ${totalDlgs} kwestii`;
  if (summaryEl) summaryEl.textContent = `${proj.title || 'Komiks'} (${proj.page_count || 1} str.)`;

  const voices = _comicAvailableVoicesList();
  const roleOptions = [
    { id: 'narrator', label: 'Narrator' },
    { id: 'speaker_m', label: 'Postać 1 (M)' },
    { id: 'speaker_f', label: 'Postać 2 (K)' },
  ];

  listEl.innerHTML = panels.map((panel, pIdx) => {
    const dlgs = panel.dialogues || [];
    const dlgsHtml = dlgs.map((d, dIdx) => {
      const roleSelect = roleOptions.map((r) => `<option value="${r.id}" ${d.role === r.id ? 'selected' : ''}>${r.label}</option>`).join('');
      const voiceSelect = ['<option value="">Domyślny dla roli</option>']
        .concat(voices.map((v) => `<option value="${escapeHtml(v.id)}" ${d.voice_override === v.id ? 'selected' : ''}>${escapeHtml(v.label)}</option>`))
        .join('');
      const hasAudioBadge = d.audio_path || d.audio_url
        ? '<span class="rounded bg-emerald-500/15 border border-emerald-400/35 px-1.5 py-0.5 text-[10px] text-emerald-300">Audio gotowe</span>'
        : '';
      return `
        <div class="rounded-lg border hairline bg-canvas/80 p-2.5 space-y-1.5 text-[11px]">
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-bold text-muted">#${dIdx + 1}</span>
            <select data-comic-dlg-role="${pIdx}:${dIdx}" class="rounded border hairline bg-surface px-2 py-0.5 text-[11px] text-ink">${roleSelect}</select>
            <select data-comic-dlg-voice="${pIdx}:${dIdx}" class="rounded border hairline bg-surface px-2 py-0.5 text-[11px] text-ink max-w-[220px]">${voiceSelect}</select>
            ${hasAudioBadge}
          </div>
          <textarea data-comic-dlg-text="${pIdx}:${dIdx}" rows="2" class="w-full rounded border hairline bg-surface px-2 py-1 text-xs text-ink">${escapeHtml(d.subtitle_text || d.text || '')}</textarea>
          <div class="text-[10px] text-muted truncate">TTS: ${escapeHtml(d.tts_text || d.subtitle_text || d.text || '')}</div>
        </div>
      `;
    }).join('');

    return `
      <div class="rounded-xl border hairline bg-surface/70 p-3 grid grid-cols-1 md:grid-cols-[180px_1fr] gap-3 items-start">
        <div class="space-y-1.5">
          ${panel.image_url ? `<img src="${escapeHtml(panel.image_url)}" alt="Kadr ${pIdx + 1}" class="w-full h-32 object-contain rounded-lg border hairline bg-black/50" />` : ''}
          <div class="text-[11px] font-semibold text-amber-300">Strona ${panel.page_number || 1} · Kadr ${panel.panel_index || pIdx + 1}</div>
        </div>
        <div class="space-y-2">${dlgsHtml}</div>
      </div>
    `;
  }).join('');

  listEl.querySelectorAll('[data-comic-dlg-role]').forEach((el) => {
    el.addEventListener('change', () => {
      const [pi, di] = el.dataset.comicDlgRole.split(':').map(Number);
      if (panels[pi]?.dialogues?.[di]) panels[pi].dialogues[di].role = el.value;
    });
  });
  listEl.querySelectorAll('[data-comic-dlg-voice]').forEach((el) => {
    el.addEventListener('change', () => {
      const [pi, di] = el.dataset.comicDlgVoice.split(':').map(Number);
      if (panels[pi]?.dialogues?.[di]) panels[pi].dialogues[di].voice_override = el.value || null;
    });
  });
  listEl.querySelectorAll('[data-comic-dlg-text]').forEach((el) => {
    el.addEventListener('input', () => {
      const [pi, di] = el.dataset.comicDlgText.split(':').map(Number);
      const dlg = panels[pi]?.dialogues?.[di];
      if (dlg) {
        dlg.text = el.value;
        dlg.subtitle_text = el.value;
        dlg.tts_text = el.value;
      }
    });
  });
}

window.loadComicIntoVideoFactory = function(comicProject, voiceCast = null) {
  if (!comicProject) return;
  window.vfComicProject = comicProject;
  if (voiceCast) {
    window.vfComicProject.voice_cast = { ...(comicProject.voice_cast || {}), ...voiceCast };
  }
  window.setVfSourceMode('comic');
  window.syncComicCastVoiceOptions();

  const statusEl = document.getElementById('comic-source-status');
  const gotoBtn = document.getElementById('comic-goto-cast-btn');
  if (statusEl) {
    statusEl.textContent = `Załadowano: ${comicProject.title || 'Komiks'} (${comicProject.panel_count || (comicProject.panels || []).length} kadrów, ${comicProject.dialogue_count || 0} kwestii)`;
  }
  gotoBtn?.classList.remove('hidden');

  const topInp = document.getElementById('topics-input');
  if (topInp && !topInp.value.trim()) {
    topInp.value = comicProject.title || 'Komiks edukacyjny';
    if (typeof updateTopicCounter === 'function') updateTopicCounter();
  }
  renderComicStoryboard();
  if (typeof refreshIcons === 'function') refreshIcons();
};

document.getElementById('comic-files-input')?.addEventListener('change', async (ev) => {
  const files = Array.from(ev.target.files || []);
  if (!files.length) return;
  const statusEl = document.getElementById('comic-source-status');
  if (statusEl) statusEl.textContent = `Przetwarzanie komiksu (${files.length} plików) przez OpenCV + OCR...`;
  const fd = new FormData();
  files.forEach((f) => fd.append('files', f));
  try {
    const res = await fetch('/api/sources/upload-comic', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Błąd parsowania komiksu.');
    window.loadComicIntoVideoFactory(data);
  } catch (err) {
    if (statusEl) statusEl.textContent = `Błąd: ${err.message}`;
  }
});

document.getElementById('comic-goto-cast-btn')?.addEventListener('click', () => {
  if (typeof switchStudioTab === 'function') switchStudioTab('voice');
});

['comic-voice-narrator', 'comic-voice-speaker-m', 'comic-voice-speaker-f'].forEach((id) => {
  document.getElementById(id)?.addEventListener('change', () => {
    if (window.vfComicProject) {
      window.vfComicProject.voice_cast = window.getComicVoiceCast();
    }
  });
});

document.querySelectorAll('[data-comic-preview-role]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const role = btn.getAttribute('data-comic-preview-role');
    const cast = window.getComicVoiceCast();
    const targetId = cast[role];
    if (!targetId || typeof voiceState === 'undefined') return;
    const match = (voiceState.voices || []).find(
      (v) =>
        v.id === targetId ||
        v.edge_voice_id === targetId ||
        v.voicestudio_id === targetId ||
        v.voicestudio_voice === targetId ||
        v.elevenlabs_voice_id === targetId ||
        (v.elevenlabs_voice_id && `elevenlabs:${v.elevenlabs_voice_id}` === targetId)
    );
    if (match && typeof toggleVoicePreview === 'function') {
      toggleVoicePreview(match);
    }
  });
});