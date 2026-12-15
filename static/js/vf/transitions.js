    const VF_TRANSITION_GROUPS = [
      {
        label: 'Inteligentny dobór (bez AI)',
        items: [
          ['auto', 'Auto (Inteligentny dobór do slajdu)'],
        ],
      },
      {
        label: 'Przenikania i Światło',
        items: [
          ['none', 'Brak (Hard Cut)'],
          ['cross_dissolve', 'Cross Dissolve'],
          ['dip_to_black', 'Dip to Black'],
          ['dip_to_white', 'Dip to White'],
          ['brand_color_dip', 'Brand Color Dip'],
          ['additive_dissolve', 'Additive Dissolve'],
          ['luma_fade', 'Luma Fade'],
          ['subtle_light_leak', 'Subtle Light Leak'],
        ],
      },
      {
        label: 'Ruch i Przesunięcia',
        items: [
          ['smooth_push', 'Smooth Push'],
          ['vertical_push', 'Vertical Push'],
          ['slide_over', 'Slide Over / Cover'],
          ['uncover', 'Uncover / Pull Away'],
          ['parallax_slide', 'Parallax Slide'],
          ['card_deck', 'Card Deck'],
          ['squeeze_slide', 'Squeeze Slide'],
          ['whip_pan', 'Whip Pan'],
        ],
      },
      {
        label: 'Odkrycia i Kształty',
        items: [
          ['soft_linear_wipe', 'Soft Linear Wipe'],
          ['diagonal_soft_wipe', 'Diagonal Soft Wipe'],
          ['split_reveal', 'Split Reveal / Barn Doors'],
          ['radial_reveal', 'Radial / Iris Reveal'],
        ],
      },
      {
        label: 'Filmowe i Zoom',
        items: [
          ['subtle_zoom_dissolve', 'Subtle Zoom Dissolve'],
          ['zoom_out_reveal', 'Zoom Out Reveal'],
          ['blur_dissolve', 'Blur Dissolve'],
          ['directional_blur', 'Directional Blur'],
          ['micro_tilt', 'Micro-Tilt'],
          ['clean_rgb_glitch', 'Clean RGB Glitch'],
        ],
      },
    ];

    const VF_TRANSITION_OPTIONS = VF_TRANSITION_GROUPS.flatMap((g) => g.items);

    function buildTransitionOptionsHtml(selectedVal = 'cross_dissolve', includeDefault = false) {
      const prefix = includeDefault ? `<option value="default" ${selectedVal === 'default' ? 'selected' : ''}>Domyślne</option>` : '';
      return prefix + VF_TRANSITION_GROUPS.map(
        (grp) => `<optgroup label="${grp.label}">${grp.items.map(([v, l]) => `<option value="${v}" ${selectedVal === v ? 'selected' : ''}>${l}</option>`).join('')}</optgroup>`,
      ).join('');
    }

    function randomizeCohesiveTransitions(config, slideCount = 4) {
      const eligiblePools = VF_TRANSITION_GROUPS
        .map((g) => g.items.map(([v]) => v).filter((v) => v !== 'none' && v !== 'auto'))
        .filter((p) => p.length > 0);
      const pool = eligiblePools[Math.floor(Math.random() * eligiblePools.length)] || ['cross_dissolve'];
      const pick = () => pool[Math.floor(Math.random() * pool.length)] || 'cross_dissolve';
      config.enabled = true;
      config.default_type = pick();
      const count = Math.max(0, Number(slideCount || 0) - 1);
      const nextPairs = {};
      for (let i = 0; i < count; i += 1) {
        nextPairs[String(i)] = { type: pick(), duration: Number(config.duration || 0.4) };
      }
      config.pairs = nextPairs;
      return config;
    }

    const VF_TRANSITION_DESCRIPTIONS = {
      auto: 'Auto (Inteligentny dobór bez AI) — lokalny silnik analizuje jasność, różnicę kadrów, gęstość tekstu i tempo lektora, dobierając optymalne przejście oraz czas dla każdej pary slajdów.',
      none: 'Brak (Hard Cut) — natychmiastowe, ostre cięcie bez nakładania.',
      cross_dissolve: 'Cross Dissolve — klasyczne, płynne przenikanie jednego slajdu w drugi.',
      dip_to_black: 'Dip to Black — szybkie ściemnienie do czerni i wyłonienie kolejnego slajdu.',
      dip_to_white: 'Dip to White — miękkie rozjaśnienie do bieli i płynne wyłonienie kolejnego slajdu.',
      brand_color_dip: 'Brand Color Dip — eleganckie przejście przez głęboki granat Learning OS.',
      additive_dissolve: 'Additive Dissolve — jasny błysk światła łączący dwa ujęcia.',
      luma_fade: 'Luma Fade — przenikanie oparte na jasności (najpierw jasne partie slajdu).',
      subtle_light_leak: 'Subtle Light Leak — delikatna smuga ciepłego światła przy zmianie slajdu.',
      smooth_push: 'Smooth Push — nowy slajd płynnie wypycha poprzedni w bok.',
      vertical_push: 'Vertical Push — dynamiczne wypchnięcie poprzedniego slajdu w górę.',
      slide_over: 'Slide Over — nowy slajd wsuwa się z prawej na lekko przyciemniony poprzedni.',
      uncover: 'Uncover / Pull Away — nowy slajd stoi stabilnie pod spodem, a stary płynnie odjeżdża.',
      parallax_slide: 'Parallax Slide — wielowarstwowe przesunięcie (tło wolniej, nowy slajd szybciej).',
      card_deck: 'Card Deck — stary slajd pomniejsza się do karty i odsuwa, wjeżdża kolejna karta.',
      squeeze_slide: 'Squeeze Slide — stary slajd zwęża się przy krawędzi, a nowy rozszerza z boku.',
      whip_pan: 'Whip Pan — dynamiczny szwenk kamery w bok z poziomym rozmyciem ruchu.',
      soft_linear_wipe: 'Soft Linear Wipe — czyste odsłonięcie nowego slajdu od lewej do prawej.',
      diagonal_soft_wipe: 'Diagonal Soft Wipe — płynne wycieranie po skosie 45°.',
      split_reveal: 'Split Reveal / Barn Doors — stary slajd rozsuwa się ze środka na boki.',
      radial_reveal: 'Radial / Iris Reveal — nowy slajd wyłania się ze środka jako rozszerzający się okrąg.',
      subtle_zoom_dissolve: 'Subtle Zoom Dissolve — delikatne zbliżenie z miękkim przenikaniem.',
      zoom_out_reveal: 'Zoom Out Reveal — stary slajd oddala się (100%→92%) i odsłania nowy.',
      blur_dissolve: 'Blur Dissolve — krótkie rozmycie podczas płynnej zmiany slajdu.',
      directional_blur: 'Directional Blur — kierunkowe rozmycie poziome przy gładkim przenikaniu.',
      micro_tilt: 'Micro-Tilt — subtelny dynamiczny przechył kadru 4° z lekkim zoomem.',
      clean_rgb_glitch: 'Clean RGB Glitch — krótkie, czyste rozwarstwienie kanałów RGB bez szumu.',
    };

    let vfPreviewShowBNext = true;
    let vfPreviewLoopTimer = null;
    let vfAutoPreviewIdx = 0;
    const VF_AUTO_DEMO_TYPES = ['subtle_zoom_dissolve', 'smooth_push', 'blur_dissolve', 'parallax_slide', 'radial_reveal'];

    function playVfTransitionPreview(forceType = null, forceDuration = null) {
      const slideA = document.getElementById('vf-tr-slide-a');
      const slideB = document.getElementById('vf-tr-slide-b');
      const descEl = document.getElementById('vf-tr-preview-desc');
      if (!slideA || !slideB) return;

      const cfg = window.vfSlideDeckTransitions || {};
      const type = forceType || (cfg.enabled === false ? 'none' : (cfg.default_type || 'cross_dissolve'));
      const animType = type === 'auto' ? VF_AUTO_DEMO_TYPES[vfAutoPreviewIdx++ % VF_AUTO_DEMO_TYPES.length] : type;
      const durSec = Math.max(0.2, Math.min(1.0, Number(forceDuration ?? cfg.duration ?? 0.4)));
      const durMs = Math.round(durSec * 1000);

      if (descEl) {
        descEl.textContent = VF_TRANSITION_DESCRIPTIONS[type] || VF_TRANSITION_DESCRIPTIONS.cross_dissolve;
      }

      slideA.getAnimations?.().forEach((a) => a.cancel());
      slideB.getAnimations?.().forEach((a) => a.cancel());

      const incoming = vfPreviewShowBNext ? slideB : slideA;
      const outgoing = vfPreviewShowBNext ? slideA : slideB;
      vfPreviewShowBNext = !vfPreviewShowBNext;

      outgoing.style.zIndex = '1';
      incoming.style.zIndex = '2';
      if (animType === 'uncover' || animType === 'zoom_out_reveal' || animType === 'split_reveal') {
        outgoing.style.zIndex = '3';
        incoming.style.zIndex = '1';
      }
      outgoing.style.opacity = '1';
      incoming.style.opacity = '1';
      outgoing.style.transform = 'none';
      incoming.style.transform = 'none';
      outgoing.style.filter = 'none';
      incoming.style.filter = 'none';
      outgoing.style.clipPath = 'none';
      incoming.style.clipPath = 'none';
      incoming.style.boxShadow = 'none';
      outgoing.style.transformOrigin = 'center center';
      incoming.style.transformOrigin = 'center center';

      if (animType === 'none') {
        outgoing.style.opacity = '0';
        return;
      }

      const timing = { duration: durMs, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' };
      const outMap = {
        cross_dissolve: [{ opacity: 1 }, { opacity: 0 }],
        dip_to_black: [{ opacity: 1, filter: 'brightness(1)' }, { opacity: 0, filter: 'brightness(0)', offset: 0.48 }, { opacity: 0 }],
        dip_to_white: [{ opacity: 1, filter: 'brightness(1)' }, { opacity: 0, filter: 'brightness(3.2)', offset: 0.48 }, { opacity: 0 }],
        brand_color_dip: [{ opacity: 1, filter: 'brightness(1) sepia(0.1)' }, { opacity: 0.08, filter: 'brightness(0.18) saturate(2)', offset: 0.48 }, { opacity: 0 }],
        additive_dissolve: [{ opacity: 1, filter: 'brightness(1)' }, { opacity: 0.7, filter: 'brightness(1.85)', offset: 0.45 }, { opacity: 0, filter: 'brightness(1)' }],
        luma_fade: [{ opacity: 1, filter: 'contrast(1)' }, { opacity: 0.4, filter: 'contrast(1.4) brightness(1.3)', offset: 0.5 }, { opacity: 0 }],
        subtle_light_leak: [{ opacity: 1, filter: 'brightness(1)' }, { opacity: 0.6, filter: 'brightness(1.5) sepia(0.45)', offset: 0.5 }, { opacity: 0 }],
        smooth_push: [{ transform: 'translateX(0%)' }, { transform: 'translateX(-100%)' }],
        vertical_push: [{ transform: 'translateY(0%)' }, { transform: 'translateY(-100%)' }],
        slide_over: [{ transform: 'scale(1)', opacity: 1 }, { transform: 'scale(0.95)', opacity: 0.25 }],
        uncover: [{ transform: 'translateX(0%)', opacity: 1 }, { transform: 'translateX(-100%)', opacity: 0.9 }],
        parallax_slide: [{ transform: 'translateX(0%)', opacity: 1 }, { transform: 'translateX(-35%)', opacity: 0.35 }],
        card_deck: [{ transform: 'scale(1) translateX(0%)', opacity: 1 }, { transform: 'scale(0.88) translateX(-110%)', opacity: 0.2 }],
        squeeze_slide: [{ transform: 'scaleX(1) translateX(0%)', opacity: 1 }, { transform: 'scaleX(0.08) translateX(-50%)', opacity: 0 }],
        whip_pan: [{ transform: 'translateX(0%)', filter: 'blur(0px)' }, { transform: 'translateX(-55%)', filter: 'blur(12px)', offset: 0.45 }, { transform: 'translateX(-110%)', filter: 'blur(0px)' }],
        soft_linear_wipe: [{ opacity: 1 }, { opacity: 1, offset: 0.99 }, { opacity: 0 }],
        diagonal_soft_wipe: [{ opacity: 1 }, { opacity: 1, offset: 0.99 }, { opacity: 0 }],
        split_reveal: [{ clipPath: 'inset(0 0 0 0)', opacity: 1 }, { clipPath: 'inset(0 50% 0 50%)', opacity: 0 }],
        radial_reveal: [{ opacity: 1 }, { opacity: 1, offset: 0.99 }, { opacity: 0 }],
        subtle_zoom_dissolve: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(1.09)' }],
        zoom_out_reveal: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(0.90)' }],
        blur_dissolve: [{ opacity: 1, filter: 'blur(0px)' }, { opacity: 0, filter: 'blur(10px)' }],
        directional_blur: [{ opacity: 1, filter: 'blur(0px)' }, { opacity: 0.35, filter: 'blur(14px)', offset: 0.5 }, { opacity: 0 }],
        micro_tilt: [{ opacity: 1, transform: 'rotate(0deg) scale(1)' }, { opacity: 0, transform: 'rotate(-4deg) scale(1.06)' }],
        clean_rgb_glitch: [{ opacity: 1, transform: 'translateX(0px)' }, { opacity: 0.7, transform: 'translateX(-5px)', filter: 'hue-rotate(30deg)', offset: 0.35 }, { opacity: 0, transform: 'translateX(4px)' }],
      };
      const inMap = {
        cross_dissolve: [{ opacity: 0 }, { opacity: 1 }],
        dip_to_black: [{ opacity: 0 }, { opacity: 0, filter: 'brightness(0)', offset: 0.52 }, { opacity: 1, filter: 'brightness(1)' }],
        dip_to_white: [{ opacity: 0 }, { opacity: 0, filter: 'brightness(3.2)', offset: 0.52 }, { opacity: 1, filter: 'brightness(1)' }],
        brand_color_dip: [{ opacity: 0 }, { opacity: 0.1, filter: 'brightness(0.25) saturate(1.8)', offset: 0.52 }, { opacity: 1, filter: 'brightness(1)' }],
        additive_dissolve: [{ opacity: 0, filter: 'brightness(1.85)' }, { opacity: 0.9, filter: 'brightness(1.55)', offset: 0.5 }, { opacity: 1, filter: 'brightness(1)' }],
        luma_fade: [{ opacity: 0, filter: 'brightness(1.6) contrast(1.5)' }, { opacity: 0.85, filter: 'brightness(1.2)', offset: 0.55 }, { opacity: 1, filter: 'brightness(1) contrast(1)' }],
        subtle_light_leak: [{ opacity: 0, filter: 'brightness(1.7) sepia(0.4)' }, { opacity: 1, filter: 'brightness(1)' }],
        smooth_push: [{ transform: 'translateX(100%)' }, { transform: 'translateX(0%)' }],
        vertical_push: [{ transform: 'translateY(100%)' }, { transform: 'translateY(0%)' }],
        slide_over: [{ transform: 'translateX(100%)', boxShadow: '-12px 0 24px rgba(0,0,0,0.75)' }, { transform: 'translateX(0%)', boxShadow: 'none' }],
        uncover: [{ opacity: 0.95, transform: 'scale(1)' }, { opacity: 1, transform: 'scale(1)' }],
        parallax_slide: [{ transform: 'translateX(100%)' }, { transform: 'translateX(0%)' }],
        card_deck: [{ transform: 'scale(0.90) translateX(100%)', opacity: 0.6 }, { transform: 'scale(1) translateX(0%)', opacity: 1 }],
        squeeze_slide: [{ transform: 'scaleX(0.08) translateX(50%)', opacity: 0.3 }, { transform: 'scaleX(1) translateX(0%)', opacity: 1 }],
        whip_pan: [{ transform: 'translateX(105%)', filter: 'blur(12px)' }, { transform: 'translateX(0%)', filter: 'blur(0px)' }],
        soft_linear_wipe: [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }],
        diagonal_soft_wipe: [{ clipPath: 'polygon(0 0, 0 0, 0 0)' }, { clipPath: 'polygon(0 0, 200% 0, 0 200%)' }],
        split_reveal: [{ opacity: 0.9, transform: 'scale(0.98)' }, { opacity: 1, transform: 'scale(1)' }],
        radial_reveal: [{ clipPath: 'circle(0% at 50% 50%)' }, { clipPath: 'circle(90% at 50% 50%)' }],
        subtle_zoom_dissolve: [{ opacity: 0, transform: 'scale(0.92)' }, { opacity: 1, transform: 'scale(1)' }],
        zoom_out_reveal: [{ opacity: 1, transform: 'scale(1)' }, { opacity: 1, transform: 'scale(1)' }],
        blur_dissolve: [{ opacity: 0, filter: 'blur(10px)' }, { opacity: 1, filter: 'blur(0px)' }],
        directional_blur: [{ opacity: 0, filter: 'blur(14px)' }, { opacity: 1, filter: 'blur(0px)' }],
        micro_tilt: [{ opacity: 0, transform: 'rotate(4deg) scale(1.06)' }, { opacity: 1, transform: 'rotate(0deg) scale(1)' }],
        clean_rgb_glitch: [{ opacity: 0, transform: 'translateX(5px)', filter: 'hue-rotate(-30deg)' }, { opacity: 0.9, transform: 'translateX(-2px)', offset: 0.6 }, { opacity: 1, transform: 'translateX(0px)', filter: 'none' }],
      };
      if (typeof outgoing.animate === 'function' && typeof incoming.animate === 'function') {
        outgoing.animate(outMap[animType] || outMap.cross_dissolve, timing);
        incoming.animate(inMap[animType] || inMap.cross_dissolve, timing);
      } else {
        outgoing.style.opacity = '0';
      }
    }

    window.vfSlideDeckTransitions = window.vfSlideDeckTransitions || {
      enabled: true,
      default_type: 'cross_dissolve',
      duration: 0.4,
      pairs: {},
    };

    function renderVfTransitionsCard() {
      const cfg = window.vfSlideDeckTransitions || { enabled: true, default_type: 'cross_dissolve', duration: 0.4, pairs: {} };
      window.vfSlideDeckTransitions = cfg;
      const enEl = document.getElementById('vf-tr-enabled');
      const defEl = document.getElementById('vf-tr-default');
      const durEl = document.getElementById('vf-tr-duration');
      const durVal = document.getElementById('vf-tr-duration-val');
      const slidesWrap = document.getElementById('vf-tr-slides-list');
      const pillsWrap = document.getElementById('vf-tr-quick-pills');
      const descEl = document.getElementById('vf-tr-preview-desc');

      const activeType = cfg.enabled === false ? 'none' : (cfg.default_type || 'cross_dissolve');
      if (enEl) enEl.checked = cfg.enabled !== false;
      if (defEl) {
        defEl.innerHTML = buildTransitionOptionsHtml(activeType, false);
        defEl.value = activeType;
      }
      const durNum = Number(cfg.duration || 0.4);
      if (durEl) durEl.value = String(durNum);
      if (durVal) durVal.textContent = `${durNum.toFixed(1)}s`;
      if (descEl) {
        descEl.textContent = VF_TRANSITION_DESCRIPTIONS[activeType] || VF_TRANSITION_DESCRIPTIONS.cross_dissolve;
      }
      if (pillsWrap) {
        const autoActive = activeType === 'auto';
        const autoBtn = `<button type="button" data-vf-tr-pill="auto" class="w-full sm:w-auto rounded-md border px-2.5 py-1 text-[11px] transition-colors ${autoActive ? 'border-cyan-400 bg-cyan-500/25 text-cyan-100 font-semibold shadow-sm' : 'border-cyan-400/40 bg-cyan-500/10 text-cyan-200 hover:bg-cyan-500/20 font-medium'}">✨ Auto (Inteligentny dobór)</button>`;
        const restPills = VF_TRANSITION_OPTIONS
          .filter(([v]) => v !== 'auto')
          .map(([v, l]) => {
            const isAct = activeType === v;
            return `<button type="button" data-vf-tr-pill="${v}" class="rounded-md border px-2 py-0.5 text-[10px] transition-colors ${isAct ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200 font-semibold' : 'hairline bg-surface/70 text-muted hover:text-ink hover:border-cyan-400/40'}">${l}</button>`;
          })
          .join('');
        pillsWrap.innerHTML = `<div class="w-full pb-1">${autoBtn}</div>${restPills}`;
      }

      if (slidesWrap) {
        const slides = Array.isArray(window.vfSlideDeckSlides) ? window.vfSlideDeckSlides : [];
        if (!slides.length) {
          slidesWrap.innerHTML = '<div class="rounded-lg border hairline bg-canvas/60 px-2.5 py-2 text-[11px] text-muted">Załaduj Slide Deck z Notebook Managera („1-Click do AI Video Factory”), aby wybierać slajdy i indywidualne przejścia między parami.</div>';
        } else {
          slidesWrap.innerHTML = slides.map((sl, idx) => {
            if (sl.selected === undefined) sl.selected = true;
            const pairCfg = cfg.pairs?.[String(idx)] || {};
            return `
              <div class="space-y-1">
                <label class="flex items-center gap-2 rounded-lg border hairline bg-canvas/80 px-2.5 py-1.5 text-xs text-ink cursor-pointer">
                  <input type="checkbox" data-vf-slide-select="${idx}" ${sl.selected ? 'checked' : ''} class="accent-cyan-400" />
                  <span class="truncate font-medium">${idx + 1}. ${escapeHtml(sl.title || `Slajd ${idx + 1}`)}</span>
                </label>
                ${idx < slides.length - 1 ? `
                  <div class="flex flex-wrap items-center gap-2 pl-4 text-[11px] text-cyan-200">
                    <span>Slajd ${idx + 1} [🔀 Przejście] Slajd ${idx + 2}</span>
                    <select data-vf-card-pair="${idx}" class="rounded border hairline bg-surface px-1.5 py-0.5 text-[11px] text-ink">
                      ${buildTransitionOptionsHtml(pairCfg.type || 'default', true)}
                    </select>
                  </div>
                ` : ''}
              </div>
            `;
          }).join('');
        }
      }
    }

    document.getElementById('vf-tr-enabled')?.addEventListener('change', (ev) => {
      window.vfSlideDeckTransitions.enabled = Boolean(ev.target.checked);
      renderVfTransitionsCard();
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-default')?.addEventListener('change', (ev) => {
      window.vfSlideDeckTransitions.default_type = ev.target.value;
      window.vfSlideDeckTransitions.enabled = ev.target.value !== 'none';
      renderVfTransitionsCard();
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-duration')?.addEventListener('input', (ev) => {
      window.vfSlideDeckTransitions.duration = Number(ev.target.value || 0.4);
      const dv = document.getElementById('vf-tr-duration-val');
      if (dv) dv.textContent = `${Number(ev.target.value || 0.4).toFixed(1)}s`;
    });
    document.getElementById('vf-tr-duration')?.addEventListener('change', () => {
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-play-preview')?.addEventListener('click', () => {
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-randomize')?.addEventListener('click', () => {
      const slideCount = Array.isArray(window.vfSlideDeckSlides) ? window.vfSlideDeckSlides.length : 4;
      randomizeCohesiveTransitions(window.vfSlideDeckTransitions, slideCount);
      renderVfTransitionsCard();
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-quick-pills')?.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-vf-tr-pill]');
      if (!btn) return;
      const val = btn.dataset.vfTrPill;
      window.vfSlideDeckTransitions.default_type = val;
      window.vfSlideDeckTransitions.enabled = val !== 'none';
      renderVfTransitionsCard();
      playVfTransitionPreview();
    });
    document.getElementById('vf-tr-preview-loop')?.addEventListener('change', (ev) => {
      if (vfPreviewLoopTimer) {
        clearInterval(vfPreviewLoopTimer);
        vfPreviewLoopTimer = null;
      }
      if (ev.target.checked) {
        playVfTransitionPreview();
        const durMs = Math.round(Number(window.vfSlideDeckTransitions?.duration || 0.4) * 1000);
        vfPreviewLoopTimer = setInterval(() => playVfTransitionPreview(), Math.max(1300, durMs + 750));
      }
    });
    document.getElementById('vf-tr-slides-list')?.addEventListener('change', (ev) => {
      const chk = ev.target.closest('[data-vf-slide-select]');
      if (chk && Array.isArray(window.vfSlideDeckSlides)) {
        const i = Number(chk.dataset.vfSlideSelect);
        if (window.vfSlideDeckSlides[i]) window.vfSlideDeckSlides[i].selected = chk.checked;
        return;
      }
      const pairSel = ev.target.closest('[data-vf-card-pair]');
      if (pairSel) {
        const i = String(pairSel.dataset.vfCardPair);
        const cur = window.vfSlideDeckTransitions.pairs?.[i] || {};
        window.vfSlideDeckTransitions.pairs = {
          ...(window.vfSlideDeckTransitions.pairs || {}),
          [i]: { type: pairSel.value, duration: Number(cur.duration || window.vfSlideDeckTransitions.duration || 0.4) },
        };
        const previewType = pairSel.value === 'default' ? null : pairSel.value;
        playVfTransitionPreview(previewType, Number(cur.duration || window.vfSlideDeckTransitions.duration || 0.4));
      }
    });
    renderVfTransitionsCard();

    document.getElementById('vf-transition-edit')?.addEventListener('change', (ev) => {
      if (!window.vfSlideDeckTransitions) return;
      window.vfSlideDeckTransitions.default_type = ev.target.value;
      window.vfSlideDeckTransitions.enabled = ev.target.value !== 'none';
      const meta = document.getElementById('vf-remix-source-meta');
      if (meta) meta.textContent = meta.textContent.replace(/przejście: [^)]+/, `przejście: ${ev.target.value === 'none' ? 'Hard Cut' : ev.target.value}`);
    });
    document.getElementById('vf-transition-pairs')?.addEventListener('change', (ev) => {
      const el=ev.target; if(!window.vfSlideDeckTransitions) return;
      const typeEl=el.closest('[data-vf-tr-pair]'); const durEl=el.closest('[data-vf-tr-duration]');
      const index=(typeEl||durEl)?.dataset.vfTrPair ?? (typeEl||durEl)?.dataset.vfTrDuration; if(index===undefined) return;
      const old=window.vfSlideDeckTransitions.pairs?.[String(index)]||{};
      window.vfSlideDeckTransitions.pairs={...(window.vfSlideDeckTransitions.pairs||{}),[String(index)]:{type:typeEl?.value||old.type||'default',duration:Number(durEl?.value||old.duration||window.vfSlideDeckTransitions.duration||0.4)}};
    });

