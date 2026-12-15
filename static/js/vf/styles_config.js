    const NLM_STYLES = [
      { id: 'casino_emerald_gold', name: 'Kasyno / Emerald & Gold', desc: 'Luksusowe ciemnoszmaragdowe tło, złote linie i elegancka typografia szeryfowa.', svg: 'emerald' },
      { id: 'cyber_tech_neon', name: 'Cyber Tech / Neon Dark', desc: 'Ciemne tło HUD, świecące linie cyjanu i neonowego fioletu.', svg: 'cyber' },
      { id: 'minimalist_apple', name: 'Minimalist Apple / White', desc: 'Czysta biel, dużo przestrzeni, duże liczby KPI i grafitowa precyzja.', svg: 'apple' },
      { id: 'financial_times', name: 'Financial Times / Editorial', desc: 'Kremowy papier redakcyjny, granatowe nagłówki i wykresy w bordo.', svg: 'ft' },
      { id: 'blueprint_engineering', name: 'Blueprint / Engineering', desc: 'Techniczny granat z białą siatką milimetrową i schematami blokowymi.', svg: 'blueprint' },
      { id: 'executive_corporate', name: 'Executive / Navy', desc: 'Biznesowy granat ze stalowym błękitem oraz kartami raportowymi KPI.', svg: 'executive' },
      { id: 'youtube_noir', name: 'YouTube Doc / Noir', desc: 'Kinowy czarny kontrast z ostrymi czerwonymi akcentami dokumentalnymi.', svg: 'noir' },
      { id: 'warm_academic', name: 'Warm Academic / Notion', desc: 'Ciepły beż z czytelnymi ramkami callout i uporządkowanymi notatkami.', svg: 'academic' },
      { id: 'vibrant_startup', name: 'Vibrant Startup / SaaS', desc: 'Energiczny gradient indygo-pomarańcz z nowoczesnymi kartami produktowymi.', svg: 'saas' },
      { id: 'dark_obsidian', name: 'Dark Obsidian / Mono', desc: 'Matowy antracyt, monochromatyczne srebro i minimalistyczne wykresy.', svg: 'obsidian' },
      { id: 'nlm_kawaii', name: 'Kawaii', desc: 'Pastelowa słodka ilustracja chibi z grubym obrysem, gwiazdkami i chmurkami.', svg: 'kawaii' },
      { id: 'nlm_clay', name: 'Clay', desc: 'Trójwymiarowe figurki lepione z matowej plasteliny w ciepłym świetle studyjnym.', svg: 'clay' },
      { id: 'nlm_sketch_note', name: 'Sketch Note', desc: 'Odręczne rysunki czarnym pisakiem na białym papierze ze strzałkami procesu.', svg: 'sketch' },
      { id: 'nlm_anime', name: 'Anime', desc: 'Dynamiczny cel-shading anime z liniami prędkości i wysokim kontrastem akcji.', svg: 'anime' },
      { id: 'nlm_editorial', name: 'Editorial', desc: 'Subtelna ilustracja prasowa piórkiem i delikatną błękitną akwarelą.', svg: 'editorial' },
      { id: 'nlm_instructional', name: 'Instructional', desc: 'Dwupanelowe kadry krok po kroku w wyrazistych czarnych ramkach komiksowych.', svg: 'instructional' },
      { id: 'nlm_bento_grid', name: 'Bento Grid', desc: 'Modułowe półprzezroczyste kafelki 3D z niebieskimi ikonami wektorowymi.', svg: 'bento' },
      { id: 'nlm_bricks', name: 'Bricks', desc: 'Kolorowe modele zbudowane z klocków konstrukcyjnych na czystym białym tle.', svg: 'bricks' },
      { id: 'nlm_scientific', name: 'Scientific', desc: 'Precyzyjne przekroje naukowo-techniczne z cienkimi liniami konturowymi.', svg: 'scientific' },
      { id: 'nlm_professional', name: 'Professional', desc: 'Minimalistyczny ciepły krem kości słoniowej z wyważoną geometrią biznesową.', svg: 'professional' },
      { id: 'nlm_classic', name: 'Classic', desc: 'Ponadczasowa biel z klasycznym granatem i szeryfową hierarchią slajdów.', svg: 'classic' },
      { id: 'nlm_whiteboard', name: 'Whiteboard', desc: 'Gładka biała tablica z mapami myśli i wykresami rysowanymi markerem.', svg: 'whiteboard' },
      { id: 'nlm_watercolor', name: 'Watercolor', desc: 'Miękkie akwarele błękitu i ochry rozmywające się na papierze bawełnianym.', svg: 'watercolor' },
      { id: 'nlm_retro_print', name: 'Retro Print', desc: 'Plakatowy druk risograph lat 70. z rastrem i palonym pomarańczem.', svg: 'retro' },
      { id: 'nlm_heritage', name: 'Heritage', desc: 'Archiwalny pergamin w sepii z grawerowanymi ramkami historycznymi.', svg: 'heritage' },
      { id: 'nlm_paper_craft', name: 'Paper-craft', desc: 'Wielowarstwowa wycinanka kartonowa 3D z realistycznymi miękkimi cieniami.', svg: 'papercraft' },
    ];

    function renderStylePreviewSvg(st, isLarge = false) {
      const h = isLarge ? 'h-full w-full' : 'h-16 w-full';
      const svgMap = {
        kawaii: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FFFDF9"/><circle cx="26" cy="22" r="5" fill="#FBCFE8" stroke="#1E293B" stroke-width="1.5"/><path d="M92 18l2 4 4 1-3 3 1 4-4-2-4 2 1-4-3-3 4-1z" fill="#FDE047" stroke="#1E293B" stroke-width="1.2"/><ellipse cx="60" cy="40" rx="14" ry="20" fill="#A7F3D0" stroke="#1E293B" stroke-width="2"/><path d="M48 48l-8 8h10zM72 48l8 8H70z" fill="#DDD6FE" stroke="#1E293B" stroke-width="1.8"/><path d="M52 24c4-6 12-6 16 0z" fill="#FBCFE8" stroke="#1E293B" stroke-width="1.8"/><circle cx="56" cy="39" r="1.8" fill="#1E293B"/><circle cx="64" cy="39" r="1.8" fill="#1E293B"/><path d="M58 43q2 2.5 4 0" fill="none" stroke="#1E293B" stroke-width="1.5" stroke-linecap="round"/></svg>`,
        clay: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><defs><radialGradient id="clayBg" cx="50%" cy="40%"><stop offset="0%" stop-color="#D8C7AE"/><stop offset="100%" stop-color="#B39B7D"/></radialGradient></defs><rect width="120" height="72" fill="url(#clayBg)"/><ellipse cx="62" cy="60" rx="22" ry="5" fill="#7C6851" opacity="0.45"/><path d="M48 44c0-18 6-28 12-30 6 2 12 12 12 30v10H48z" fill="#2563EB"/><path d="M52 22c3-6 13-6 16 0z" fill="#DC2626"/><circle cx="60" cy="33" r="6" fill="#E5E7EB"/><circle cx="60" cy="33" r="3.2" fill="#1E3A8A"/><path d="M48 46l-7 10h8zM72 46l7 10h-8z" fill="#DC2626"/></svg>`,
        sketch: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FFFFFF"/><g stroke="#111827" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M44 48L72 20c5-5 12-6 14-4 2 2 1 9-4 14L54 58z"/><circle cx="68" cy="32" r="4"/><path d="M44 48l-8 10 10-8M36 32q8-6 18-3M76 50q8-4 14-12M26 52c4-4 8-2 10-7"/></g></svg>`,
        anime: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#0F172A"/><g stroke="#38BDF8" stroke-width="1.2" opacity="0.65"><line x1="0" y1="10" x2="120" y2="34"/><line x1="0" y1="62" x2="120" y2="38"/><line x1="20" y1="0" x2="90" y2="72"/></g><polygon points="22,60 44,44 54,54" fill="#38BDF8"/><polygon points="36,48 92,16 74,46" fill="#2563EB" stroke="#F8FAFC" stroke-width="1.5"/><polygon points="56,36 86,20 72,40" fill="#F97316"/></svg>`,
        editorial: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#E0F2FE"/><circle cx="88" cy="24" r="14" fill="#FAF6F0" opacity="0.85"/><path d="M22 62l12-10h52l12 10" fill="none" stroke="#92400E" stroke-width="2"/><path d="M52 52V28c0-10 4-16 8-18 4 2 8 8 8 18v24z" fill="#FBBF24" stroke="#334155" stroke-width="1.4"/><path d="M52 28h16v24H52z" fill="#EF4444" opacity="0.65"/></svg>`,
        instructional: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#E2E8F0"/><rect x="10" y="10" width="48" height="52" fill="#CBD5E1" stroke="#111827" stroke-width="2"/><rect x="62" y="10" width="48" height="52" fill="#7DD3FC" stroke="#111827" stroke-width="2"/><rect x="28" y="24" width="12" height="28" rx="4" fill="#2563EB" stroke="#111827" stroke-width="1.4"/><polygon points="28,26 34,15 40,26" fill="#DC2626" stroke="#111827" stroke-width="1.2"/><rect x="78" y="18" width="11" height="24" rx="4" fill="#2563EB" stroke="#111827" stroke-width="1.4" transform="rotate(15 84 30)"/><path d="M74 52q10-8 16 0" stroke="#FFFFFF" stroke-width="3" fill="none"/></svg>`,
        bento: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#CBD5E1"/><rect x="10" y="10" width="60" height="52" rx="8" fill="#F8FAFC" opacity="0.92"/><rect x="76" y="10" width="34" height="23" rx="6" fill="#F8FAFC" opacity="0.92"/><rect x="76" y="39" width="34" height="23" rx="6" fill="#F8FAFC" opacity="0.92"/><path d="M30 46l18-18c4-4 9-4 10-3 1 1 1 6-3 10L37 53z" fill="#2563EB"/><circle cx="93" cy="21" r="6" fill="#2563EB"/><line x1="84" y1="47" x2="102" y2="47" stroke="#2563EB" stroke-width="2.5"/><line x1="84" y1="53" x2="98" y2="53" stroke="#38BDF8" stroke-width="2.5"/></svg>`,
        bricks: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F8FAFC"/><ellipse cx="60" cy="60" rx="22" ry="4" fill="#CBD5E1"/><rect x="52" y="16" width="16" height="10" fill="#DC2626"/><rect x="48" y="26" width="24" height="10" fill="#2563EB"/><rect x="48" y="36" width="24" height="8" fill="#FACC15"/><rect x="48" y="44" width="24" height="10" fill="#2563EB"/><rect x="40" y="46" width="8" height="12" fill="#DC2626"/><rect x="72" y="46" width="8" height="12" fill="#DC2626"/></svg>`,
        scientific: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FFFFFF"/><path d="M50 56V26c0-10 5-18 10-20 5 2 10 10 10 20v30z" fill="#E2E8F0" stroke="#1E293B" stroke-width="1.4"/><rect x="57" y="14" width="6" height="22" fill="#EA580C" opacity="0.85"/><rect x="55" y="38" width="10" height="14" fill="#2563EB" opacity="0.8"/><line x1="34" y1="28" x2="54" y2="28" stroke="#475569" stroke-width="1" stroke-dasharray="2 2"/><line x1="68" y1="44" x2="88" y2="44" stroke="#475569" stroke-width="1" stroke-dasharray="2 2"/></svg>`,
        professional: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F5F0E1"/><circle cx="96" cy="18" r="14" fill="#E07A5F" opacity="0.25"/><rect x="14" y="18" width="46" height="6" rx="2" fill="#334155"/><rect x="14" y="30" width="32" height="3" rx="1.5" fill="#64748B"/><rect x="14" y="42" width="26" height="16" rx="3" fill="#FFFFFF" stroke="#CBD5E1"/><rect x="46" y="42" width="26" height="16" rx="3" fill="#FFFFFF" stroke="#CBD5E1"/><rect x="78" y="42" width="26" height="16" rx="3" fill="#334155"/></svg>`,
        classic: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FFFFFF"/><rect x="0" y="0" width="120" height="8" fill="#1E3A8A"/><rect x="14" y="18" width="52" height="6" fill="#1F2937"/><rect x="14" y="30" width="40" height="3" fill="#9CA3AF"/><rect x="14" y="38" width="34" height="3" fill="#9CA3AF"/><rect x="72" y="44" width="8" height="16" fill="#93C5FD"/><rect x="84" y="34" width="8" height="26" fill="#3B82F6"/><rect x="96" y="24" width="8" height="36" fill="#1E3A8A"/></svg>`,
        whiteboard: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F8FAFC"/><rect x="4" y="4" width="112" height="64" rx="4" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/><circle cx="34" cy="36" r="14" fill="none" stroke="#2563EB" stroke-width="2.2"/><path d="M34 36V22M34 36l10 9" stroke="#EF4444" stroke-width="2.2"/><path d="M56 26h42M56 38h30M56 50q14-6 36 0" stroke="#16A34A" stroke-width="2.2" fill="none" stroke-linecap="round"/></svg>`,
        watercolor: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FCF9F2"/><circle cx="42" cy="36" r="24" fill="#93C5FD" opacity="0.55"/><circle cx="72" cy="30" r="22" fill="#A7F3D0" opacity="0.55"/><circle cx="68" cy="48" r="18" fill="#FDE68A" opacity="0.6"/><path d="M18 52q24-14 48 0t36-8" fill="none" stroke="#1E40AF" stroke-width="1.5" opacity="0.65"/></svg>`,
        retro: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F4ECD8"/><circle cx="78" cy="34" r="20" fill="#EA580C" opacity="0.88"/><rect x="14" y="18" width="44" height="36" fill="#0D9488" opacity="0.88"/><circle cx="28" cy="30" r="3" fill="#F4ECD8"/><circle cx="38" cy="30" r="3" fill="#F4ECD8"/><rect x="20" y="42" width="32" height="4" fill="#1F2937"/></svg>`,
        heritage: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#EFE6D5"/><rect x="8" y="8" width="104" height="56" fill="none" stroke="#785A3C" stroke-width="1.4"/><rect x="11" y="11" width="98" height="50" fill="none" stroke="#785A3C" stroke-width="0.7"/><circle cx="38" cy="36" r="14" fill="none" stroke="#4A3520" stroke-width="1.4"/><path d="M24 36h28M38 22v28" stroke="#4A3520" stroke-width="0.9"/><rect x="62" y="24" width="38" height="4" fill="#4A3520"/><rect x="62" y="34" width="30" height="2.5" fill="#785A3C"/><rect x="62" y="42" width="34" height="2.5" fill="#785A3C"/></svg>`,
        papercraft: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F4F1DE"/><path d="M0 44q35-14 64 0t56-8v36H0z" fill="#81B29A"/><path d="M0 54q40-12 76 4t44-6v20H0z" fill="#E07A5F"/><circle cx="88" cy="22" r="10" fill="#F2CC8F"/></svg>`,
        emerald: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#0D2B1D"/><rect x="8" y="8" width="104" height="56" rx="4" fill="none" stroke="#D4AF37" stroke-width="1.2"/><rect x="16" y="18" width="44" height="5" fill="#D4AF37"/><rect x="16" y="30" width="36" height="24" rx="3" fill="#133D29" stroke="#D4AF37" stroke-width="0.8"/><path d="M64 50l14-14 10 8 16-18" fill="none" stroke="#D4AF37" stroke-width="2.2"/></svg>`,
        cyber: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#0A0E17"/><circle cx="84" cy="36" r="18" fill="none" stroke="#22D3EE" stroke-width="1.5" stroke-dasharray="6 3"/><circle cx="84" cy="36" r="10" fill="none" stroke="#A855F7" stroke-width="1.5"/><rect x="14" y="18" width="42" height="5" fill="#22D3EE"/><rect x="14" y="30" width="30" height="3" fill="#A855F7"/><rect x="14" y="42" width="36" height="14" rx="2" fill="#111827" stroke="#22D3EE" stroke-width="0.8"/></svg>`,
        apple: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F8FAFC"/><rect x="14" y="18" width="48" height="8" rx="2" fill="#0F172A"/><rect x="14" y="34" width="36" height="4" rx="2" fill="#94A3B8"/><rect x="74" y="18" width="32" height="36" rx="6" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/><circle cx="90" cy="36" r="9" fill="#0F172A"/></svg>`,
        ft: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#FFF1E5"/><line x1="12" y1="14" x2="108" y2="14" stroke="#990F3D" stroke-width="2"/><rect x="14" y="22" width="48" height="5" fill="#1E293B"/><path d="M16 54l18-12 18 6 22-18 28 4" fill="none" stroke="#990F3D" stroke-width="2.2"/></svg>`,
        blueprint: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#0F2942"/><g stroke="#FFFFFF" stroke-width="0.4" opacity="0.2"><line x1="0" y1="18" x2="120" y2="18"/><line x1="0" y1="36" x2="120" y2="36"/><line x1="0" y1="54" x2="120" y2="54"/><line x1="30" y1="0" x2="30" y2="72"/><line x1="60" y1="0" x2="60" y2="72"/><line x1="90" y1="0" x2="90" y2="72"/></g><rect x="18" y="20" width="34" height="32" fill="none" stroke="#FFFFFF" stroke-width="1.4"/><circle cx="84" cy="36" r="14" fill="none" stroke="#38BDF8" stroke-width="1.5"/><line x1="52" y1="36" x2="70" y2="36" stroke="#38BDF8" stroke-width="1.4"/></svg>`,
        executive: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#102A43"/><rect x="14" y="14" width="52" height="5" fill="#F8FAFC"/><rect x="14" y="28" width="28" height="28" rx="4" fill="#1E3A5F" stroke="#38BDF8"/><rect x="48" y="28" width="28" height="28" rx="4" fill="#1E3A5F"/><rect x="82" y="28" width="24" height="28" rx="4" fill="#38BDF8" opacity="0.85"/></svg>`,
        noir: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#09090B"/><rect x="14" y="18" width="54" height="7" fill="#FFFFFF"/><rect x="14" y="30" width="28" height="3" fill="#EF4444"/><rect x="76" y="18" width="30" height="36" fill="#18181B" stroke="#EF4444" stroke-width="1.5"/></svg>`,
        academic: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#F7F5F0"/><rect x="14" y="14" width="92" height="18" rx="4" fill="#FEF3C7" stroke="#D97706" stroke-width="1"/><rect x="22" y="21" width="48" height="4" fill="#2F2F2F"/><rect x="14" y="40" width="42" height="18" rx="4" fill="#FFFFFF" stroke="#E5E7EB"/><rect x="64" y="40" width="42" height="18" rx="4" fill="#FFFFFF" stroke="#E5E7EB"/></svg>`,
        saas: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="saasBg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#312E81"/><stop offset="100%" stop-color="#9A3412"/></linearGradient></defs><rect width="120" height="72" fill="url(#saasBg)"/><rect x="14" y="16" width="52" height="40" rx="6" fill="#FFFFFF" opacity="0.16"/><rect x="72" y="16" width="34" height="18" rx="5" fill="#F97316"/><rect x="72" y="38" width="34" height="18" rx="5" fill="#6366F1"/></svg>`,
        obsidian: `<svg viewBox="0 0 120 72" class="${h}" xmlns="http://www.w3.org/2000/svg"><rect width="120" height="72" fill="#121212"/><rect x="16" y="18" width="44" height="6" fill="#FFFFFF"/><rect x="16" y="30" width="30" height="3" fill="#64748B"/><polyline points="16,54 44,40 72,46 102,24" fill="none" stroke="#CBD5E1" stroke-width="2"/></svg>`,
      };
      return svgMap[st.svg] || svgMap.classic;
    }

    state.selectedNlmStyleId = 'casino_emerald_gold';

    function renderNlmStyleGallery() {
      const grid = document.getElementById('nlm-styles-grid');
      const label = document.getElementById('nlm-selected-style-label');
      const activePreview = document.getElementById('active-style-preview');
      if (!grid) return;
      grid.innerHTML = '';

      NLM_STYLES.forEach((st) => {
        const active = st.id === state.selectedNlmStyleId;
        if (active && label) label.textContent = st.name;
        if (active && activePreview) {
          activePreview.innerHTML = `
            <div class="w-28 h-16 shrink-0 rounded-lg overflow-hidden border hairline shadow-sm">
              ${renderStylePreviewSvg(st, true)}
            </div>
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex items-center gap-2">
                <span class="text-xs font-bold text-ink">${escapeHtml(st.name)}</span>
                <span class="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">Aktywny preset</span>
              </div>
              <p class="text-[11px] text-muted leading-snug">${escapeHtml(st.desc)}</p>
            </div>
          `;
        }

        const card = document.createElement('button');
        card.type = 'button';
        card.dataset.nlmStyle = st.id;
        card.className = active
          ? 'group text-left rounded-xl border-2 border-amber-400 bg-canvas p-1.5 shadow-md transition-all'
          : 'group text-left rounded-xl border hairline bg-canvas/70 p-1.5 hover:border-amber-400/60 hover:-translate-y-0.5 transition-all';

        card.innerHTML = `
          <div class="w-full rounded-lg overflow-hidden border border-black/20">
            ${renderStylePreviewSvg(st, false)}
          </div>
          <div class="mt-1.5 px-0.5">
            <div class="text-[11px] font-semibold text-ink truncate">${escapeHtml(st.name)}</div>
            <div class="text-[9px] text-muted truncate">${escapeHtml(st.desc)}</div>
          </div>
        `;

        card.addEventListener('click', () => {
          state.selectedNlmStyleId = st.id;
          renderNlmStyleGallery();
        });
        grid.appendChild(card);
      });
    }

    renderNlmStyleGallery();

    document.getElementById('extract-brief-btn')?.addEventListener('click', async () => {
      const btn = document.getElementById('extract-brief-btn');
      const statusEl = document.getElementById('brief-status');
      const briefEl = document.getElementById('nlmBriefText');
      const useExisting = document.getElementById('use-existing-notebook')?.checked;
      const selNotebook = document.getElementById('existingNotebook');
      const selectedOpt = selNotebook?.selectedOptions?.[0];
      const notebookUrl = useExisting ? (selectedOpt?.value || '').trim() : '';
      const notebookTitle = useExisting ? (selectedOpt?.dataset?.title || selectedOpt?.textContent || '').trim() : '';
      const firstTopic = getParsedTopics()[0] || '';

      if (!notebookUrl && (!notebookTitle || notebookTitle.startsWith('--')) && !firstTopic) {
        statusEl.className = 'text-[11px] text-red-400';
        statusEl.textContent = 'Wybierz notatnik albo wpisz temat powyżej.';
        return;
      }

      btn.disabled = true;
      statusEl.className = 'text-[11px] text-amber-300';
      statusEl.textContent = 'Łączenie z NotebookLM i wyciąganie esencji...';
      try {
        const res = await fetch('/api/notebooklm/extract-brief', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            notebook_url: notebookUrl || null,
            notebook_title: (notebookTitle && !notebookTitle.startsWith('--')) ? notebookTitle : null,
            topic: firstTopic || null,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Błąd pobierania esencji.');
        briefEl.value = data.brief || '';
        statusEl.className = 'text-[11px] text-emerald-400';
        statusEl.textContent = `Gotowe (${(data.brief || '').length} znaków) — możesz edytować plan poniżej.`;
      } catch (err) {
        statusEl.className = 'text-[11px] text-red-400';
        statusEl.textContent = `Błąd: ${err.message}`;
      } finally {
        btn.disabled = false;
      }
    });

    // Muzyka i VoiceStudio
    async function loadMusicAndConfig() {
      try {
        const [mRes, cRes] = await Promise.all([fetch('/api/music'), fetch('/api/config')]);
        const mData = await mRes.json();
        const cfg = await cRes.json();
        state.config = cfg;

        const sel = document.getElementById('music-select');
        sel.innerHTML = '<option value="">Bez podkładu</option>';
        (mData.tracks || []).forEach((t) => {
          const opt = document.createElement('option');
          opt.value = t.filename;
          opt.textContent = t.filename;
          sel.appendChild(opt);
        });

        const vs = cfg.audio?.voicestudio || {};
        if (vs.mode) document.getElementById('vs-mode').value = vs.mode;
        if (vs.voice && vs.voice !== 'pl_default') {
          document.getElementById('vs-voice').value = vs.voice;
          state.selectedVoice = vs.voice;
          const badge = document.getElementById('vs-summary-voice');
          if (badge) badge.textContent = vs.voice;
        }
        if (vs.speed) document.getElementById('vs-speed').value = vs.speed;
        if (vs.api_url) document.getElementById('vs-url').value = vs.api_url;
      } catch {
        // cichy fallback
      }
    }

    // Biblioteka głosów ElevenLabs-style (VoiceStudio)
