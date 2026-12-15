    const state = {
      activeModule: 'home',
      activeView: 'studio',
      engines: [],
      selectedEngineId: 'tailwind',
      activeEventSource: null,
      lastFailedJobId: null,
      config: null,
    };

    function formatApiError(data, fallback = 'Wystąpił nieznany błąd.') {
      if (!data) return fallback;
      if (typeof data === 'string') return data;
      const raw = data.detail !== undefined ? data.detail : (data.message !== undefined ? data.message : data);
      if (typeof raw === 'string') return raw;
      if (Array.isArray(raw)) {
        const parts = raw.map((item) => {
          if (typeof item === 'string') return item;
          if (item && typeof item === 'object') {
            const loc = Array.isArray(item.loc) ? item.loc.slice(-2).join('.') : '';
            const msg = item.msg || item.message || JSON.stringify(item);
            return loc ? `${loc}: ${msg}` : msg;
          }
          return String(item);
        });
        return parts.filter(Boolean).join('; ') || fallback;
      }
      if (raw && typeof raw === 'object') {
        if (typeof raw.message === 'string') return raw.message;
        try {
          return JSON.stringify(raw);
        } catch {
          return fallback;
        }
      }
      return String(raw || fallback);
    }

    const ENGINE_META = {
      tailwind: { icon: 'layout-template', short: 'Tailwind Slajdy', sub: 'Slajdy HTML i CSS' },
      notebooklm: { icon: 'book-open', short: 'NotebookLM', sub: 'Ze źródeł Google' },
      comfyui_flux: { icon: 'sparkles', short: 'ComfyUI Flux', sub: 'Obrazy z GPU' },
    };

    function escapeHtml(str) {
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    let _iconRafId = 0;
    function refreshIcons(rootEl = document) {
      if (!window.lucide || typeof window.lucide.createIcons !== 'function') return;
      if (_iconRafId) cancelAnimationFrame(_iconRafId);
      _iconRafId = requestAnimationFrame(() => {
        _iconRafId = 0;
        try {
          window.lucide.createIcons({ root: rootEl || document });
        } catch (_) {
          window.lucide.createIcons();
        }
      });
    }

    function setStatusPill(id, label, online = null) {
      const pill = document.getElementById(id);
      if (!pill) return;
      const text = pill.querySelector('span:last-child');
      const dot = pill.querySelector('span:first-child');
      if (text) text.textContent = label || 'Niedostępny';
      if (dot) {
        const color = online === true ? 'bg-emerald-400' : online === false ? 'bg-red-400' : 'bg-slate-500';
        dot.className = `h-1.5 w-1.5 rounded-full shrink-0 ${color}`;
      }
    }

    function healthSignal(timeout) {
      return typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function'
        ? AbortSignal.timeout(timeout)
        : undefined;
    }

    function applySystemHealth(system) {
      if (!system) return;
      const label = system.status_label || 'Status systemu';
      const online = !system.is_vercel;
      ['status-google', 'status-nvenc', 'status-voicestudio', 'status-comfyui', 'dash-status-voicestudio', 'dash-status-canva', 'dash-status-vf']
        .forEach((id) => setStatusPill(id, label, online));
      setStatusPill('status-canva', system.is_vercel ? 'Cloud — lokalnie niedostępne' : label, online);
      const mobilePill = document.getElementById('mobile-nvenc-pill');
      if (mobilePill) mobilePill.textContent = system.is_vercel ? 'Cloud' : 'GPU...';
    }

    window.loadHealth = async function loadHealth() {
      let systemStatus = null;
      try {
        const statusRes = await fetch('/api/system/status', { signal: healthSignal(2500) });
        if (statusRes.ok) {
          systemStatus = await statusRes.json();
          if (systemStatus.is_vercel) {
            applySystemHealth(systemStatus);
            return systemStatus;
          }
        }
      } catch (_) {}

      try {
        const res = await fetch('/api/health', { signal: healthSignal(3000) });
        if (!res.ok) {
          applySystemHealth(systemStatus);
          return null;
        }
        const data = await res.json();
        const google = data.google_session || {};
        const voice = data.voicestudio_status || {};
        const comfy = data.comfyui_status || {};
        const canva = data.canva_status || {};
        const online = (item) => Boolean(item.online ?? item.connected);
        setStatusPill('status-google', google.label || (online(google) ? 'Zalogowany' : 'Brak sesji'), online(google));
        setStatusPill('status-nvenc', data.nvenc_available ? 'NVENC OK' : 'CPU', Boolean(data.nvenc_available));
        setStatusPill('status-voicestudio', voice.label || 'Niedostępny', online(voice));
        setStatusPill('status-comfyui', comfy.label || 'Niedostępny', online(comfy));
        setStatusPill('status-canva', canva.label || (online(canva) ? 'Połączono' : 'Niepołączono'), online(canva));
        setStatusPill('dash-status-voicestudio', voice.label || 'Niedostępny', online(voice));
        setStatusPill('dash-status-canva', canva.label || (online(canva) ? 'Połączono' : 'Niepołączono'), online(canva));
        if (!state.activeEventSource) setStatusPill('dash-status-vf', 'Gotowe', true);
        const mobilePill = document.getElementById('mobile-nvenc-pill');
        if (mobilePill) mobilePill.textContent = data.nvenc_available ? 'NVENC OK' : 'CPU';
        ['studio-lan-url', 'settings-lan-url'].forEach((id) => {
          const el = document.getElementById(id);
          if (el) el.textContent = data.lan_url || '';
        });
        return data;
      } catch (_) {
        applySystemHealth(systemStatus);
        return null;
      }
    };
    window.__safeLoadHealth = window.loadHealth;

