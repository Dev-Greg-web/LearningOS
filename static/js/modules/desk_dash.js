    // =========================================================================
    // MODUŁ AKTYWNY: Desk Dash (osadzona gra 3D z d:\FullStackRoad\DeskDash)
    // =========================================================================
    async function loadDeskDashModule() {
      const iframe = document.getElementById('desk-dash-iframe');
      const urlInput = document.getElementById('dd-app-url-input');
      const openBtn = document.getElementById('dd-open-app-btn');
      let targetUrl = iframe?.getAttribute('data-src') || '/desk-dash-app/';
      try {
        const res = await fetch('/api/desk-dash/config');
        if (res.ok) {
          const cfg = await res.json();
          if (cfg.app_url) targetUrl = cfg.app_url;
        }
      } catch {}
      if (urlInput) urlInput.value = targetUrl;
      if (openBtn) openBtn.href = targetUrl;
      if (iframe && !iframe.getAttribute('src')) {
        iframe.setAttribute('src', targetUrl);
      }
    }

    document.getElementById('dd-save-config-btn')?.addEventListener('click', async () => {
      const urlVal = (document.getElementById('dd-app-url-input')?.value || '').trim() || '/desk-dash-app/';
      const iframe = document.getElementById('desk-dash-iframe');
      const openBtn = document.getElementById('dd-open-app-btn');
      try {
        const res = await fetch('/api/desk-dash/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ app_url: urlVal }),
        });
        const data = await res.json();
        const savedUrl = data.app_url || urlVal;
        if (openBtn) openBtn.href = savedUrl;
        if (iframe) iframe.setAttribute('src', savedUrl);
      } catch {
        if (iframe) iframe.setAttribute('src', urlVal);
      }
    });

    document.getElementById('dd-reload-iframe-btn')?.addEventListener('click', () => {
      const iframe = document.getElementById('desk-dash-iframe');
      if (!iframe) return;
      const urlVal = (document.getElementById('dd-app-url-input')?.value || '').trim() || '/desk-dash-app/';
      iframe.setAttribute('src', urlVal);
    });

    document.getElementById('dd-fullscreen-btn')?.addEventListener('click', () => {
      const iframe = document.getElementById('desk-dash-iframe');
      if (iframe && typeof iframe.requestFullscreen === 'function') {
        iframe.requestFullscreen().catch(() => {});
      }
    });

