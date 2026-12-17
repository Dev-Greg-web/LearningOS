// Zaawansowane notatki samoprzylepne (tytuł, formatowanie, kolory, zwijanie, ukrywanie)
(function () {
  const BG_COLORS = ['#fef9c3', '#e0f2fe', '#dcfce7', '#fce7f3', '#f3e8ff'];
  let _notesHidden = false;

  function buildNoteCard(item, selected, isEraser, tool, overlayEl, el, handlers) {
    if (_notesHidden || item.hidden) { el.style.display = 'none'; return; }
    el.className = 'wb-note-card flex flex-col overflow-hidden text-slate-900 select-none';
    el.style.width = item.collapsed ? 'auto' : `${item.w || 24}%`;
    el.style.minWidth = item.collapsed ? '120px' : '180px';
    if (!item.collapsed && item.h) el.style.minHeight = `${item.h}%`;
    el.style.background = item.bgColor || '#fef9c3';
    el.style.color = item.textColor || '#0f172a';
    if (selected && !isEraser && tool === 'browse') el.classList.add('wb-selected-ring');

    // Nagłówek (uchwyt przeciągania + tytuł + akcje)
    const head = document.createElement('div');
    head.className = 'flex items-center justify-between gap-1 px-2 py-1 border-b border-black/10 cursor-move bg-black/[0.04]';
    const titleInp = document.createElement('input');
    titleInp.type = 'text';
    titleInp.value = item.title || 'Notatka';
    titleInp.placeholder = 'Tytuł...';
    titleInp.className = 'bg-transparent outline-none text-[11px] font-bold w-full min-w-[60px]';
    titleInp.style.color = item.textColor || '#0f172a';
    titleInp.onpointerdown = (e) => { if (!isEraser) e.stopPropagation(); };
    titleInp.oninput = () => { item.title = titleInp.value; handlers.onSave(); };

    const btns = document.createElement('div');
    btns.className = 'flex items-center gap-0.5 shrink-0';
    const mkBtn = (icon, title, fn) => {
      const b = document.createElement('button');
      b.type = 'button'; b.title = title;
      b.className = 'rounded p-0.5 hover:bg-black/10 transition';
      b.innerHTML = `<i data-lucide="${icon}" class="h-3 w-3"></i>`;
      b.onpointerdown = (e) => e.stopPropagation();
      b.onclick = (e) => { e.stopPropagation(); if (!isEraser) fn(); };
      return b;
    };

    btns.append(
      mkBtn(item.collapsed ? 'maximize-2' : 'minimize-2', item.collapsed ? 'Rozwiń' : 'Zwiń', () => {
        item.collapsed = !item.collapsed; handlers.onSave(); handlers.onRefresh();
      }),
      mkBtn('eye-off', 'Ukryj notatkę (bez usuwania)', () => {
        item.hidden = true; handlers.onSave(); handlers.onRefresh();
      }),
      mkBtn('copy', 'Duplikuj notatkę', () => handlers.onDuplicate(item.id)),
      mkBtn('x', 'Usuń notatkę', () => handlers.onRemoveEmpty(item.id))
    );

    head.append(titleInp, btns);
    head.onpointerdown = (e) => handlers.onItemPointerDown(e, overlayEl, item, el);
    el.appendChild(head);

    if (item.collapsed) return;

    // Pasek formatowania (B, I, U, Lista, Kolor tła)
    const fmt = document.createElement('div');
    fmt.className = 'wb-note-fmt flex flex-wrap items-center gap-1 px-2 py-1 border-b border-black/10 text-[10px] bg-white/30';
    const cmdBtn = (icon, title, cmd) => mkBtn(icon, title, () => {
      body.focus();
      try { document.execCommand(cmd, false, null); } catch (_) {}
      item.html = body.innerHTML; item.text = body.innerText; handlers.onSave();
    });
    fmt.append(
      cmdBtn('bold', 'Pogrubienie', 'bold'),
      cmdBtn('italic', 'Kursywa', 'italic'),
      cmdBtn('underline', 'Podkreślenie', 'underline'),
      cmdBtn('list', 'Lista punktowana', 'insertUnorderedList')
    );

    const sep = document.createElement('span');
    sep.className = 'h-3 w-px bg-black/15 mx-0.5';
    fmt.appendChild(sep);

    BG_COLORS.forEach((bg) => {
      const sw = document.createElement('button');
      sw.type = 'button'; sw.title = 'Kolor tła notatki';
      sw.className = 'h-3 w-3 rounded-full border border-black/25';
      sw.style.background = bg;
      sw.onpointerdown = (e) => e.stopPropagation();
      sw.onclick = (e) => { e.stopPropagation(); item.bgColor = bg; el.style.background = bg; handlers.onSave(); };
      fmt.appendChild(sw);
    });

    const txtCol = document.createElement('input');
    txtCol.type = 'color'; txtCol.value = item.textColor || '#0f172a'; txtCol.title = 'Kolor tekstu';
    txtCol.className = 'h-3.5 w-4 cursor-pointer bg-transparent border-0 p-0 ml-auto';
    txtCol.onpointerdown = (e) => e.stopPropagation();
    txtCol.oninput = () => {
      item.textColor = txtCol.value; body.style.color = txtCol.value; titleInp.style.color = txtCol.value; handlers.onSave();
    };
    fmt.appendChild(txtCol);
    el.appendChild(fmt);

    // Treść notatki (auto-zapis)
    const body = document.createElement('div');
    body.contentEditable = isEraser ? 'false' : 'true';
    body.className = 'px-2.5 py-2 text-xs leading-relaxed outline-none min-h-[56px] max-h-[200px] overflow-y-auto cursor-text';
    body.style.color = item.textColor || '#0f172a';
    if (item.html) body.innerHTML = item.html;
    else body.textContent = item.text || '';
    body.onpointerdown = (e) => { if (!isEraser) e.stopPropagation(); };
    body.oninput = () => { item.html = body.innerHTML; item.text = body.innerText; handlers.onSave(); };
    el.appendChild(body);
  }

  window.WorkbookNotesUI = {
    buildNoteCard,
    isHidden: () => _notesHidden,
    toggleHiddenAll: () => { _notesHidden = !_notesHidden; return _notesHidden; },
  };
})();
