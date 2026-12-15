    function syncSubtitleInputsFromState() {
      const c = subtitleState.cfg;
      const setVal = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = String(v); };
      const setChk = (id, v) => { const el = document.getElementById(id); if (el) el.checked = Boolean(v); };
      const setText = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v); };

      c.pos_x_pct = clampPct(c.pos_x_pct, 50);
      c.pos_y_pct = clampPct(c.pos_y_pct, 80);

      setVal('sub-render-engine', c.render_engine || 'pro_html');
      setVal('sub-layout-mode', c.subtitle_layout || 'below_slide');
      setChk('burn-subtitles', c.enabled);
      setVal('sub-font-family', c.font_family);
      setChk('sub-all-caps', c.all_caps);
      setChk('sub-bold', c.bold);
      setChk('sub-clean-punctuation', Boolean(c.clean_punctuation));
      setVal('sub-font-size', c.font_size);
      setVal('sub-tracking', c.tracking ?? 0);
      setVal('sub-line-height', c.line_height ?? 1.15);
      setVal('sub-max-words', c.max_words_per_caption);
      setVal('sub-color-mode', c.color_mode || 'solid');
      setVal('sub-text-color', c.text_color);
      setVal('sub-grad-1', c.gradient_color_1 || '#FFFFFF');
      setVal('sub-grad-2', c.gradient_color_2 || '#D1D5DB');
      setVal('sub-grad-angle', c.gradient_angle ?? 180);

      setVal('sub-outline-color', c.outline_color);
      setVal('sub-outline-width', c.outline_width);
      setChk('sub-glow-enabled', c.glow_enabled);
      setVal('sub-glow-color', c.glow_color || '#22D3EE');
      setVal('sub-glow-radius', c.glow_radius ?? 16);
      setVal('sub-glow-intensity', c.glow_intensity ?? 1.0);
      setChk('sub-ambient-shadow', c.ambient_shadow !== false);
      setVal('sub-shadow-color', c.shadow_color);
      setVal('sub-shadow-blur', c.shadow_blur ?? 6);
      setVal('sub-shadow-angle', c.shadow_angle ?? 90);
      setVal('sub-shadow-distance', c.shadow_distance ?? 4);
      setChk('sub-box-enabled', c.box_enabled);
      setChk('sub-box-glass', c.box_glass);
      setVal('sub-box-color', c.box_color);
      setVal('sub-box-opacity', c.box_opacity);
      setVal('sub-box-radius', c.box_border_radius ?? 12);
      setVal('sub-box-padding', c.box_padding ?? 12);

      setVal('sub-pos-x', Math.round(c.pos_x_pct));
      setVal('sub-pos-y', Math.round(c.pos_y_pct));
      setText('sub-pos-x-val', `${Math.round(c.pos_x_pct)}%`);
      setText('sub-pos-y-val', `${Math.round(c.pos_y_pct)}%`);
      setVal('sub-horizontal-align', c.horizontal_align || 'center');

      setVal('sub-animation', c.animation || 'pop_bounce');
      setVal('sub-exit-animation', c.exit_animation || 'fade');
      setVal('sub-easing', c.easing || 'spring_overshoot');
      c.custom_bezier = normalizeCustomBezier(c.custom_bezier);
      document.getElementById('sub-spline-editor-panel')?.classList.toggle('hidden', c.easing !== 'custom_spline');
      renderCustomSplineEditor();
      setChk('sub-word-stagger', c.word_stagger);
      setChk('sub-active-tilt', c.active_word_tilt);
      setChk('sub-karaoke', c.karaoke_enabled);
      setVal('sub-active-color', c.active_word_color);
      setVal('sub-active-scale', c.active_word_scale);
      setChk('sub-active-pill', c.active_word_pill);
      setVal('sub-pill-color', c.active_word_pill_color || '#7C3AED');
      setVal('sub-pill-radius', c.active_word_pill_radius ?? 10);
      setChk('sub-dim-upcoming', Boolean(c.dim_upcoming_words));
      setVal('sub-dim-opacity', c.dim_upcoming_opacity ?? 35);
      setChk('sub-smart-numbers', Boolean(c.smart_highlight_numbers));
      setVal('sub-number-color', c.number_highlight_color || '#38BDF8');
      setVal('sub-number-scale', c.number_highlight_scale ?? 112);

      document.getElementById('sub-solid-color-row')?.classList.toggle('hidden', c.color_mode === 'gradient');
      document.getElementById('sub-gradient-color-row')?.classList.toggle('hidden', c.color_mode !== 'gradient');
      document.getElementById('sub-dim-opacity-row')?.classList.toggle('hidden', !c.dim_upcoming_words);

      const karBox = document.getElementById('sub-karaoke-controls');
      if (karBox) {
        karBox.style.opacity = c.karaoke_enabled ? '1' : '0.45';
        karBox.style.pointerEvents = c.karaoke_enabled ? 'auto' : 'none';
      }
      const smartBox = document.getElementById('sub-smart-numbers-controls');
      if (smartBox) {
        smartBox.style.opacity = c.smart_highlight_numbers ? '1' : '0.45';
        smartBox.style.pointerEvents = c.smart_highlight_numbers ? 'auto' : 'none';
      }
      const ctrlBody = document.getElementById('sub-controls-body');
      if (ctrlBody) ctrlBody.style.opacity = c.enabled ? '1' : '0.45';

      setText('sub-font-size-val', `${c.font_size} px`);
      setText('sub-tracking-val', `${Number(c.tracking ?? 0).toFixed(2)} em`);
      setText('sub-line-height-val', Number(c.line_height ?? 1.15).toFixed(2));
      const mw = Number(c.max_words_per_caption);
      setText('sub-max-words-val', `${mw} ${mw === 1 ? 'słowo' : (mw <= 4 ? 'słowa' : 'słów')}`);
      setText('sub-outline-val', `${Number(c.outline_width).toFixed(1)} px`);
      setText('sub-glow-radius-val', `${c.glow_radius ?? 16}px`);
      setText('sub-glow-intensity-val', Number(c.glow_intensity ?? 1.0).toFixed(1));
      setText('sub-shadow-blur-val', `${c.shadow_blur ?? 6}px`);
      setText('sub-shadow-angle-val', `${c.shadow_angle ?? 90}°`);
      setText('sub-shadow-dist-val', `${c.shadow_distance ?? 4}px`);
      setText('sub-box-opacity-val', `${c.box_opacity}%`);
      setText('sub-box-radius-val', `${c.box_border_radius ?? 12}px`);
      setText('sub-box-padding-val', `${c.box_padding ?? 12}px`);
      setText('sub-active-scale-val', `${c.active_word_scale}%`);
      setText('sub-pill-radius-val', `${c.active_word_pill_radius ?? 10}px`);
      setText('sub-dim-opacity-val', `${c.dim_upcoming_opacity ?? 35}%`);
      setText('sub-number-scale-val', `${c.number_highlight_scale ?? 112}%`);
      setText('sub-drag-coords', `X: ${Math.round(c.pos_x_pct)}% • Y: ${Math.round(c.pos_y_pct)}%`);
      refreshAllRangeTracks();
    }

    function readSubtitleControlsToState(ev) {
      const c = subtitleState.cfg;
      const targetId = ev?.target?.id || '';
      const forceAnimTrigger = targetId === 'sub-animation' || targetId === 'sub-exit-animation' || targetId === 'sub-easing' || targetId === 'sub-word-stagger';

      c.render_engine = document.getElementById('sub-render-engine')?.value || 'pro_html';
      c.subtitle_layout = document.getElementById('sub-layout-mode')?.value || 'below_slide';
      c.enabled = Boolean(document.getElementById('burn-subtitles')?.checked);

      c.font_family = document.getElementById('sub-font-family')?.value || 'Montserrat';
      c.all_caps = Boolean(document.getElementById('sub-all-caps')?.checked);
      c.bold = Boolean(document.getElementById('sub-bold')?.checked);
      c.clean_punctuation = Boolean(document.getElementById('sub-clean-punctuation')?.checked);
      c.font_size = parseInt(document.getElementById('sub-font-size')?.value || '68', 10);
      c.tracking = parseFloat(document.getElementById('sub-tracking')?.value || '0.02');
      c.line_height = parseFloat(document.getElementById('sub-line-height')?.value || '1.15');
      c.max_words_per_caption = parseInt(document.getElementById('sub-max-words')?.value || '3', 10);
      c.color_mode = document.getElementById('sub-color-mode')?.value || 'solid';
      c.text_color = document.getElementById('sub-text-color')?.value || '#FFFFFF';
      c.gradient_color_1 = document.getElementById('sub-grad-1')?.value || '#FFFFFF';
      c.gradient_color_2 = document.getElementById('sub-grad-2')?.value || '#D1D5DB';
      c.gradient_angle = parseInt(document.getElementById('sub-grad-angle')?.value || '180', 10);

      c.outline_color = document.getElementById('sub-outline-color')?.value || '#000000';
      c.outline_width = parseFloat(document.getElementById('sub-outline-width')?.value || '5');
      c.glow_enabled = Boolean(document.getElementById('sub-glow-enabled')?.checked);
      c.glow_color = document.getElementById('sub-glow-color')?.value || '#22D3EE';
      c.glow_radius = parseFloat(document.getElementById('sub-glow-radius')?.value || '16');
      c.glow_intensity = parseFloat(document.getElementById('sub-glow-intensity')?.value || '1.0');
      c.ambient_shadow = Boolean(document.getElementById('sub-ambient-shadow')?.checked);
      c.shadow_color = document.getElementById('sub-shadow-color')?.value || '#000000';
      c.shadow_blur = parseFloat(document.getElementById('sub-shadow-blur')?.value || '6');
      c.shadow_angle = parseInt(document.getElementById('sub-shadow-angle')?.value || '90', 10);
      c.shadow_distance = parseFloat(document.getElementById('sub-shadow-distance')?.value || '4');
      c.shadow_depth = c.shadow_distance;

      c.box_enabled = Boolean(document.getElementById('sub-box-enabled')?.checked);
      c.box_glass = Boolean(document.getElementById('sub-box-glass')?.checked);
      c.box_color = document.getElementById('sub-box-color')?.value || '#000000';
      c.box_opacity = parseInt(document.getElementById('sub-box-opacity')?.value || '70', 10);
      c.box_border_radius = parseInt(document.getElementById('sub-box-radius')?.value || '12', 10);
      c.box_padding = parseInt(document.getElementById('sub-box-padding')?.value || '12', 10);

      c.pos_x_pct = clampPct(document.getElementById('sub-pos-x')?.value, 50);
      c.pos_y_pct = clampPct(document.getElementById('sub-pos-y')?.value, 80);
      c.vertical_align = c.pos_y_pct < 33 ? 'top' : (c.pos_y_pct > 66 ? 'bottom' : 'middle');
      c.margin_y_pct = c.vertical_align === 'top' ? Math.round(c.pos_y_pct) : (c.vertical_align === 'bottom' ? Math.max(4, Math.round(100 - c.pos_y_pct)) : 10);
      c.horizontal_align = document.getElementById('sub-horizontal-align')?.value || 'center';

      c.animation = document.getElementById('sub-animation')?.value || 'pop_bounce';
      c.exit_animation = document.getElementById('sub-exit-animation')?.value || 'fade';
      c.easing = document.getElementById('sub-easing')?.value || 'spring_overshoot';
      c.word_stagger = Boolean(document.getElementById('sub-word-stagger')?.checked);
      c.active_word_tilt = Boolean(document.getElementById('sub-active-tilt')?.checked);
      c.karaoke_enabled = Boolean(document.getElementById('sub-karaoke')?.checked);
      c.active_word_color = document.getElementById('sub-active-color')?.value || '#FFE600';
      c.active_word_scale = parseInt(document.getElementById('sub-active-scale')?.value || '112', 10);
      c.active_word_pill = Boolean(document.getElementById('sub-active-pill')?.checked);
      c.active_word_pill_color = document.getElementById('sub-pill-color')?.value || '#7C3AED';
      c.active_word_pill_radius = parseInt(document.getElementById('sub-pill-radius')?.value || '10', 10);
      c.dim_upcoming_words = Boolean(document.getElementById('sub-dim-upcoming')?.checked);
      c.dim_upcoming_opacity = parseInt(document.getElementById('sub-dim-opacity')?.value || '35', 10);
      c.smart_highlight_numbers = Boolean(document.getElementById('sub-smart-numbers')?.checked);
      c.number_highlight_color = document.getElementById('sub-number-color')?.value || '#38BDF8';
      c.number_highlight_scale = parseInt(document.getElementById('sub-number-scale')?.value || '112', 10);

      syncSubtitleInputsFromState();
      renderSubtitleLivePreview(forceAnimTrigger);
    }


    // Podpięcie wszystkich kontrolek 4 zakładek (0 ms Live Preview)
    [
      'sub-render-engine', 'sub-layout-mode', 'burn-subtitles', 'sub-font-family', 'sub-all-caps', 'sub-bold', 'sub-clean-punctuation',
      'sub-font-size', 'sub-tracking', 'sub-line-height', 'sub-max-words',
      'sub-color-mode', 'sub-text-color', 'sub-grad-1', 'sub-grad-2', 'sub-grad-angle',
      'sub-outline-color', 'sub-outline-width', 'sub-glow-enabled', 'sub-glow-color',
      'sub-glow-radius', 'sub-glow-intensity', 'sub-ambient-shadow', 'sub-shadow-color', 'sub-shadow-blur',
      'sub-shadow-angle', 'sub-shadow-distance', 'sub-box-enabled', 'sub-box-glass', 'sub-box-color',
      'sub-box-opacity', 'sub-box-radius', 'sub-box-padding', 'sub-pos-x', 'sub-pos-y',
      'sub-horizontal-align', 'sub-animation', 'sub-exit-animation', 'sub-easing',
      'sub-word-stagger', 'sub-active-tilt', 'sub-karaoke', 'sub-active-color', 'sub-active-scale',
      'sub-active-pill', 'sub-pill-color', 'sub-pill-radius',
      'sub-dim-upcoming', 'sub-dim-opacity', 'sub-smart-numbers', 'sub-number-color', 'sub-number-scale',
    ].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('input', readSubtitleControlsToState);
        el.addEventListener('change', readSubtitleControlsToState);
      }
    });

    document.querySelectorAll('[data-sub-aspect]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const val = btn.getAttribute('data-sub-aspect');
        const radio = document.querySelector(`input[name="aspect_ratio"][value="${val}"]`);
        if (radio) radio.checked = true;
        subtitleState.lastStructureKey = '';
        renderSubtitleLivePreview(true);
      });
    });

    document.querySelectorAll('input[name="aspect_ratio"]').forEach((r) => {
      r.addEventListener('change', () => {
        subtitleState.lastStructureKey = '';
        renderSubtitleLivePreview(true);
      });
    });

    document.getElementById('sub-safe-zones-toggle')?.addEventListener('change', (ev) => {
      const checked = Boolean(ev.target.checked);
      document.getElementById('sub-safe-zones-overlay')?.classList.toggle('hidden', !checked);
      if (checked) {
        const radio916 = document.querySelector('input[name="aspect_ratio"][value="9:16"]');
        if (radio916 && !radio916.checked) {
          radio916.checked = true;
          subtitleState.lastStructureKey = '';
          renderSubtitleLivePreview(true);
        }
      }
    });

    document.querySelectorAll('.sub-bg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        subtitleState.previewBg = btn.dataset.previewBg || 'dark';
        document.querySelectorAll('.sub-bg-btn').forEach((b) => {
          const active = b === btn;
          b.className = active
            ? 'sub-bg-btn rounded px-2 py-0.5 border border-amber-400/50 bg-amber-500/15 text-amber-300 font-medium'
            : 'sub-bg-btn rounded px-2 py-0.5 border hairline bg-surface text-muted hover:text-ink';
        });
        renderSubtitleLivePreview(false);
      });
    });

    document.getElementById('sub-play-pause-btn')?.addEventListener('click', (ev) => {
      subtitleState.playing = !subtitleState.playing;
      if (!subtitleState.playing && subtitleState.exitTimer) {
        clearTimeout(subtitleState.exitTimer);
        subtitleState.exitTimer = null;
      }
      ev.currentTarget.textContent = subtitleState.playing ? '⏸ Pauza' : '▶ Play';
    });

    document.getElementById('sub-restart-btn')?.addEventListener('click', () => {
      if (subtitleState.exitTimer) {
        clearTimeout(subtitleState.exitTimer);
        subtitleState.exitTimer = null;
      }
      subtitleState.timelineIdx = 0;
      subtitleState.lastGroupKey = '';
      subtitleState.lastStructureKey = '';
      renderSubtitleLivePreview(true);
    });

    document.getElementById('sub-timeline-scrubber')?.addEventListener('input', (ev) => {
      subtitleState.playing = false;
      if (subtitleState.exitTimer) {
        clearTimeout(subtitleState.exitTimer);
        subtitleState.exitTimer = null;
      }
      const playBtn = document.getElementById('sub-play-pause-btn');
      if (playBtn) playBtn.textContent = '▶ Play';
      subtitleState.timelineIdx = parseInt(ev.target.value || '0', 10);
      updateRangeTrack(ev.target);
      renderSubtitleLivePreview(false);
    });

    document.querySelectorAll('[data-karaoke-swatch]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const hex = btn.getAttribute('data-karaoke-swatch');
        const picker = document.getElementById('sub-active-color');
        if (picker && hex) {
          picker.value = hex;
          readSubtitleControlsToState();
        }
      });
    });


    document.getElementById('sub-save-preset-btn')?.addEventListener('click', async () => {
      const nameInput = document.getElementById('sub-save-name');
      const statusEl = document.getElementById('sub-preset-status');
      const name = (nameInput?.value || '').trim();
      if (!name) {
        statusEl.textContent = 'Wpisz nazwę nowego presetu.';
        statusEl.className = 'text-[11px] text-red-400';
        statusEl.classList.remove('hidden');
        return;
      }
      try {
        const res = await fetch('/api/subtitle-presets', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, config: subtitleState.cfg }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(formatApiError(data, 'Błąd zapisu presetu.'));
        subtitleState.presets = data.presets || [];
        if (data.preset?.id) subtitleState.cfg.preset_id = data.preset.id;
        nameInput.value = '';
        statusEl.textContent = `Zapisano preset „${name}”.`;
        statusEl.className = 'text-[11px] text-emerald-400';
        statusEl.classList.remove('hidden');
        renderSubtitlePresetsBar();
      } catch (err) {
        statusEl.textContent = `Błąd: ${err.message}`;
        statusEl.className = 'text-[11px] text-red-400';
        statusEl.classList.remove('hidden');
      }
    });

    setInterval(() => {
      if (!subtitleState.playing) return;
      const c = subtitleState.cfg;
      const maxW = Math.max(1, Number(c.max_words_per_caption || 3));
      const { groups, totalWords } = getSubtitleGroupsAndFlatWords(maxW, Boolean(c.clean_punctuation));
      subtitleState.timelineIdx = (subtitleState.timelineIdx + 1) % totalWords;
      renderSubtitleLivePreview(false);

      // Zaplanuj animację wyjścia (~150 ms) na ostatnim słowie bieżącej grupy
      if (c.enabled && c.exit_animation && c.exit_animation !== 'none') {
        const curFlat = subtitleState.timelineIdx % totalWords;
        const isLastInGroup = groups.some((g) => g.words.length > 0 && g.words[g.words.length - 1].globalIdx === curFlat);
        if (isLastInGroup) {
          if (subtitleState.exitTimer) clearTimeout(subtitleState.exitTimer);
          const captionEl = document.getElementById('sub-preview-caption');
          const easingCss = resolveEasingCss(c.easing, c.custom_bezier);
          subtitleState.exitTimer = setTimeout(() => {
            if (subtitleState.playing && captionEl) {
              playCaptionExitAnimation(captionEl, c.exit_animation, easingCss, Number(c.tracking ?? 0));
            }
          }, 390);
        }
      }
    }, 560);

