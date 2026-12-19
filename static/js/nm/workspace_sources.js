    function renderNmSources(d) {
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
              const selected = chk.checked;
              const prev = document.getElementById('nm-source-preview-box');
              chk.disabled = true;
              try {
                const res = await fetch('/api/notebook-manager/sources/toggle', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ notebook_url: nmState.notebookUrl, source_id: sid, selected }),
                });
                if (!res.ok) throw new Error('Nie udało się zmienić wyboru źródła.');
                nmState.data = await res.json();
                if (prev) prev.classList.add('hidden');
              } catch {
                chk.checked = !selected;
                if (prev) {
                  prev.textContent = 'Nie udało się zmienić wyboru źródła. Sprawdź połączenie i spróbuj ponownie.';
                  prev.classList.remove('hidden');
                }
              } finally {
                chk.disabled = false;
              }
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

    }
