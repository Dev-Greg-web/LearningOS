    const NM_BRANCH_PALETTE = ['#f59e0b', '#10b981', '#8b5cf6', '#06b6d4', '#f43f5e', '#38bdf8'];
    const NM_COLOR_HEX = {
      amber: '#f59e0b',
      emerald: '#10b981',
      violet: '#8b5cf6',
      cyan: '#06b6d4',
      rose: '#f43f5e',
      sky: '#38bdf8',
    };

    const nmTreeBindings = new WeakMap();

    function bindNmTreeEvents(treeEl, rootNode, positioned) {
      const state = { rootNode, byId: new Map(positioned.map((p) => [String(p.nid), p])) };
      const bound = nmTreeBindings.has(treeEl);
      nmTreeBindings.set(treeEl, state);
      if (bound) return;
      treeEl.addEventListener('click', (ev) => {
        const target = ev.target;
        if (!(target instanceof Element)) return;
        const current = nmTreeBindings.get(treeEl);
        if (!current) return;
        const collapse = target.closest('[data-nm-toggle-collapse]');
        if (collapse && treeEl.contains(collapse)) {
          ev.stopPropagation();
          const tid = collapse.getAttribute('data-nm-toggle-collapse');
          if (!tid) return;
          if (nmState.mmCollapsedIds.has(tid)) nmState.mmCollapsedIds.delete(tid);
          else nmState.mmCollapsedIds.add(tid);
          renderNmMindMapTree(current.rootNode);
          return;
        }
        const button = target.closest('[data-nm-node-id]');
        if (!button || !treeEl.contains(button)) return;
        const p = current.byId.get(button.getAttribute('data-nm-node-id'));
        if (!p) return;
        if (nmState.mmFocusBranchId && p.depth > 0) nmState.mmFocusBranchId = p.branchId;
        selectNmNodeOnCard(p.node, p.pathLabels, current.rootNode);
      });
    }

    function applyNmStageTransform() {
      const stage = document.getElementById('nm-mm-stage');
      if (stage) {
        stage.style.transform = `translate(${nmState.mmPanX}px, ${nmState.mmPanY}px) scale(${nmState.mmZoom})`;
      }
      updateNmMinimapCamera();
    }

    function updateNmMinimapCamera() {
      const vp = document.getElementById('nm-mm-viewport');
      const camRect = document.getElementById('nm-mm-minimap-cam');
      if (!vp || !camRect) return;
      const bw = Math.max(nmState.mmLayoutBounds.width, 1);
      const bh = Math.max(nmState.mmLayoutBounds.height, 1);
      const scale = Math.min(152 / bw, 76 / bh);
      const vx = Math.max(0, -nmState.mmPanX / nmState.mmZoom) * scale + 4;
      const vy = Math.max(0, -nmState.mmPanY / nmState.mmZoom) * scale + 4;
      const vw = Math.min(152, (vp.clientWidth / nmState.mmZoom) * scale);
      const vh = Math.min(76, (vp.clientHeight / nmState.mmZoom) * scale);
      camRect.setAttribute('x', String(vx.toFixed(1)));
      camRect.setAttribute('y', String(vy.toFixed(1)));
      camRect.setAttribute('width', String(Math.max(12, vw).toFixed(1)));
      camRect.setAttribute('height', String(Math.max(10, vh).toFixed(1)));
    }

    function selectNmNodeOnCard(found, pathLabels, rootNode) {
      nmState.selectedNode = found;
      nmState.mmRecallRevealed = false;
      const bc = document.getElementById('nm-node-breadcrumbs');
      if (bc) bc.textContent = pathLabels.join(' › ');
      document.getElementById('nm-node-title').textContent = `${found.icon || '💡'} ${found.label || 'Węzeł'}`;

      const sumEl = document.getElementById('nm-node-summary');
      const revBtn = document.getElementById('nm-node-reveal-btn');
      const copyBtn = document.getElementById('nm-node-copy-btn');
      const rawSummary = found.summary || 'Brak opisu TapNote dla tego kafelka — kliknij „Wzbogać kafelki (styl TapNote)” lub wpisz własny.';
      if (nmState.mmActiveRecall && !nmState.mmRecallRevealed) {
        sumEl.textContent = 'Tryb Active Recall aktywny — przypomnij sobie odpowiedź z głowy, a następnie kliknij „Sprawdź odpowiedź”.';
        sumEl.classList.add('italic', 'text-amber-200/80');
        revBtn?.classList.remove('hidden');
      } else {
        sumEl.textContent = rawSummary;
        sumEl.classList.remove('italic', 'text-amber-200/80');
        revBtn?.classList.add('hidden');
      }
      copyBtn?.classList.remove('hidden');

      const editBox = document.getElementById('nm-node-edit-box');
      if (editBox) {
        editBox.classList.remove('hidden');
        const iconInp = document.getElementById('nm-node-edit-icon');
        if (iconInp) iconInp.value = found.icon || '💡';
        document.getElementById('nm-node-edit-label').value = found.label || '';
        document.getElementById('nm-node-edit-summary').value = found.summary || '';
      }
      const stPill = document.getElementById('nm-node-status-pill');
      if (stPill) {
        if (found.status === 'mastered') {
          stPill.textContent = 'Opanowane';
          stPill.className = 'rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300';
          stPill.classList.remove('hidden');
        } else if (found.status === 'review') {
          stPill.textContent = 'Do powtórki';
          stPill.className = 'rounded-full border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-300';
          stPill.classList.remove('hidden');
        } else if (found.status === 'hard') {
          stPill.textContent = 'Trudne';
          stPill.className = 'rounded-full border border-red-400/40 bg-red-500/15 px-2 py-0.5 text-[10px] font-semibold text-red-300';
          stPill.classList.remove('hidden');
        } else {
          stPill.classList.add('hidden');
        }
      }
      ['nm-node-ask-chat-btn', 'nm-node-to-flashcards-btn', 'nm-node-to-quiz-btn'].forEach((bid) => {
        const b = document.getElementById(bid);
        if (b) b.disabled = false;
      });
      renderNmMindMapTree(rootNode);
    }

    function renderNmMindMapTree(rootNode) {
      const treeEl = document.getElementById('nm-mindmap-tree');
      const svgEl = document.getElementById('nm-mm-edges-svg');
      const miniSvg = document.getElementById('nm-mm-minimap-svg');
      if (!treeEl || !rootNode || typeof rootNode !== 'object' || !(rootNode.id || rootNode.label)) return;

      // 1. Spłaszcz wszystkie węzły dla licznika opanowania
      const allNodes = [];
      (function collectAll(n) {
        allNodes.push(n);
        (Array.isArray(n.children) ? n.children : []).filter(Boolean).forEach(collectAll);
      })(rootNode);
      const masteredCnt = allNodes.filter((n) => n.status === 'mastered').length;
      const progPill = document.getElementById('nm-mm-progress-pill');
      if (progPill) progPill.textContent = `Opanowano: ${masteredCnt}/${allNodes.length}`;

      // 2. Zbuduj drzewo widoczne z uwzględnieniem zwiniętych gałęzi i kolorów gałęzi poziomu 1
      const NODE_W = 264;
      const NODE_H = 56;
      const COL_GAP = 320;
      const ROW_GAP = 74;
      const positioned = [];
      const edges = [];

      function buildLayout(node, depth, branchId, branchHex, pathLabels) {
        const nid = node.id || node.label;
        const myPath = [...pathLabels, node.label || 'Węzeł'];
        const rawChildren = Array.isArray(node.children) ? node.children.filter(Boolean) : [];
        const isCollapsed = nmState.mmCollapsedIds.has(String(nid));
        const visibleChildren = isCollapsed ? [] : rawChildren;

        const childLayouts = visibleChildren.map((ch, idx) => {
          const bId = depth === 0 ? (ch.id || ch.label) : branchId;
          const bHex = depth === 0
            ? (NM_COLOR_HEX[ch.color] || (String(ch.color || '').startsWith('#') ? ch.color : NM_BRANCH_PALETTE[idx % NM_BRANCH_PALETTE.length]))
            : branchHex;
          return buildLayout(ch, depth + 1, bId, bHex, myPath);
        });

        let yCenter;
        if (!childLayouts.length) {
          yCenter = buildLayout.nextLeafY;
          buildLayout.nextLeafY += ROW_GAP;
        } else {
          yCenter = (childLayouts[0].y + childLayouts[childLayouts.length - 1].y) / 2;
        }

        const item = {
          node,
          nid,
          depth,
          branchId: depth === 0 ? 'root' : branchId,
          branchHex: depth === 0 ? '#f59e0b' : branchHex,
          pathLabels: myPath,
          x: depth * COL_GAP,
          y: yCenter,
          hiddenChildrenCount: isCollapsed ? rawChildren.length : 0,
          hasChildren: rawChildren.length > 0,
          isCollapsed,
        };
        positioned.push(item);
        childLayouts.forEach((chItem) => {
          edges.push({ from: item, to: chItem, color: chItem.branchHex, branchId: chItem.branchId });
        });
        return item;
      }
      buildLayout.nextLeafY = 24;
      buildLayout(rootNode, 0, 'root', '#f59e0b', []);

      const maxX = Math.max(...positioned.map((p) => p.x + NODE_W + 40), 700);
      const maxY = Math.max(...positioned.map((p) => p.y + NODE_H + 40), 380);
      nmState.mmLayoutBounds = { width: maxX, height: maxY };

      treeEl.style.width = `${maxX}px`;
      treeEl.style.height = `${maxY}px`;
      if (svgEl) {
        svgEl.setAttribute('width', String(maxX));
        svgEl.setAttribute('height', String(maxY));
        svgEl.style.position = 'absolute';
        svgEl.style.top = '0';
        svgEl.style.left = '0';
      }

      const query = (nmState.mmSearch || '').trim().toLowerCase();
      const focusBranch = nmState.mmFocusBranchId;

      // 3. Rysuj krzywe cubic-bezier SVG
      if (svgEl) {
        svgEl.innerHTML = edges.map((e) => {
          const x1 = e.from.x + NODE_W;
          const y1 = e.from.y + NODE_H / 2;
          const x2 = e.to.x;
          const y2 = e.to.y + NODE_H / 2;
          const cx1 = x1 + (x2 - x1) * 0.5;
          const cx2 = x2 - (x2 - x1) * 0.5;
          const dimmed = focusBranch && e.branchId !== focusBranch;
          return `<path d="M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}" fill="none" stroke="${e.color}" stroke-width="${dimmed ? '1.5' : '2.4'}" stroke-opacity="${dimmed ? '0.18' : '0.78'}" />`;
        }).join('');
      }

      // 4. Rysuj wyłącznie kompaktowe pigułki (ZERO wall-of-text!)
      const statusDotColor = {
        mastered: '#10b981',
        review: '#f59e0b',
        hard: '#ef4444',
        new: '#64748b',
      };
      treeEl.innerHTML = positioned.map((p) => {
        const n = p.node;
        const isSelected = (nmState.selectedNode?.id || nmState.selectedNode?.label) === p.nid;
        const isMatch = query && String(n.label || '').toLowerCase().includes(query);
        const dimSearch = query && !isMatch;
        const dimFocus = focusBranch && p.depth > 0 && p.branchId !== focusBranch;
        const recallBlur = nmState.mmActiveRecall && p.depth > 0 && !isSelected;
        const opacity = (dimSearch || dimFocus) ? '0.28' : '1';
        const dotHex = statusDotColor[n.status || 'new'] || '#64748b';
        const borderStyle = isSelected || isMatch ? `border: 2px solid #f59e0b; box-shadow: 0 0 18px ${p.branchHex}55;` : `border: 1.5px solid ${p.branchHex}88;`;
        const collapseBtn = p.hasChildren
          ? `<button type="button" data-nm-toggle-collapse="${escapeHtml(p.nid)}" title="${p.isCollapsed ? 'Rozwiń' : 'Zwiń'}"
                     class="shrink-0 ml-1 rounded-full border border-slate-600/80 bg-[#0B0E14] px-1.5 py-0.2 text-[10px] font-bold text-slate-200 hover:border-amber-400">${p.isCollapsed ? `+${p.hiddenChildrenCount}` : '−'}</button>`
          : '';
        return `
          <div style="position:absolute; left:${p.x}px; top:${p.y}px; width:${NODE_W}px; height:${NODE_H}px; opacity:${opacity};"
               class="flex items-center">
            <button type="button" data-nm-node-id="${escapeHtml(p.nid)}"
                    style="${borderStyle} background: #131826;"
                    class="w-full h-full rounded-2xl px-3 flex items-center gap-2 text-left transition-all hover:brightness-110">
              <span class="shrink-0 h-2.5 w-2.5 rounded-full" style="background:${dotHex};" title="Status: ${escapeHtml(n.status || 'new')}"></span>
              <span class="shrink-0 text-sm">${escapeHtml(n.icon || '💡')}</span>
              <span class="text-xs font-semibold text-ink line-clamp-2 leading-tight whitespace-normal flex-1 ${recallBlur ? 'blur-[3px] hover:blur-none' : ''}">${escapeHtml(n.label || '')}</span>
              ${collapseBtn}
            </button>
          </div>
        `;
      }).join('');

      // 5. Mini-mapa Radar
      if (miniSvg) {
        const sc = Math.min(152 / maxX, 76 / maxY);
        const rects = positioned.map((p) => {
          const rx = (p.x * sc + 4).toFixed(1);
          const ry = (p.y * sc + 4).toFixed(1);
          const rw = Math.max(8, NODE_W * sc).toFixed(1);
          const rh = Math.max(4, NODE_H * sc).toFixed(1);
          return `<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="2" fill="${p.branchHex}" fill-opacity="0.75" />`;
        }).join('');
        miniSvg.innerHTML = `${rects}<rect id="nm-mm-minimap-cam" x="4" y="4" width="60" height="32" rx="2" fill="none" stroke="#f59e0b" stroke-width="1.2" stroke-dasharray="3 2" />`;
      }

      applyNmStageTransform();

      bindNmTreeEvents(treeEl, rootNode, positioned);
    }

    function fitNmMindMapToViewport() {
      const vp = document.getElementById('nm-mm-viewport');
      if (!vp) return;
      const bw = Math.max(nmState.mmLayoutBounds.width, 300);
      const bh = Math.max(nmState.mmLayoutBounds.height, 200);
      const fitScale = Math.min(1.15, Math.max(0.45, Math.min((vp.clientWidth - 40) / bw, (vp.clientHeight - 40) / bh)));
      nmState.mmZoom = +fitScale.toFixed(2);
      nmState.mmPanX = 24;
      nmState.mmPanY = Math.max(20, (vp.clientHeight - bh * nmState.mmZoom) / 2);
      applyNmStageTransform();
    }

    async function openNmMindMapModal(autoEnrich = false) {
      document.getElementById('nm-mindmap-modal')?.classList.remove('hidden');
      if (nmState.data?.mind_map && !autoEnrich) {
        renderNmMindMapTree(nmState.data.mind_map);
        setTimeout(fitNmMindMapToViewport, 30);
        return;
      }
      if (!nmState.notebookUrl) return;
      try {
        const res = await fetch('/api/notebook-manager/mind-map/load', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notebook_url: nmState.notebookUrl, enrich: autoEnrich }),
        });
        if (res.ok) {
          nmState.data = await res.json();
          if (nmState.data.mind_map) {
            renderNmMindMapTree(nmState.data.mind_map);
            setTimeout(fitNmMindMapToViewport, 30);
          }
        }
      } catch {}
    }


    document.getElementById('nm-open-mindmap-btn')?.addEventListener('click', () => openNmMindMapModal(false));
    document.getElementById('nm-mindmap-close-btn')?.addEventListener('click', () => {
      document.getElementById('nm-mindmap-modal')?.classList.add('hidden');
    });
    document.getElementById('nm-mm-zoom-in-btn')?.addEventListener('click', () => {
      nmState.mmZoom = Math.min(1.6, +(nmState.mmZoom + 0.12).toFixed(2));
      applyNmStageTransform();
    });
    document.getElementById('nm-mm-zoom-out-btn')?.addEventListener('click', () => {
      nmState.mmZoom = Math.max(0.45, +(nmState.mmZoom - 0.12).toFixed(2));
      applyNmStageTransform();
    });
    document.getElementById('nm-mm-zoom-fit-btn')?.addEventListener('click', fitNmMindMapToViewport);

    // Płynny Pan & Zoom (przeciąganie myszką + scroll) + Mini-mapa click
    (function setupNmPanZoom() {
      const vp = document.getElementById('nm-mm-viewport');
      if (!vp) return;
      let dragging = false;
      let startX = 0;
      let startY = 0;
      let basePanX = 0;
      let basePanY = 0;

      vp.addEventListener('mousedown', (ev) => {
        if (ev.target.closest('button') || ev.target.closest('#nm-mm-minimap')) return;
        dragging = true;
        startX = ev.clientX;
        startY = ev.clientY;
        basePanX = nmState.mmPanX;
        basePanY = nmState.mmPanY;
        vp.style.cursor = 'grabbing';
      });
      window.addEventListener('mousemove', (ev) => {
        if (!dragging) return;
        nmState.mmPanX = basePanX + (ev.clientX - startX);
        nmState.mmPanY = basePanY + (ev.clientY - startY);
        applyNmStageTransform();
      });
      window.addEventListener('mouseup', () => {
        if (!dragging) return;
        dragging = false;
        vp.style.cursor = 'grab';
      });
      vp.addEventListener('wheel', (ev) => {
        ev.preventDefault();
        const delta = ev.deltaY < 0 ? 0.08 : -0.08;
        nmState.mmZoom = Math.min(1.8, Math.max(0.4, +(nmState.mmZoom + delta).toFixed(2)));
        applyNmStageTransform();
      }, { passive: false });

      document.getElementById('nm-mm-minimap')?.addEventListener('click', (ev) => {
        const rect = ev.currentTarget.getBoundingClientRect();
        const relX = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
        const relY = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
        const targetX = relX * nmState.mmLayoutBounds.width;
        const targetY = relY * nmState.mmLayoutBounds.height;
        nmState.mmPanX = vp.clientWidth / 2 - targetX * nmState.mmZoom;
        nmState.mmPanY = vp.clientHeight / 2 - targetY * nmState.mmZoom;
        applyNmStageTransform();
      });
    })();

