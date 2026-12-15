window.NM_VIEWERS = window.NM_VIEWERS || {};
window.NM_VIEWERS.comic = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
  const panels = Array.isArray(p.panels) ? p.panels : [];
  let curIdx = 0;

  function renderComicReader() {
    const panel = panels[curIdx] || null;
    const dlgs = panel && Array.isArray(panel.dialogues) ? panel.dialogues : [];
    const roleBadge = (role) => {
      if (role === 'narrator') return '<span class="rounded bg-amber-500/15 border border-amber-400/40 px-2 py-0.5 text-[10px] font-semibold text-amber-300">Narrator</span>';
      if (role === 'speaker_f') return '<span class="rounded bg-pink-500/15 border border-pink-400/40 px-2 py-0.5 text-[10px] font-semibold text-pink-300">Postać K</span>';
      return '<span class="rounded bg-cyan-500/15 border border-cyan-400/40 px-2 py-0.5 text-[10px] font-semibold text-cyan-300">Postać M</span>';
    };

    bodyEl.innerHTML = `
      <div class="space-y-4">
        <div class="saas-card p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="font-bold text-ink">Czytnik Komiksu — Kadr ${curIdx + 1} / ${Math.max(1, panels.length)}</div>
          <div class="flex flex-wrap items-center gap-2">
            <button type="button" id="nm-comic-prev-btn" class="rounded-lg border hairline bg-canvas px-3 py-1 text-ink">←</button>
            <button type="button" id="nm-comic-next-btn" class="rounded-lg border hairline bg-canvas px-3 py-1 text-ink">→</button>
            <button type="button" id="nm-comic-gen-audio-btn" class="rounded-lg border border-cyan-400/45 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-200 hover:bg-cyan-500/25">
              Wygeneruj audio wielogłosowe
            </button>
            <button type="button" id="nm-comic-to-vf-btn" class="rounded-lg bg-amber-500 px-3.5 py-1.5 font-bold text-[#0B0E14] hover:bg-amber-400">
              Wyślij do AI Video Factory (Film wielogłosowy)
            </button>
          </div>
        </div>
        <div id="nm-comic-status" class="hidden rounded-xl border border-amber-400/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-200"></div>
        ${panel ? `
          <div class="grid grid-cols-1 lg:grid-cols-[1.15fr_1fr] gap-4">
            <div class="saas-card p-3 flex flex-col items-center justify-center bg-black/50 min-h-[300px]">
              ${panel.image_url ? `<img src="${escapeHtml(panel.image_url)}" alt="Kadr ${curIdx + 1}" class="max-h-[46vh] w-auto object-contain rounded-lg" />` : '<div class="text-xs text-muted">Brak podglądu kadru</div>'}
              <div class="mt-2 text-[11px] text-muted">Strona ${panel.page_number || 1} · Kadr ${panel.panel_index || curIdx + 1}</div>
            </div>
            <div class="saas-card p-4 space-y-2.5 max-h-[52vh] overflow-y-auto">
              <div class="text-xs font-bold text-amber-300">Kwestie i dymki w kadrze (${dlgs.length})</div>
              ${dlgs.map((d, di) => `
                <div class="rounded-lg border hairline bg-canvas/80 p-2.5 space-y-1.5 text-xs">
                  <div class="flex items-center justify-between gap-2">
                    <div class="flex items-center gap-2">${roleBadge(d.role)}<span class="text-[10px] text-muted">#${di + 1}</span></div>
                    ${d.duration_sec ? `<span class="text-[10px] text-emerald-300">${Number(d.duration_sec).toFixed(1)}s</span>` : ''}
                  </div>
                  <div class="text-ink whitespace-pre-wrap">${escapeHtml(d.subtitle_text || d.text || '')}</div>
                  <div class="text-[10px] text-muted">TTS: ${escapeHtml(d.tts_text || '')}</div>
                  ${d.audio_url ? `<audio controls src="${escapeHtml(d.audio_url)}" class="w-full h-8"></audio>` : ''}
                </div>
              `).join('')}
            </div>
          </div>
          <div class="flex flex-wrap gap-2">
            ${panels.map((pn, idx) => `
              <button type="button" data-nm-comic-idx="${idx}" class="rounded-lg border px-2.5 py-1 text-[11px] ${idx === curIdx ? 'border-amber-400 bg-amber-500/15 text-amber-200 font-bold' : 'hairline bg-surface text-muted'}">
                Str.${pn.page_number || 1} #${pn.panel_index || idx + 1}
              </button>
            `).join('')}
          </div>
        ` : '<div class="saas-card p-6 text-xs text-muted">Brak wykrytych kadrów w tym komiksie.</div>'}
      </div>
    `;

    document.getElementById('nm-comic-prev-btn')?.addEventListener('click', () => {
      if (curIdx > 0) { curIdx -= 1; renderComicReader(); }
    });
    document.getElementById('nm-comic-next-btn')?.addEventListener('click', () => {
      if (curIdx < panels.length - 1) { curIdx += 1; renderComicReader(); }
    });
    bodyEl.querySelectorAll('[data-nm-comic-idx]').forEach((b) => {
      b.addEventListener('click', () => {
        curIdx = Number(b.getAttribute('data-nm-comic-idx'));
        renderComicReader();
      });
    });

    document.getElementById('nm-comic-gen-audio-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      const st = document.getElementById('nm-comic-status');
      if (st) {
        st.textContent = 'Generowanie wielogłosowego audio dla wszystkich kwestii komiksu...';
        st.classList.remove('hidden');
      }
      try {
        const r = await fetch('/api/notebook-manager/comics/generate-audio', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id }),
        });
        const data = await r.json();
        if (!r.ok) throw new Error(formatApiError(data));
        nmState.data = data.state;
        art.payload = data.artifact?.payload || art.payload;
        p.panels = art.payload?.panels || p.panels;
        renderNmWorkspace();
        renderComicReader();
      } catch (err) {
        if (st) st.textContent = `Błąd syntezy: ${err.message}`;
      }
    });

    document.getElementById('nm-comic-to-vf-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      const r = await fetch('/api/notebook-manager/artifacts/prepare-video-factory', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id }),
      });
      if (!r.ok) return;
      const payload = await r.json();
      modal.classList.add('hidden');
      switchOsModule('video-factory');
      switchView('studio');
      if (typeof window.loadComicIntoVideoFactory === 'function') {
        window.loadComicIntoVideoFactory(payload.comic_project, payload.comic_voice_cast);
      }
      if (typeof switchStudioTab === 'function') switchStudioTab('voice');
      const ban = document.getElementById('vf-remix-source-banner');
      const meta = document.getElementById('vf-remix-source-meta');
      if (ban && meta) {
        meta.textContent = `Komiks wielogłosowy: ${payload.title || payload.topic} (${(payload.comic_project?.panels || []).length} kadrów)`;
        ban.classList.remove('hidden');
      }
    });
  }

  renderComicReader();
};
