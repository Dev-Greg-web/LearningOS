    // =========================================================================
    // MODUŁ AKTYWNY: Notebook Manager v5 (Horizontal Graph v2 + 1:1 Configurator)
    // =========================================================================
    const nmState = {
      notebookUrl: '',
      data: null,
      selectedNode: null,
      highlightedSourceId: null,
      studioMode: 'notebooklm',
      chatModeChip: '',
      mmZoom: 1.0,
      mmPanX: 48,
      mmPanY: 48,
      mmSearch: '',
      mmFocusBranchId: null,
      mmActiveRecall: false,
      mmRecallRevealed: false,
      mmCollapsedIds: new Set(),
      mmLayoutBounds: { width: 900, height: 500 },
      cfgArtifactType: null,
      cfgOptions: {},
      cfgSuggestedTemplates: [],
      cfgReportEditing: false,
      studioTimer: null,
    };

    function showNmEntryStatus(ok, msg) {
      const el = document.getElementById('nm-entry-status');
      if (!el) return;
      el.textContent = msg;
      el.className = ok
        ? 'rounded-xl border border-emerald-400/35 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300'
        : 'rounded-xl border border-red-400/35 bg-red-500/10 px-4 py-2.5 text-xs text-red-300';
      el.classList.remove('hidden');
    }

    function openNmWorkspace(data) {
      nmState.data = data;
      nmState.notebookUrl = data.notebook_url || nmState.notebookUrl;
      document.getElementById('nm-entry-view')?.classList.add('hidden');
      document.getElementById('nm-workspace-view')?.classList.remove('hidden');
      renderNmWorkspace();
    }


