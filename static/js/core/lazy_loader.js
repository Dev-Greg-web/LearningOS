// Leniwe ładowanie skryptów modułów Learning OS na żądanie (z cache w pamięci)
(function () {
  const _loadedScripts = new Set();
  const _inflightScripts = new Map();
  const _initializedModules = new Set();

  const MODULE_SCRIPTS = {
    'video-factory': [
      '/static/js/vf/project_sources.js',
      '/static/js/vf/styles_config.js',
      '/static/js/vf/voices.js',
      '/static/js/vf/voices_actions.js',
      '/static/js/vf/comic_cast.js',
      '/static/js/vf/transitions.js',
      '/static/js/vf/music_audio.js',
      '/static/js/vf/subtitles_presets.js',
      '/static/js/vf/subtitles_spline.js',
      '/static/js/vf/subtitles_controls.js',
      '/static/js/vf/subtitles_preview.js',
      '/static/js/vf/subtitles_init.js',
      '/static/js/vf/gallery_settings.js',
      '/static/js/vf/elevenlabs_settings.js',
    ],
    'desk-dash': ['/static/js/modules/desk_dash.js'],
    'canva-bulk': ['/static/js/modules/canva_bulk.js'],
    fiszki: [
      '/static/js/modules/fiszki_csv.js',
      '/static/js/modules/fiszki_history.js',
      '/static/js/modules/fiszki_engine.js',
      '/static/js/modules/fiszki_tts.js',
      '/static/js/modules/fiszki_decks_ui.js',
      '/static/js/modules/fiszki_shock_ui.js',
      '/static/js/modules/fiszki_ui.js',
    ],
    'notebook-manager': [
        '/static/js/nm/task_status.js',
      '/static/js/nm/viewer_audio_video.js',
      '/static/js/nm/viewer_timeline_quiz.js',
      '/static/js/nm/viewer_slide_deck.js',
      '/static/js/nm/viewer_infographic_report.js',
      '/static/js/nm/viewer_comic.js',
      '/static/js/nm/artifact_viewers.js',
      '/static/js/nm/state.js',
      '/static/js/nm/workspace.js?v=1',
        '/static/js/nm/workspace_sources.js',
        '/static/js/nm/workspace_chat.js',
        '/static/js/nm/workspace_artifacts.js',
      '/static/js/nm/mindmap_v2.js?v=1',
      '/static/js/nm/studio_config.js',
        '/static/js/nm/studio_config_helpers.js',
        '/static/js/nm/studio_config_modal.js',
      '/static/js/nm/studio_events.js',
        '/static/js/nm/studio_events_workspace.js',
      '/static/js/nm/node_actions.js',
      ].map(src => src.split('?')[0] + '?v=' + (window.NM_ASSET_VERSION || '2')),
    'book-reader': [
      '/static/js/reader/pdf_bridge.js?v=9',
      '/static/js/reader/book_touch_gestures.js?v=1',
      '/static/js/reader/page_flip_3d.js?v=11',
      '/static/js/reader/book_reader_resize.js?v=1',
      '/static/js/reader/second_brain_md.js?v=1',
      '/static/js/reader/book_quick_capture.js?v=2',
      '/static/js/reader/notes_panel.js?v=8',
      '/static/js/reader/book_library.js?v=16',
      '/static/js/reader/book_reader_progress.js?v=1',
      '/static/js/reader/book_reader.js?v=13',
    ],
  };

  function loadScriptOnce(src) {
    if (_loadedScripts.has(src)) return Promise.resolve();
    if (_inflightScripts.has(src)) return _inflightScripts.get(src);

    const promise = new Promise((resolve, reject) => {
      const el = document.createElement('script');
      el.src = src;
      el.async = false;
      el.onload = () => {
        _loadedScripts.add(src);
        _inflightScripts.delete(src);
        if (src.endsWith('/static/js/vf/project_sources.js') && typeof window.__safeLoadHealth === 'function') {
          window.loadHealth = window.__safeLoadHealth;
        }
        resolve();
      };
      el.onerror = () => {
        _inflightScripts.delete(src);
        reject(new Error(`Nie udało się załadować skryptu: ${src}`));
      };
      document.body.appendChild(el);
    });
    _inflightScripts.set(src, promise);
    return promise;
  }

  async function ensureModuleLoaded(moduleId) {
    const scripts = MODULE_SCRIPTS[moduleId];
    if (!scripts || scripts.length === 0) return;
    // Ładowanie sekwencyjne zachowuje kolejność zależności między plikami modułu
    for (const src of scripts) {
      await loadScriptOnce(src);
    }
    if (!_initializedModules.has(moduleId)) {
      _initializedModules.add(moduleId);
      if (moduleId === 'video-factory' && typeof window.initVideoFactoryModule === 'function') {
        window.initVideoFactoryModule();
      }
    }
  }

  window.loadScriptOnce = loadScriptOnce;
  window.ensureModuleLoaded = ensureModuleLoaded;
})();
