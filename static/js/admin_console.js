(() => {
  const MODULES = [
    { id: 'ai_video_factory', label: 'AI Video Factory', desc: 'Generowanie wideo i napisów', icon: '🎬', color: 'border-amber-400/40 bg-amber-500/15 text-amber-200' },
    { id: 'fiszki', label: 'Fiszki', desc: 'Powtórki i Shock Learning', icon: '🧠', color: 'border-purple-400/40 bg-purple-500/15 text-purple-200' },
    { id: 'desk_dash', label: 'Desk Dash', desc: 'Zestawy i Ghost Run', icon: '🎮', color: 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200' },
    { id: 'canva_bulk', label: 'Canva Bulk Create', desc: 'Paczki ZIP i kolejka YT', icon: '🎨', color: 'border-amber-400/40 bg-orange-500/15 text-orange-200' },
    { id: 'notebook_manager', label: 'Notebook Manager', desc: 'Studio, Czat i Mapa Myśli', icon: '📓', color: 'border-sky-400/40 bg-sky-500/15 text-sky-200' },
    { id: 'book_reader', label: 'Book Reader 3D', desc: 'PDF, zakładki i notatki', icon: '📖', color: 'border-amber-400/40 bg-amber-500/15 text-amber-200' },
  ];

  let allUsers = [];
  let currentFilter = 'all';
  let searchQuery = '';
  let createSelected = new Set(['fiszki', 'desk_dash']);
  let openInline = { id: null, mode: null };

  const $ = (id) => document.getElementById(id);
  const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString('pl-PL', { dateStyle: 'short', timeStyle: 'short' }) : 'Brak');
  const genPw = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789!@#$'[b % 59]).join('');

  async function api(url, opts = {}) {
    const res = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Błąd HTTP ${res.status}`);
    return data;
  }

  function renderCreateModules() {
    const grid = $('create-modules-grid');
    grid.innerHTML = MODULES.map((m) => {
      const active = createSelected.has(m.id);
      return `<label class="module-row ${active ? 'active' : ''} w-full flex items-center justify-between gap-3 rounded-xl px-3 py-2.5">
        <input type="checkbox" name="modules" value="${m.id}" ${active ? 'checked' : ''} class="sr-only" />
        <div class="flex items-center gap-3 min-w-0">
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/5 text-base">${m.icon}</span>
          <div class="min-w-0">
            <div class="text-xs font-semibold text-white truncate">${m.label}</div>
            <div class="text-[11px] text-gray-400 truncate">${m.desc}</div>
          </div>
        </div>
        <span class="cyber-switch" aria-hidden="true"></span>
      </label>`;
    }).join('');
    grid.querySelectorAll('input[name="modules"]').forEach((cb) => {
      cb.onchange = () => {
        cb.checked ? createSelected.add(cb.value) : createSelected.delete(cb.value);
        cb.closest('.module-row').classList.toggle('active', cb.checked);
      };
    });
  }

  async function loadOverview() {
    const { overview: o } = await api('/api/admin/overview');
    $('kpi-users').textContent = `${o.active_users} / ${o.total_users}`;
    $('kpi-users-sub').textContent = `${o.active_users} aktywnych kont`;
    $('kpi-resources').textContent = `${o.flashcard_decks_total + o.desk_dash_decks_total}`;
    $('kpi-resources-sub').textContent = `${o.flashcard_decks_total} fiszek • ${o.desk_dash_decks_total} Desk Dash`;
    $('kpi-db').textContent = o.db_engine;
    $('kpi-last-login').textContent = o.last_login_user || 'Brak danych';
    $('kpi-last-login-time').textContent = fmtDate(o.last_login_at);
  }

  function buildInlinePanel(u) {
    if (openInline.id !== u.id) return '';
    if (openInline.mode === 'edit') {
      const sel = new Set(u.permissions || []);
      return `<div class="mt-3 rounded-xl border border-amber-400/30 bg-[#090c14]/95 p-3.5 space-y-3">
        <div class="flex items-center justify-between"><span class="text-xs font-bold text-amber-300">⚙️ Edycja uprawnień i roli</span>
          <select id="inl-role-${u.id}" class="rounded-lg border border-white/15 bg-[#0d101a] px-2.5 py-1 text-xs text-white">
            <option value="user" ${u.role === 'user' ? 'selected' : ''}>Użytkownik</option>
            <option value="admin" ${u.role === 'admin' ? 'selected' : ''}>Administrator</option>
          </select>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5">${MODULES.map((m) => `<label class="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1.5 text-xs text-gray-200 cursor-pointer"><input type="checkbox" value="${m.id}" ${sel.has(m.id) ? 'checked' : ''} class="inl-perm-${u.id} accent-amber-500" /> ${m.icon} ${m.label}</label>`).join('')}</div>
        <div class="flex justify-end gap-2"><button data-inl-cancel class="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-gray-300">Anuluj</button><button data-inl-save="edit" data-id="${u.id}" class="rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-bold text-gray-950">Zapisz zmiany</button></div>
      </div>`;
    }
    if (openInline.mode === 'pw') {
      return `<div class="mt-3 rounded-xl border border-amber-400/30 bg-[#090c14]/95 p-3.5 space-y-2.5">
        <div class="text-xs font-bold text-amber-300">🔑 Reset hasła dla ${u.username}</div>
        <div class="flex gap-2">
          <input id="inl-pw-${u.id}" type="text" placeholder="Wpisz nowe hasło..." class="flex-1 rounded-lg border border-white/15 bg-[#0d101a] px-3 py-1.5 text-xs text-white" />
          <button data-inl-gen="${u.id}" type="button" class="rounded-lg border border-amber-400/30 px-2.5 text-xs text-amber-300">⚡ Generuj</button>
        </div>
        <div class="flex justify-end gap-2"><button data-inl-cancel class="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-gray-300">Anuluj</button><button data-inl-save="pw" data-id="${u.id}" class="rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-bold text-gray-950">Zapisz hasło</button></div>
      </div>`;
    }
    return '';
  }

  function renderUsers() {
    const list = $('users-list');
    const filtered = allUsers.filter((u) => {
      if (searchQuery && !u.username.toLowerCase().includes(searchQuery)) return false;
      if (currentFilter === 'active') return u.is_active;
      if (currentFilter === 'blocked') return !u.is_active;
      if (currentFilter === 'admin') return u.role === 'admin';
      return true;
    });
    if (!filtered.length) {
      list.innerHTML = '<p class="text-xs text-gray-400 py-8 text-center">Brak kont spełniających kryteria.</p>';
      return;
    }
    list.innerHTML = filtered.map((u) => {
      const isSuper = u.id === 1;
      const ringCls = isSuper ? 'avatar-ring-super' : 'avatar-ring-user';
      const roleBadge = isSuper
        ? '<span class="super-admin-badge rounded-full px-2.5 py-0.5 text-[10px] font-bold">✦ SUPER ADMIN</span>'
        : u.role === 'admin'
          ? '<span class="rounded-full border border-purple-400/40 bg-purple-500/20 px-2.5 py-0.5 text-[10px] font-semibold text-purple-200">ADMIN</span>'
          : '<span class="rounded-full border border-white/15 bg-white/5 px-2.5 py-0.5 text-[10px] text-gray-300">USER</span>';
      const statusPill = u.is_active
        ? '<span class="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300"><span class="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse"></span>Aktywny</span>'
        : '<span class="inline-flex items-center gap-1.5 rounded-full border border-red-400/30 bg-red-500/15 px-2 py-0.5 text-[10px] font-semibold text-red-300"><span class="h-1.5 w-1.5 rounded-full bg-red-500"></span>Zablokowany</span>';
      const pills = (u.permissions || []).map((pid) => {
        const mod = MODULES.find((m) => m.id === pid);
        return mod ? `<span class="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium ${mod.color}"><span>${mod.icon}</span><span>${mod.label}</span></span>` : '';
      }).join('');
      const actions = isSuper
        ? '<span class="super-admin-badge rounded-xl px-3 py-1.5 text-[11px] font-semibold">🛡️ Chronione konto główne</span>'
        : `<div class="flex flex-wrap gap-1.5">
            <button data-act="edit" data-id="${u.id}" class="rounded-lg border border-purple-400/30 bg-purple-500/10 px-2.5 py-1 text-[11px] text-purple-200 hover:bg-purple-500/20">⚙️ Uprawnienia</button>
            <button data-act="pw" data-id="${u.id}" class="rounded-lg border border-amber-400/30 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-200 hover:bg-amber-500/20">🔑 Hasło</button>
            <button data-act="toggle" data-id="${u.id}" class="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-[11px] ${u.is_active ? 'text-orange-300 hover:bg-orange-500/15' : 'text-emerald-300 hover:bg-emerald-500/15'}">${u.is_active ? '🚫 Zablokuj' : '✅ Odblokuj'}</button>
            <button data-act="del" data-id="${u.id}" class="rounded-lg border border-red-500/35 bg-red-500/10 px-2.5 py-1 text-[11px] text-red-300 hover:bg-red-500/25">🗑️ Usuń</button>
          </div>`;
      return `<div class="user-profile-card p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <div class="p-[2px] rounded-full ${ringCls}"><div class="flex h-[46px] w-[46px] items-center justify-center rounded-full bg-[#090c14] text-sm font-extrabold text-white">${u.username.slice(0, 2).toUpperCase()}</div></div>
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-[1.15rem] font-bold text-white">${u.username}</span>${roleBadge}${statusPill}
            </div>
          </div>
          ${actions}
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-gray-300">
          <div class="rounded-lg border border-white/5 bg-white/[0.03] px-2.5 py-1.5">📚 <strong>${u.flashcard_decks_count || 0}</strong> talii fiszek</div>
          <div class="rounded-lg border border-white/5 bg-white/[0.03] px-2.5 py-1.5">🎮 <strong>${u.desk_dash_count || 0}</strong> talii Desk Dash</div>
          <div class="rounded-lg border border-white/5 bg-white/[0.03] px-2.5 py-1.5 truncate">🕒 Ostatnie logowanie: <strong>${fmtDate(u.last_login_at)}</strong></div>
        </div>
        <div class="flex flex-wrap gap-1.5 pt-1 border-t border-white/5">${pills || '<span class="text-[11px] text-gray-500">Brak przypisanych modułów</span>'}</div>
        ${buildInlinePanel(u)}
      </div>`;
    }).join('');

    list.querySelectorAll('[data-act]').forEach((btn) => {
      const u = allUsers.find((x) => x.id === Number(btn.dataset.id));
      if (u) btn.onclick = () => handleUserAction(btn.dataset.act, u);
    });
    list.querySelectorAll('[data-inl-cancel]').forEach((b) => { b.onclick = () => { openInline = { id: null, mode: null }; renderUsers(); }; });
    list.querySelectorAll('[data-inl-gen]').forEach((b) => { b.onclick = () => { $(`inl-pw-${b.dataset.inlGen}`).value = genPw(); }; });
    list.querySelectorAll('[data-inl-save]').forEach((b) => {
      b.onclick = async () => {
        const uid = Number(b.dataset.id);
        if (b.dataset.inlSave === 'edit') {
          const perms = Array.from(document.querySelectorAll(`.inl-perm-${uid}:checked`)).map((el) => el.value);
          await api(`/api/admin/users/${uid}`, { method: 'PATCH', body: JSON.stringify({ role: $(`inl-role-${uid}`).value, permissions: perms }) });
        } else {
          await api(`/api/admin/users/${uid}/reset-password`, { method: 'POST', body: JSON.stringify({ password: $(`inl-pw-${uid}`).value }) });
        }
        openInline = { id: null, mode: null };
        await refreshAll();
      };
    });
  }

  function openModal(title, html) {
    $('modal-title').textContent = title;
    $('modal-body').innerHTML = html;
    $('admin-modal').classList.remove('hidden');
    $('admin-modal').classList.add('flex');
  }
  const closeModal = () => { $('admin-modal').classList.add('hidden'); $('admin-modal').classList.remove('flex'); };

  async function handleUserAction(act, u) {
    if (act === 'toggle') {
      await api(`/api/admin/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: !u.is_active }) });
      await refreshAll();
    } else if (act === 'edit' || act === 'pw') {
      openInline = openInline.id === u.id && openInline.mode === act ? { id: null, mode: null } : { id: u.id, mode: act };
      renderUsers();
    } else if (act === 'del') {
      openModal(`Usuń konto: ${u.username}`, `
        <p class="text-gray-300">Wpisz <strong>${u.username}</strong> aby potwierdzić usunięcie konta.</p>
        <input id="m-del-confirm" type="text" class="w-full rounded-lg border border-white/10 bg-[#090c14] p-2 text-white" />
        <label class="flex items-center gap-2 text-gray-300"><input id="m-del-cleanup" type="checkbox" class="accent-red-500" /> Usuń także zestawy fiszek i Desk Dash tego użytkownika</label>
        <button id="m-confirm-del" class="w-full rounded-lg bg-red-600 py-2 font-bold text-white">Usuń trwale</button>
      `);
      $('m-confirm-del').onclick = async () => {
        if ($('m-del-confirm').value.trim() !== u.username) return;
        const cleanup = $('m-del-cleanup').checked ? 'true' : 'false';
        await api(`/api/admin/users/${u.id}?cleanup=${cleanup}`, { method: 'DELETE' });
        closeModal();
        await refreshAll();
      };
    }
  }

  async function loadUsers() { allUsers = (await api('/api/admin/users')).users || []; renderUsers(); }
  async function loadLogs() {
    const { logs } = await api('/api/admin/logs');
    const box = $('audit-logs-list');
    box.innerHTML = logs.length
      ? logs.map((l) => `<div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/5 bg-[#090c14]/75 px-3 py-2"><div class="flex items-center gap-2"><span class="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">${l.event_type}</span><span class="text-gray-200"><strong>${l.actor}</strong> → ${l.target || '—'}</span><span class="text-gray-400">${l.details || ''}</span></div><span class="text-[11px] text-gray-500">${l.ip_address} • ${fmtDate(l.created_at)}</span></div>`).join('')
      : '<p class="text-gray-500">Brak zarejestrowanych zdarzeń.</p>';
  }
  async function refreshAll() { await Promise.all([loadOverview(), loadUsers(), loadLogs()]); }

  document.addEventListener('DOMContentLoaded', () => {
    renderCreateModules();
    document.querySelectorAll('[data-role-seg]').forEach((btn) => {
      btn.onclick = () => {
        document.querySelectorAll('[data-role-seg]').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        $('new-role').value = btn.dataset.roleSeg;
      };
    });
    $('toggle-new-pw').onclick = () => { const inp = $('new-password'); inp.type = inp.type === 'password' ? 'text' : 'password'; };
    $('gen-password-btn').onclick = () => { $('new-password').type = 'text'; $('new-password').value = genPw(); };
    $('preset-all-btn').onclick = () => { createSelected = new Set(MODULES.map((m) => m.id)); renderCreateModules(); };
    $('preset-learn-btn').onclick = () => { createSelected = new Set(['fiszki', 'desk_dash']); renderCreateModules(); };
    $('create-user-form').onsubmit = async (e) => {
      e.preventDefault();
      const msg = $('create-user-msg');
      try {
        await api('/api/admin/users', { method: 'POST', body: JSON.stringify({ username: $('new-username').value.trim(), password: $('new-password').value, role: $('new-role').value, permissions: Array.from(createSelected) }) });
        $('create-user-form').reset();
        msg.textContent = 'Konto zostało utworzone.';
        msg.className = 'text-xs text-emerald-300';
        msg.classList.remove('hidden');
        await refreshAll();
      } catch (err) {
        msg.textContent = err.message;
        msg.className = 'text-xs text-red-400';
        msg.classList.remove('hidden');
      }
    };
    $('users-search').oninput = (e) => { searchQuery = e.target.value.trim().toLowerCase(); renderUsers(); };
    document.querySelectorAll('.filter-pill').forEach((btn) => {
      btn.onclick = () => { document.querySelectorAll('.filter-pill').forEach((b) => b.classList.remove('active')); btn.classList.add('active'); currentFilter = btn.dataset.filter; renderUsers(); };
    });
    $('refresh-logs-btn').onclick = loadLogs;
    $('modal-close').onclick = closeModal;
    $('admin-logout-btn').onclick = async () => { await fetch('/api/auth/logout', { method: 'POST' }); window.location.href = '/login'; };
    if (window.lucide) window.lucide.createIcons();
    refreshAll();
  });
})();
