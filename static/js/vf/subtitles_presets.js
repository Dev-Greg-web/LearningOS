    function fixPolishOrphans(text) {
      return String(text || '').replace(/(^|[^\p{L}\p{N}_])(w|i|z|a|o|u|ze|na|do)[ \t]+/giu, '$1$2\u00A0');
    }

    function cleanSubtitlePunctuation(text) {
      return String(text || '')
        .replace(/(?<!\d)[.,](?!\d)/g, '')
        .replace(/[;:—…]/g, '')
        .replace(/(?:^|\s)-(?=\s|$)/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
    }

    const NUMBER_HIGHLIGHT_REGEX = /^\d+(?:[.,]\d+)?(?:%|zł|€|\$|k|m|gb|mb|px|ms|s|h|r)?$/i;
    function isNumberHighlightToken(word) {
      const cleaned = String(word || '').trim().replace(/^[\(\["'„]+|[?!.,;:\)\]"”]+$/g, '');
      if (!cleaned) return false;
      return NUMBER_HIGHLIGHT_REGEX.test(cleaned);
    }

    const SUBTITLE_SAMPLE_TEXT = 'W 2026 roku, 95% widzów ogląda filmy z napisami!';

    function getSubtitleGroupsAndFlatWords(maxWordsPerCaption, cleanPunct = false) {
      const rawText = cleanPunct ? cleanSubtitlePunctuation(SUBTITLE_SAMPLE_TEXT) : SUBTITLE_SAMPLE_TEXT;
      const sampleWords = fixPolishOrphans(rawText).split(/[ \t]+/).filter(Boolean);
      const maxW = Math.max(1, Number(maxWordsPerCaption || 3));
      const groups = [];
      let flatCursor = 0;
      for (let i = 0; i < sampleWords.length; i += maxW) {
        const unitSlice = sampleWords.slice(i, i + maxW);
        const unitItems = [];
        const groupWords = [];
        unitSlice.forEach((rawUnit) => {
          const parts = String(rawUnit).split(/[\s\u00A0]+/).filter(Boolean);
          const wordIndices = [];
          parts.forEach((w) => {
            const idx = flatCursor++;
            groupWords.push({ text: w, globalIdx: idx });
            wordIndices.push(idx);
          });
          unitItems.push({ parts, wordIndices, isPair: parts.length > 1 });
        });
        groups.push({ units: unitItems, words: groupWords, rawKey: unitSlice.join('|') });
      }
      return { groups, totalWords: flatCursor };
    }

    const DEFAULT_SUBTITLE_PRESETS = [
      {
        id: 'hormozi_viral',
        name: 'Hormozi Viral',
        builtin: true,
        config: {
          render_engine: 'pro_html', preset_id: 'hormozi_viral', enabled: true,
          font_family: 'Montserrat', all_caps: true, bold: true, font_size: 68, tracking: 0.02, line_height: 1.15, max_words_per_caption: 3,
          color_mode: 'solid', text_color: '#FFFFFF', gradient_color_1: '#FFFFFF', gradient_color_2: '#D1D5DB', gradient_angle: 180,
          active_word_color: '#FFE600', active_word_scale: 116, active_word_pill: false, active_word_pill_color: '#7C3AED', active_word_pill_radius: 10,
          outline_color: '#000000', outline_width: 5.0, shadow_color: '#000000', shadow_depth: 2.5, shadow_blur: 6.0, shadow_angle: 90, shadow_distance: 4.0, ambient_shadow: true,
          glow_enabled: false, glow_color: '#22D3EE', glow_intensity: 1.0, glow_radius: 16.0,
          box_enabled: false, box_glass: false, box_color: '#000000', box_opacity: 70, box_border_radius: 12, box_padding: 12,
          vertical_align: 'bottom', horizontal_align: 'center', subtitle_layout: 'below_slide', margin_y_pct: 14, pos_x_pct: 50, pos_y_pct: 80,
          animation: 'pop_bounce', exit_animation: 'fade', easing: 'spring_overshoot', karaoke_enabled: true,
          word_stagger: false, active_word_tilt: true,
          clean_punctuation: false, dim_upcoming_words: false, dim_upcoming_opacity: 35,
          smart_highlight_numbers: false, number_highlight_color: '#38BDF8', number_highlight_scale: 112,
          custom_bezier: [0.25, 1.0, 0.5, 1.0],
        },
      },
      {
        id: 'minimal_clean',
        name: 'Minimal Clean',
        builtin: true,
        config: {
          render_engine: 'pro_html', preset_id: 'minimal_clean', enabled: true,
          font_family: 'Inter', all_caps: false, bold: true, font_size: 50, tracking: 0.0, line_height: 1.2, max_words_per_caption: 6,
          color_mode: 'solid', text_color: '#FFFFFF', gradient_color_1: '#FFFFFF', gradient_color_2: '#D1D5DB', gradient_angle: 180,
          active_word_color: '#38BDF8', active_word_scale: 106, active_word_pill: false, active_word_pill_color: '#7C3AED', active_word_pill_radius: 10,
          outline_color: '#000000', outline_width: 0.0, shadow_color: '#000000', shadow_depth: 2.0, shadow_blur: 10.0, shadow_angle: 90, shadow_distance: 2.0, ambient_shadow: true,
          glow_enabled: false, glow_color: '#22D3EE', glow_intensity: 1.0, glow_radius: 14.0,
          box_enabled: false, box_glass: false, box_color: '#090B0F', box_opacity: 55, box_border_radius: 10, box_padding: 10,
          vertical_align: 'bottom', horizontal_align: 'center', margin_y_pct: 10, pos_x_pct: 50, pos_y_pct: 80,
          animation: 'fade', exit_animation: 'fade', easing: 'ease-out', karaoke_enabled: false,
          word_stagger: false, active_word_tilt: false,
          clean_punctuation: false, dim_upcoming_words: false, dim_upcoming_opacity: 35,
          smart_highlight_numbers: false, number_highlight_color: '#38BDF8', number_highlight_scale: 112,
          custom_bezier: [0.25, 1.0, 0.5, 1.0],
        },
      },
      {
        id: 'documentary_classic',
        name: 'Documentary Classic',
        builtin: true,
        config: {
          render_engine: 'pro_html', preset_id: 'documentary_classic', enabled: true,
          font_family: 'Poppins', all_caps: false, bold: true, font_size: 48, tracking: 0.0, line_height: 1.25, max_words_per_caption: 7,
          color_mode: 'solid', text_color: '#F8FAFC', gradient_color_1: '#F8FAFC', gradient_color_2: '#D1D5DB', gradient_angle: 180,
          active_word_color: '#F59E0B', active_word_scale: 108, active_word_pill: false, active_word_pill_color: '#7C3AED', active_word_pill_radius: 10,
          outline_color: '#000000', outline_width: 1.0, shadow_color: '#000000', shadow_depth: 0.0, shadow_blur: 0.0, shadow_angle: 90, shadow_distance: 0.0, ambient_shadow: true,
          glow_enabled: false, glow_color: '#22D3EE', glow_intensity: 1.0, glow_radius: 14.0,
          box_enabled: true, box_glass: false, box_color: '#090B0F', box_opacity: 72, box_border_radius: 10, box_padding: 12,
          vertical_align: 'bottom', horizontal_align: 'center', margin_y_pct: 10, pos_x_pct: 50, pos_y_pct: 80,
          animation: 'fade', exit_animation: 'fade', easing: 'ease-out', karaoke_enabled: false,
          word_stagger: false, active_word_tilt: false,
          clean_punctuation: false, dim_upcoming_words: false, dim_upcoming_opacity: 35,
          smart_highlight_numbers: false, number_highlight_color: '#38BDF8', number_highlight_scale: 112,
          custom_bezier: [0.25, 1.0, 0.5, 1.0],
        },
      },
      {
        id: 'neon_glow',
        name: 'Neon Glow',
        builtin: true,
        config: {
          render_engine: 'pro_html', preset_id: 'neon_glow', enabled: true,
          font_family: 'Montserrat', all_caps: true, bold: true, font_size: 60, tracking: 0.04, line_height: 1.15, max_words_per_caption: 4,
          color_mode: 'gradient', text_color: '#E0F2FE', gradient_color_1: '#FFFFFF', gradient_color_2: '#22D3EE', gradient_angle: 180,
          active_word_color: '#22D3EE', active_word_scale: 114, active_word_pill: false, active_word_pill_color: '#7C3AED', active_word_pill_radius: 10,
          outline_color: '#A855F7', outline_width: 2.5, shadow_color: '#22D3EE', shadow_depth: 4.0, shadow_blur: 8.0, shadow_angle: 90, shadow_distance: 2.0, ambient_shadow: true,
          glow_enabled: true, glow_color: '#22D3EE', glow_intensity: 1.4, glow_radius: 20.0,
          box_enabled: false, box_glass: false, box_color: '#0A0E17', box_opacity: 60, box_border_radius: 12, box_padding: 12,
          vertical_align: 'bottom', horizontal_align: 'center', subtitle_layout: 'below_slide', margin_y_pct: 14, pos_x_pct: 50, pos_y_pct: 80,
          animation: 'slide_up', exit_animation: 'fade', easing: 'spring_overshoot', karaoke_enabled: true,
          word_stagger: true, active_word_tilt: false,
          clean_punctuation: false, dim_upcoming_words: false, dim_upcoming_opacity: 35,
          smart_highlight_numbers: false, number_highlight_color: '#38BDF8', number_highlight_scale: 112,
          custom_bezier: [0.25, 1.0, 0.5, 1.0],
        },
      },
      {
        id: 'podcast_box',
        name: 'Podcast Box',
        builtin: true,
        config: {
          render_engine: 'pro_html', preset_id: 'podcast_box', enabled: true,
          font_family: 'Bebas Neue', all_caps: true, bold: true, font_size: 62, tracking: 0.03, line_height: 1.15, max_words_per_caption: 4,
          color_mode: 'solid', text_color: '#FFFFFF', gradient_color_1: '#FFFFFF', gradient_color_2: '#D1D5DB', gradient_angle: 180,
          active_word_color: '#FFFFFF', active_word_scale: 112, active_word_pill: true, active_word_pill_color: '#16A34A', active_word_pill_radius: 10,
          outline_color: '#000000', outline_width: 1.5, shadow_color: '#000000', shadow_depth: 0.0, shadow_blur: 0.0, shadow_angle: 90, shadow_distance: 0.0, ambient_shadow: true,
          glow_enabled: false, glow_color: '#22D3EE', glow_intensity: 1.0, glow_radius: 14.0,
          box_enabled: true, box_glass: true, box_color: '#111827', box_opacity: 72, box_border_radius: 14, box_padding: 14,
          vertical_align: 'bottom', horizontal_align: 'center', subtitle_layout: 'below_slide', margin_y_pct: 14, pos_x_pct: 50, pos_y_pct: 80,
          animation: 'pop_bounce', exit_animation: 'pop_out', easing: 'spring_overshoot', karaoke_enabled: true,
          word_stagger: false, active_word_tilt: true,
          clean_punctuation: false, dim_upcoming_words: false, dim_upcoming_opacity: 35,
          smart_highlight_numbers: false, number_highlight_color: '#38BDF8', number_highlight_scale: 112,
          custom_bezier: [0.25, 1.0, 0.5, 1.0],
        },
      },
    ];

    const subtitleState = {
      presets: [...DEFAULT_SUBTITLE_PRESETS],
      playing: true,
      timelineIdx: 0,
      lastGroupKey: '',
      lastStructureKey: '',
      exitTimer: null,
      previewBg: 'dark',
      dragging: false,
      cfg: { ...DEFAULT_SUBTITLE_PRESETS[0].config },
    };

    function updateRangeTrack(el) {
      if (!el || el.type !== 'range') return;
      const min = parseFloat(el.min || '0');
      const max = parseFloat(el.max || '100');
      const val = parseFloat(el.value || String(min));
      const pct = max > min ? Math.max(0, Math.min(100, ((val - min) / (max - min)) * 100)) : 0;
      el.style.setProperty('--range-pct', `${pct.toFixed(1)}%`);
    }

    function refreshAllRangeTracks() {
      document.querySelectorAll('input[type="range"]').forEach(updateRangeTrack);
    }

    function hexToRgba(hex, opacityPct) {
      const h = (hex || '#000000').replace('#', '');
      const full = h.length === 3 ? h.split('').map((c) => c + c).join('') : h.padEnd(6, '0').slice(0, 6);
      const r = parseInt(full.slice(0, 2), 16) || 0;
      const g = parseInt(full.slice(2, 4), 16) || 0;
      const b = parseInt(full.slice(4, 6), 16) || 0;
      const a = Math.max(0, Math.min(1, Number(opacityPct ?? 70) / 100));
      return `rgba(${r}, ${g}, ${b}, ${a.toFixed(2)})`;
    }

    function clampPct(val, fallback) {
      const n = Number(val);
      if (!Number.isFinite(n) || n <= 0) return fallback;
      return Math.max(10, Math.min(90, n));
    }


    const LAYOUT_PROTECTED_KEYS = [
      'enabled',
      'subtitle_layout',
      'pos_x_pct',
      'pos_y_pct',
      'vertical_align',
      'margin_y_pct',
      'horizontal_align',
      'max_words_per_caption',
    ];

    function applyPresetWithLayoutOption(preset) {
      if (!preset) return;
      const preserveEl = document.getElementById('sub-preserve-layout');
      const preserveLayout = preserveEl ? Boolean(preserveEl.checked) : true;
      const prevCfg = { ...subtitleState.cfg };
      const visualDefaults = {
        clean_punctuation: false,
        dim_upcoming_words: false,
        dim_upcoming_opacity: 35,
        smart_highlight_numbers: false,
        number_highlight_color: '#38BDF8',
        number_highlight_scale: 112,
        custom_bezier: [0.25, 1.0, 0.5, 1.0],
      };
      const nextCfg = {
        ...visualDefaults,
        ...prevCfg,
        ...(preset.config || {}),
        preset_id: preset.id,
      };
      if (preserveLayout) {
        LAYOUT_PROTECTED_KEYS.forEach((k) => {
          if (prevCfg[k] !== undefined) nextCfg[k] = prevCfg[k];
        });
      }
      nextCfg.pos_x_pct = clampPct(nextCfg.pos_x_pct, 50);
      nextCfg.pos_y_pct = clampPct(nextCfg.pos_y_pct, 80);
      subtitleState.cfg = nextCfg;
      subtitleState.timelineIdx = 0;
      subtitleState.lastGroupKey = '';
      subtitleState.lastStructureKey = '';
      syncSubtitleInputsFromState();
      renderSubtitlePresetsBar();
      renderSubtitleLivePreview(true);
    }

    function renderSubtitlePresetsBar() {
      const container = document.getElementById('sub-presets-list');
      const badge = document.getElementById('sub-active-preset-badge');
      if (!container) return;
      container.innerHTML = '';

      const list = (subtitleState.presets && subtitleState.presets.length > 0)
        ? subtitleState.presets
        : DEFAULT_SUBTITLE_PRESETS;

      list.forEach((p) => {
        const pc = p.config || {};
        const active = p.id === subtitleState.cfg.preset_id;
        if (active && badge) badge.textContent = p.name;

        const card = document.createElement('div');
        card.className = active
          ? 'ui-smooth relative rounded-xl border-2 border-amber-400 bg-[#0B0D13] p-2 text-center shadow-[0_0_18px_rgba(245,158,11,0.28)]'
          : 'ui-smooth relative rounded-xl border hairline bg-surface/80 p-2 text-center hover:border-amber-400/50 hover:-translate-y-0.5';

        const aaBtn = document.createElement('button');
        aaBtn.type = 'button';
        aaBtn.dataset.subPreset = p.id;
        aaBtn.className = 'w-full flex flex-col items-center gap-1.5 cursor-pointer';

        const boxBg = pc.box_enabled ? hexToRgba(pc.box_color || '#000000', pc.box_opacity ?? 80) : '#111622';
        const glowCss = pc.glow_enabled
          ? `0 0 10px ${pc.glow_color || '#22D3EE'}`
          : '0 2px 6px rgba(0, 0, 0, 0.72)';
        const aaColor = pc.karaoke_enabled && pc.active_word_color ? pc.active_word_color : (pc.text_color || '#FFFFFF');
        const aaStroke = (pc.outline_width && pc.outline_width > 0)
          ? `${Math.min(1.6, pc.outline_width * 0.28)}px ${pc.outline_color || '#000'}`
          : '0px transparent';

        aaBtn.innerHTML = `
          <div class="w-full h-14 rounded-lg flex items-center justify-center border border-white/10 shadow-inner"
               style="background: ${boxBg};">
            <span style="font-family: '${escapeHtml(pc.font_family || 'Montserrat')}', sans-serif; font-weight: 800; font-size: 25px; line-height: 1; color: ${aaColor}; -webkit-text-stroke: ${aaStroke}; paint-order: stroke fill; text-shadow: ${glowCss};">
              ${pc.all_caps ? 'AA' : 'Aa'}
            </span>
          </div>
          <span class="text-[11px] font-semibold truncate w-full ${active ? 'text-amber-300' : 'text-ink'}">${escapeHtml(p.name)}</span>
        `;
        aaBtn.addEventListener('click', () => {
          applyPresetWithLayoutOption(p);
        });
        card.appendChild(aaBtn);

        if (!p.builtin) {
          const del = document.createElement('button');
          del.type = 'button';
          del.title = 'Usuń własny preset';
          del.className = 'absolute top-0.5 right-0.5 h-4 w-4 rounded bg-surface text-[9px] text-muted hover:text-red-400';
          del.textContent = '✕';
          del.addEventListener('click', async (ev) => {
            ev.stopPropagation();
            await fetch('/api/subtitle-presets/' + encodeURIComponent(p.id), { method: 'DELETE' });
            await loadSubtitlePresets();
          });
          card.appendChild(del);
        }
        container.appendChild(card);
      });
    }

    function applyPreviewBackgroundStyle(stage) {
      if (subtitleState.previewBg === 'light') {
        stage.style.background = 'linear-gradient(135deg, #F8FAFC 0%, #CBD5E1 100%)';
      } else if (subtitleState.previewBg === 'gradient') {
        stage.style.background = 'linear-gradient(135deg, #312E81 0%, #7C2D12 55%, #0F172A 100%)';
      } else {
        stage.style.background = 'radial-gradient(circle at 25% 25%, #1E293B 0%, #0F172A 55%, #090B0F 100%)';
      }
    }

