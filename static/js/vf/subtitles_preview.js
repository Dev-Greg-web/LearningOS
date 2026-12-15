    function renderSubtitleLivePreview(forceAnim = false) {
      const stage = document.getElementById('sub-preview-stage');
      const posEl = document.getElementById('sub-preview-pos');
      const captionEl = document.getElementById('sub-preview-caption');
      if (!stage || !posEl || !captionEl) return;

      const aspect = document.querySelector('input[name="aspect_ratio"]:checked')?.value || '16:9';
      updateAspectButtonsUI(aspect);
      stage.className = aspect === '9:16'
        ? 'relative w-[224px] mx-auto aspect-[9/16] overflow-hidden rounded-lg border hairline shadow-inner select-none'
        : 'relative w-full aspect-video overflow-hidden rounded-lg border hairline shadow-inner select-none';
      applyPreviewBackgroundStyle(stage);

      const c = subtitleState.cfg;
      const isBelowSlide = (c.subtitle_layout || 'below_slide') === 'below_slide';
      document.getElementById('sub-preview-below-band')?.classList.toggle('hidden', !isBelowSlide);
      const px = clampPct(c.pos_x_pct, 50);
      const py = isBelowSlide ? 91.5 : clampPct(c.pos_y_pct, 80);

      // Zewnętrzny kontener wyłącznie do pozycjonowania (nigdy nie nadpisywany przez animację!)
      posEl.style.position = 'absolute';
      posEl.style.left = `${px}%`;
      posEl.style.top = `${py}%`;
      posEl.style.transform = 'translate(-50%, -50%)';
      posEl.style.width = '90%';
      posEl.style.maxWidth = '90%';
      posEl.style.display = 'flex';
      posEl.style.justifyContent = c.horizontal_align === 'left' ? 'flex-start' : (c.horizontal_align === 'right' ? 'flex-end' : 'center');
      posEl.style.textAlign = c.horizontal_align || 'center';
      posEl.style.pointerEvents = 'auto';

      if (!c.enabled) {
        captionEl.getAnimations?.().forEach((a) => a.cancel());
        subtitleState.lastStructureKey = 'disabled';
        captionEl.style.backgroundColor = 'transparent';
        captionEl.style.backdropFilter = 'none';
        captionEl.style.border = 'none';
        captionEl.style.padding = '0';
        captionEl.innerHTML = '<span class="text-xs text-muted/60 italic">Napisy wyłączone</span>';
        return;
      }

      const maxW = Math.max(1, Number(c.max_words_per_caption || 3));
      const { groups, totalWords } = getSubtitleGroupsAndFlatWords(maxW, Boolean(c.clean_punctuation));
      const curFlatIdx = subtitleState.timelineIdx % totalWords;
      let curGroupIdx = 0;
      let curWordInGroup = 0;
      for (let gi = 0; gi < groups.length; gi++) {
        const foundPos = groups[gi].words.findIndex((w) => w.globalIdx === curFlatIdx);
        if (foundPos >= 0) {
          curGroupIdx = gi;
          curWordInGroup = foundPos;
          break;
        }
      }
      const curGroup = groups[curGroupIdx];

      const scrubber = document.getElementById('sub-timeline-scrubber');
      const readout = document.getElementById('sub-time-readout');
      if (scrubber) {
        scrubber.max = String(totalWords - 1);
        scrubber.value = String(curFlatIdx);
        updateRangeTrack(scrubber);
      }
      if (readout) readout.textContent = `${curFlatIdx + 1} / ${totalWords}`;

      const previewScaleRatio = aspect === '9:16' ? 0.33 : 0.36;
      const previewPx = Math.max(11, Math.round(Number(c.font_size || 64) * previewScaleRatio));
      const strokePx = Math.max(0, Number(c.outline_width || 0) * 0.45);

      const rad = (Number(c.shadow_angle ?? 90) * Math.PI) / 180;
      const dist = Number(c.shadow_distance ?? 4) * 0.45;
      const blur = Number(c.shadow_blur ?? 6) * 0.55;
      const shadows = [];
      if (dist > 0 || blur > 0) {
        shadows.push(`${(Math.cos(rad) * dist).toFixed(1)}px ${(Math.sin(rad) * dist).toFixed(1)}px ${blur.toFixed(1)}px ${hexToRgba(c.shadow_color, 90)}`);
      }
      if (c.ambient_shadow !== false) {
        shadows.push('0 2px 5px rgba(0, 0, 0, 0.72)', '0 6px 18px rgba(0, 0, 0, 0.5)');
      }
      if (c.glow_enabled) {
        const gr = Number(c.glow_radius ?? 16) * 0.55;
        const glowRgba = hexToRgba(c.glow_color || '#22D3EE', Math.min(100, (c.glow_intensity ?? 1.0) * 85));
        shadows.push(`0 0 ${(gr * 0.5).toFixed(1)}px ${glowRgba}`, `0 0 ${gr.toFixed(1)}px ${glowRgba}`);
      }

      captionEl.style.position = 'relative';
      captionEl.style.display = 'inline-flex';
      captionEl.style.flexWrap = 'wrap';
      captionEl.style.justifyContent = c.horizontal_align === 'left' ? 'flex-start' : (c.horizontal_align === 'right' ? 'flex-end' : 'center');
      captionEl.style.alignItems = 'center';
      captionEl.style.columnGap = '0.38em';
      captionEl.style.rowGap = '0.18em';
      captionEl.style.textWrap = 'balance';
      captionEl.style.fontFamily = `'${c.font_family}', sans-serif`;
      captionEl.style.fontWeight = c.bold ? '800' : '500';
      captionEl.style.fontSize = `${previewPx}px`;
      captionEl.style.letterSpacing = `${Number(c.tracking ?? 0).toFixed(2)}em`;
      captionEl.style.lineHeight = String(c.line_height ?? 1.15);
      captionEl.style.textAlign = c.horizontal_align || 'center';
      captionEl.style.webkitTextStroke = strokePx > 0 ? `${strokePx}px ${c.outline_color}` : '0px transparent';
      captionEl.style.paintOrder = 'stroke fill';
      captionEl.style.textShadow = shadows.length ? shadows.join(', ') : 'none';
      captionEl.style.backgroundColor = c.box_enabled ? hexToRgba(c.box_color, c.box_opacity) : 'transparent';
      captionEl.style.padding = c.box_enabled ? `${Math.round((c.box_padding ?? 12) * 0.4)}px ${Math.round((c.box_padding ?? 12) * 0.7)}px` : '2px 4px';
      captionEl.style.borderRadius = c.box_enabled ? `${Math.round((c.box_border_radius ?? 12) * 0.5)}px` : '0';
      if (c.box_enabled && c.box_glass) {
        captionEl.style.backdropFilter = 'blur(12px)';
        captionEl.style.webkitBackdropFilter = 'blur(12px)';
        captionEl.style.border = '1px solid rgba(255, 255, 255, 0.16)';
      } else {
        captionEl.style.backdropFilter = 'none';
        captionEl.style.webkitBackdropFilter = 'none';
        captionEl.style.border = 'none';
      }

      const easingCss = resolveEasingCss(c.easing, c.custom_bezier);

      // Przebuduj tokeny słów TYLKO przy zmianie grupy (rozbijając wszystkie białe znaki i pakując sierotki w .orphan-pair)
      const structureKey = `${curGroupIdx}|${maxW}|${c.all_caps}|${Boolean(c.clean_punctuation)}|${curGroup.rawKey}`;
      const structureChanged = structureKey !== subtitleState.lastStructureKey;
      if (structureChanged) {
        subtitleState.lastStructureKey = structureKey;
        let localIdx = 0;
        const htmlUnits = curGroup.units.map((u) => {
          const spans = u.parts.map((w) => {
            const shown = c.all_caps ? w.toUpperCase() : w;
            const spanHtml = `<span class="sub-word-tok" data-word-idx="${localIdx}" data-raw-word="${escapeHtml(w)}">${escapeHtml(shown)}</span>`;
            localIdx++;
            return spanHtml;
          }).join('');
          return u.isPair ? `<span class="orphan-pair">${spans}</span>` : spans;
        }).join('');
        captionEl.innerHTML = '<span class="karaoke-pill"></span>' + htmlUnits;
      }

      // Aktualizuj style słów bez przebudowywania DOM + dynamiczny marginInline przy scale > 1.0
      const activeScaleNum = Number(c.active_word_scale || 112) / 100;
      const activeScaleRatio = activeScaleNum.toFixed(2);
      const dynamicMarginEm = activeScaleNum > 1.0 ? `${((activeScaleNum - 1.0) * 0.55).toFixed(3)}em` : '0px';
      const numScaleNum = Math.max(100, Math.min(130, Number(c.number_highlight_scale ?? 112))) / 100;
      const numScaleRatio = numScaleNum.toFixed(2);
      const numMarginEm = numScaleNum > 1.0 ? `${((numScaleNum - 1.0) * 0.55).toFixed(3)}em` : '0px';
      const dimOpacityRatio = (Math.max(15, Math.min(80, Number(c.dim_upcoming_opacity ?? 35))) / 100).toFixed(2);
      const tokenEls = captionEl.querySelectorAll('.sub-word-tok');
      let activeTokEl = null;
      tokenEls.forEach((tok, idx) => {
        const isActive = c.karaoke_enabled && idx === curWordInGroup;
        const isUpcoming = Boolean(c.dim_upcoming_words) && idx > curWordInGroup;
        const rawTok = tok.dataset.rawWord || tok.textContent || '';
        const isSmartNumber = Boolean(c.smart_highlight_numbers) && isNumberHighlightToken(rawTok);
        tok.style.opacity = isUpcoming ? dimOpacityRatio : '1';

        if (isActive) {
          activeTokEl = tok;
          tok.classList.add('active-word');
          tok.style.backgroundImage = 'none';
          tok.style.webkitBackgroundClip = 'border-box';
          tok.style.backgroundClip = 'border-box';
          tok.style.color = c.active_word_color;
          tok.style.marginInline = dynamicMarginEm;
          const tiltDeg = c.active_word_tilt ? (idx % 2 === 0 ? -2 : 2) : 0;
          tok.style.transform = `scale(${activeScaleRatio}) rotate(${tiltDeg}deg)`;
        } else if (isSmartNumber) {
          tok.classList.remove('active-word');
          tok.style.backgroundImage = 'none';
          tok.style.webkitBackgroundClip = 'border-box';
          tok.style.backgroundClip = 'border-box';
          tok.style.color = c.number_highlight_color || '#38BDF8';
          tok.style.marginInline = numMarginEm;
          tok.style.transform = `scale(${numScaleRatio}) rotate(0deg)`;
        } else {
          tok.classList.remove('active-word');
          tok.style.marginInline = '0px';
          if (c.color_mode === 'gradient') {
            tok.style.backgroundImage = `linear-gradient(${c.gradient_angle ?? 180}deg, ${c.gradient_color_1 || '#FFFFFF'}, ${c.gradient_color_2 || '#D1D5DB'})`;
            tok.style.webkitBackgroundClip = 'text';
            tok.style.backgroundClip = 'text';
            tok.style.color = 'transparent';
          } else {
            tok.style.backgroundImage = 'none';
            tok.style.webkitBackgroundClip = 'border-box';
            tok.style.backgroundClip = 'border-box';
            tok.style.color = c.text_color;
          }
          tok.style.transform = 'scale(1) rotate(0deg)';
        }
      });

      requestAnimationFrame(() => positionSlidingPill(captionEl, activeTokEl, c));

      const groupAnimKey = `${curGroupIdx}|${c.animation}|${c.easing}|${resolveEasingCss(c.easing, c.custom_bezier)}|${maxW}|${c.word_stagger}`;
      if (forceAnim || structureChanged || groupAnimKey !== subtitleState.lastGroupKey) {
        subtitleState.lastGroupKey = groupAnimKey;
        playCaptionEntranceAnimation(captionEl, c.animation, easingCss, Boolean(c.word_stagger), Number(c.tracking ?? 0));
      }
    }

