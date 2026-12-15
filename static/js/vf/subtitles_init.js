    async function loadCustomFonts() {
      try {
        const res = await fetch('/api/fonts');
        if (!res.ok) return;
        const data = await res.json();
        const custom = data.custom || [];
        const sel = document.getElementById('sub-font-family');
        if (!sel || custom.length === 0) return;

        let styleTag = document.getElementById('custom-fonts-css');
        if (!styleTag) {
          styleTag = document.createElement('style');
          styleTag.id = 'custom-fonts-css';
          document.head.appendChild(styleTag);
        }
        styleTag.textContent = custom
          .map((f) => `@font-face { font-family: '${f.family}'; src: url('${f.url}'); font-display: swap; }`)
          .join('\n');

        custom.forEach((f) => {
          if (!Array.from(sel.options).some((o) => o.value === f.family)) {
            const opt = document.createElement('option');
            opt.value = f.family;
            opt.textContent = `${f.family} (własny)`;
            sel.appendChild(opt);
          }
        });
      } catch {}
    }

    async function loadSubtitlePresets() {
      // Natychmiast pokaż wbudowane karty Aa (zanim odpowie API)
      syncSubtitleInputsFromState();
      renderSubtitlePresetsBar();
      renderSubtitleLivePreview(true);

      await loadCustomFonts();
      try {
        const res = await fetch('/api/subtitle-presets');
        if (!res.ok) return;
        const data = await res.json();
        if (Array.isArray(data?.presets) && data.presets.length > 0) {
          subtitleState.presets = data.presets;
          const matched = subtitleState.presets.find((p) => p.id === subtitleState.cfg.preset_id) || subtitleState.presets[0];
          if (matched && matched.config) {
            subtitleState.cfg = {
              clean_punctuation: false,
              dim_upcoming_words: false,
              dim_upcoming_opacity: 35,
              smart_highlight_numbers: false,
              number_highlight_color: '#38BDF8',
              number_highlight_scale: 112,
              custom_bezier: [0.25, 1.0, 0.5, 1.0],
              ...subtitleState.cfg,
              ...matched.config,
              preset_id: matched.id,
            };
            subtitleState.cfg.pos_x_pct = clampPct(subtitleState.cfg.pos_x_pct, 50);
            subtitleState.cfg.pos_y_pct = clampPct(subtitleState.cfg.pos_y_pct, 80);
          }
          syncSubtitleInputsFromState();
          renderSubtitlePresetsBar();
          renderSubtitleLivePreview(true);
        }
      } catch {}
    }

    // Zakładki Studio (1. Projekt & Źródła | 2. Lektor | 3. Napisy & Styl | 4. Przejścia | 5. Muzyka & Audio)
    document.querySelectorAll('.studio-tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.studioTab || 'project';
        document.querySelectorAll('.studio-tab-btn').forEach((b) => {
          const active = b === btn;
          b.className = active
            ? 'studio-tab-btn ui-smooth rounded-full py-1.5 px-3 text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-400/40 shadow-sm whitespace-nowrap'
            : 'studio-tab-btn ui-smooth rounded-full py-1.5 px-3 text-xs font-medium text-muted hover:text-ink border border-transparent whitespace-nowrap';
        });
        document.querySelectorAll('.studio-tab-panel').forEach((panel) => {
          panel.classList.toggle('hidden', panel.dataset.studioPanel !== target);
        });
        if (target === 'subtitles') {
          subtitleState.lastStructureKey = '';
          requestAnimationFrame(() => renderSubtitleLivePreview(true));
        } else if (target === 'transitions' && typeof renderVfTransitionsCard === 'function') {
          renderVfTransitionsCard();
        }
      });
    });

    // Zakładki Inspektora DaVinci (1..4)
    document.querySelectorAll('.sub-tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetTab = btn.dataset.inspectorTab || 'text';
        document.querySelectorAll('.sub-tab-btn').forEach((b) => {
          const active = b === btn;
          b.className = active
            ? 'sub-tab-btn ui-smooth py-2.5 font-semibold text-amber-300 border-b-2 border-amber-400 bg-control/80'
            : 'sub-tab-btn ui-smooth py-2.5 font-medium text-muted hover:text-ink';
        });
        document.querySelectorAll('.sub-tab-panel').forEach((panel) => {
          panel.classList.toggle('hidden', panel.dataset.inspectorPanel !== targetTab);
        });
      });
    });

    // Magnetyczne przeciąganie napisu X/Y po oknie podglądu (clamp 10%-90%)
    const subPreviewStage = document.getElementById('sub-preview-stage');
    const subPreviewPos = document.getElementById('sub-preview-pos');
    if (subPreviewStage && subPreviewPos) {
      subPreviewPos.addEventListener('mousedown', (ev) => {
        ev.preventDefault();
        subtitleState.dragging = true;
      });
      window.addEventListener('mousemove', (ev) => {
        if (!subtitleState.dragging) return;
        const rect = subPreviewStage.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        let px = ((ev.clientX - rect.left) / rect.width) * 100;
        let py = ((ev.clientY - rect.top) / rect.height) * 100;
        px = Math.max(10, Math.min(90, px));
        py = Math.max(10, Math.min(90, py));

        const snapX = Math.abs(px - 50) <= 3.0;
        const snapY = Math.abs(py - 50) <= 3.0;
        if (snapX) px = 50;
        if (snapY) py = 50;

        document.getElementById('sub-snap-v')?.classList.toggle('hidden', !snapX);
        document.getElementById('sub-snap-h')?.classList.toggle('hidden', !snapY);

        subtitleState.cfg.pos_x_pct = Math.round(px);
        subtitleState.cfg.pos_y_pct = Math.round(py);
        syncSubtitleInputsFromState();
        renderSubtitleLivePreview(false);
      });
      window.addEventListener('mouseup', () => {
        if (!subtitleState.dragging) return;
        subtitleState.dragging = false;
        document.getElementById('sub-snap-v')?.classList.add('hidden');
        document.getElementById('sub-snap-h')?.classList.add('hidden');
      });
    }

    document.getElementById('sub-center-xy-btn')?.addEventListener('click', () => {
      subtitleState.cfg.pos_x_pct = 50;
      subtitleState.cfg.pos_y_pct = 80;
      syncSubtitleInputsFromState();
      renderSubtitleLivePreview(false);
    });

    // Interaktywny edytor Custom Spline (P1 / P2 drag, edycja formuły, Testuj krzywą)
    (function initCustomSplineEditor() {
      const svgEl = document.getElementById('sub-spline-svg');
      const p1El = document.getElementById('sub-spline-p1');
      const p2El = document.getElementById('sub-spline-p2');
      const formulaEl = document.getElementById('sub-spline-formula');
      const copyBtn = document.getElementById('sub-spline-copy-btn');
      const testBtn = document.getElementById('sub-spline-test-btn');
      let activeSplineHandle = 0;

      const clientToSvgPoint = (clientX, clientY) => {
        if (!svgEl) return { x: 0, y: 0 };
        const ctm = svgEl.getScreenCTM?.();
        if (ctm && typeof svgEl.createSVGPoint === 'function') {
          const pt = svgEl.createSVGPoint();
          pt.x = clientX;
          pt.y = clientY;
          return pt.matrixTransform(ctm.inverse());
        }
        const rect = svgEl.getBoundingClientRect();
        return {
          x: ((clientX - rect.left) / Math.max(1, rect.width)) * 320,
          y: ((clientY - rect.top) / Math.max(1, rect.height)) * 200,
        };
      };

      const startDrag = (handleIdx) => (ev) => {
        ev.preventDefault();
        activeSplineHandle = handleIdx;
        ev.currentTarget?.setPointerCapture?.(ev.pointerId);
      };
      p1El?.addEventListener('pointerdown', startDrag(1));
      p2El?.addEventListener('pointerdown', startDrag(2));

      window.addEventListener('pointermove', (ev) => {
        if (!activeSplineHandle) return;
        const pt = clientToSvgPoint(ev.clientX, ev.clientY);
        const [bx, by] = svgToBezierCoords(pt.x, pt.y);
        const pts = normalizeCustomBezier(subtitleState.cfg.custom_bezier);
        if (activeSplineHandle === 1) {
          pts[0] = bx;
          pts[1] = by;
        } else {
          pts[2] = bx;
          pts[3] = by;
        }
        subtitleState.cfg.custom_bezier = pts;
        renderCustomSplineEditor();
      });

      const endDrag = () => {
        if (!activeSplineHandle) return;
        activeSplineHandle = 0;
        subtitleState.lastGroupKey = '';
        renderSubtitleLivePreview(true);
      };
      window.addEventListener('pointerup', endDrag);
      window.addEventListener('pointercancel', endDrag);

      const applyFormulaInput = () => {
        if (!formulaEl) return;
        const nums = String(formulaEl.value || '').match(/-?\d*\.?\d+/g);
        if (nums && nums.length >= 4) {
          subtitleState.cfg.custom_bezier = normalizeCustomBezier(nums.slice(0, 4).map(Number));
          formulaEl.blur();
          renderCustomSplineEditor();
          subtitleState.lastGroupKey = '';
          renderSubtitleLivePreview(true);
        } else {
          renderCustomSplineEditor();
        }
      };
      formulaEl?.addEventListener('change', applyFormulaInput);
      formulaEl?.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          applyFormulaInput();
        }
      });

      copyBtn?.addEventListener('click', async () => {
        if (!formulaEl) return;
        try {
          await navigator.clipboard?.writeText(formulaEl.value);
          const oldTxt = copyBtn.textContent;
          copyBtn.textContent = 'Skopiowano ✓';
          setTimeout(() => { copyBtn.textContent = oldTxt; }, 1200);
        } catch {}
      });

      testBtn?.addEventListener('click', () => {
        subtitleState.lastGroupKey = '';
        renderSubtitleLivePreview(true);
      });
    })();

