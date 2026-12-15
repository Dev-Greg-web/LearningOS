// Nawigacja i mobilny drawer
    const sidebar = document.getElementById('app-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');

    function setSidebarOpen(open) {
      if (!sidebar || !backdrop) return;
      if (open) {
        sidebar.classList.remove('-translate-x-full');
        backdrop.classList.remove('hidden');
      } else {
        sidebar.classList.add('-translate-x-full');
        backdrop.classList.add('hidden');
      }
    }

    document.getElementById('mobile-menu-btn')?.addEventListener('click', () => setSidebarOpen(true));
    document.getElementById('close-sidebar-btn')?.addEventListener('click', () => setSidebarOpen(false));
    backdrop?.addEventListener('click', () => setSidebarOpen(false));

    const OS_SOON_MODULES = {};

    async function switchOsModule(moduleId) {
      const currentUser = window.LEARNING_OS_USER || {};
      const sidebarBookBtn = document.querySelector('[data-os-module="book-reader"]');
      const hasBookAccess =
        currentUser.role === 'admin' ||
        (Array.isArray(currentUser.permissions) && currentUser.permissions.includes('book_reader')) ||
        Boolean(sidebarBookBtn);
      if (moduleId === 'book-reader' && !hasBookAccess) moduleId = 'home';

      const validDirect = ['home', 'video-factory', 'fiszki', 'desk-dash', 'canva-bulk', 'notebook-manager', 'book-reader'];
      const targetId =
        validDirect.includes(moduleId) || OS_SOON_MODULES[moduleId]
          ? moduleId
          : 'home';
      state.activeModule = targetId;

      const homeContainer = document.getElementById('os-module-home');
      const vfContainer = document.getElementById('os-module-video-factory');
      const ddContainer = document.getElementById('os-module-desk-dash');
      const fkContainer = document.getElementById('os-module-fiszki');
      const cbContainer = document.getElementById('os-module-canva-bulk');
      const nmContainer = document.getElementById('os-module-notebook-manager');
      const brContainer = document.getElementById('os-module-book-reader');
      const soonContainer = document.getElementById('os-module-soon');

      const isHome = targetId === 'home';
      const isVideoFactory = targetId === 'video-factory';
      const isDeskDash = targetId === 'desk-dash';
      const isFiszki = targetId === 'fiszki';
      const isCanvaBulk = targetId === 'canva-bulk';
      const isNotebookManager = targetId === 'notebook-manager';
      const isBookReader = targetId === 'book-reader';
      const isSoon = Boolean(OS_SOON_MODULES[targetId]);

      homeContainer?.classList.toggle('hidden', !isHome);
      vfContainer?.classList.toggle('hidden', !isVideoFactory);
      ddContainer?.classList.toggle('hidden', !isDeskDash);
      fkContainer?.classList.toggle('hidden', !isFiszki);
      cbContainer?.classList.toggle('hidden', !isCanvaBulk);
      nmContainer?.classList.toggle('hidden', !isNotebookManager);
      brContainer?.classList.toggle('hidden', !isBookReader);
      soonContainer?.classList.toggle('hidden', !isSoon);

      document.querySelectorAll('.os-module-btn').forEach((btn) => {
        const active = btn.dataset.osModule === targetId;
        btn.className = active
          ? 'os-module-btn os-module-btn-active flex w-full items-center justify-between gap-1.5 rounded-xl px-3 py-2.5 text-[13px] transition-all duration-150'
          : 'os-module-btn os-module-btn-idle flex w-full items-center justify-between gap-1.5 rounded-xl px-3 py-2 text-[13px] transition-all duration-150';
      });

      const activeLabel = document.getElementById('sidebar-active-module-label');
      if (activeLabel) {
        if (isHome) {
          activeLabel.textContent = 'Widok: Menu / Dashboard';
        } else if (isVideoFactory) {
          activeLabel.textContent = 'Aktywny: AI Video Factory';
        } else if (isDeskDash) {
          activeLabel.textContent = 'Aktywny: Desk Dash';
        } else if (isFiszki) {
          activeLabel.textContent = 'Aktywny: Fiszki';
        } else if (isCanvaBulk) {
          activeLabel.textContent = 'Aktywny: Canva Bulk Create';
        } else if (isNotebookManager) {
          activeLabel.textContent = 'Aktywny: Notebook Manager';
        } else if (isBookReader) {
          activeLabel.textContent = 'Aktywny: Book Reader 3D';
        } else {
          activeLabel.textContent = `Podgląd: ${OS_SOON_MODULES[targetId].title} (soon)`;
        }
      }

      if (isSoon) {
        const meta = OS_SOON_MODULES[targetId];
        const titleEl = document.getElementById('os-soon-title');
        const descEl = document.getElementById('os-soon-desc');
        const iconWrap = document.getElementById('os-soon-icon-wrap');
        if (titleEl) titleEl.textContent = meta.title;
        if (descEl) descEl.textContent = meta.desc;
        if (iconWrap) iconWrap.innerHTML = `<i data-lucide="${escapeHtml(meta.icon)}" class="h-5 w-5"></i>`;
        refreshIcons();
      }
      if (typeof window.ensureModuleLoaded === 'function' && targetId !== 'home' && !isSoon) {
        await window.ensureModuleLoaded(targetId).catch((err) => console.error('[LazyLoader]', err));
      }
      if (isNotebookManager && !state.nmNotebooksAutoLoaded && typeof window.loadNmNotebooksList === 'function') {
        state.nmNotebooksAutoLoaded = true;
        window.loadNmNotebooksList(false);
      }
      if (isDeskDash && typeof loadDeskDashModule === 'function') {
        loadDeskDashModule();
      }
      if (isFiszki && typeof loadFiszkiModule === 'function') {
        loadFiszkiModule();
      }
      if (isBookReader && typeof window.initBookReader === 'function') {
        await window.initBookReader().catch((err) => console.error('[BookReader]', err));
      }
      if (isCanvaBulk && typeof loadCanvaBulkState === 'function') {
        loadCanvaBulkState();
      } else if (!isCanvaBulk && typeof stopCanvaBulkPolling === 'function') {
        stopCanvaBulkPolling();
      }
      setSidebarOpen(false);
    }

    async function switchView(viewName) {
      if (state.activeModule !== 'video-factory') {
        await switchOsModule('video-factory');
      }
      state.activeView = viewName;
      document.querySelectorAll('.view-panel').forEach((panel) => {
        panel.classList.toggle('hidden', panel.id !== `view-${viewName}`);
      });
      document.querySelectorAll('.nav-tab').forEach((btn) => {
        const active = btn.dataset.view === viewName;
        btn.className = active
          ? 'nav-tab nav-tab-active flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs transition-all duration-150'
          : 'nav-tab nav-tab-idle flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs transition-all duration-150';
      });
      setSidebarOpen(false);
      if (viewName === 'gallery') loadGallery();
      if (viewName === 'settings') loadSettingsView();
    }

    document.querySelectorAll('.os-module-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchOsModule(btn.dataset.osModule));
    });

    document.querySelectorAll('.os-back-home-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchOsModule('home'));
    });

    document.querySelectorAll('[data-os-launch]').forEach((btn) => {
      btn.addEventListener('click', () => switchOsModule(btn.dataset.osLaunch));
    });

    document.querySelectorAll('[data-view-launch]').forEach((btn) => {
      btn.addEventListener('click', () => switchView(btn.dataset.viewLaunch));
    });

    document.getElementById('dash-open-logs-btn')?.addEventListener('click', () => {
      switchView('studio');
      setRenderDrawerOpen(true);
    });

    document.getElementById('os-back-to-video-factory-btn')?.addEventListener('click', () => {
      switchOsModule('video-factory');
    });

    document.querySelectorAll('.nav-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchView(btn.dataset.view));
    });

    const refreshGoogleStatus = async () => {
      const label = document.getElementById('sidebar-google-label');
      const discBtn = document.getElementById('sidebar-google-disconnect-btn');
      if (!label) return;
      try {
        const res = await fetch('/api/google/status', { credentials: 'same-origin' });
        if (!res.ok) return;
        const data = await res.json();
        if (data.connected) {
          label.textContent = data.email ? `Google: ${data.email}` : 'Konto Google połączone';
          discBtn?.classList.remove('hidden');
        } else {
          label.textContent = 'Połącz konto Google';
          discBtn?.classList.add('hidden');
        }
      } catch (_) {}
    };
    window.loadGoogleOAuthStatus = refreshGoogleStatus;

    document.getElementById('sidebar-google-oauth-btn')?.addEventListener('click', async () => {
      const hint = document.getElementById('sidebar-chrome-hint');
      if (hint) {
        hint.classList.remove('hidden');
        hint.textContent = 'Łączenie z kontem Google...';
      }
      try {
        const res = await fetch('/api/google/auth-url', { credentials: 'same-origin' });
        const data = await res.json().catch(() => ({}));
        if (res.ok && data.auth_url) {
          window.location.href = data.auth_url;
          return;
        }
        if (hint) hint.textContent = data.detail || 'Brak konfiguracji Google OAuth.';
      } catch (err) {
        if (hint) hint.textContent = `Błąd: ${err.message}`;
      }
    });

    document.getElementById('sidebar-open-chrome-btn')?.addEventListener('click', async () => {
      const hint = document.getElementById('sidebar-chrome-hint');
      if (hint) {
        hint.classList.remove('hidden');
        hint.textContent = 'Uruchamianie lokalnego bota Edge...';
      }
      try {
        const res = await fetch('/api/open-google-login', { method: 'POST' });
        const data = await res.json().catch(() => ({}));
        if (hint) hint.textContent = data.message || data.detail || 'Otwarto okno bota Edge.';
      } catch (err) {
        if (hint) hint.textContent = `Błąd: ${err.message}`;
      }
    });

    document.getElementById('sidebar-google-disconnect-btn')?.addEventListener('click', async () => {
      const hint = document.getElementById('sidebar-chrome-hint');
      try {
        await fetch('/api/google/disconnect', { method: 'POST', credentials: 'same-origin' });
        await refreshGoogleStatus();
        if (hint) {
          hint.classList.remove('hidden');
          hint.textContent = 'Odłączono konto Google.';
        }
      } catch (err) {
        if (hint) hint.textContent = `Błąd: ${err.message}`;
      }
    });

    document.getElementById('sidebar-reset-bot-btn')?.addEventListener('click', async () => {
      const hint = document.getElementById('sidebar-chrome-hint');
      if (hint) {
        hint.classList.remove('hidden');
        hint.textContent = 'Resetowanie procesów bota...';
      }
      try {
        const res = await fetch('/api/reset-bot', { method: 'POST' });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(data.detail || `Błąd serwera (${res.status})`);
        }
        if (hint) hint.textContent = data.message || 'Zresetowano bota.';
        if (typeof window.loadHealth === 'function') await window.loadHealth();
      } catch (err) {
        if (hint) hint.textContent = `Błąd: ${err.message}`;
      }
    });