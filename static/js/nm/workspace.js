    function renderNmWorkspace() {
      const d = nmState.data;
      if (!d) return;
      const titleEl = document.getElementById('nm-active-title');
      if (titleEl) titleEl.textContent = d.title || 'Notatnik NotebookLM';
      const extLink = document.getElementById('nm-open-external-link');
      if (extLink && d.notebook_url) extLink.href = d.notebook_url;

      // Źródła (z podświetleniem z klikniętego cytowania)
      const srcEl = document.getElementById('nm-sources-list');
      const sources = Array.isArray(d.sources) ? d.sources : [];
      if (srcEl) {
        if (!sources.length) {
          srcEl.innerHTML = '<p class="text-xs text-muted">Brak wczytanych źródeł. Kliknij „+ Dodaj źródło”.</p>';
        } else {
          srcEl.innerHTML = sources.map((s) => {
            const hl = nmState.highlightedSourceId === s.id ? 'border-cyan-400 bg-cyan-500/15' : 'hairline bg-surface/80';
            return `
              <div class="rounded-xl border p-2.5 flex items-start gap-2 text-xs transition-colors ${hl}">
                <input type="checkbox" data-nm-src-chk="${escapeHtml(s.id)}" ${s.selected !== false ? 'checked' : ''} class="mt-0.5 accent-amber-500" />
                <button type="button" data-nm-src-preview="${escapeHtml(s.id)}" class="text-left min-w-0 flex-1 hover:text-amber-300">
                  <div class="font-medium text-ink truncate">${escapeHtml(s.title || s.id)}</div>
                  <div class="text-[10px] text-muted">${escapeHtml(s.kind || 'Źródło')}</div>
                </button>
              </div>
            `;
          }).join('');

          srcEl.querySelectorAll('[data-nm-src-chk]').forEach((chk) => {
            chk.addEventListener('change', async () => {
              const sid = chk.getAttribute('data-nm-src-chk');
              const res = await fetch('/api/notebook-manager/sources/toggle', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notebook_url: nmState.notebookUrl, source_id: sid, selected: chk.checked }),
              });
              if (res.ok) nmState.data = await res.json();
            });
          });

          srcEl.querySelectorAll('[data-nm-src-preview]').forEach((btn) => {
            btn.addEventListener('click', () => {
              const sid = btn.getAttribute('data-nm-src-preview');
              const found = sources.find((x) => x.id === sid);
              const prev = document.getElementById('nm-source-preview-box');
              if (prev && found) {
                prev.textContent = found.snippet ? `${found.title}: ${found.snippet}` : `${found.title} (${found.kind || 'Źródło'})`;
                prev.classList.remove('hidden');
              }
            });
          });
        }
      }

      // Czat Bridge v4.0 (klikalne cytowania + przypinanie jako notatka / kafelek)
      const chatEl = document.getElementById('nm-chat-messages');
      const msgs = Array.isArray(d.chat_history) ? d.chat_history : [];
      if (chatEl) {
        if (!msgs.length) {
          chatEl.innerHTML = '<div class="rounded-xl border hairline bg-surface/60 p-4 text-xs text-muted">Zadaj pytanie — aplikacja prześle je przez Playwright bezpośrednio do aktywnego czatu w NotebookLM i zwróci odpowiedź wraz z klikalnymi cytowaniami.</div>';
        } else {
          chatEl.innerHTML = msgs.map((m, mIdx) => {
            const isUser = m.role === 'user';
            const cites = Array.isArray(m.citations) ? m.citations : [];
            const citesHtml = cites.length
              ? `<div class="flex flex-wrap gap-1.5 mt-2">${cites.map((c, ci) => {
                  const lbl = typeof c === 'string' ? c : (c.label || `[${c.num || ci + 1}]`);
                  const sid = typeof c === 'object' ? (c.source_id || '') : '';
                  const snip = typeof c === 'object' ? (c.snippet || c.source_title || lbl) : lbl;
                  return `<button type="button" data-nm-cite-src="${escapeHtml(sid)}" data-nm-cite-snip="${escapeHtml(snip)}" class="nm-cite-btn rounded-full border border-cyan-400/35 bg-cyan-500/10 px-2 py-0.5 text-[10px] text-cyan-200 hover:bg-cyan-500/25">${escapeHtml(lbl)}</button>`;
                }).join('')}</div>`
              : '';
            const actionsHtml = !isUser
              ? `<div class="flex flex-wrap gap-2 mt-2.5 pt-2 border-t hairline">
                   <button type="button" data-nm-pin-note="${mIdx}" class="rounded-md border hairline bg-control px-2 py-1 text-[10px] text-muted hover:text-amber-300">Przypnij jako notatkę (Źródło)</button>
                   <button type="button" data-nm-pin-map="${mIdx}" class="rounded-md border hairline bg-control px-2 py-1 text-[10px] text-muted hover:text-cyan-300">Dodaj jako kafelek na Mapie Myśli</button>
                 </div>`
              : '';
            return `
              <div class="rounded-xl border p-3.5 text-xs ${isUser ? 'border-amber-400/35 bg-amber-500/10 ml-8' : 'hairline bg-surface mr-4'}">
                <div class="flex items-center justify-between text-[10px] text-muted mb-1">
                  <span class="font-bold ${isUser ? 'text-amber-300' : 'text-emerald-300'}">${isUser ? 'Ty' : 'NotebookLM'}</span>
                  <span>${escapeHtml(m.timestamp || '')}</span>
                </div>
                <div class="text-ink whitespace-pre-wrap leading-relaxed">${escapeHtml(m.text || '')}</div>
                ${citesHtml}
                ${actionsHtml}
              </div>
            `;
          }).join('');
          chatEl.scrollTop = chatEl.scrollHeight;

          chatEl.querySelectorAll('.nm-cite-btn').forEach((btn) => {
            btn.addEventListener('click', () => {
              const sid = btn.getAttribute('data-nm-cite-src');
              const snip = btn.getAttribute('data-nm-cite-snip') || '';
              if (sid) nmState.highlightedSourceId = sid;
              const prev = document.getElementById('nm-source-preview-box');
              if (prev) {
                prev.textContent = `Cytowanie: ${snip}`;
                prev.classList.remove('hidden');
              }
              renderNmWorkspace();
            });
          });

          chatEl.querySelectorAll('[data-nm-pin-note]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              const idx = Number(btn.getAttribute('data-nm-pin-note'));
              const msg = msgs[idx];
              if (!msg || !nmState.notebookUrl) return;
              const res = await fetch('/api/notebook-manager/chat/pin-source', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notebook_url: nmState.notebookUrl, reply_text: msg.text }),
              });
              if (res.ok) {
                nmState.data = await res.json();
                renderNmWorkspace();
              }
            });
          });

          chatEl.querySelectorAll('[data-nm-pin-map]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              const idx = Number(btn.getAttribute('data-nm-pin-map'));
              const msg = msgs[idx];
              if (!msg || !nmState.notebookUrl) return;
              const res = await fetch('/api/notebook-manager/chat/to-mindmap', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notebook_url: nmState.notebookUrl, reply_text: msg.text }),
              });
              if (res.ok) {
                nmState.data = await res.json();
                renderNmWorkspace();
                openNmMindMapModal(false);
              }
            });
          });
        }
      }

      // Wygenerowane artefakty: twardy filtr frontowy + podział na "Wersja własna" i "NotebookLM"
      const NM_IGNORED_ICONS = new Set([
        'audio_spark', 'tablet', 'videocam', 'flowchart', 'auto_tab_group', 'copy',
        'quiz', 'stacked_bar_chart', 'more_vert', 'edit', 'share', 'download',
        'play_arrow', 'description', 'slideshow', 'account_tree', 'style', 'bar_chart',
        'podcasts', 'schema', 'lightbulb', 'notes', 'edit_note', 'fact_check',
        'auto_awesome', 'graphic_eq', 'movie', 'school', 'psychology', 'visibility',
        'download_for_offline', 'more', 'more_horiz', 'close', 'add', 'refresh',
        'audio overview', 'video overview', 'reports', 'raport', 'slide deck',
        'mind map', 'flashcards', 'infographic', 'audio overview slide deck',
      ]);
      function isNmValidArtifactTitle(rawTitle) {
        const txt = String(rawTitle || '').trim();
        if (txt.length < 3 || txt.length > 180) return false;
        if (!/[A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż]/.test(txt)) return false;
        const low = txt.toLowerCase();
        if (NM_IGNORED_ICONS.has(low)) return false;
        if (/^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$/.test(txt)) return false;
        if (/^[\d\s·•]*(?:source|sources|źródeł|źródła|źródło)\b/i.test(low)) return false;
        if (/\b\d+\s+(?:source|sources|źródeł|źródła|źródło)\b/i.test(low) && (low.includes('·') || low.includes('ago') || low.includes('temu'))) return false;
        if (/^(?:just now|today|yesterday|przed chwilą|dzisiaj|wczoraj|\d+\s*(?:min|sec|h|d|m|s|godz|dni)\s*(?:ago|temu)?)\b/i.test(low)) return false;
        return true;
      }

      const NM_ART_ICON_MAP = {
        audio_overview: { icon: 'headphones', color: 'text-amber-300' },
        video_overview: { icon: 'video', color: 'text-amber-300' },
        report: { icon: 'file-text', color: 'text-sky-300' },
        quiz: { icon: 'help-circle', color: 'text-emerald-300' },
        slide_deck: { icon: 'presentation', color: 'text-violet-300' },
        mind_map: { icon: 'git-branch', color: 'text-amber-300' },
        flashcards: { icon: 'layers', color: 'text-cyan-300' },
        infographic: { icon: 'bar-chart-2', color: 'text-rose-300' },
        timeline: { icon: 'clock', color: 'text-cyan-300' },
        cause_effect: { icon: 'workflow', color: 'text-emerald-300' },
        comic: { icon: 'book-open', color: 'text-amber-300' },
      };

      const artEl = document.getElementById('nm-artifacts-list');
      const customEl = document.getElementById('nm-artifacts-custom-list');
      const nlmEl = document.getElementById('nm-artifacts-nlm-list');
      const customCnt = document.getElementById('nm-artifacts-custom-count');
      const nlmCnt = document.getElementById('nm-artifacts-nlm-count');
      const arts = (Array.isArray(d.artifacts) ? d.artifacts : []).filter((a) => a && isNmValidArtifactTitle(a.title));

      function renderNmArtifactCard(a) {
        const origin = a.source_origin || 'NotebookLM';
        const kind = a.artifact_type || 'report';
        const iconMeta = NM_ART_ICON_MAP[kind] || { icon: 'file-text', color: 'text-muted' };
        let cleanTitle = (a.title || kind) === 'Mind Map (Tryb TapNote)' ? 'Mind Map' : (a.title || kind);
        if (kind === 'mind_map' && (origin === 'Własny' || origin === 'Przerobiony z NLM') && cleanTitle === 'Mind Map') {
          cleanTitle = 'Mind Map v2 [TapNote + Active Recall]';
        }
        const originCls = origin === 'Własny'
          ? 'border-cyan-400/35 bg-cyan-500/10 text-cyan-200'
          : (origin === 'Przerobiony z NLM' ? 'border-amber-400/35 bg-amber-500/10 text-amber-200' : 'border-emerald-400/35 bg-emerald-500/10 text-emerald-200');
        const toVfBtn = (kind === 'slide_deck' || kind === 'audio_overview' || kind === 'video_overview' || kind === 'comic')
          ? `<button type="button" data-nm-pipe-vf="${escapeHtml(a.id)}" class="rounded-md border border-amber-400/35 bg-amber-500/10 px-2 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/20">${kind === 'comic' ? 'Wyślij do AI Video Factory (Film wielogłosowy)' : 'Wyślij do AI Video Factory'}</button>`
          : '';
        const toDdBtn = (kind === 'quiz' || kind === 'flashcards')
          ? `<button type="button" data-nm-pipe-dd="${escapeHtml(a.id)}" class="rounded-md border border-emerald-400/35 bg-emerald-500/10 px-2 py-1 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/20">Wyślij do Fiszek / Desk Dash</button>`
          : '';
        return `
          <div class="rounded-xl border hairline bg-surface/80 p-3 space-y-2 text-xs">
            <div class="flex items-start justify-between gap-2 relative">
              <div class="flex items-start gap-2.5 min-w-0">
                <i data-lucide="${iconMeta.icon}" class="h-4 w-4 shrink-0 mt-0.5 ${iconMeta.color}"></i>
                <div class="min-w-0">
                  <div class="font-semibold text-ink truncate">${escapeHtml(cleanTitle)}</div>
                  ${a.meta ? `<div class="text-[10px] text-muted mt-0.5 truncate">${escapeHtml(a.meta)}</div>` : ''}
                  <div class="flex flex-wrap items-center gap-1.5 mt-1">
                    <span class="rounded-full border hairline bg-control px-2 py-0.5 text-[9px] text-muted">${escapeHtml(kind)}</span>
                    <span class="rounded-full border px-2 py-0.5 text-[9px] font-semibold ${originCls}">${escapeHtml(origin)}</span>
                  </div>
                </div>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <button type="button" data-nm-open-art="${escapeHtml(a.id)}"
                        class="rounded-lg border hairline bg-control px-2.5 py-1 text-[11px] font-semibold text-ink hover:border-amber-400/50">
                  Odtwórz / Otwórz
                </button>
                <button type="button" data-nm-art-menu="${escapeHtml(a.id)}" title="Więcej opcji"
                        class="rounded-lg border hairline bg-control px-1.5 py-1 text-xs font-bold text-muted hover:text-ink">⋮</button>
              </div>
              <div id="nm-art-dd-${escapeHtml(a.id)}" class="hidden absolute right-0 top-8 z-20 w-40 rounded-xl border border-slate-700 bg-[#111520] shadow-xl p-1 text-[11px]">
                <button type="button" data-nm-art-trash="${escapeHtml(a.id)}"
                        class="w-full text-left rounded-lg px-2.5 py-1.5 text-red-300 hover:bg-red-500/15">
                  Usuń do kosza
                </button>
              </div>
            </div>
            ${(toVfBtn || toDdBtn) ? `<div class="flex flex-wrap gap-1.5 pt-1 border-t hairline">${toVfBtn}${toDdBtn}</div>` : ''}
          </div>
        `;
      }

      if (artEl) {
        const customArts = arts.filter((a) => a.source_origin === 'Własny' || a.source_origin === 'Przerobiony z NLM');
        const nlmArts = arts.filter((a) => a.source_origin !== 'Własny' && a.source_origin !== 'Przerobiony z NLM');
        if (customCnt) customCnt.textContent = String(customArts.length);
        if (nlmCnt) nlmCnt.textContent = String(nlmArts.length);

        if (customEl) {
          customEl.innerHTML = customArts.length
            ? customArts.map(renderNmArtifactCard).join('')
            : '<p class="text-[11px] text-muted">Brak lokalnych artefaktów (Mind Map v2, Oś czasu, Przyczyna → Skutek).</p>';
        }
        if (nlmEl) {
          nlmEl.innerHTML = nlmArts.length
            ? nlmArts.map(renderNmArtifactCard).join('')
            : '<p class="text-[11px] text-muted">Brak artefaktów pobranych z NotebookLM.</p>';
        }
        const trashArts = Array.isArray(d.trash) ? d.trash : [];
        const trashCnt = document.getElementById('nm-artifacts-trash-count');
        const trashListEl = document.getElementById('nm-artifacts-trash-list');
        const emptyTrashBtn = document.getElementById('nm-empty-trash-btn');
        if (trashCnt) trashCnt.textContent = String(trashArts.length);
        if (emptyTrashBtn) emptyTrashBtn.classList.toggle('hidden', trashArts.length === 0);
        if (trashListEl) {
          trashListEl.innerHTML = trashArts.length
            ? trashArts.map((t) => `
                <div class="rounded-lg border hairline bg-canvas/70 px-2.5 py-2 flex items-center justify-between gap-2 text-[11px]">
                  <span class="truncate text-muted">${escapeHtml(t.title || t.artifact_type || 'Artefakt')}</span>
                  <div class="flex items-center gap-1 shrink-0">
                    <button type="button" data-nm-art-restore="${escapeHtml(t.id)}" class="rounded border hairline bg-surface px-2 py-0.5 text-emerald-300 hover:border-emerald-400">Przywróć</button>
                    <button type="button" data-nm-art-delete-perm="${escapeHtml(t.id)}" class="rounded border border-red-400/35 bg-red-500/10 px-2 py-0.5 text-red-300 hover:bg-red-500/20">Usuń na zawsze</button>
                  </div>
                </div>
              `).join('')
            : '<p class="text-[11px] text-muted">Kosz jest pusty.</p>';
        }
        refreshIcons();

        artEl.querySelectorAll('[data-nm-art-menu]').forEach((btn) => {
          btn.addEventListener('click', (ev) => {
            ev.stopPropagation();
            const aid = btn.getAttribute('data-nm-art-menu');
            document.getElementById(`nm-art-dd-${aid}`)?.classList.toggle('hidden');
          });
        });
        artEl.querySelectorAll('[data-nm-art-trash]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const aid = btn.getAttribute('data-nm-art-trash');
            const r = await fetch('/api/notebook-manager/artifacts/trash', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: aid }),
            });
            if (r.ok) { nmState.data = await r.json(); renderNmWorkspace(); }
          });
        });
        artEl.querySelectorAll('[data-nm-art-restore]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const aid = btn.getAttribute('data-nm-art-restore');
            const r = await fetch('/api/notebook-manager/artifacts/restore', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: aid }),
            });
            if (r.ok) { nmState.data = await r.json(); renderNmWorkspace(); }
          });
        });
        artEl.querySelectorAll('[data-nm-art-delete-perm]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const aid = btn.getAttribute('data-nm-art-delete-perm');
            const r = await fetch('/api/notebook-manager/artifacts/delete-permanent', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: aid }),
            });
            if (r.ok) { nmState.data = await r.json(); renderNmWorkspace(); }
          });
        });
        emptyTrashBtn?.addEventListener('click', async () => {
          const r = await fetch('/api/notebook-manager/artifacts/empty-trash', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notebook_url: nmState.notebookUrl }),
          });
          if (r.ok) { nmState.data = await r.json(); renderNmWorkspace(); }
        });

          artEl.querySelectorAll('[data-nm-open-art]').forEach((btn) => {
            btn.addEventListener('click', () => {
              const aid = btn.getAttribute('data-nm-open-art');
              const found = arts.find((x) => x.id === aid);
              if (found) openNmArtifactPlayer(found);
            });
          });

          artEl.querySelectorAll('[data-nm-pipe-vf]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              const aid = btn.getAttribute('data-nm-pipe-vf');
              const res = await fetch('/api/notebook-manager/artifacts/prepare-video-factory', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: aid }),
              });
              if (!res.ok) return;
              const payload = await res.json();
              if (payload.artifact_type === 'comic') {
                switchOsModule('video-factory');
                switchView('studio');
                if (typeof window.loadComicIntoVideoFactory === 'function') {
                  window.loadComicIntoVideoFactory(payload.comic_project, payload.comic_voice_cast);
                }
                if (typeof switchStudioTab === 'function') switchStudioTab('voice');
                return;
              }
              window.vfSlideDeckSlides = payload.slides?.length ? payload.slides : null;
              window.vfSlideDeckTransitions = payload.slides?.length ? payload.transitions : null;
              switchView('studio');
              const topInput = document.getElementById('topics-input');
              const briefInput = document.getElementById('nlmBriefText');
              if (topInput) topInput.value = payload.topic || '';
              if (briefInput) briefInput.value = payload.brief || '';
            });
          });

          artEl.querySelectorAll('[data-nm-pipe-dd]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              const aid = btn.getAttribute('data-nm-pipe-dd');
              const res = await fetch('/api/notebook-manager/artifacts/send-to-desk-dash', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: aid }),
              });
              const stBox = document.getElementById('nm-studio-task-status');
              if (res.ok && stBox) {
                const out = await res.json();
                stBox.textContent = out.message || 'Zestaw wysłany do Desk Dash!';
                stBox.classList.remove('hidden');
              }
            });
          });
      }

      if (d.mind_map) {
        renderNmMindMapTree(d.mind_map);
      }
    }

