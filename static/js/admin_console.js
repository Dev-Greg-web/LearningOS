(() => {
  const MODULES = [
    { id: 'ai_video_factory', label: 'AI Video Factory', desc: 'Generowanie wideo i napisów', icon: '🎬', color: 'border-amber-400/40 bg-amber-500/15 text-amber-200' },
    { id: 'fiszki', label: 'Fiszki', desc: 'Powtórki i Shock Learning', icon: '📚', color: 'border-purple-400/40 bg-purple-500/15 text-purple-200' },
    { id: 'desk_dash', label: 'Desk Dash', desc: 'Zestawy i Ghost Run', icon: '🎮', color: 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200' },
    { id: 'canva_bulk', label: 'Canva Bulk Create', desc: 'Paczki ZIP i kolejka YT', icon: '🎨', color: 'border-amber-400/40 bg-orange-500/15 text-orange-200' },
    { id: 'notebook_manager', label: 'Notebook Manager', desc: 'Studio, Czat i Mapa Myśli', icon: '🧠', color: 'border-sky-400/40 bg-sky-500/15 text-sky-200' },
  ];

  let allUsers = [];
  let currentFilter = 'all';
  let searchQuery = '';
  let createSelected = new Set(['fiszki', 'desk_dash']);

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
      return `<button type="button" data-mod="${m.id}" class="module-row ${active ? 'active' : ''} w-full flex items-center justify-between gap-3 rounded-xl px-3 py-2 text-left">
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-sm">${m.icon}</span>
          <div class="min-w-0">
            <div class="text-xs font-semibold text-white truncate">${m.label}</div>
            <div class="text-[10px] text-gray-400 truncate">${m.desc}</div>
          </div>
        </div>
        <span class="cyber-switch" aria-hidden="true"></span>
      </button>`;
    }).join('');
    grid.querySelectorAll('[data-mod]').forEach((btn) => {
      btn.onclick = () => {
        const id = btn.dataset.mod;
        createSelected.has(id) ? createSelected.delete(id) : createSelected.add(id);
        renderCreateModules();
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
        ? '<span class="super-admin-badge rounded-full px-2 py-0.5 text-[10px] font-bold">✦ SUPER ADMIN</span>'
        : u.role === 'admin'
          ? '<span class="rounded-full border border-purple-400/40 bg-purple-500/20 px-2 py-0.5 text-[10px] font-semibold text-purple-200">ADMIN</span>'
          : '<span class="rounded-full border border-white/15 bg-white/5 px-2 py-0.5 text-[10px] text-gray-300">USER</span>';
      const statusBadge = u.is_active
        ? '<span class="inline-flex items-center gap-1 text-[11px] text-emerald-300"><span class="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse"></span>Aktywny</span>'
        : '<span class="inline-flex items-center gap-1 text-[11px] text-red-400"><span class="h-1.5 w-1.5 rounded-full bg-red-500"></span>Zablokowany</span>';
      const pills = (u.permissions || []).map((pid) => {
        const mod = MODULES.find((m) => m.id === pid);
        return mod ? `<span class="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[10px] font-medium ${mod.color}"><span>${mod.icon}</span><span>${mod.label}</span></span>` : '';
      }).join('');
      const actions = isSuper
        ? '<span class="super-admin-badge rounded-xl px-3 py-1.5 text-[11px] font-semibold">🛡️ Chronione konto główne</span>'
        : `<div class="flex flex-wrap gap-1.5">
            <button data-act="edit" data-id="${u.id}" class="rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] text-gray-200 hover:bg-white/10">⚙️ Uprawnienia</button>
            <button data-act="pw" data-id="${u.id}" class="rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] text-amber-200 hover:bg-amber-500/20">🔑 Hasło</button>
            <button data-act="toggle" data-id="${u.id}" class="rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] ${u.is_active ? 'text-orange-300' : 'text-emerald-300'} hover:bg-white/10">${u.is_active ? '🚫 Zablokuj' : '✅ Odblokuj'}</button>
            <button data-act="del" data-id="${u.id}" class="rounded-lg border border-red-500/30 bg-red-500/10 px-2.5 py-1 text-[11px] text-red-300 hover:bg-red-500/20">🗑️ Usuń</button>
          </div>`;
      return `<div class="profile-card rounded-2xl p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <div class="p-[2px] rounded-full ${ringCls}"><div class="flex h-12 w-12 items-center justify-center rounded-full bg-[#090c14] text-sm font-extrabold text-white">${u.username.slice(0, 2).toUpperCase()}</div></div>
            <div>
              <div class="flex flex-wrap items-center gap-2"><span class="text-sm font-bold text-white">${u.username}</span>${roleBadge}${statusBadge}</div>
              <div class="mt-1 flex flex-wrap gap-2 text-[11px] text-gray-400">
                <span class="rounded-md bg-white/5 px-1.5 py-0.5">📚 ${u.flashcard_decks_count || 0} talii fiszek</span>
                <span class="rounded-md bg-white/5 px-1.5 py-0.5">🎮 ${u.desk_dash_count || 0} Desk Dash</span>
                <span class="rounded-md bg-white/5 px-1.5 py-0.5">🕒 ${fmtDate(u.last_login_at)}</span>
              </div>
            </div>
          </div>
          ${actions}
        </div>
        <div class="flex flex-wrap gap-1.5 pt-1 border-t border-white/5">${pills || '<span class="text-[11px] text-gray-500">Brak przypisanych modułów</span>'}</div>
      </div>`;
    }).join('');

    list.querySelectorAll('[data-act]').forEach((btn) => {
      const u = allUsers.find((x) => x.id === Number(btn.dataset.id));
      if (u) btn.onclick = () => handleUserAction(btn.dataset.act, u);
    });
  }

  function openModal(title, html) {
    $('modal-title').textContent = title;
    $('modal-body').innerHTML = html;
    $('admin-modal').classList.remove('hidden');
    $('admin-modal').classList.add('flex');
  }
  const closeModal = () => {
    $('admin-modal').classList.add('hidden');
    $('admin-modal').classList.remove('flex');
  };

  async function handleUserAction(act, u) {
    if (act === 'toggle') {
      await api(`/api/admin/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: !u.is_active }) });
      await refreshAll();
    } else if (act === 'edit') {
      const sel = new Set(u.permissions || []);
      openModal(`Uprawnienia: ${u.username}`, `
        <label class="block text-gray-300">Rola</label>
        <select id="m-role" class="w-full rounded-lg border border-white/10 bg-[#090c14] p-2 text-white">
          <option value="user" ${u.role === 'user' ? 'selected' : ''}>Użytkownik</option>
          <option value="admin" ${u.role === 'admin' ? 'selected' : ''}>Administrator</option>
        </select>
        <div class="space-y-1.5 pt-1">${MODULES.map((m) => `<label class="flex items-center gap-2 text-gray-200"><input type="checkbox" value="${m.id}" ${sel.has(m.id) ? 'checked' : ''} class="m-perm accent-amber-500"/> ${m.icon} ${m.label}</label>`).join('')}</div>
        <button id="m-save-edit" class="btn-shimmer w-full rounded-lg py-2 font-bold text-white">Zapisz zmiany</button>
      `);
      $('m-save-edit').onclick = async () => {
        const perms = Array.from(document.querySelectorAll('.m-perm:checked')).map((el) => el.value);
        await api(`/api/admin/users/${u.id}`, { method: 'PATCH', body: JSON.stringify({ role: $('m-role').value, permissions: perms }) });
        closeModal();
        await refreshAll();
      };
    } else if (act === 'pw') {
      openModal(`Reset hasła: ${u.username}`, `
        <div class="flex gap-2">
          <input id="m-new-pw" type="text" placeholder="Nowe hasło" class="flex-1 rounded-lg border border-white/10 bg-[#090c14] p-2 text-white" />
          <button id="m-gen-pw" type="button" class="rounded-lg border border-white/10 px-2.5 text-amber-300">Generuj</button>
        </div>
        <button id="m-save-pw" class="btn-shimmer w-full rounded-lg py-2 font-bold text-white">Zapisz nowe hasło</button>
      `);
      $('m-gen-pw').onclick = () => { $('m-new-pw').value = genPw(); };
      $('m-save-pw').onclick = async () => {
        await api(`/api/admin/users/${u.id}/reset-password`, { method: 'POST', body: JSON.stringify({ password: $('m-new-pw').value }) });
        closeModal();
        await refreshAll();
      };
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

  async function loadUsers() {
    const data = await api('/api/admin/users');
    allUsers = data.users || [];
    renderUsers();
  }

  async function loadLogs() {
    const { logs } = await api('/api/admin/logs');
    const box = $('audit-logs-list');
    if (!logs.length) {
      box.innerHTML = '<p class="text-gray-500">Brak zarejestrowanych zdarzeń.</p>';
      return;
    }
    box.innerHTML = logs.map((l) => `<div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/5 bg-[#090c14]/75 px-3 py-2">
      <div class="flex items-center gap-2">
        <span class="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">${l.event_type}</span>
        <span class="text-gray-200"><strong>${l.actor}</strong> → ${l.target || '—'}</span>
        <span class="text-gray-400">${l.details || ''}</span>
      </div>
      <span class="text-[11px] text-gray-500">${l.ip_address} • ${fmtDate(l.created_at)}</span>
    </div>`).join('');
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
        await api('/api/admin/users', {
          method: 'POST',
          body: JSON.stringify({ username: $('new-username').value.trim(), password: $('new-password').value, role: $('new-role').value, permissions: Array.from(createSelected) }),
        });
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
      btn.onclick = () => {
        document.querySelectorAll('.filter-pill').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        currentFilter = btn.dataset.filter;
        renderUsers();
      };
    });
    $('refresh-logs-btn').onclick = loadLogs;
    $('modal-close').onclick = closeModal;
    $('admin-logout-btn').onclick = async () => { await fetch('/api/auth/logout', { method: 'POST' }); window.location.href = '/login'; };
    if (window.lucide) window.lucide.createIcons();
    refreshAll();
  });
})();
