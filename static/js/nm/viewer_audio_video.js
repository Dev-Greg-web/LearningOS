window.NM_VIEWERS = window.NM_VIEWERS || {};
window.NM_VIEWERS.audio_overview = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const segs = Array.isArray(p.segments) ? p.segments : [];
        bodyEl.innerHTML = `
          <div class="saas-card p-5 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <div class="text-sm font-bold text-ink">Odtwarzacz Audio Overview v2.0</div>
              <div class="flex flex-wrap items-center gap-2">
                <button type="button" id="nm-audio-pause-ask-btn"
                        class="rounded-lg border border-amber-400/45 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25">
                  Zatrzymaj i dopytaj
                </button>
                ${(() => { const mf = art.media_url ? String(art.media_url).split('/').pop().split('?')[0] : ''; return mf ? `<a id="nm-audio-export-wav-btn" href="/api/audio/export?filename=${encodeURIComponent(mf)}&fmt=wav" download class="rounded-lg border border-sky-400/45 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/25">Pobierz WAV (48kHz)</a><a id="nm-audio-export-mp3-btn" href="/api/audio/export?filename=${encodeURIComponent(mf)}&fmt=mp3" download class="rounded-lg border border-emerald-400/45 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25">Pobierz MP3 (192k)</a>` : ''; })()}
                <label class="text-xs text-muted">Prędkość:
                  <select id="nm-audio-speed" class="ml-1 rounded border hairline bg-canvas px-2 py-1 text-xs text-ink">
                    <option value="1">1.0x</option><option value="1.25">1.25x</option><option value="1.5">1.5x</option>
                  </select>
                </label>
              </div>
            </div>
            ${art.media_url ? `<audio id="nm-art-audio-el" controls src="${escapeHtml(art.media_url)}" class="w-full"></audio>` : '<div class="text-xs text-amber-300">Brak pliku audio MP3/WAV — dostępny transkrypt poniżej (lub wyślij do AI Video Factory, aby zsyntezować lektora).</div>'}
            <div id="nm-audio-ask-panel" class="hidden rounded-xl border border-cyan-400/35 bg-cyan-500/5 p-4 space-y-2.5 text-xs">
              <div class="flex items-center justify-between gap-2">
                <span id="nm-audio-ask-ts" class="font-bold text-cyan-300">Zapytaj NLM o moment 00:00</span>
                <button type="button" id="nm-audio-resume-btn" class="rounded-lg border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-semibold text-emerald-200">
                  Wznów odtwarzanie
                </button>
              </div>
              <div class="flex gap-2">
                <input id="nm-audio-ask-input" type="text" placeholder="Zadaj pytanie o ten fragment podcastu..."
                       class="flex-1 rounded-lg border hairline bg-canvas px-3 py-1.5 text-ink" />
                <button type="button" id="nm-audio-ask-send-btn" class="rounded-lg bg-amber-500 px-3.5 py-1.5 font-bold text-[#0B0E14]">Wyślij</button>
              </div>
              <div id="nm-audio-ask-reply" class="hidden rounded-lg border hairline bg-canvas/80 p-3 text-ink whitespace-pre-wrap leading-relaxed"></div>
            </div>
            <div class="space-y-2 pt-2 border-t hairline text-xs">
              ${segs.length ? segs.map((s) => `<div class="rounded-lg border hairline bg-canvas/70 p-3"><span class="font-bold text-amber-300">${escapeHtml(s.speaker)}:</span> <span class="text-ink">${escapeHtml(s.text)}</span></div>`).join('') : `<pre class="whitespace-pre-wrap text-ink">${escapeHtml(p.script || 'Otwórz w NotebookLM, aby odsłuchać wygenerowany podcast.')}</pre>`}
            </div>
          </div>
        `;
        const speedSel = document.getElementById('nm-audio-speed');
        const audioEl = document.getElementById('nm-art-audio-el');
        speedSel?.addEventListener('change', () => { if (audioEl) audioEl.playbackRate = parseFloat(speedSel.value || '1'); });
        document.getElementById('nm-audio-pause-ask-btn')?.addEventListener('click', () => {
          if (audioEl && !audioEl.paused) audioEl.pause();
          const sec = Math.floor(audioEl?.currentTime || 0);
          const mm = String(Math.floor(sec / 60)).padStart(2, '0');
          const ss = String(sec % 60).padStart(2, '0');
          const tsEl = document.getElementById('nm-audio-ask-ts');
          if (tsEl) tsEl.textContent = `Zapytaj NLM o moment ${mm}:${ss}`;
          document.getElementById('nm-audio-ask-panel')?.classList.remove('hidden');
          document.getElementById('nm-audio-ask-input')?.focus();
        });
        document.getElementById('nm-audio-resume-btn')?.addEventListener('click', () => {
          if (audioEl) audioEl.play().catch(() => {});
        });
        document.getElementById('nm-audio-ask-send-btn')?.addEventListener('click', async () => {
          const q = (document.getElementById('nm-audio-ask-input')?.value || '').trim();
          const rep = document.getElementById('nm-audio-ask-reply');
          if (!q || !nmState.notebookUrl || !rep) return;
          const tsTxt = document.getElementById('nm-audio-ask-ts')?.textContent || '00:00';
          rep.textContent = 'Wysyłanie pytania do NotebookLM...';
          rep.classList.remove('hidden');
          try {
            const r = await fetch('/api/notebook-manager/chat', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                notebook_url: nmState.notebookUrl,
                prompt: `[Kontekst Audio Overview: "${art.title || 'Podcast'}", ${tsTxt}] ${q}`,
              }),
            });
            const d = await r.json();
            if (!r.ok) throw new Error(formatApiError(d));
            nmState.data = d;
            const lastMsg = (d.chat_history || []).filter((m) => m.role === 'assistant').pop();
            rep.textContent = lastMsg?.text || 'Brak odpowiedzi tekstowej z NLM.';
            renderNmWorkspace();
          } catch (e) {
            rep.textContent = `Błąd: ${e.message}`;
          }
        });
};
window.NM_VIEWERS.video_overview = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const scenes = Array.isArray(p.scenes) ? p.scenes : [];
        bodyEl.innerHTML = `
          <div class="saas-card p-5 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="text-sm font-bold text-ink">Odtwarzacz Video Overview v2.0</div>
              <button type="button" id="nm-video-remix-vf-btn"
                      class="rounded-lg border border-amber-400/45 bg-amber-500/20 px-3.5 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/30">
                1-Click Remix w AI Video Factory
              </button>
            </div>
            ${art.media_url ? `<video controls src="${escapeHtml(art.media_url)}" class="w-full rounded-xl border hairline bg-black"></video>` : ''}
            <p class="text-sm text-ink">${escapeHtml(p.summary || 'Scenariusz wideo na bazie źródeł notatnika.')}</p>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              ${scenes.map((sc) => `<div class="rounded-xl border hairline bg-canvas p-3.5 space-y-1"><div class="font-bold text-amber-300">${escapeHtml(sc.title)}</div><div class="text-ink">${escapeHtml(sc.narration)}</div><div class="text-[11px] text-muted">${escapeHtml(sc.visual_cue || '')}</div></div>`).join('')}
            </div>
          </div>
        `;
        document.getElementById('nm-video-remix-vf-btn')?.addEventListener('click', async () => {
          if (!nmState.notebookUrl) return;
          const res = await fetch('/api/notebook-manager/artifacts/prepare-video-factory', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id }),
          });
          if (!res.ok) return;
          const payload = await res.json();
          window.vfSlideDeckSlides = null; window.vfSlideDeckTransitions = null;
          document.getElementById('vf-transition-edit-wrap')?.classList.add('hidden'); document.getElementById('vf-transition-pairs')?.classList.add('hidden');
          modal.classList.add('hidden');
          switchOsModule('video-factory');
          switchView('studio');
          const topInp = document.getElementById('topics-input');
          const briefInp = document.getElementById('nlmBriefText');
          if (topInp) topInp.value = payload.topic || '';
          if (briefInp) briefInp.value = payload.brief || '';
          const ban = document.getElementById('vf-remix-source-banner');
          const meta = document.getElementById('vf-remix-source-meta');
          if (ban && meta) {
            meta.textContent = `${payload.title || payload.topic}${payload.local_video_path ? ` · Plik: ${payload.local_video_path}` : ''}`;
            ban.classList.remove('hidden');
          }
        });
};
