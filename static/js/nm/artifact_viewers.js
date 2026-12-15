    function openNmArtifactPlayer(art) {
      const modal = document.getElementById('nm-artifact-modal');
      const titleEl = document.getElementById('nm-art-modal-title');
      const badgeEl = document.getElementById('nm-art-modal-badge');
      const bodyEl = document.getElementById('nm-art-modal-body');
      if (!modal || !bodyEl || !art) return;

      const kind = art.artifact_type || 'report';
      if (kind === 'mind_map') {
        openNmMindMapModal(false);
        return;
      }

      if (titleEl) titleEl.textContent = art.title || 'Artefakt';
      if (badgeEl) badgeEl.textContent = `${kind} · ${art.source_origin || 'Własny'}`;
      const p = art.payload || {};

      const renderer = (window.NM_VIEWERS && (window.NM_VIEWERS[kind] || window.NM_VIEWERS.report));
      if (renderer) renderer({ art, modal, titleEl, badgeEl, bodyEl, p, kind });
      modal.classList.remove('hidden');
    }
