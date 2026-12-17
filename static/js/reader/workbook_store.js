// Stan, historia Undo/Redo, schowek i synchronizacja adnotacji Smart Workbook
(function () {
  const MAX_HISTORY = 60;
  let _bookId = null;
  let _annotations = [];
  let _undoStack = [];
  let _redoStack = [];
  let _selectedIds = new Set();
  let _clipboard = [];
  let _loadSeq = 0;
  const _saveTimers = new Map();

  const clone = (list) => JSON.parse(JSON.stringify(list || []));
  const cacheKey = (id) => `br_ann_${id}`;

  function saveLocal() {
    if (!_bookId) return;
    try { localStorage.setItem(cacheKey(_bookId), JSON.stringify(_annotations)); } catch (_) {}
  }

  function scheduleSync() {
    saveLocal();
    if (!_bookId) return;
    const bookId = _bookId, snapshot = clone(_annotations);
    clearTimeout(_saveTimers.get(bookId));
    _saveTimers.set(bookId, setTimeout(async () => {
      _saveTimers.delete(bookId);
      try {
        const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/annotations`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ annotations: snapshot }),
        });
        if (!res.ok) console.warn('[WorkbookStore] Synchronizacja adnotacji nie powiodła się:', bookId, res.status);
      } catch (err) { console.warn('[WorkbookStore] Brak połączenia podczas synchronizacji adnotacji:', bookId, err); }
    }, 450));
  }

  function pushHistory() {
    _undoStack.push(clone(_annotations));
    if (_undoStack.length > MAX_HISTORY) _undoStack.shift();
    _redoStack = [];
  }

  function undo() {
    if (!_undoStack.length) return false;
    _redoStack.push(clone(_annotations));
    _annotations = _undoStack.pop();
    pruneSelection();
    scheduleSync();
    return true;
  }

  function redo() {
    if (!_redoStack.length) return false;
    _undoStack.push(clone(_annotations));
    _annotations = _redoStack.pop();
    pruneSelection();
    scheduleSync();
    return true;
  }

  function pruneSelection() {
    const valid = new Set(_annotations.map((a) => a.id));
    _selectedIds = new Set([..._selectedIds].filter((id) => valid.has(id)));
  }

  async function loadForBook(bookId) {
    const seq = ++_loadSeq;
    _bookId = bookId;
    _undoStack = [];
    _redoStack = [];
    _selectedIds.clear();
    try { _annotations = JSON.parse(localStorage.getItem(cacheKey(bookId)) || '[]'); } catch (_) { _annotations = []; }
    try {
      const res = await fetch(`/api/books/${encodeURIComponent(bookId)}/annotations`);
      if (res.ok) {
        const data = await res.json();
        if (seq !== _loadSeq) return;
        if (Array.isArray(data.annotations) && data.annotations.length > _annotations.length) {
          _annotations = data.annotations;
          saveLocal();
        }
      } else if (seq === _loadSeq) console.warn('[WorkbookStore] Pobranie adnotacji nie powiodło się:', res.status);
    } catch (err) { if (seq === _loadSeq) console.warn('[WorkbookStore] Nie udało się pobrać adnotacji:', err); }
  }

  function addItem(item, recordHistory = true) {
    if (recordHistory) pushHistory();
    _annotations.push(item);
    _selectedIds = new Set([item.id]);
    scheduleSync();
    return item;
  }

  function removeIds(ids) {
    const target = new Set(Array.isArray(ids) ? ids : [ids]);
    if (!target.size || !_annotations.some((a) => target.has(a.id))) return false;
    pushHistory();
    _annotations = _annotations.filter((a) => !target.has(a.id));
    target.forEach((id) => _selectedIds.delete(id));
    scheduleSync();
    return true;
  }

  function clearPages(pages) {
    const set = new Set(pages.filter((p) => p > 0));
    if (!set.size || !_annotations.some((a) => set.has(a.page))) return false;
    pushHistory();
    _annotations = _annotations.filter((a) => !set.has(a.page));
    pruneSelection();
    scheduleSync();
    return true;
  }

  function select(id, additive = false) {
    if (!additive) _selectedIds.clear();
    if (id) _selectedIds.add(id);
  }

  function toggleSelect(id) {
    if (_selectedIds.has(id)) _selectedIds.delete(id);
    else _selectedIds.add(id);
  }

  function getSelectedItems() {
    return _annotations.filter((a) => _selectedIds.has(a.id));
  }

  function copySelected() {
    const items = getSelectedItems();
    if (!items.length) return false;
    _clipboard = clone(items);
    return true;
  }

  function pasteClipboard(targetPage = null) {
    if (!_clipboard.length) return [];
    pushHistory();
    const created = _clipboard.map((src, idx) => {
      const copy = clone(src);
      copy.id = `a_${Date.now()}_${idx}_${Math.random().toString(36).slice(2, 6)}`;
      if (targetPage) copy.page = targetPage;
      if (typeof copy.x === 'number') copy.x = Math.min(92, copy.x + 2.5);
      if (typeof copy.y === 'number') copy.y = Math.min(92, copy.y + 2.5);
      if (Array.isArray(copy.points)) {
        copy.points = copy.points.map(([px, py]) => [Math.min(98, px + 2.5), Math.min(98, py + 2.5)]);
      }
      _annotations.push(copy);
      return copy;
    });
    _selectedIds = new Set(created.map((c) => c.id));
    _clipboard = clone(created);
    scheduleSync();
    return created;
  }

  function duplicateSelected() {
    return copySelected() ? pasteClipboard(null) : [];
  }

  window.WorkbookStore = {
    getAll: () => _annotations,
    getByPage: (page) => _annotations.filter((a) => a.page === page),
    getById: (id) => _annotations.find((a) => a.id === id),
    getSelectedIds: () => _selectedIds,
    getSelectedItems,
    select,
    toggleSelect,
    clearSelection: () => _selectedIds.clear(),
    loadForBook,
    pushHistory,
    scheduleSync,
    addItem,
    removeIds,
    clearPages,
    undo,
    redo,
    canUndo: () => _undoStack.length > 0,
    canRedo: () => _redoStack.length > 0,
    copySelected,
    pasteClipboard,
    duplicateSelected,
  };
})();
