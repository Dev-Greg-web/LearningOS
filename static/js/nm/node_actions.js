    // Wyszukiwarka na mapie (Ctrl+F + centrowanie na pierwszym trafieniu)
    function findNodePathInTree(node, query, path = []) {
      if (!node) return null;
      const curPath = [...path, node];
      if (String(node.label || '').toLowerCase().includes(query)) return { node, path: curPath };
      for (const ch of node.children || []) {
        const hit = findNodePathInTree(ch, query, curPath);
        if (hit) return hit;
      }
      return null;
    }

    document.getElementById('nm-mm-search-input')?.addEventListener('input', (e) => {
      nmState.mmSearch = e.target.value || '';
      if (nmState.data?.mind_map) {
        renderNmMindMapTree(nmState.data.mind_map);
        const q = nmState.mmSearch.trim().toLowerCase();
        if (q) {
          const hitEl = document.querySelector('#nm-mindmap-tree [data-nm-node-id]');
          const hit = findNodePathInTree(nmState.data.mind_map, q);
          if (hit) {
            const btnMatch = Array.from(document.querySelectorAll('#nm-mindmap-tree [data-nm-node-id]'))
              .find((b) => b.getAttribute('data-nm-node-id') === (hit.node.id || hit.node.label));
            const wrap = btnMatch?.parentElement;
            const vp = document.getElementById('nm-mm-viewport');
            if (wrap && vp) {
              const wx = parseFloat(wrap.style.left || '0');
              const wy = parseFloat(wrap.style.top || '0');
              nmState.mmPanX = vp.clientWidth / 2 - (wx + 114) * nmState.mmZoom;
              nmState.mmPanY = vp.clientHeight / 2 - (wy + 22) * nmState.mmZoom;
              applyNmStageTransform();
            }
          }
          void hitEl;
        }
      }
    });

    window.addEventListener('keydown', (ev) => {
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'f') {
        const mmModal = document.getElementById('nm-mindmap-modal');
        if (mmModal && !mmModal.classList.contains('hidden')) {
          ev.preventDefault();
          const inp = document.getElementById('nm-mm-search-input');
          inp?.focus();
          inp?.select();
        }
      }
    });

    // Tryb Focus Branch (Izoluj gałąź)
    document.getElementById('nm-mm-focus-branch-btn')?.addEventListener('click', () => {
      if (nmState.mmFocusBranchId) {
        nmState.mmFocusBranchId = null;
      } else {
        const root = nmState.data?.mind_map;
        const firstChild = root?.children?.[0];
        let targetBranch = firstChild ? (firstChild.id || firstChild.label) : null;
        if (nmState.selectedNode && root?.children) {
          const containsSel = (n, tid) => (n.id || n.label) === tid || (n.children || []).some((c) => containsSel(c, tid));
          const selId = nmState.selectedNode.id || nmState.selectedNode.label;
          const b = root.children.find((ch) => containsSel(ch, selId));
          if (b) targetBranch = b.id || b.label;
        }
        nmState.mmFocusBranchId = targetBranch;
      }
      const btn = document.getElementById('nm-mm-focus-branch-btn');
      if (btn) {
        btn.className = nmState.mmFocusBranchId
          ? 'ui-smooth rounded-lg border border-cyan-400 bg-cyan-500/20 px-2.5 py-1 text-xs font-semibold text-cyan-200'
          : 'ui-smooth rounded-lg border hairline bg-surface px-2.5 py-1 text-xs text-muted hover:text-cyan-300';
      }
      if (nmState.data?.mind_map) renderNmMindMapTree(nmState.data.mind_map);
    });

    // Tryb Active Recall (Zakryj i sprawdź)
    document.getElementById('nm-mm-recall-btn')?.addEventListener('click', () => {
      nmState.mmActiveRecall = !nmState.mmActiveRecall;
      nmState.mmRecallRevealed = false;
      const btn = document.getElementById('nm-mm-recall-btn');
      if (btn) {
        btn.className = nmState.mmActiveRecall
          ? 'ui-smooth rounded-lg border border-amber-400 bg-amber-500/20 px-2.5 py-1 text-xs font-semibold text-amber-200'
          : 'ui-smooth rounded-lg border hairline bg-surface px-2.5 py-1 text-xs text-muted hover:text-amber-300';
      }
      if (nmState.selectedNode && nmState.data?.mind_map) {
        selectNmNodeOnCard(nmState.selectedNode, [nmState.selectedNode.label || 'Węzeł'], nmState.data.mind_map);
      } else if (nmState.data?.mind_map) {
        renderNmMindMapTree(nmState.data.mind_map);
      }
    });

    document.getElementById('nm-node-reveal-btn')?.addEventListener('click', () => {
      nmState.mmRecallRevealed = true;
      const sumEl = document.getElementById('nm-node-summary');
      const revBtn = document.getElementById('nm-node-reveal-btn');
      if (sumEl && nmState.selectedNode) {
        sumEl.textContent = nmState.selectedNode.summary || 'Brak opisu dla tego węzła.';
        sumEl.classList.remove('italic', 'text-amber-200/80');
      }
      revBtn?.classList.add('hidden');
    });

    document.getElementById('nm-node-copy-btn')?.addEventListener('click', async () => {
      const txt = nmState.selectedNode?.summary || document.getElementById('nm-node-summary')?.textContent || '';
      if (!txt) return;
      try { await navigator.clipboard.writeText(txt); } catch {}
      const b = document.getElementById('nm-node-copy-btn');
      if (b) {
        const prev = b.textContent;
        b.textContent = 'Skopiowano!';
        setTimeout(() => { b.textContent = prev; }, 1200);
      }
    });

    document.getElementById('nm-mm-add-toggle-btn')?.addEventListener('click', () => {
      document.getElementById('nm-mm-add-form')?.classList.toggle('hidden');
    });
    document.getElementById('nm-node-add-child-btn')?.addEventListener('click', () => {
      document.getElementById('nm-mm-add-form')?.classList.remove('hidden');
      document.getElementById('nm-mm-new-label')?.focus();
    });

    document.getElementById('nm-mm-add-submit-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      const label = (document.getElementById('nm-mm-new-label')?.value || '').trim();
      if (!label) return;
      const icon = (document.getElementById('nm-mm-new-icon')?.value || '💡').trim();
      const summary = (document.getElementById('nm-mm-new-summary')?.value || '').trim();
      const parentId = nmState.selectedNode?.id || 'root';
      const res = await fetch('/api/notebook-manager/mind-map/nodes/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, parent_id: parentId, label, icon, summary }),
      });
      if (res.ok) {
        nmState.data = await res.json();
        document.getElementById('nm-mm-new-label').value = '';
        document.getElementById('nm-mm-new-summary').value = '';
        document.getElementById('nm-mm-add-form')?.classList.add('hidden');
        renderNmWorkspace();
      }
    });

    function refreshSelectedNmNodeFromTree(root) {
      if (!root || !nmState.selectedNode) return;
      const targetId = nmState.selectedNode.id || nmState.selectedNode.label;
      const hit = (function findPath(n, p = []) {
        const nextP = [...p, n.label || 'Węzeł'];
        if ((n.id || n.label) === targetId) return { node: n, path: nextP };
        for (const ch of n.children || []) {
          const sub = findPath(ch, nextP);
          if (sub) return sub;
        }
        return null;
      })(root);
      if (hit) selectNmNodeOnCard(hit.node, hit.path, root);
    }

    async function updateSelectedNmNode(patch) {
      if (!nmState.notebookUrl || !nmState.selectedNode?.id) return;
      const res = await fetch('/api/notebook-manager/mind-map/nodes/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, node_id: nmState.selectedNode.id, ...patch }),
      });
      if (res.ok) {
        nmState.data = await res.json();
        renderNmWorkspace();
        if (nmState.data?.mind_map) refreshSelectedNmNodeFromTree(nmState.data.mind_map);
      }
    }

    document.getElementById('nm-node-save-edit-btn')?.addEventListener('click', () => {
      updateSelectedNmNode({
        icon: document.getElementById('nm-node-edit-icon')?.value || '💡',
        label: document.getElementById('nm-node-edit-label')?.value || '',
        summary: document.getElementById('nm-node-edit-summary')?.value || '',
      });
    });
    document.getElementById('nm-node-status-mastered-btn')?.addEventListener('click', () => updateSelectedNmNode({ status: 'mastered' }));
    document.getElementById('nm-node-status-review-btn')?.addEventListener('click', () => updateSelectedNmNode({ status: 'review' }));
    document.getElementById('nm-node-status-hard-btn')?.addEventListener('click', () => updateSelectedNmNode({ status: 'hard' }));
    document.getElementById('nm-node-delete-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl || !nmState.selectedNode?.id || nmState.selectedNode.id === 'root') return;
      const res = await fetch('/api/notebook-manager/mind-map/nodes/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, node_id: nmState.selectedNode.id }),
      });
      if (res.ok) {
        nmState.selectedNode = null;
        nmState.data = await res.json();
        document.getElementById('nm-node-edit-box')?.classList.add('hidden');
        renderNmWorkspace();
      }
    });

    document.getElementById('nm-mindmap-enrich-btn')?.addEventListener('click', async () => {
      if (!nmState.notebookUrl) return;
      document.getElementById('nm-node-summary').textContent = 'Generowanie 2–3 zdaniowych opisów TapNote ze źródeł NotebookLM...';
      const res = await fetch('/api/notebook-manager/mind-map/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, enrich: true }),
      });
      if (res.ok) {
        nmState.data = await res.json();
        if (nmState.data.mind_map) renderNmMindMapTree(nmState.data.mind_map);
      }
    });

    document.getElementById('nm-node-ask-chat-btn')?.addEventListener('click', () => {
      const lbl = nmState.selectedNode?.label;
      if (!lbl) return;
      document.getElementById('nm-mindmap-modal')?.classList.add('hidden');
      const chatInput = document.getElementById('nm-chat-input');
      if (chatInput) {
        chatInput.value = `Wyjaśnij szczegółowo na podstawie źródeł zagadnienie: "${lbl}".`;
        chatInput.focus();
      }
    });

    async function runNmBranchStudy(mode) {
      const lbl = nmState.selectedNode?.label;
      if (!lbl || !nmState.notebookUrl) return;
      document.getElementById('nm-mindmap-modal')?.classList.add('hidden');
      const res = await fetch('/api/notebook-manager/mind-map/branch-study', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, node_label: lbl, mode }),
      });
      if (res.ok) {
        nmState.data = await res.json();
        renderNmWorkspace();
      }
    }

    document.getElementById('nm-node-to-flashcards-btn')?.addEventListener('click', () => runNmBranchStudy('flashcards'));
