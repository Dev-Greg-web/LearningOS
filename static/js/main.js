var loadHealth = window.loadHealth || async function loadHealthFallback() {
  if (typeof window.__safeLoadHealth === 'function') {
    return window.__safeLoadHealth();
  }
  return null;
};
window.loadHealth = loadHealth;
    
    document.getElementById('nm-node-to-quiz-btn')?.addEventListener('click', () => runNmBranchStudy('quiz'));

    // Obsługa powrotu z Canva OAuth (?canva=connected / ?canva_error=...)
    (function handleCanvaOAuthQuery() {
      const qs = new URLSearchParams(window.location.search);
      const canvaOk = qs.get('canva');
      const canvaErr = qs.get('canva_error');
      if (canvaOk === 'connected' || canvaErr) {
        switchView('settings');
        const alertEl = document.getElementById('canva-oauth-alert');
        if (alertEl) {
          if (canvaErr) {
            alertEl.textContent = canvaErr;
            alertEl.className = 'rounded-lg border border-red-400/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300';
          } else {
            alertEl.textContent = 'Pomyślnie połączono z kontem Canva (OAuth 2.0 PKCE)!';
            alertEl.className = 'rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-300';
          }
          alertEl.classList.remove('hidden');
        }
        window.history.replaceState({}, document.title, window.location.pathname);
      } else {
        switchOsModule('home');
      }
    })();

    // Inicjalizacja lekkiego rdzenia (ciężkie moduły i ich endpointy ładują się na żądanie)
    window.initVideoFactoryModule = function initVideoFactoryModule() {
      if (window.__vfInitialized) return;
      window.__vfInitialized = true;
      Promise.all([
        typeof loadEngines === 'function' ? loadEngines() : Promise.resolve(),
        typeof loadMusicAndConfig === 'function'
          ? loadMusicAndConfig().then(() => (typeof loadVoiceStudioSelect === 'function' ? loadVoiceStudioSelect() : null))
          : Promise.resolve(),
        typeof loadVoices === 'function' ? loadVoices() : Promise.resolve(),
        typeof loadSubtitlePresets === 'function' ? loadSubtitlePresets() : Promise.resolve(),
      ]).catch(() => {});
    };

    SoundFX.syncControls();
    refreshIcons();

    function applyUserPermissionsUI(user) {
      if (!user || typeof user !== 'object') return;
      window.LEARNING_OS_USER = user;
      const adminBtn = document.getElementById('sidebar-admin-btn');
      if (adminBtn) adminBtn.classList.toggle('hidden', user.role !== 'admin');
    }

    try {
      const cachedUser = sessionStorage.getItem('los_user_cache');
      if (cachedUser) applyUserPermissionsUI(JSON.parse(cachedUser));
    } catch (_) {}

    async function initAuthAndPermissions() {
      try {
        const res = await fetch('/api/auth/me', { credentials: 'same-origin' });
        if (!res.ok) return null;
        const user = await res.json();
        applyUserPermissionsUI(user);
        try { sessionStorage.setItem('los_user_cache', JSON.stringify(user)); } catch (_) {}
        return user;
      } catch (_) {
        return null;
      }
    }

    async function loadSystemStatus() {
      try {
        const res = await fetch('/api/system/status', { signal: AbortSignal.timeout(2500) });
        if (!res.ok) return null;
        const st = await res.json();
        window.__LEARNING_OS_STATUS = st;
        if (st.is_vercel) {
          document.querySelectorAll('[data-system-status]').forEach((el) => {
            el.textContent = st.status_label || 'Offline (Cloud)';
          });
          document.getElementById('sidebar-open-chrome-btn')?.classList.add('hidden');
          document.getElementById('sidebar-reset-bot-btn')?.classList.add('hidden');
        }
        return st;
      } catch (_) {
        return null;
      }
    }

    Promise.allSettled([
      initAuthAndPermissions(),
      typeof window.loadHealth === 'function' ? window.loadHealth() : Promise.resolve(),
      typeof window.loadGoogleOAuthStatus === 'function' ? window.loadGoogleOAuthStatus() : Promise.resolve(),
      loadSystemStatus(),
    ]);
