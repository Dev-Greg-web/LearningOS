    function nmArtifactNeedsNotebook(art) {
      if ((art.source_origin || 'NotebookLM') !== 'NotebookLM') return false;
      const p = art.payload || {};
      if (['audio_overview', 'video_overview'].includes(art.artifact_type)) return !art.media_url;
      if (art.artifact_type === 'mind_map') return !p.mind_map_tree;
      if (art.artifact_type === 'slide_deck') return !art.media_url && !p.slides?.length;
      if (art.artifact_type === 'quiz') return !p.questions?.length;
      if (art.artifact_type === 'flashcards') return !p.cards?.length;
      if (art.artifact_type === 'infographic') return !art.media_url && !p.magic_layers && !p.headline && !p.stats?.length && !p.takeaways?.length;
      if (art.artifact_type === 'report') return !p.markdown && !p.sections?.length;
      return !art.media_url && !Object.keys(p).length;
    }

    function showNmRemoteArtifact(bodyEl) {
      bodyEl.replaceChildren();
      const message = document.createElement('p');
      message.textContent = 'Artefakt jest dostępny w NotebookLM. Brak lokalnej kopii do otwarcia.';
      bodyEl.appendChild(message);
      if (nmState.notebookUrl) {
        const link = document.createElement('a');
        link.href = nmState.notebookUrl;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.className = 'inline-block mt-3 text-amber-300 underline';
        link.textContent = 'Otwórz notatnik w NotebookLM';
        bodyEl.appendChild(link);
      } else {
        const error = document.createElement('p');
        error.textContent = 'Brak adresu notatnika. Wybierz notatnik ponownie.';
        bodyEl.appendChild(error);
      }
    }

    function openNmArtifactPlayer(art) {
      const modal = document.getElementById('nm-artifact-modal');
      const titleEl = document.getElementById('nm-art-modal-title');
      const badgeEl = document.getElementById('nm-art-modal-badge');
      const bodyEl = document.getElementById('nm-art-modal-body');
      if (!modal || !bodyEl || !art) return;

      const kind = art.artifact_type || 'report';
      if (nmArtifactNeedsNotebook(art)) {
        if (titleEl) titleEl.textContent = art.title || 'Artefakt';
        if (badgeEl) badgeEl.textContent = 'Dostępny w NLM';
        showNmRemoteArtifact(bodyEl);
        modal.classList.remove('hidden');
        return;
      }
      if (kind === 'mind_map') {
        if (art.payload?.mind_map_tree && nmState.data) nmState.data.mind_map = art.payload.mind_map_tree;
        openNmMindMapModal(false);
        return;
      }

      if (titleEl) titleEl.textContent = art.title || 'Artefakt';
      if (badgeEl) badgeEl.textContent = `${kind} · ${art.source_origin || 'Własny'}`;
      const p = art.payload || {};
      if (kind === 'slide_deck' && art.media_url && !p.slides?.length) {
        const frame = document.createElement('iframe');
        frame.src = art.media_url;
        frame.title = art.title || 'Prezentacja';
        frame.className = 'w-full h-[65vh]';
        bodyEl.replaceChildren(frame);
        modal.classList.remove('hidden');
        return;
      }

      const renderer = (window.NM_VIEWERS && (window.NM_VIEWERS[kind] || window.NM_VIEWERS.report));
      bodyEl.replaceChildren();
      try {
        if (renderer) renderer({ art, modal, titleEl, badgeEl, bodyEl, p, kind });
        else bodyEl.textContent = 'Brak danych lub widoku tego artefaktu.';
      } catch (error) {
        bodyEl.textContent = 'Nie udało się otworzyć artefaktu: ' + error.message;
      }
      modal.classList.remove('hidden');
    }
