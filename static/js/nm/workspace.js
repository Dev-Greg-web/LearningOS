    function renderNmWorkspace() {
      const d = nmState.data;
      if (!d) return;
      renderNmSources(d);
      renderNmChat(d);
      renderNmArtifacts(d);
      if (d.mind_map) renderNmMindMapTree(d.mind_map);
    }
