window.NM_VIEWERS = window.NM_VIEWERS || {};
window.NM_VIEWERS.infographic = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const stats = Array.isArray(p.stats) ? p.stats : [];
        const takes = Array.isArray(p.takeaways) ? p.takeaways : [];
        let magicState = p.magic_layers ? JSON.parse(JSON.stringify(p.magic_layers)) : {
          background_url: art.media_url || '',
          width: 960,
          height: 600,
          layers: [
            { id: 'l_head', type: 'text', x: 48, y: 40, w: 860, h: 48, text: p.headline || art.title || 'Infografika', font_size: 28, color: '#fbbf24', visible: true },
            ...stats.map((st, idx) => ({ id: `l_st_${idx}`, type: 'card', x: 48 + (idx % 2) * 440, y: 112 + Math.floor(idx / 2) * 104, w: 410, h: 86, text: `${st.value || ''} — ${st.label || ''}`, font_size: 20, color: '#38bdf8', visible: true })),
            ...takes.slice(0, 5).map((tk, idx) => ({ id: `l_tk_${idx}`, type: 'text', x: 48, y: 240 + idx * 58, w: 860, h: 44, text: `• ${tk}`, font_size: 16, color: '#e2e8f0', visible: true })),
          ],
        };
        let activeStyle = 'original';
        let walkthroughOn = false;
        let stepIdx = 0;
        let selLayerIdx = 0;
        let bgImageObj = null;

        bodyEl.innerHTML = `
          <div class="saas-card p-5 space-y-4 text-xs">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <button type="button" id="nm-info-magic-layers-btn" class="rounded-lg bg-amber-500 px-3 py-1.5 font-bold text-[#0B0E14] hover:bg-amber-400">
                  Magic Layers (Rozbij na warstwy)
                </button>
                <button type="button" id="nm-info-walkthrough-btn" class="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 font-semibold text-cyan-200">
                  Krok po kroku
                </button>
                <button type="button" id="nm-info-step-prev" class="hidden rounded border hairline bg-surface px-2 py-1 text-ink">← Poprzedni krok</button>
                <button type="button" id="nm-info-step-next" class="hidden rounded border hairline bg-surface px-2 py-1 text-ink">Następny krok →</button>
              </div>
              <div class="flex flex-wrap items-center gap-1.5">
                <button type="button" id="nm-info-export-png-btn" class="rounded-lg border border-emerald-400/40 bg-emerald-500/15 px-3 py-1.5 font-semibold text-emerald-200">Eksportuj PNG</button>
                <button type="button" id="nm-info-export-pdf-btn" class="rounded-lg border border-violet-400/40 bg-violet-500/15 px-3 py-1.5 font-semibold text-violet-200">Eksportuj PDF</button>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-muted mr-1">Smart Style:</span>
              <button type="button" data-nm-info-style="original" class="nm-info-style-btn rounded-full border border-amber-400 bg-amber-500/20 px-2.5 py-0.5 font-semibold text-amber-200">Oryginał</button>
              <button type="button" data-nm-info-style="dark" class="nm-info-style-btn rounded-full border hairline bg-surface px-2.5 py-0.5 text-muted">Dark Mode</button>
              <button type="button" data-nm-info-style="contrast" class="nm-info-style-btn rounded-full border hairline bg-surface px-2.5 py-0.5 text-muted">Wysoki kontrast</button>
              <button type="button" data-nm-info-style="print" class="nm-info-style-btn rounded-full border hairline bg-surface px-2.5 py-0.5 text-muted">Minimalistyczny do druku (A4)</button>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-[1fr_280px] gap-4 items-start">
              <div class="overflow-auto rounded-xl border hairline bg-[#07090E] p-2">
                <canvas id="nm-info-canvas" width="${magicState.width || 960}" height="${magicState.height || 600}" class="w-full h-auto rounded-lg cursor-move"></canvas>
              </div>
              <div class="rounded-xl border hairline bg-surface/80 p-3 space-y-3">
                <div class="flex items-center justify-between">
                  <span class="font-bold text-ink">Warstwy (${magicState.layers.length})</span>
                  <div class="flex gap-1">
                    <button type="button" id="nm-info-add-text-btn" class="rounded border hairline bg-canvas px-2 py-0.5 text-[10px] text-cyan-200">+ Tekst</button>
                    <button type="button" id="nm-info-add-shape-btn" class="rounded border hairline bg-canvas px-2 py-0.5 text-[10px] text-amber-200">+ Kształt</button>
                  </div>
                </div>
                <div id="nm-info-layers-panel" class="max-h-44 overflow-y-auto space-y-1.5"></div>
                <div id="nm-info-layer-edit" class="space-y-2 pt-2 border-t hairline">
                  <input id="nm-info-lyr-text" type="text" placeholder="Treść warstwy..." class="w-full rounded border hairline bg-canvas px-2 py-1 text-ink" />
                  <div class="grid grid-cols-2 gap-2">
                    <input id="nm-info-lyr-size" type="number" min="10" max="72" value="18" class="rounded border hairline bg-canvas px-2 py-1 text-ink" />
                    <input id="nm-info-lyr-color" type="color" value="#e2e8f0" class="w-full h-7 rounded border hairline bg-canvas" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        `;

        const canvas = document.getElementById('nm-info-canvas');
        const ctx = canvas?.getContext('2d');

        function drawInfographicCanvas() {
          if (!ctx || !canvas) return;
          const W = canvas.width;
          const H = canvas.height;
          ctx.clearRect(0, 0, W, H);
          const themeMap = {
            original: { bg: '#0B0E14', filter: 'none', textOverride: null },
            dark: { bg: '#05070B', filter: 'contrast(1.08) brightness(0.95)', textOverride: '#f8fafc' },
            contrast: { bg: '#000000', filter: 'contrast(1.35)', textOverride: '#ffff00' },
            print: { bg: '#ffffff', filter: 'grayscale(0.2) contrast(1.1)', textOverride: '#0f172a' },
          };
          const th = themeMap[activeStyle] || themeMap.original;
          ctx.fillStyle = th.bg;
          ctx.fillRect(0, 0, W, H);
          if (bgImageObj && activeStyle !== 'print') {
            ctx.save();
            ctx.filter = th.filter;
            ctx.drawImage(bgImageObj, 0, 0, W, H);
            ctx.restore();
          }
          magicState.layers.forEach((lyr, idx) => {
            if (lyr.visible === false) return;
            const dimmed = walkthroughOn && idx !== stepIdx;
            ctx.save();
            ctx.globalAlpha = dimmed ? 0.16 : 1.0;
            if (lyr.type === 'shape' || lyr.type === 'card') {
              ctx.strokeStyle = th.textOverride || lyr.color || '#38bdf8';
              ctx.lineWidth = idx === selLayerIdx ? 3 : 1.5;
              ctx.strokeRect(lyr.x, lyr.y, lyr.w, lyr.h);
            }
            if (lyr.text) {
              ctx.fillStyle = th.textOverride || lyr.color || '#e2e8f0';
              ctx.font = `600 ${lyr.font_size || 18}px sans-serif`;
              ctx.fillText(lyr.text, lyr.x + 8, lyr.y + (lyr.font_size || 18) + 8, Math.max(80, lyr.w - 16));
            }
            if (walkthroughOn && idx === stepIdx) {
              ctx.strokeStyle = '#fbbf24';
              ctx.lineWidth = 3;
              ctx.strokeRect(lyr.x - 4, lyr.y - 4, lyr.w + 8, lyr.h + 8);
            }
            ctx.restore();
          });
        }

        function renderLayersPanel() {
          const panel = document.getElementById('nm-info-layers-panel');
          if (!panel) return;
          panel.innerHTML = magicState.layers.map((l, idx) => `
            <div class="flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] ${idx === selLayerIdx ? 'border-amber-400 bg-amber-500/15' : 'hairline bg-canvas'}">
              <input type="checkbox" data-nm-lyr-vis="${idx}" ${l.visible !== false ? 'checked' : ''} class="accent-amber-500" />
              <button type="button" data-nm-lyr-sel="${idx}" class="flex-1 text-left truncate text-ink">${escapeHtml(l.text || l.type || `Warstwa ${idx + 1}`)}</button>
            </div>
          `).join('');
          panel.querySelectorAll('[data-nm-lyr-vis]').forEach((chk) => {
            chk.addEventListener('change', () => {
              magicState.layers[Number(chk.getAttribute('data-nm-lyr-vis'))].visible = chk.checked;
              drawInfographicCanvas();
            });
          });
          panel.querySelectorAll('[data-nm-lyr-sel]').forEach((b) => {
            b.addEventListener('click', () => {
              selLayerIdx = Number(b.getAttribute('data-nm-lyr-sel'));
              const cur = magicState.layers[selLayerIdx];
              if (cur) {
                document.getElementById('nm-info-lyr-text').value = cur.text || '';
                document.getElementById('nm-info-lyr-size').value = cur.font_size || 18;
                document.getElementById('nm-info-lyr-color').value = cur.color || '#e2e8f0';
              }
              renderLayersPanel();
              drawInfographicCanvas();
            });
          });
        }

        if (magicState.background_url) {
          const img = new Image();
          img.crossOrigin = 'anonymous';
          img.onload = () => { bgImageObj = img; drawInfographicCanvas(); };
          img.src = magicState.background_url;
        }
        renderLayersPanel();
        drawInfographicCanvas();

        document.getElementById('nm-info-lyr-text')?.addEventListener('input', (e) => {
          if (magicState.layers[selLayerIdx]) { magicState.layers[selLayerIdx].text = e.target.value; renderLayersPanel(); drawInfographicCanvas(); }
        });
        document.getElementById('nm-info-lyr-size')?.addEventListener('input', (e) => {
          if (magicState.layers[selLayerIdx]) { magicState.layers[selLayerIdx].font_size = Number(e.target.value) || 18; drawInfographicCanvas(); }
        });
        document.getElementById('nm-info-lyr-color')?.addEventListener('input', (e) => {
          if (magicState.layers[selLayerIdx]) { magicState.layers[selLayerIdx].color = e.target.value; drawInfographicCanvas(); }
        });
        document.getElementById('nm-info-add-text-btn')?.addEventListener('click', () => {
          magicState.layers.push({ id: `l_txt_${Date.now()}`, type: 'text', x: 80, y: 120, w: 360, h: 42, text: 'Nowy podpis', font_size: 20, color: '#fbbf24', visible: true });
          selLayerIdx = magicState.layers.length - 1;
          renderLayersPanel();
          drawInfographicCanvas();
        });
        document.getElementById('nm-info-add-shape-btn')?.addEventListener('click', () => {
          magicState.layers.push({ id: `l_shp_${Date.now()}`, type: 'shape', x: 100, y: 160, w: 220, h: 90, text: '', font_size: 16, color: '#38bdf8', visible: true });
          selLayerIdx = magicState.layers.length - 1;
          renderLayersPanel();
          drawInfographicCanvas();
        });

        let dragIdx = -1;
        let dragOffX = 0;
        let dragOffY = 0;
        canvas?.addEventListener('mousedown', (ev) => {
          const r = canvas.getBoundingClientRect();
          const cx = ((ev.clientX - r.left) / r.width) * canvas.width;
          const cy = ((ev.clientY - r.top) / r.height) * canvas.height;
          for (let i = magicState.layers.length - 1; i >= 0; i--) {
            const l = magicState.layers[i];
            if (l.visible !== false && cx >= l.x && cx <= l.x + l.w && cy >= l.y && cy <= l.y + l.h) {
              dragIdx = i;
              selLayerIdx = i;
              dragOffX = cx - l.x;
              dragOffY = cy - l.y;
              renderLayersPanel();
              break;
            }
          }
        });
        window.addEventListener('mousemove', (ev) => {
          if (dragIdx < 0 || !canvas) return;
          const r = canvas.getBoundingClientRect();
          const cx = ((ev.clientX - r.left) / r.width) * canvas.width;
          const cy = ((ev.clientY - r.top) / r.height) * canvas.height;
          magicState.layers[dragIdx].x = Math.round(cx - dragOffX);
          magicState.layers[dragIdx].y = Math.round(cy - dragOffY);
          drawInfographicCanvas();
        });
        window.addEventListener('mouseup', () => { dragIdx = -1; });

        document.getElementById('nm-info-magic-layers-btn')?.addEventListener('click', async () => {
          if (!nmState.notebookUrl) return;
          const res = await fetch('/api/notebook-manager/infographic/magic-layers', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_id: art.id }),
          });
          if (res.ok) {
            magicState = await res.json();
            canvas.width = magicState.width || 960;
            canvas.height = magicState.height || 600;
            if (magicState.background_url) {
              const img = new Image();
              img.crossOrigin = 'anonymous';
              img.onload = () => { bgImageObj = img; drawInfographicCanvas(); };
              img.src = magicState.background_url;
            }
            renderLayersPanel();
            drawInfographicCanvas();
          }
        });

        document.getElementById('nm-info-walkthrough-btn')?.addEventListener('click', () => {
          walkthroughOn = !walkthroughOn;
          stepIdx = 0;
          document.getElementById('nm-info-step-prev')?.classList.toggle('hidden', !walkthroughOn);
          document.getElementById('nm-info-step-next')?.classList.toggle('hidden', !walkthroughOn);
          drawInfographicCanvas();
        });
        document.getElementById('nm-info-step-prev')?.addEventListener('click', () => {
          stepIdx = (stepIdx - 1 + Math.max(magicState.layers.length, 1)) % Math.max(magicState.layers.length, 1);
          drawInfographicCanvas();
        });
        document.getElementById('nm-info-step-next')?.addEventListener('click', () => {
          stepIdx = (stepIdx + 1) % Math.max(magicState.layers.length, 1);
          drawInfographicCanvas();
        });
        bodyEl.querySelectorAll('.nm-info-style-btn').forEach((sb) => {
          sb.addEventListener('click', () => {
            activeStyle = sb.getAttribute('data-nm-info-style') || 'original';
            bodyEl.querySelectorAll('.nm-info-style-btn').forEach((x) => {
              const on = x.getAttribute('data-nm-info-style') === activeStyle;
              x.className = on
                ? 'nm-info-style-btn rounded-full border border-amber-400 bg-amber-500/20 px-2.5 py-0.5 font-semibold text-amber-200'
                : 'nm-info-style-btn rounded-full border hairline bg-surface px-2.5 py-0.5 text-muted';
            });
            drawInfographicCanvas();
          });
        });

        document.getElementById('nm-info-export-png-btn')?.addEventListener('click', () => {
          if (!canvas) return;
          const a = document.createElement('a');
          a.href = canvas.toDataURL('image/png');
          a.download = `${(art.id || 'infographic').replace(/[^a-zA-Z0-9_-]/g, '_')}.png`;
          a.click();
        });
        document.getElementById('nm-info-export-pdf-btn')?.addEventListener('click', async () => {
          if (!canvas) return;
          const res = await fetch('/api/notebook-manager/infographic/export-pdf', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ png_data_url: canvas.toDataURL('image/png'), title: art.title || 'Infographic' }),
          });
          if (!res.ok) return;
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = `${(art.id || 'infographic').replace(/[^a-zA-Z0-9_-]/g, '_')}.pdf`;
          a.click();
          URL.revokeObjectURL(url);
        });
};
window.NM_VIEWERS.report = function(viewerCtx) {
  const { art, modal, bodyEl, p } = viewerCtx;
        const secs = Array.isArray(p.sections) ? p.sections : [];
        const reportHtml = secs.length
          ? secs.map((sec) => `
              <section class="space-y-2">
                <h3 class="font-display text-lg font-bold text-amber-300">${escapeHtml(sec.heading || art.title)}</h3>
                <ul class="space-y-1.5 text-sm text-ink list-disc pl-5 leading-relaxed">
                  ${(sec.bullets || []).map((b) => `<li>${escapeHtml(b)}</li>`).join('')}
                </ul>
              </section>
            `).join('')
          : `<div class="text-sm text-ink whitespace-pre-wrap leading-relaxed">${escapeHtml(p.markdown || 'Artefakt dostępny bezpośrednio w NotebookLM.')}</div>`;

        bodyEl.innerHTML = `
          <div class="relative space-y-3">
            <div class="text-[11px] text-cyan-300">Zaznacz dowolny fragment tekstu poniżej, aby otworzyć menu szybkich akcji (Czat, Fiszka, Mapa Myśli v2).</div>
            <div id="nm-report-highlight-menu" class="hidden fixed z-50 rounded-xl border border-amber-400/50 bg-[#111520] shadow-2xl p-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
              <button type="button" id="nm-hl-explain-btn" class="rounded-lg bg-cyan-500/20 px-2.5 py-1 font-semibold text-cyan-200 hover:bg-cyan-500/30">Wytłumacz prościej (Czat)</button>
              <button type="button" id="nm-hl-flashcard-btn" class="rounded-lg bg-emerald-500/20 px-2.5 py-1 font-semibold text-emerald-200 hover:bg-emerald-500/30">Zrób z tego fiszkę</button>
              <button type="button" id="nm-hl-mindmap-btn" class="rounded-lg bg-amber-500/20 px-2.5 py-1 font-semibold text-amber-200 hover:bg-amber-500/30">Dodaj jako kafelek do Mapy Myśli v2</button>
            </div>
            <div id="nm-report-hl-reply" class="hidden rounded-xl border border-cyan-400/35 bg-cyan-500/10 p-3.5 text-xs text-ink whitespace-pre-wrap"></div>
            <div id="nm-report-reader" class="saas-card p-6 space-y-5 select-text">${reportHtml}</div>
          </div>
        `;
        let selectedReportText = '';
        const readerEl = document.getElementById('nm-report-reader');
        const hlMenu = document.getElementById('nm-report-highlight-menu');
        readerEl?.addEventListener('mouseup', () => {
          const sel = window.getSelection();
          const txt = (sel?.toString() || '').trim();
          if (txt.length >= 3 && hlMenu && sel?.rangeCount) {
            selectedReportText = txt;
            const rect = sel.getRangeAt(0).getBoundingClientRect();
            hlMenu.style.left = `${Math.max(16, Math.min(window.innerWidth - 420, rect.left))}px`;
            hlMenu.style.top = `${Math.max(16, rect.top - 48)}px`;
            hlMenu.classList.remove('hidden');
          } else {
            hlMenu?.classList.add('hidden');
          }
        });

        async function runHighlightAction(kindAct) {
          const rep = document.getElementById('nm-report-hl-reply');
          hlMenu?.classList.add('hidden');
          if (!selectedReportText || !nmState.notebookUrl || !rep) return;
          rep.classList.remove('hidden');
          if (kindAct === 'explain') {
            rep.textContent = 'Wysyłanie zaznaczonego fragmentu do czatu NLM...';
            const r = await fetch('/api/notebook-manager/chat', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, prompt: selectedReportText, mode_chip: 'eli14' }),
            });
            const d = await r.json();
            if (r.ok) {
              nmState.data = d;
              const lastMsg = (d.chat_history || []).filter((m) => m.role === 'assistant').pop();
              rep.textContent = lastMsg?.text || 'Wyjaśniono na czacie.';
              renderNmWorkspace();
            } else rep.textContent = `Błąd: ${formatApiError(d)}`;
          } else if (kindAct === 'flashcard') {
            const r = await fetch('/api/notebook-manager/flashcards/from-selection', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, selection_text: selectedReportText }),
            });
            const d = await r.json();
            if (r.ok) {
              nmState.data = d.state || nmState.data;
              rep.textContent = `Dodano nową fiszkę: "${d.card?.front || ''}"`;
              renderNmWorkspace();
            }
          } else {
            const r = await fetch('/api/notebook-manager/chat/to-mindmap', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ notebook_url: nmState.notebookUrl, reply_text: selectedReportText }),
            });
            if (r.ok) {
              nmState.data = await r.json();
              rep.textContent = 'Dodano zaznaczony fragment jako nowy kafelek na Mapie Myśli v2!';
              renderNmWorkspace();
            }
          }
        }
        document.getElementById('nm-hl-explain-btn')?.addEventListener('click', () => runHighlightAction('explain'));
        document.getElementById('nm-hl-flashcard-btn')?.addEventListener('click', () => runHighlightAction('flashcard'));
        document.getElementById('nm-hl-mindmap-btn')?.addEventListener('click', () => runHighlightAction('mindmap'));
};
