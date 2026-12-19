    async function launchNmStudioGeneration(artType, mode, options = {}) {
      if (!nmState.notebookUrl) return;
      const stBox = document.getElementById('nm-studio-task-status');
      if (stBox) {
        stBox.textContent = `Generowanie (${mode}): ${artType}...`;
        stBox.classList.remove('hidden');
      }
      try {
        const res = await fetch('/api/notebook-manager/studio/generate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: nmState.notebookUrl, artifact_type: artType, mode, options }),
        });
        const task = await res.json();
        if (!res.ok) throw new Error(formatApiError(task));
        if (task.status === 'completed') {
          if (stBox) stBox.textContent = task.message;
          if (task.state) {
            nmState.data = task.state;
            renderNmWorkspace();
          }
          if (artType === 'mind_map') {
            openNmMindMapModal(false);
          } else if ((artType === 'timeline' || artType === 'cause_effect') && task.state?.artifacts?.length) {
            openNmArtifactPlayer(task.state.artifacts[0]);
          }
          return;
        }
        const update = message => { if (stBox) stBox.textContent = message; };
        const finished = await waitNmStudioTask(task, update);
        update(finished.message || 'Generowanie zakończone.');
        if (finished.state) {
          nmState.data = finished.state;
          renderNmWorkspace();
        }
        if (artType === 'mind_map') openNmMindMapModal(false);
        if (typeof SoundFX !== 'undefined') SoundFX.playSuccess();
      } catch (err) {
        if (stBox) stBox.textContent = `Błąd: ${err.message}`;
      }
    }

    document.getElementById('nm-art-modal-close-btn')?.addEventListener('click', () => {
      document.getElementById('nm-artifact-modal')?.classList.add('hidden');
    });

    document.getElementById('nm-cfg-close-btn')?.addEventListener('click', () => {
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
    });
    document.getElementById('nm-cfg-cancel-btn')?.addEventListener('click', () => {
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
    });
    document.getElementById('nm-cfg-submit-btn')?.addEventListener('click', () => {
      const artType = nmState.cfgArtifactType;
      document.getElementById('nm-studio-config-modal')?.classList.add('hidden');
      if (artType) launchNmStudioGeneration(artType, nmState.studioMode, nmState.cfgOptions);
    });
    document.querySelectorAll('.nm-cfg-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        nmState.studioMode = btn.getAttribute('data-nm-cfg-mode') || 'notebooklm';
        syncNmCfgModeButtons();
      });
    });

    document.querySelectorAll('.nm-studio-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        nmState.studioMode = btn.getAttribute('data-nm-studio-mode') || 'notebooklm';
        syncNmCfgModeButtons();
      });
    });

    document.querySelectorAll('.nm-chat-chip').forEach((btn) => {
      btn.addEventListener('click', () => {
        const chip = btn.getAttribute('data-nm-chip') || '';
        nmState.chatModeChip = nmState.chatModeChip === chip ? '' : chip;
        document.querySelectorAll('.nm-chat-chip').forEach((b) => {
          const active = b.getAttribute('data-nm-chip') === nmState.chatModeChip;
          b.className = active
            ? 'nm-chat-chip rounded-full border border-amber-400 bg-amber-500/20 px-2.5 py-1 text-[10px] font-semibold text-amber-300'
            : 'nm-chat-chip rounded-full border hairline bg-surface px-2.5 py-1 text-[10px] font-medium text-muted hover:border-amber-400/50 hover:text-amber-300';
        });
      });
    });

    document.getElementById('nm-change-notebook-btn')?.addEventListener('click', () => {
      document.getElementById('nm-workspace-view')?.classList.add('hidden');
      document.getElementById('nm-entry-view')?.classList.remove('hidden');
    });

