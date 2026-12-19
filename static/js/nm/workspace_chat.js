    function renderNmChat(d) {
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
              if (sid && srcEl) {
                srcEl.querySelectorAll('[data-nm-src-chk]').forEach((chk) => {
                  const active = chk.getAttribute('data-nm-src-chk') === sid;
                  const row = chk.parentElement;
                  if (!row) return;
                  row.classList.toggle('border-cyan-400', active);
                  row.classList.toggle('bg-cyan-500/15', active);
                  row.classList.toggle('hairline', !active);
                  row.classList.toggle('bg-surface/80', !active);
                });
              }
            });
          });

          chatEl.querySelectorAll('[data-nm-pin-note]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              const idx = Number(btn.getAttribute('data-nm-pin-note'));
              const msg = msgs[idx];
              if (!msg || !nmState.notebookUrl) return;
              const status = document.getElementById('nm-chat-status');
              const previousText = btn.textContent;
              btn.disabled = true;
              btn.textContent = 'Przypinanie…';
              try {
                const res = await fetch('/api/notebook-manager/chat/pin-source', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ notebook_url: nmState.notebookUrl, reply_text: msg.text }),
                });
                if (!res.ok) throw new Error('Nie udało się przypiąć notatki.');
                nmState.data = await res.json();
                renderNmWorkspace();
                if (status) status.textContent = 'Notatka przypięta.';
              } catch {
                if (status) status.textContent = 'Nie udało się przypiąć notatki. Sprawdź połączenie i spróbuj ponownie.';
              } finally {
                btn.disabled = false;
                btn.textContent = previousText;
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

    }
