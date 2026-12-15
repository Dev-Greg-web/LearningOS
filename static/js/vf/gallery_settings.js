    // Galeria wideo (#t=0.5 dla nieczarnych miniatur)
    async function loadGallery() {
      const grid = document.getElementById('gallery-grid');
      try {
        const res = await fetch('/api/videos');
        const data = await res.json();
        const videos = data.videos || [];
        if (videos.length === 0) {
          grid.innerHTML = '<p class="text-sm text-muted">Brak wyrenderowanych filmów w katalogu output/.</p>';
          return;
        }
        grid.innerHTML = '';
        videos.forEach((v) => {
          const card = document.createElement('article');
          card.className = 'rounded-xl border hairline bg-surface overflow-hidden flex flex-col';
          const posterAttr = v.thumbnail_url ? `poster="${escapeHtml(v.thumbnail_url)}"` : '';
          const canvaRowHtml = (v.thumbnail_url || v.canva_edit_url)
            ? `<div class="px-4 py-2.5 border-t hairline bg-cyan-500/5 flex items-center justify-between gap-2">
                 <div class="flex items-center gap-2 min-w-0">
                   ${v.thumbnail_url ? `<img src="${escapeHtml(v.thumbnail_url)}" alt="Miniatura Canva" class="h-8 w-14 rounded border hairline object-cover shrink-0" />` : ''}
                   <span class="text-[11px] font-medium text-cyan-300 truncate">Miniatura Canva PNG</span>
                 </div>
                 ${v.canva_edit_url ? `<a href="${escapeHtml(v.canva_edit_url)}" target="_blank" rel="noopener noreferrer" class="shrink-0 rounded-md border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/25">Edytuj warstwy w Canvie</a>` : ''}
               </div>`
            : '';
          card.innerHTML = `
            <div class="bg-black aspect-video w-full">
              <video controls playsinline preload="metadata" ${posterAttr} class="h-full w-full object-contain">
                <source src="${escapeHtml(v.url)}#t=0.5" type="video/mp4" />
              </video>
            </div>
            ${canvaRowHtml}
            <div class="p-4 flex items-center justify-between gap-3 border-t hairline">
              <div class="min-w-0">
                <div class="text-sm font-medium text-ink truncate">${escapeHtml(v.filename)}</div>
                <div class="text-xs text-muted tabular mt-0.5">${escapeHtml(v.size_mb)} MB | ${escapeHtml(v.created_at)}</div>
              </div>
              <div class="flex items-center gap-3 shrink-0">
                <a href="${escapeHtml(v.url)}" download="${escapeHtml(v.filename)}"
                   class="text-xs font-semibold text-accent hover:text-accentHover">Pobierz</a>
                <button type="button" data-delete="${escapeHtml(v.filename)}"
                        class="text-xs font-medium text-muted hover:text-red-400">Usuń</button>
              </div>
            </div>
          `;
          grid.appendChild(card);
        });

        grid.querySelectorAll('button[data-delete]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const fname = btn.getAttribute('data-delete');
            if (!fname) return;
            await fetch(`/api/videos/${encodeURIComponent(fname)}`, { method: 'DELETE' });
            loadGallery();
          });
        });
      } catch {
        grid.innerHTML = '<p class="text-sm text-red-400">Błąd pobierania galerii.</p>';
      }
    }

    document.getElementById('refresh-gallery-btn').addEventListener('click', loadGallery);

    // Ustawienia i zapis klucza Gemini API
    async function loadSettingsView() {
      const list = document.getElementById('settings-engines-list');
      list.innerHTML = '';
      state.engines.forEach((eng) => {
        const meta = ENGINE_META[eng.engine_id] || { short: eng.display_name };
        const card = document.createElement('div');
        card.className = 'rounded-xl border hairline bg-surface p-4 space-y-1.5';
        const ok = eng.status?.online !== false;
        card.innerHTML = `
          <div class="flex items-center justify-between gap-2">
            <span class="font-display text-sm font-semibold text-ink">${escapeHtml(meta.short)}</span>
            <span class="text-xs font-medium ${ok ? 'text-emerald-400' : 'text-muted'}">${escapeHtml(eng.status?.label || '')}</span>
          </div>
          <p class="text-xs text-muted leading-relaxed">${escapeHtml(eng.description || '')}</p>
        `;
        list.appendChild(card);
      });

      const [cfgRes, healthRes] = await Promise.all([fetch('/api/config'), fetch('/api/health')]);
      const cfg = await cfgRes.json();
      const health = await healthRes.json();
      state.config = cfg;

      const profEl = document.getElementById('chrome-profile-status');
      profEl.className = 'text-xs text-emerald-400';
      profEl.textContent = health.google_session?.label || 'Gotowy (Auto-sesja)';

      document.getElementById('cfg-nlm-limit').value = cfg.visual?.notebooklm?.daily_limit ?? 20;
      document.getElementById('cfg-chunk-size').value = cfg.gemini_web?.chunk_size ?? 15;
      document.getElementById('cfg-comfy-url').value = cfg.visual?.comfyui?.api_url ?? 'http://127.0.0.1:8188';
      document.getElementById('cfg-music-vol').value = cfg.composer?.music_volume ?? 0.15;
      document.getElementById('cfg-ken-burns').value = String(cfg.composer?.ken_burns_enabled ?? true);
      document.getElementById('cfg-prefer-nvenc').value = String(cfg.composer?.prefer_nvenc ?? true);
      window.loadElevenLabsSettings?.(cfg);
      await loadCanvaStatus();
    }

    async function loadCanvaStatus() {
      try {
        const res = await fetch('/api/canva/status');
        if (!res.ok) return;
        const data = await res.json();
        const creds = data.credentials || {};
        const tpls = data.templates || {};

        const idInput = document.getElementById('canva-client-id');
        const secretInput = document.getElementById('canva-client-secret');
        const redirInput = document.getElementById('canva-redirect-uri');
        if (idInput && creds.client_id) idInput.value = creds.client_id;
        if (secretInput) {
          secretInput.placeholder = creds.has_client_secret ? '•••••••• (zapisany w .env)' : 'Wklej CANVA_CLIENT_SECRET';
        }
        if (redirInput && creds.redirect_uri) redirInput.value = creds.redirect_uri;

        const chartEl = document.getElementById('canva-chart-template');
        const tableEl = document.getElementById('canva-table-template');
        const thumbEl = document.getElementById('canva-thumb-template');
        const brandEl = document.getElementById('canva-is-brand-template');
        if (chartEl) chartEl.value = tpls.chart_template_id || '';
        if (tableEl) tableEl.value = tpls.table_template_id || '';
        if (thumbEl) thumbEl.value = tpls.thumbnail_template_id || '';
        if (brandEl) brandEl.checked = Boolean(tpls.is_brand_template);

        const badge = document.getElementById('canva-settings-status');
        const accLabel = document.getElementById('canva-account-label');
        const discBtn = document.getElementById('canva-disconnect-btn');
        const alertEl = document.getElementById('canva-oauth-alert');

        if (data.connected) {
          if (badge) {
            badge.className = 'rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300';
            badge.textContent = 'Połączono';
          }
          if (accLabel) accLabel.textContent = data.display_name ? `Konto: ${data.display_name}` : '';
          discBtn?.classList.remove('hidden');
        } else {
          if (badge) {
            badge.className = 'rounded-full border hairline bg-control px-2.5 py-0.5 text-xs font-medium text-muted';
            badge.textContent = 'Niepołączono';
          }
          if (accLabel) accLabel.textContent = '';
          discBtn?.classList.add('hidden');
        }
        if (data.error && alertEl) {
          alertEl.textContent = data.error;
          alertEl.className = 'rounded-lg border border-amber-400/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200';
          alertEl.classList.remove('hidden');
        }
        renderBadge('status-canva', Boolean(data.connected), 'Połączono', 'Niepołączono');
      } catch {}
    }

    async function saveCanvaConfig() {
      const alertEl = document.getElementById('canva-oauth-alert');
      const payload = {
        client_id: document.getElementById('canva-client-id')?.value || '',
        client_secret: document.getElementById('canva-client-secret')?.value || '',
        redirect_uri: document.getElementById('canva-redirect-uri')?.value || 'http://127.0.0.1:8000/api/canva/callback',
        chart_template_id: document.getElementById('canva-chart-template')?.value || '',
        table_template_id: document.getElementById('canva-table-template')?.value || '',
        thumbnail_template_id: document.getElementById('canva-thumb-template')?.value || '',
        is_brand_template: Boolean(document.getElementById('canva-is-brand-template')?.checked),
      };
      const res = await fetch('/api/canva/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Nie udało się zapisać ustawień Canvy.');
      if (document.getElementById('canva-client-secret')) {
        document.getElementById('canva-client-secret').value = '';
      }
      if (alertEl) {
        alertEl.textContent = 'Zapisano poświadczenia Canva (.env) i szablony (config.json).';
        alertEl.className = 'rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-300';
        alertEl.classList.remove('hidden');
      }
      await loadCanvaStatus();
    }

    document.getElementById('canva-save-config-btn')?.addEventListener('click', async () => {
      try {
        await saveCanvaConfig();
      } catch (err) {
        const alertEl = document.getElementById('canva-oauth-alert');
        if (alertEl) {
          alertEl.textContent = err.message;
          alertEl.className = 'rounded-lg border border-red-400/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300';
          alertEl.classList.remove('hidden');
        }
      }
    });

    document.getElementById('canva-connect-btn')?.addEventListener('click', async () => {
      const alertEl = document.getElementById('canva-oauth-alert');
      try {
        await saveCanvaConfig();
        window.location.href = '/api/canva/auth';
      } catch (err) {
        if (alertEl) {
          alertEl.textContent = err.message;
          alertEl.className = 'rounded-lg border border-red-400/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300';
          alertEl.classList.remove('hidden');
        }
      }
    });

    document.getElementById('canva-disconnect-btn')?.addEventListener('click', async () => {
      await fetch('/api/canva/disconnect', { method: 'POST' });
      const alertEl = document.getElementById('canva-oauth-alert');
      if (alertEl) {
        alertEl.textContent = 'Odłączono konto Canva.';
        alertEl.className = 'rounded-lg border hairline bg-control px-3.5 py-2.5 text-xs text-muted';
        alertEl.classList.remove('hidden');
      }
      await loadCanvaStatus();
      await loadHealth();
    });

    document.getElementById('canva-fetch-templates-btn')?.addEventListener('click', async () => {
      const listEl = document.getElementById('canva-templates-list');
      const alertEl = document.getElementById('canva-oauth-alert');
      if (!listEl) return;
      listEl.classList.remove('hidden');
      listEl.innerHTML = '<span class="text-muted">Pobieranie projektów i szablonów z konta Canva...</span>';
      try {
        const res = await fetch('/api/canva/templates');
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd pobierania szablonów Canvy.');
        const designs = data.designs || [];
        const bts = data.brand_templates || [];
        const warnings = data.warnings || [];
        if (warnings.length > 0 && alertEl) {
          alertEl.textContent = warnings.join(' | ');
          alertEl.className = 'rounded-lg border border-amber-400/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200';
          alertEl.classList.remove('hidden');
        }
        const items = [
          ...bts.map((t) => ({ id: t.id, title: t.title || t.id, kind: 'Brand Template' })),
          ...designs.map((d) => ({ id: d.id, title: d.title || d.id, kind: 'Design' })),
        ];
        if (items.length === 0) {
          listEl.innerHTML = '<span class="text-muted">Nie znaleziono projektów ani szablonów na koncie Canva.</span>';
          return;
        }
        listEl.innerHTML = items.slice(0, 16).map((it) => `
          <div class="flex flex-wrap items-center justify-between gap-2 border-b hairline last:border-b-0 py-1.5">
            <div class="min-w-0">
              <span class="font-medium text-ink">${escapeHtml(it.title)}</span>
              <span class="ml-1.5 rounded bg-control px-1.5 py-0.5 text-[10px] text-cyan-300 font-mono">${escapeHtml(it.id)}</span>
              <span class="ml-1 text-[10px] text-muted">(${escapeHtml(it.kind)})</span>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <button type="button" data-canva-assign="chart:${escapeHtml(it.id)}" class="rounded border hairline bg-surface px-2 py-0.5 text-[10px] text-muted hover:text-ink">Jako Wykres</button>
              <button type="button" data-canva-assign="table:${escapeHtml(it.id)}" class="rounded border hairline bg-surface px-2 py-0.5 text-[10px] text-muted hover:text-ink">Jako Tabela</button>
              <button type="button" data-canva-assign="thumb:${escapeHtml(it.id)}" class="rounded border hairline bg-surface px-2 py-0.5 text-[10px] text-muted hover:text-ink">Jako Miniatura</button>
            </div>
          </div>
        `).join('');
        listEl.querySelectorAll('[data-canva-assign]').forEach((btn) => {
          btn.addEventListener('click', () => {
            const [slot, id] = String(btn.getAttribute('data-canva-assign') || '').split(':');
            if (slot === 'chart') document.getElementById('canva-chart-template').value = id;
            if (slot === 'table') document.getElementById('canva-table-template').value = id;
            if (slot === 'thumb') document.getElementById('canva-thumb-template').value = id;
          });
        });
      } catch (err) {
        listEl.innerHTML = `<span class="text-red-400">${escapeHtml(err.message)}</span>`;
      }
    });

    document.getElementById('open-chrome-profile-btn').addEventListener('click', async () => {
      const profEl = document.getElementById('chrome-profile-status');
      profEl.className = 'text-xs text-muted';
      profEl.textContent = 'Uruchamianie okna logowania...';
      try {
        const res = await fetch('/api/open-google-login', { method: 'POST' });
        const data = await res.json();
        profEl.className = 'text-xs text-emerald-400';
        profEl.textContent = data.message;
      } catch {
        profEl.className = 'text-xs text-red-400';
        profEl.textContent = 'Nie udało się otworzyć okna przeglądarki.';
      }
    });

    document.getElementById('config-form').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const updated = {
        gemini_web: { chunk_size: parseInt(document.getElementById('cfg-chunk-size').value || '15', 10) },
        visual: {
          notebooklm: { daily_limit: parseInt(document.getElementById('cfg-nlm-limit').value || '20', 10) },
          comfyui: { api_url: document.getElementById('cfg-comfy-url').value.trim() },
        },
        composer: {
          music_volume: parseFloat(document.getElementById('cfg-music-vol').value || '0.15'),
          ken_burns_enabled: document.getElementById('cfg-ken-burns').value === 'true',
          prefer_nvenc: document.getElementById('cfg-prefer-nvenc').value === 'true',
        },
      };
      await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updated),
      });
      const msg = document.getElementById('config-save-msg');
      msg.classList.remove('hidden');
      setTimeout(() => msg.classList.add('hidden'), 2000);
      loadHealth();
      loadEngines();
    });

