window.NM_VIEWERS = window.NM_VIEWERS || {};
window.NM_VIEWERS.slide_deck = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const slides = Array.isArray(p.slides) ? p.slides : [];
        slides.forEach((s) => { if (s.selected === undefined) s.selected = true; });
        const deckTransitions = p.transitions || { enabled: true, default_type: 'cross_dissolve', duration: 0.4, pairs: {} };
        const selectedSlideIndexes = () => slides.map((s, i) => s.selected ? i : -1).filter((i) => i >= 0);
        let curSlideIdx = 0;
        const transitionTypeFor = (fromIndex) => { if (deckTransitions.enabled === false) return 'none'; const kind=deckTransitions.pairs?.[String(fromIndex)]?.type; return !kind || kind==='default' ? (deckTransitions.default_type || 'cross_dissolve') : kind; };
        const transitionDurationFor = (fromIndex) => Number(deckTransitions.pairs?.[String(fromIndex)]?.duration || deckTransitions.duration || 0.4);
        const animateDeckCard = (type, duration, entering = true) => {
          const panel = document.querySelector('#nm-deck-presenter-panel .saas-card.p-6'); if (!panel) return;
          const autoDemo = ['subtle_zoom_dissolve', 'smooth_push', 'blur_dissolve', 'parallax_slide'];
          const resolvedType = type === 'auto' ? autoDemo[curSlideIdx % autoDemo.length] : type;
          const effects = {
            none: [{ opacity: 1 }, { opacity: 1 }],
            cross_dissolve: [{ opacity: 0 }, { opacity: 1 }],
            dip_to_black: [{ opacity: 0, filter: 'brightness(0)' }, { opacity: 1, filter: 'brightness(1)' }],
            dip_to_white: [{ opacity: 0, filter: 'brightness(2.8)' }, { opacity: 1, filter: 'brightness(1)' }],
            brand_color_dip: [{ opacity: 0.1, filter: 'brightness(0.25) saturate(1.8)' }, { opacity: 1, filter: 'brightness(1)' }],
            additive_dissolve: [{ opacity: 0, filter: 'brightness(1.45)' }, { opacity: 1, filter: 'brightness(1)' }],
            luma_fade: [{ opacity: 0, filter: 'contrast(1.4) brightness(1.35)' }, { opacity: 1, filter: 'contrast(1) brightness(1)' }],
            subtle_light_leak: [{ opacity: 0, filter: 'brightness(1.5) sepia(0.35)' }, { opacity: 1, filter: 'brightness(1)' }],
            smooth_push: [{ opacity: .3, transform: 'translateX(28px)' }, { opacity: 1, transform: 'translateX(0)' }],
            vertical_push: [{ opacity: .4, transform: 'translateY(32px)' }, { opacity: 1, transform: 'translateY(0)' }],
            slide_over: [{ transform: 'translateX(40px)', boxShadow: '-12px 0 20px #0008' }, { transform: 'translateX(0)', boxShadow: 'none' }],
            uncover: [{ opacity: .65, transform: 'translateX(-24px)' }, { opacity: 1, transform: 'translateX(0)' }],
            parallax_slide: [{ opacity: .35, transform: 'translateX(48px) scale(.99)' }, { opacity: 1, transform: 'translateX(0) scale(1)' }],
            card_deck: [{ opacity: .4, transform: 'scale(.90) translateX(36px)' }, { opacity: 1, transform: 'scale(1) translateX(0)' }],
            squeeze_slide: [{ opacity: .3, transform: 'scaleX(.18) translateX(40%)' }, { opacity: 1, transform: 'scaleX(1) translateX(0)' }],
            whip_pan: [{ opacity: .5, transform: 'translateX(45%)', filter: 'blur(8px)' }, { opacity: 1, transform: 'translateX(0)', filter: 'blur(0)' }],
            soft_linear_wipe: [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }],
            diagonal_soft_wipe: [{ clipPath: 'polygon(0 0, 0 0, 0 0)' }, { clipPath: 'polygon(0 0, 200% 0, 0 200%)' }],
            split_reveal: [{ clipPath: 'inset(0 50% 0 50%)' }, { clipPath: 'inset(0 0 0 0)' }],
            radial_reveal: [{ clipPath: 'circle(0% at 50% 50%)' }, { clipPath: 'circle(90% at 50% 50%)' }],
            subtle_zoom_dissolve: [{ opacity: 0, transform: 'scale(.96)' }, { opacity: 1, transform: 'scale(1)' }],
            zoom_out_reveal: [{ opacity: 0, transform: 'scale(1.06)' }, { opacity: 1, transform: 'scale(1)' }],
            blur_dissolve: [{ opacity: 0, filter: 'blur(8px)' }, { opacity: 1, filter: 'blur(0)' }],
            directional_blur: [{ opacity: 0, filter: 'blur(12px)' }, { opacity: 1, filter: 'blur(0)' }],
            micro_tilt: [{ opacity: 0, transform: 'rotate(3deg) scale(1.04)' }, { opacity: 1, transform: 'rotate(0deg) scale(1)' }],
            clean_rgb_glitch: [{ opacity: 0, transform: 'translateX(5px)', filter: 'hue-rotate(-25deg)' }, { opacity: 1, transform: 'translateX(0)', filter: 'none' }],
          };
          const frames = effects[resolvedType] || effects.cross_dissolve;
          panel.animate(entering ? frames : [...frames].reverse(), { duration: Math.max(200, Math.min(1000, duration * 1000)), easing: 'cubic-bezier(.2,.8,.2,1)' });
        };
        const persistSlideDeckCache = async () => {
          if (!nmState.notebookUrl) return;
          deckTransitions.enabled=document.getElementById('nm-tr-enabled')?.checked??deckTransitions.enabled??true;
          deckTransitions.default_type=document.getElementById('nm-tr-default')?.value||deckTransitions.default_type||'cross_dissolve';
          deckTransitions.duration=Number(document.getElementById('nm-tr-duration')?.value||deckTransitions.duration||0.4);
          deckTransitions.pairs=Object.fromEntries([...bodyEl.querySelectorAll('[data-nm-tr-pair]')].map(e=>[e.dataset.nmTrPair,{type:e.value,duration:Number(bodyEl.querySelector(`[data-nm-tr-duration="${e.dataset.nmTrPair}"]`)?.value||deckTransitions.duration)}]));
          const res=await fetch('/api/notebook-manager/artifacts/update-slides',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({notebook_url:nmState.notebookUrl,artifact_id:art.id,slides,transitions:deckTransitions})}); if(res.ok) nmState.data=await res.json();
        };

        function renderSlideDeckPresenter() {
          const sl = slides[curSlideIdx] || { index: 1, title: art.title || 'Slajd', subtitle_text: '' };
          bodyEl.innerHTML = `
            <div id="nm-deck-presenter-panel" class="space-y-4">
              <div class="saas-card p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div class="font-bold text-ink">Panel Prezentera — Slajd ${curSlideIdx + 1} / ${Math.max(slides.length, 1)}</div>
                <div class="flex flex-wrap items-center gap-2">
                  <button type="button" id="nm-slide-prev-btn" class="rounded-lg border hairline bg-canvas px-3 py-1 text-ink">←</button>
                  <button type="button" id="nm-slide-next-btn" class="rounded-lg border hairline bg-canvas px-3 py-1 text-ink">→</button>
                  <button type="button" id="nm-deck-to-vf-btn" class="rounded-lg bg-amber-500 px-3.5 py-1.5 font-bold text-[#0B0E14] hover:bg-amber-400">
                    1-Click do AI Video Factory
                  </button>
                </div>
              </div>
              ${art.media_url ? `<div class="saas-card p-3 space-y-2 text-xs"><div class="flex justify-between"><span class="font-bold text-amber-300">PDF z NotebookLM</span><a href="${escapeHtml(art.media_url)}" download class="text-cyan-300 underline">Pobierz PDF</a></div><iframe src="${escapeHtml(art.media_url)}" class="w-full h-[38vh] rounded-xl border hairline bg-white"></iframe></div>` : ''}
              ${slides.length ? `
                <div class="saas-card p-3 space-y-2 text-xs border-cyan-400/30">
                  <div class="flex flex-wrap items-center gap-3"><strong>Przejścia</strong><label><input id="nm-tr-enabled" type="checkbox" ${deckTransitions.enabled !== false ? 'checked' : ''}/> Włącz przejścia</label><select id="nm-tr-default" class="rounded border hairline bg-canvas px-2 py-1">${buildTransitionOptionsHtml(deckTransitions.enabled === false ? 'none' : (deckTransitions.default_type || 'cross_dissolve'), false)}</select><label>Czas <input id="nm-tr-duration" type="range" min="0.2" max="1" step="0.1" value="${deckTransitions.duration || 0.4}"/> <span id="nm-tr-duration-label">${Number(deckTransitions.duration || 0.4).toFixed(1)}s</span></label><button type="button" id="nm-tr-preview" class="rounded border border-cyan-400/45 bg-cyan-500/15 px-2.5 py-1 font-semibold text-cyan-200">Podgląd przejścia</button><button type="button" id="nm-tr-randomize" class="rounded border border-amber-400/45 bg-amber-500/15 px-2.5 py-1 font-semibold text-amber-200">🎲 Losuj spójne przejścia</button><button type="button" id="nm-sl-all" class="rounded border hairline px-2 py-1">Zaznacz wszystkie</button><button type="button" id="nm-sl-none" class="rounded border hairline px-2 py-1">Odznacz wszystkie</button><span id="nm-sl-count"></span></div>
                </div>
                <div class="grid grid-cols-1 lg:grid-cols-[1.2fr_1fr] gap-4">
                  <div class="space-y-3">
                    <div class="saas-card p-6 space-y-3 min-h-[200px]">
                      <div class="text-[11px] font-bold text-amber-300">SLAJD #${curSlideIdx + 1}</div>
                      <h3 class="font-display text-lg font-bold text-ink">${escapeHtml(sl.title || '')}</h3>
                      <p class="text-sm text-muted leading-relaxed whitespace-pre-wrap">${escapeHtml(sl.subtitle_text || sl.tts_text || '')}</p>
                    </div>
                    <div id="nm-slide-thumbs" class="flex flex-wrap gap-2">
                      ${slides.map((s, si) => `
                        <div class="flex items-center gap-1 ${s.selected ? '' : 'opacity-40'}"><div class="nm-slide-thumb rounded-lg border px-2.5 py-1.5 text-[11px] text-left max-w-[180px] ${si === curSlideIdx ? 'border-amber-400 bg-amber-500/15 text-amber-200 font-bold' : 'hairline bg-surface text-muted'}">
                          <input type="checkbox" data-nm-sl-select="${si}" ${s.selected ? 'checked' : ''} class="accent-amber-500 mr-1" />
                          <button type="button" data-nm-sl-idx="${si}" class="truncate">${si + 1}. ${escapeHtml(s.title || 'Slajd')}</button>
                        </div>${si < slides.length - 1 ? `<details class="relative"><summary class="cursor-pointer list-none rounded-full border border-cyan-400/40 bg-cyan-500/10 px-2 py-1 text-[11px] text-cyan-200" title="Ustaw przejście">🔀</summary><div class="absolute left-1/2 top-full z-20 mt-1 w-56 -translate-x-1/2 rounded-lg border hairline bg-surface p-2 shadow-xl space-y-2"><div class="font-semibold">Slajd ${si+1} → ${si+2}</div><select data-nm-tr-pair="${si}" class="w-full rounded bg-canvas px-2 py-1">${buildTransitionOptionsHtml(deckTransitions.pairs?.[si]?.type || 'default', true)}</select><label class="block">Czas <input aria-label="Czas przejścia ${si+1}" data-nm-tr-duration="${si}" type="range" min="0.2" max="1" step="0.1" value="${deckTransitions.pairs?.[si]?.duration || deckTransitions.duration || 0.4}" class="w-full" /></label></div></details>` : ''}</div>
                      `).join('')}
                    </div>
                  </div>
                  <div class="saas-card p-4 space-y-3 text-xs">
                    <div class="font-bold text-cyan-300">Notatki prezentera i edycja lektora</div>
                    <input id="nm-slide-edit-title" type="text" value="${escapeHtml(sl.title || '')}"
                           class="w-full rounded-lg border hairline bg-canvas px-3 py-1.5 text-ink" />
                    <textarea id="nm-slide-edit-notes" rows="5" placeholder="Notatka lektora / treść slajdu..."
                              class="w-full rounded-lg border hairline bg-canvas px-3 py-2 text-ink">${escapeHtml(sl.subtitle_text || sl.tts_text || '')}</textarea>
                    <div class="flex flex-wrap gap-2">
                      <button type="button" id="nm-slide-save-btn" class="rounded-lg bg-amber-500 px-3 py-1.5 font-bold text-[#0B0E14]">Zapisz slajd</button>
                      <button type="button" id="nm-slide-ask-chat-btn" class="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-200">
                        Dopytaj o ten slajd
                      </button>
                    </div>
                    <div id="nm-slide-chat-reply" class="hidden rounded-lg border hairline bg-canvas/80 p-3 text-ink whitespace-pre-wrap leading-relaxed"></div>
                  </div>
                </div>
              ` : (!art.media_url ? '<div class="saas-card p-6 text-xs text-muted">Prezentacja wygenerowana w Studio NotebookLM.</div>' : '')}
            </div>
          `;

          const moveSelected = async (direction) => { const ids=selectedSlideIndexes(); const pos=ids.indexOf(curSlideIdx); const next=ids[pos+direction]; if(next!==undefined){const pair=Math.min(curSlideIdx,next),type=transitionTypeFor(pair),duration=transitionDurationFor(pair);if(type!=='none'){animateDeckCard(type,duration,false);await new Promise(resolve=>setTimeout(resolve,Math.min(500,duration*500)));}curSlideIdx=next;renderSlideDeckPresenter();if(type!=='none')requestAnimationFrame(()=>animateDeckCard(type,duration,true));} };
          document.getElementById('nm-slide-prev-btn')?.addEventListener('click', () => moveSelected(-1));
          document.getElementById('nm-slide-next-btn')?.addEventListener('click', () => moveSelected(1));
          bodyEl.querySelectorAll('.nm-slide-thumb').forEach((b) => {
            b.querySelector('button')?.addEventListener('click', () => { const prev=curSlideIdx;curSlideIdx=Number(b.querySelector('button').getAttribute('data-nm-sl-idx'));const type=transitionTypeFor(Math.min(prev,curSlideIdx)),duration=transitionDurationFor(Math.min(prev,curSlideIdx));renderSlideDeckPresenter();requestAnimationFrame(()=>animateDeckCard(type,duration,true)); });
          });
          const updateCount = () => { const el=document.getElementById('nm-sl-count'); if(el) el.textContent=`Wybrane slajdy: ${selectedSlideIndexes().length} / ${slides.length}`; };
          if (window.nmDeckKeyHandler) window.removeEventListener('keydown', window.nmDeckKeyHandler);
          window.nmDeckKeyHandler = (ev) => { if (modal.classList.contains('hidden') || /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) return; if (ev.key === 'ArrowRight') { ev.preventDefault(); moveSelected(1); } else if (ev.key === 'ArrowLeft') { ev.preventDefault(); moveSelected(-1); } };
          window.addEventListener('keydown', window.nmDeckKeyHandler);
          bodyEl.querySelectorAll('[data-nm-sl-select]').forEach((c) => c.addEventListener('change', async () => { slides[Number(c.dataset.nmSlSelect)].selected=c.checked; updateCount(); await persistSlideDeckCache(); renderSlideDeckPresenter(); }));
          document.getElementById('nm-sl-all')?.addEventListener('click',async()=>{slides.forEach(s=>s.selected=true);await persistSlideDeckCache();renderSlideDeckPresenter();});
          document.getElementById('nm-sl-none')?.addEventListener('click',async()=>{slides.forEach(s=>s.selected=false);await persistSlideDeckCache();renderSlideDeckPresenter();});
          document.getElementById('nm-tr-duration')?.addEventListener('input',(e)=>{document.getElementById('nm-tr-duration-label').textContent=`${Number(e.target.value).toFixed(1)}s`;});
          bodyEl.querySelectorAll('[data-nm-tr-pair], [data-nm-tr-duration], #nm-tr-enabled, #nm-tr-default, #nm-tr-duration').forEach(e=>e.addEventListener('change',persistSlideDeckCache));
          document.getElementById('nm-tr-preview')?.addEventListener('click',()=>moveSelected(1));
          document.getElementById('nm-tr-randomize')?.addEventListener('click', async () => {
            randomizeCohesiveTransitions(deckTransitions, slides.length);
            await persistSlideDeckCache();
            renderSlideDeckPresenter();
            moveSelected(1);
          });
          updateCount();
          document.getElementById('nm-slide-save-btn')?.addEventListener('click', async () => {
            if (!slides[curSlideIdx]) return;
            slides[curSlideIdx].title = document.getElementById('nm-slide-edit-title')?.value || '';
            const notesVal = document.getElementById('nm-slide-edit-notes')?.value || '';
            slides[curSlideIdx].subtitle_text = notesVal;
            slides[curSlideIdx].tts_text = notesVal;
            await persistSlideDeckCache();
            renderNmWorkspace();
            renderSlideDeckPresenter();
          });
          document.getElementById('nm-slide-ask-chat-btn')?.addEventListener('click', async () => {
            const rep = document.getElementById('nm-slide-chat-reply');
            if (!rep || !nmState.notebookUrl) return;
            rep.textContent = 'Wysyłanie pytania o ten slajd do NLM...';
            rep.classList.remove('hidden');
            const r = await fetch('/api/notebook-manager/chat', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                notebook_url: nmState.notebookUrl,
                prompt: `Rozwiń i podaj konkretne przykłady dla slajdu "${sl.title}": ${sl.subtitle_text || ''}`,
              }),
            });
            const d = await r.json();
            if (r.ok) {
              nmState.data = d;
              const lastMsg = (d.chat_history || []).filter((m) => m.role === 'assistant').pop();
              rep.textContent = lastMsg?.text || 'Brak odpowiedzi z NLM.';
              renderNmWorkspace();
            } else {
              rep.textContent = `Błąd: ${formatApiError(d)}`;
            }
          });
          document.getElementById('nm-deck-to-vf-btn')?.addEventListener('click', async () => {
            if (!nmState.notebookUrl) return;
            await persistSlideDeckCache();
            const r = await fetch('/api/notebook-manager/artifacts/prepare-video-factory', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id }),
            });
            if (!r.ok) return;
            const payload = await r.json();
            window.vfSlideDeckSlides = payload.slides || [];
            window.vfSlideDeckTransitions = payload.transitions || { enabled: true, default_type: 'cross_dissolve', duration: 0.4, pairs: {} };
            renderVfTransitionsCard();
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
              const transitionSummary = payload.transitions?.enabled === false ? 'Hard Cut' : (payload.transitions?.default_type || 'cross_dissolve');
              meta.textContent = `Slide Deck: ${payload.title || payload.topic} (${(payload.slides || slides).length} slajdów, przejście: ${transitionSummary})`;
              const wrap = document.getElementById('vf-transition-edit-wrap');
              const select = document.getElementById('vf-transition-edit');
              if (select && wrap) { select.innerHTML = buildTransitionOptionsHtml(window.vfSlideDeckTransitions.enabled === false ? 'none' : window.vfSlideDeckTransitions.default_type, false); select.value = window.vfSlideDeckTransitions.enabled === false ? 'none' : window.vfSlideDeckTransitions.default_type; wrap.classList.remove('hidden'); }
              const pairWrap=document.getElementById('vf-transition-pairs');
              if(pairWrap){const selected=payload.slides||[];pairWrap.innerHTML=selected.slice(0,-1).map((_,i)=>`<label class="rounded border hairline bg-canvas/70 p-1 text-[10px]">${i+1}→${i+2}<select data-vf-tr-pair="${i}" class="ml-1 rounded bg-canvas px-1">${buildTransitionOptionsHtml(window.vfSlideDeckTransitions.pairs?.[String(i)]?.type||'default', true)}</select><input data-vf-tr-duration="${i}" type="range" min="0.2" max="1" step="0.1" value="${window.vfSlideDeckTransitions.pairs?.[String(i)]?.duration||window.vfSlideDeckTransitions.duration||0.4}" class="ml-1 w-14 align-middle" /></label>`).join('');pairWrap.classList.remove('hidden');}
              ban.classList.remove('hidden');
            }
          });
        }
        renderSlideDeckPresenter();
};
