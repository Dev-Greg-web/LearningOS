    const EASING_CSS_MAP = {
      'linear': 'linear',
      'ease-out': 'ease-out',
      'spring_overshoot': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
      'ease_out_expo': 'cubic-bezier(0.16, 1, 0.3, 1)',
      'ease_in_out_expo': 'cubic-bezier(0.87, 0, 0.13, 1)',
      'ease_out_quint': 'cubic-bezier(0.22, 1, 0.36, 1)',
      'ease_in_out_cubic': 'cubic-bezier(0.65, 0, 0.35, 1)',
      'snappy_ui': 'cubic-bezier(0.2, 0.9, 0.2, 1)',
      'back_out_soft': 'cubic-bezier(0.34, 1.35, 0.64, 1)',
      'back_in_out': 'cubic-bezier(0.68, -0.55, 0.265, 1.55)',
      'anticipate_in': 'cubic-bezier(0.36, 0, 0.66, -0.56)',
      'whip_pan': 'cubic-bezier(0.95, 0.05, 0.15, 0.95)',
      'steps_retro': 'steps(6, end)',
    };

    function normalizeCustomBezier(pts) {
      if (!Array.isArray(pts) || pts.length !== 4) return [0.25, 1.0, 0.5, 1.0];
      const clampX = (n) => Math.max(0, Math.min(1, Number.isFinite(Number(n)) ? Number(n) : 0.5));
      const clampY = (n) => Math.max(-0.6, Math.min(1.6, Number.isFinite(Number(n)) ? Number(n) : 1.0));
      return [
        Math.round(clampX(pts[0]) * 100) / 100,
        Math.round(clampY(pts[1]) * 100) / 100,
        Math.round(clampX(pts[2]) * 100) / 100,
        Math.round(clampY(pts[3]) * 100) / 100,
      ];
    }

    function resolveEasingCss(easing, customBezier) {
      if (easing === 'custom_spline') {
        const [x1, y1, x2, y2] = normalizeCustomBezier(customBezier);
        return `cubic-bezier(${x1.toFixed(2)}, ${y1.toFixed(2)}, ${x2.toFixed(2)}, ${y2.toFixed(2)})`;
      }
      return EASING_CSS_MAP[easing] || 'ease-out';
    }

    const SPLINE_PLOT = { x0: 36, y0: 138.18, x3: 296, y3: 61.82, w: 260, h: 168, left: 36, bottom: 184 };

    function bezierToSvgCoords(bx, by) {
      const sx = SPLINE_PLOT.left + bx * SPLINE_PLOT.w;
      const sy = SPLINE_PLOT.bottom - ((by - (-0.6)) / 2.2) * SPLINE_PLOT.h;
      return [sx, sy];
    }

    function svgToBezierCoords(sx, sy) {
      const bx = Math.max(0, Math.min(1, (sx - SPLINE_PLOT.left) / SPLINE_PLOT.w));
      const by = Math.max(-0.6, Math.min(1.6, -0.6 + ((SPLINE_PLOT.bottom - sy) / SPLINE_PLOT.h) * 2.2));
      return [Math.round(bx * 100) / 100, Math.round(by * 100) / 100];
    }

    function renderCustomSplineEditor() {
      const pts = normalizeCustomBezier(subtitleState.cfg.custom_bezier);
      subtitleState.cfg.custom_bezier = pts;
      const [x1, y1, x2, y2] = pts;
      const [px1, py1] = bezierToSvgCoords(x1, y1);
      const [px2, py2] = bezierToSvgCoords(x2, y2);

      const pathEl = document.getElementById('sub-spline-path');
      if (pathEl) {
        pathEl.setAttribute(
          'd',
          `M ${SPLINE_PLOT.x0} ${SPLINE_PLOT.y0} C ${px1.toFixed(2)} ${py1.toFixed(2)}, ${px2.toFixed(2)} ${py2.toFixed(2)}, ${SPLINE_PLOT.x3} ${SPLINE_PLOT.y3}`
        );
      }
      const h1 = document.getElementById('sub-spline-handle-1');
      if (h1) { h1.setAttribute('x2', px1.toFixed(2)); h1.setAttribute('y2', py1.toFixed(2)); }
      const h2 = document.getElementById('sub-spline-handle-2');
      if (h2) { h2.setAttribute('x2', px2.toFixed(2)); h2.setAttribute('y2', py2.toFixed(2)); }

      const p1 = document.getElementById('sub-spline-p1');
      if (p1) { p1.setAttribute('cx', px1.toFixed(2)); p1.setAttribute('cy', py1.toFixed(2)); }
      const p2 = document.getElementById('sub-spline-p2');
      if (p2) { p2.setAttribute('cx', px2.toFixed(2)); p2.setAttribute('cy', py2.toFixed(2)); }

      const coordsEl = document.getElementById('sub-spline-coords');
      if (coordsEl) {
        coordsEl.textContent = `P1(${x1.toFixed(2)}, ${y1.toFixed(2)}) • P2(${x2.toFixed(2)}, ${y2.toFixed(2)})`;
      }
      const formulaEl = document.getElementById('sub-spline-formula');
      if (formulaEl && document.activeElement !== formulaEl) {
        formulaEl.value = `cubic-bezier(${x1.toFixed(2)}, ${y1.toFixed(2)}, ${x2.toFixed(2)}, ${y2.toFixed(2)})`;
      }
    }

    function playCaptionEntranceAnimation(captionEl, anim, easingCss, wordStagger, targetTrackingEm = 0) {
      if (!captionEl || typeof captionEl.animate !== 'function') return;
      captionEl.getAnimations().forEach((a) => a.cancel());

      const duration = 260;
      const targetLs = `${Number(targetTrackingEm || 0).toFixed(2)}em`;
      const keyframesMap = {
        fade: [{ opacity: 0 }, { opacity: 1 }],
        pop_bounce: [
          { opacity: 0, transform: 'scale(0.72)' },
          { opacity: 1, transform: 'scale(1.12)', offset: 0.65 },
          { opacity: 1, transform: 'scale(1)' },
        ],
        slide_up: [
          { opacity: 0, transform: 'translateY(28px)', filter: 'blur(3px)' },
          { opacity: 1, transform: 'translateY(0)', filter: 'blur(0px)' },
        ],
        slide_down: [
          { opacity: 0, transform: 'translateY(-28px)', filter: 'blur(3px)' },
          { opacity: 1, transform: 'translateY(0)', filter: 'blur(0px)' },
        ],
        blur_in: [
          { opacity: 0, filter: 'blur(12px)' },
          { opacity: 1, filter: 'blur(0px)' },
        ],
        mask_reveal_up: [
          { clipPath: 'inset(100% 0 0 0)', transform: 'translateY(40%)' },
          { clipPath: 'inset(0 0 0 0)', transform: 'translateY(0)' },
        ],
        mask_reveal_left: [
          { clipPath: 'inset(0 100% 0 0)' },
          { clipPath: 'inset(0 0 0 0)' },
        ],
        zoom_in_cinema: [
          { opacity: 0, transform: 'scale(0.85)' },
          { opacity: 1, transform: 'scale(1)' },
        ],
        zoom_out_punch: [
          { opacity: 0, transform: 'scale(1.35)' },
          { opacity: 1, transform: 'scale(1)' },
        ],
        flip_3d_x: [
          { opacity: 0, transform: 'perspective(600px) rotateX(-75deg)' },
          { opacity: 1, transform: 'perspective(600px) rotateX(0deg)' },
        ],
        swing_in: [
          { opacity: 0, transform: 'rotate(-6deg) translateY(18px)' },
          { opacity: 1, transform: 'rotate(0deg) translateY(0px)' },
        ],
        tracking_expand: [
          { opacity: 0, letterSpacing: '-0.15em' },
          { opacity: 1, letterSpacing: targetLs },
        ],
        tracking_contract: [
          { opacity: 0, letterSpacing: '0.35em' },
          { opacity: 1, letterSpacing: targetLs },
        ],
        glitch_snap: [
          { opacity: 0, transform: 'skewX(16deg) translateX(-8px)' },
          { opacity: 1, transform: 'skewX(-8deg) translateX(4px)', offset: 0.5 },
          { opacity: 1, transform: 'skewX(0deg) translateX(0px)' },
        ],
        elastic_drop: [
          { opacity: 0, transform: 'translateY(-32px) scaleY(1.18)' },
          { opacity: 1, transform: 'translateY(4px) scaleY(0.94)', offset: 0.65 },
          { opacity: 1, transform: 'translateY(0px) scaleY(1)' },
        ],
      };

      if (anim && anim !== 'none' && keyframesMap[anim]) {
        captionEl.animate(keyframesMap[anim], { duration, easing: easingCss, fill: 'both' });
      }

      if (wordStagger) {
        captionEl.querySelectorAll('.sub-word-tok').forEach((tok, idx) => {
          tok.getAnimations().forEach((a) => a.cancel());
          tok.animate(
            [
              { opacity: 0, translate: '0 10px' },
              { opacity: 1, translate: '0 0' },
            ],
            { duration: 180, delay: idx * 40, easing: easingCss, fill: 'both' }
          );
        });
      }
    }

    function playCaptionExitAnimation(captionEl, exitAnim, easingCss, targetTrackingEm = 0) {
      if (!captionEl || typeof captionEl.animate !== 'function' || !exitAnim || exitAnim === 'none') return;
      const targetLs = `${Number(targetTrackingEm || 0).toFixed(2)}em`;
      const keyframesMap = {
        fade: [{ opacity: 1 }, { opacity: 0 }],
        pop_out: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(0.78)' }],
        slide_up: [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: 'translateY(-22px)' }],
        slide_down: [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: 'translateY(22px)' }],
        blur_out: [{ opacity: 1, filter: 'blur(0px)' }, { opacity: 0, filter: 'blur(12px)' }],
        mask_hide_down: [
          { clipPath: 'inset(0 0 0 0)', transform: 'translateY(0)' },
          { clipPath: 'inset(100% 0 0 0)', transform: 'translateY(40%)' },
        ],
        mask_hide_right: [
          { clipPath: 'inset(0 0 0 0)' },
          { clipPath: 'inset(0 0 0 100%)' },
        ],
        slide_up_out: [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: 'translateY(-28px)' }],
        zoom_in_out: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(1.3)' }],
        zoom_out_vanish: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(0.75)' }],
        flip_3d_out: [
          { opacity: 1, transform: 'perspective(600px) rotateX(0deg)' },
          { opacity: 0, transform: 'perspective(600px) rotateX(75deg)' },
        ],
        tracking_disperse: [
          { opacity: 1, letterSpacing: targetLs },
          { opacity: 0, letterSpacing: '0.4em' },
        ],
        glitch_out: [
          { opacity: 1, transform: 'skewX(0deg) translateX(0px)' },
          { opacity: 0.8, transform: 'skewX(-18deg) translateX(8px)', offset: 0.45 },
          { opacity: 0, transform: 'skewX(12deg) translateX(0px)' },
        ],
        drop_gravity: [
          { opacity: 1, transform: 'translateY(0px) rotate(0deg)' },
          { opacity: 0, transform: 'translateY(32px) rotate(3deg)' },
        ],
      };
      if (keyframesMap[exitAnim]) {
        captionEl.animate(keyframesMap[exitAnim], { duration: 170, easing: easingCss, fill: 'forwards' });
      }
    }

    function positionSlidingPill(captionEl, activeTokEl, c) {
      const pill = captionEl.querySelector('.karaoke-pill');
      if (!pill) return;
      if (!c.karaoke_enabled || !c.active_word_pill || !activeTokEl) {
        pill.style.opacity = '0';
        return;
      }
      const padX = 6;
      const padY = 2;
      const left = activeTokEl.offsetLeft - padX;
      const top = activeTokEl.offsetTop - padY;
      const w = activeTokEl.offsetWidth + padX * 2;
      const h = activeTokEl.offsetHeight + padY * 2;
      if (w <= padX * 2) return;
      pill.style.opacity = '1';
      pill.style.transform = `translate3d(${left}px, ${top}px, 0)`;
      pill.style.width = `${w}px`;
      pill.style.height = `${h}px`;
      pill.style.backgroundColor = c.active_word_pill_color || '#7C3AED';
      pill.style.borderRadius = `${Math.round((c.active_word_pill_radius ?? 10) * 0.5)}px`;
    }

    function updateAspectButtonsUI(aspectVal) {
      document.querySelectorAll('[data-sub-aspect]').forEach((btn) => {
        const isMatch = btn.getAttribute('data-sub-aspect') === aspectVal;
        const isCompact = btn.textContent.trim().length <= 5;
        btn.className = isMatch
          ? `sub-aspect-btn ui-smooth ${isCompact ? 'rounded-lg px-2.5 py-1 text-[11px]' : 'rounded-[10px] py-2 text-xs'} font-semibold bg-control text-amber-300 border border-amber-400/30`
          : `sub-aspect-btn ui-smooth ${isCompact ? 'rounded-lg px-2.5 py-1 text-[11px]' : 'rounded-[10px] py-2 text-xs'} font-medium text-muted hover:text-ink border border-transparent`;
      });
    }

