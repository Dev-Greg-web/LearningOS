window.NM_VIEWERS = window.NM_VIEWERS || {};
window.NM_VIEWERS.timeline = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const events = Array.isArray(p.events) ? p.events : [];
        bodyEl.innerHTML = `
          <div class="saas-card p-6 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h3 class="font-display text-base font-bold text-cyan-200">Interaktywna Oś Czasu</h3>
              <input id="nm-timeline-search" type="search" placeholder="Filtruj daty, etapy, tagi..."
                     class="w-56 rounded-lg border hairline bg-canvas px-3 py-1.5 text-xs text-ink" />
            </div>
            <div id="nm-timeline-list" class="border-l-2 border-cyan-400/50 pl-5 space-y-3">
              ${events.map((ev, idx) => `
                <button type="button" data-nm-tl-idx="${idx}"
                        class="nm-tl-card w-full text-left relative rounded-xl border hairline bg-canvas/80 p-4 hover:border-cyan-400/50 transition-colors">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="inline-block rounded-full border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-0.5 text-[10px] font-bold text-cyan-200">${escapeHtml(ev.date || ev.date_or_stage || `Etap ${idx + 1}`)}</span>
                    ${ev.tag ? `<span class="inline-block rounded-full border hairline bg-surface px-2 py-0.5 text-[10px] text-muted">${escapeHtml(ev.tag)}</span>` : ''}
                  </div>
                  <div class="font-display text-sm font-bold text-ink mt-1.5">${escapeHtml(ev.title || '')}</div>
                  <p class="nm-tl-desc text-xs text-muted mt-1 leading-relaxed line-clamp-2">${escapeHtml(ev.summary || ev.description || '')}</p>
                </button>
              `).join('')}
            </div>
          </div>
        `;
        bodyEl.querySelectorAll('.nm-tl-card').forEach((card) => {
          card.addEventListener('click', () => {
            card.querySelector('.nm-tl-desc')?.classList.toggle('line-clamp-2');
          });
        });
        document.getElementById('nm-timeline-search')?.addEventListener('input', (e) => {
          const q = (e.target.value || '').trim().toLowerCase();
          bodyEl.querySelectorAll('.nm-tl-card').forEach((card) => {
            card.classList.toggle('hidden', Boolean(q) && !card.innerText.toLowerCase().includes(q));
          });
        });
};
window.NM_VIEWERS.cause_effect = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const chains = Array.isArray(p.chains) ? p.chains : [];
        let hideEffects = false;
        bodyEl.innerHTML = `
          <div class="saas-card p-6 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h3 class="font-display text-base font-bold text-emerald-200">Schemat Przyczynowo-Skutkowy</h3>
              <button type="button" id="nm-ce-recall-toggle"
                      class="rounded-lg border border-amber-400/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/20">
                Zakryj skutki (Active Recall)
              </button>
            </div>
            <div class="space-y-3">
              ${chains.map((ch, idx) => `
                <div data-nm-ce-row="${idx}" class="nm-ce-row rounded-xl border hairline bg-canvas/40 p-3 space-y-2 cursor-pointer hover:border-amber-400/40">
                  <div class="grid grid-cols-1 md:grid-cols-[1fr_28px_1fr_28px_1fr] gap-2 items-center text-xs">
                    <div class="rounded-xl border border-rose-400/40 bg-rose-500/10 p-3"><div class="text-[10px] font-bold text-rose-300 mb-1">PRZYCZYNA</div><div class="text-ink">${escapeHtml(ch.cause)}</div></div>
                    <svg viewBox="0 0 28 16" class="hidden md:block w-7 h-4 text-amber-300"><path d="M2 8 H22 M18 3 L24 8 L18 13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
                    <div class="rounded-xl border border-sky-400/40 bg-sky-500/10 p-3"><div class="text-[10px] font-bold text-sky-300 mb-1">WYDARZENIE / MECHANIZM</div><div class="text-ink">${escapeHtml(ch.event)}</div></div>
                    <svg viewBox="0 0 28 16" class="hidden md:block w-7 h-4 text-emerald-300"><path d="M2 8 H22 M18 3 L24 8 L18 13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
                    <div class="nm-ce-effect rounded-xl border border-emerald-400/40 bg-emerald-500/10 p-3"><div class="text-[10px] font-bold text-emerald-300 mb-1">SKUTEK</div><div class="nm-ce-effect-txt text-ink">${escapeHtml(ch.effect)}</div></div>
                  </div>
                  ${ch.details ? `<div class="nm-ce-details hidden text-xs text-muted pt-2 border-t hairline">${ch.category ? `<span class="font-bold text-cyan-300">[${escapeHtml(ch.category)}]</span> ` : ''}${escapeHtml(ch.details)}</div>` : ''}
                </div>
              `).join('')}
            </div>
          </div>
        `;
        document.getElementById('nm-ce-recall-toggle')?.addEventListener('click', (ev) => {
          hideEffects = !hideEffects;
          ev.currentTarget.className = hideEffects
            ? 'rounded-lg border border-amber-400 bg-amber-500/25 px-3 py-1.5 text-xs font-bold text-amber-200'
            : 'rounded-lg border border-amber-400/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/20';
          bodyEl.querySelectorAll('.nm-ce-effect-txt').forEach((el) => el.classList.toggle('blur-[5px]', hideEffects));
        });
        bodyEl.querySelectorAll('.nm-ce-row').forEach((row) => {
          row.addEventListener('click', () => {
            row.querySelector('.nm-ce-effect-txt')?.classList.remove('blur-[5px]');
            row.querySelector('.nm-ce-details')?.classList.toggle('hidden');
          });
        });
};
window.NM_VIEWERS.quiz = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const allQs = Array.isArray(p.questions) ? p.questions : [];
        let activeQs = [...allQs];
        const wrongIds = new Set();

        function renderNmQuizRound() {
          const wrongArr = allQs.filter((q, idx) => wrongIds.has(String(q.id || `q${idx + 1}`)));
          bodyEl.innerHTML = `
            <div class="saas-card p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div class="flex items-center gap-2">
                <span class="font-bold text-ink">Pytania: ${activeQs.length}</span>
                <span id="nm-quiz-wrong-badge" class="rounded-full border border-red-400/35 bg-red-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-red-300">Bank Błędów: ${wrongArr.length}</span>
              </div>
              <div class="flex flex-wrap items-center gap-2">
                <button type="button" id="nm-quiz-retry-wrong-btn" ${wrongArr.length ? '' : 'disabled'}
                        class="rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 font-semibold text-amber-200 disabled:opacity-40">
                  Powtórz tylko błędne (${wrongArr.length})
                </button>
                <select id="nm-quiz-dd-scope" class="rounded-lg border hairline bg-canvas px-2 py-1.5 text-xs text-ink">
                  <option value="all">Cały quiz</option>
                  <option value="wrong">Tylko Bank Błędów</option>
                </select>
                <button type="button" id="nm-quiz-send-dd-btn"
                        class="rounded-lg border border-emerald-400/40 bg-emerald-500/15 px-3 py-1.5 font-semibold text-emerald-200 hover:bg-emerald-500/25">
                  Wyślij do Desk Dash
                </button>
                <button type="button" id="nm-quiz-goto-dd-btn" class="hidden rounded-lg bg-emerald-500 px-3 py-1.5 font-bold text-[#0B0E14]">
                  Przejdź do gry w Desk Dash
                </button>
              </div>
            </div>
            <div id="nm-quiz-dd-status" class="hidden rounded-lg border border-emerald-400/35 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200"></div>
            <div class="space-y-4">
              ${activeQs.map((q, qi) => {
                const qid = String(q.id || `q${qi + 1}`);
                return `
                  <div class="saas-card p-5 space-y-2.5 text-xs">
                    <div class="font-bold text-amber-300">Pytanie ${qi + 1}</div>
                    <div class="text-sm font-semibold text-ink">${escapeHtml(q.question)}</div>
                    <div class="space-y-1.5">
                      ${(q.options || []).map((opt, oi) => `<button type="button" data-nm-qid="${escapeHtml(qid)}" data-nm-quiz-opt="${qi}:${oi}:${q.correctIndex || 0}" class="nm-quiz-opt w-full text-left rounded-lg border hairline bg-canvas px-3 py-2 text-ink hover:border-amber-400/50">${escapeHtml(opt)}</button>`).join('')}
                    </div>
                    <div id="nm-quiz-fb-${qi}" class="hidden text-[11px] text-emerald-300 pt-1">${escapeHtml(q.explanation || '')}</div>
                  </div>
                `;
              }).join('')}
            </div>
          `;
          bodyEl.querySelectorAll('.nm-quiz-opt').forEach((btn) => {
            btn.addEventListener('click', () => {
              const qid = btn.getAttribute('data-nm-qid');
              const [qi, oi, ci] = btn.getAttribute('data-nm-quiz-opt').split(':').map(Number);
              if (oi === ci) {
                wrongIds.delete(qid);
                btn.className = 'nm-quiz-opt w-full text-left rounded-lg border border-emerald-400 bg-emerald-500/20 px-3 py-2 text-emerald-200 font-semibold';
              } else {
                wrongIds.add(qid);
                btn.className = 'nm-quiz-opt w-full text-left rounded-lg border border-red-400 bg-red-500/20 px-3 py-2 text-red-200';
              }
              document.getElementById(`nm-quiz-fb-${qi}`)?.classList.remove('hidden');
              const wBadge = document.getElementById('nm-quiz-wrong-badge');
              const rBtn = document.getElementById('nm-quiz-retry-wrong-btn');
              if (wBadge) wBadge.textContent = `Bank Błędów: ${wrongIds.size}`;
              if (rBtn) {
                rBtn.disabled = wrongIds.size === 0;
                rBtn.textContent = `Powtórz tylko błędne (${wrongIds.size})`;
              }
            });
          });
          document.getElementById('nm-quiz-retry-wrong-btn')?.addEventListener('click', () => {
            activeQs = allQs.filter((q, idx) => wrongIds.has(String(q.id || `q${idx + 1}`)));
            if (activeQs.length) renderNmQuizRound();
          });
          document.getElementById('nm-quiz-send-dd-btn')?.addEventListener('click', async () => {
            if (!nmState.notebookUrl) return;
            const scope = document.getElementById('nm-quiz-dd-scope')?.value || 'all';
            const onlyIds = scope === 'wrong' && wrongIds.size ? Array.from(wrongIds) : null;
            const r = await fetch('/api/notebook-manager/artifacts/send-to-desk-dash', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id, only_question_ids: onlyIds }),
            });
            const st = document.getElementById('nm-quiz-dd-status');
            if (r.ok && st) {
              const out = await r.json();
              st.textContent = out.message || 'Zestaw zapisany w Desk Dash!';
              st.classList.remove('hidden');
              document.getElementById('nm-quiz-goto-dd-btn')?.classList.remove('hidden');
            }
          });
          document.getElementById('nm-quiz-goto-dd-btn')?.addEventListener('click', () => {
            modal.classList.add('hidden');
            switchOsModule('desk-dash');
          });
        }
        renderNmQuizRound();
};
window.NM_VIEWERS.flashcards = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const cards = Array.isArray(p.cards) ? p.cards : [];
        bodyEl.innerHTML = `
          <div class="space-y-3">
            <div class="text-xs text-muted">Kliknij dowolną fiszkę, aby odwrócić i sprawdzić odpowiedź.</div>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
              ${cards.map((c, idx) => `
                <button type="button" data-nm-fc-idx="${idx}"
                        class="nm-fc-card saas-card p-5 space-y-2 text-left text-xs hover:border-amber-400/50 transition-colors cursor-pointer">
                  <div class="flex items-center justify-between">
                    <span class="text-[10px] font-bold text-amber-300">FISZKA #${idx + 1}</span>
                    <span class="nm-fc-side rounded-full border hairline bg-canvas px-2 py-0.5 text-[9px] text-muted">Przód (kliknij)</span>
                  </div>
                  <div class="nm-fc-front text-sm font-bold text-ink leading-snug">${escapeHtml(c.front)}</div>
                  <div class="nm-fc-back hidden pt-2 border-t hairline text-emerald-300 leading-relaxed">${escapeHtml(c.back)}</div>
                </button>
              `).join('')}
            </div>
          </div>
        `;
        bodyEl.querySelectorAll('.nm-fc-card').forEach((cardBtn) => {
          cardBtn.addEventListener('click', () => {
            const backEl = cardBtn.querySelector('.nm-fc-back');
            const sideEl = cardBtn.querySelector('.nm-fc-side');
            if (!backEl) return;
            const nowOpen = backEl.classList.toggle('hidden') === false;
            if (sideEl) sideEl.textContent = nowOpen ? 'Tył (odkryte)' : 'Przód (kliknij)';
          });
        });
};
