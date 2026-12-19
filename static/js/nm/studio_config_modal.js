    async function openNmStudioConfigModal(artifactType) {
      const meta = NM_CFG_META[artifactType] || { title: artifactType, subtitle: '' };
      nmState.cfgArtifactType = artifactType;
      nmState.cfgReportEditing = false;

      const modeWrap = document.getElementById('nm-cfg-mode-wrap');
      const nlmBadge = document.getElementById('nm-cfg-nlm-only-badge');
      const nlmButton = modeWrap?.querySelector('[data-nm-cfg-mode="notebooklm"]');
      const customButton = modeWrap?.querySelector('[data-nm-cfg-mode="custom"]');
      if (nlmButton) nlmButton.textContent = 'NotebookLM';
      if (customButton) customButton.textContent = 'Wersja własna';
      modeWrap?.classList.toggle('hidden', ['timeline', 'cause_effect'].includes(artifactType));
      nlmBadge?.classList.add('hidden');
      nmState.studioMode = ['timeline', 'cause_effect'].includes(artifactType) ? 'custom' : 'notebooklm';

      nmState.cfgOptions = {
        language: 'polski',
        format: artifactType === 'audio_overview' ? 'Deep Dive' : (artifactType === 'video_overview' ? 'Explainer' : (artifactType === 'slide_deck' ? 'Detailed Deck' : undefined)),
        visual_style: artifactType === 'video_overview' ? 'Auto-select' : undefined,
        report_format: artifactType === 'report' ? 'Document' : undefined,
        template: artifactType === 'report' ? 'Briefing Doc' : undefined,
        num_questions: artifactType === 'quiz' ? 'Standard' : undefined,
        difficulty: artifactType === 'quiz' ? 'Medium' : undefined,
        include_images: artifactType === 'quiz' ? 'Include' : undefined,
        question_types: artifactType === 'quiz' ? ['Multiple Choice'] : undefined,
        length: 'Default',
        selected_sources: [],
        focus_prompt: '',
      };

      document.getElementById('nm-cfg-title').textContent = meta.title;
      document.getElementById('nm-cfg-subtitle').textContent = meta.subtitle;
      syncNmCfgModeButtons();
      renderNmStudioConfigForm();
      document.getElementById('nm-studio-config-modal')?.classList.remove('hidden');

      if (artifactType === 'report' && nmState.notebookUrl) {
        try {
          const r = await fetch(`/api/notebook-manager/reports/suggested-templates?notebook_url=${encodeURIComponent(nmState.notebookUrl)}`);
          if (r.ok) {
            const payload = await r.json();
            nmState.cfgSuggestedTemplates = payload.templates || [];
            if (nmState.cfgArtifactType === 'report') renderNmStudioConfigForm();
          }
        } catch {}
      }
    }

