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

    function refreshIcons() {
      if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
      }
    }

