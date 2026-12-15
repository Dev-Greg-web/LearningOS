(function () {
  const MODULE_MAP = {
    'video-factory': 'ai_video_factory',
    'fiszki': 'fiszki',
    'desk-dash': 'desk_dash',
    'canva-bulk': 'canva_bulk',
    'notebook-manager': 'notebook_manager'
  };

  const MODULE_LABELS = [
    ['ai_video_factory', 'AI Video Factory'],
    ['fiszki', 'Fiszki'],
    ['desk_dash', 'Desk Dash'],
    ['canva_bulk', 'Canva Bulk Create'],
    ['notebook_manager', 'Notebook Manager']
  ];

  async function initAuthAndPermissions() {
    let me = null;
    try {
      const res = await fetch('/api/auth/me', { credentials: 'same-origin' });
      if (!res.ok) return;
      me = await res.json();
    } catch (_e) {
      return;
    }

    const perms = new Set(me.permissions || []);
    const isAdmin = me.role === 'admin';

    Object.entries(MODULE_MAP).forEach(([domKey, permKey]) => {
      if (!isAdmin && !perms.has(permKey)) {
        document.querySelectorAll(`[data-os-module="${domKey}"]`).forEach((el) => {
          el.classList.add('hidden');
        });
      }
    });

    const adminBtn = document.getElementById('sidebar-admin-btn');
    if (adminBtn && isAdmin) {
      adminBtn.classList.remove('hidden');
      adminBtn.addEventListener('click', openAdminModal);
    }
  }

  function ensureAdminModal() {
    let modal = document.getElementById('admin-users-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'admin-users-modal';
    modal.className = 'fixed inset-0 z-50 hidden items-center justify-center bg-black/70 backdrop-blur-sm p-4';
    modal.innerHTML = `
      <div class="w-full max-w-2xl rounded-2xl border border-white/10 bg-[#121622] p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
        <div class="flex items-center justify-between mb-4">
          <h2 class="font-display text-lg font-bold text-white">Panel Administratora — Konta</h2>
          <button type="button" id="admin-modal-close" class="text-gray-400 hover:text-white text-sm">Zamknij ✕</button>
        </div>
        <form id="admin-create-form" class="space-y-3 rounded-xl border border-white/10 bg-[#0d101a] p-4 mb-5">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input id="admin-new-user" type="text" placeholder="Nick (login)" required class="rounded-lg border border-white/10 bg-[#161b2a] px-3 py-2 text-xs text-white" />
            <input id="admin-new-pass" type="password" placeholder="Hasło" required class="rounded-lg border border-white/10 bg-[#161b2a] px-3 py-2 text-xs text-white" />
            <select id="admin-new-role" class="rounded-lg border border-white/10 bg-[#161b2a] px-3 py-2 text-xs text-white">
              <option value="user">Użytkownik</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <div class="flex flex-wrap gap-3 text-xs text-gray-300">
            ${MODULE_LABELS.map(([k, lbl]) => `
              <label class="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" name="perm" value="${k}" checked class="accent-amber-500" />
                <span>${lbl}</span>
              </label>
            `).join('')}
          </div>
          <button type="submit" class="rounded-lg bg-amber-500 px-4 py-1.5 text-xs font-semibold text-black hover:bg-amber-400">Utwórz konto</button>
          <span id="admin-create-msg" class="ml-3 text-xs text-amber-300"></span>
        </form>
        <div id="admin-users-list" class="space-y-2 text-xs"></div>
      </div>
    `;
    document.body.appendChild(modal);
    document.getElementById('admin-modal-close').addEventListener('click', () => {
      modal.classList.add('hidden');
      modal.classList.remove('flex');
    });
    document.getElementById('admin-create-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const username = document.getElementById('admin-new-user').value;
      const password = document.getElementById('admin-new-pass').value;
      const role = document.getElementById('admin-new-role').value;
      const permissions = Array.from(modal.querySelectorAll('input[name="perm"]:checked')).map((c) => c.value);
      const msg = document.getElementById('admin-create-msg');
      const res = await fetch('/api/admin/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ username, password, role, permissions })
      });
      if (res.ok) {
        msg.textContent = 'Utworzono konto!';
        e.target.reset();
        loadUsersList();
      } else {
        const err = await res.json().catch(() => ({}));
        msg.textContent = err.detail || 'Błąd';
      }
    });
    return modal;
  }

  async function loadUsersList() {
    const listEl = document.getElementById('admin-users-list');
    if (!listEl) return;
    const res = await fetch('/api/admin/users', { credentials: 'same-origin' });
    if (!res.ok) return;
    const { users } = await res.json();
    listEl.innerHTML = users.map((u) => `
      <div class="flex items-center justify-between rounded-xl border border-white/10 bg-[#0d101a] px-3.5 py-2.5">
        <div>
          <span class="font-semibold text-white">${u.username}</span>
          <span class="ml-2 rounded-full bg-white/10 px-2 py-0.5 text-[10px] text-amber-300">${u.role}</span>
          <div class="text-[11px] text-gray-400 mt-0.5">${(u.permissions || []).join(', ') || 'brak modułów'}</div>
        </div>
        ${u.id === 1 ? '<span class="text-[10px] text-gray-500">Super Admin</span>' : `
          <button type="button" data-del-user="${u.id}" class="rounded-lg border border-red-500/30 px-2.5 py-1 text-[11px] text-red-300 hover:bg-red-500/20">Usuń</button>
        `}
      </div>
    `).join('');
    listEl.querySelectorAll('[data-del-user]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        await fetch(`/api/admin/users/${btn.dataset.delUser}`, { method: 'DELETE', credentials: 'same-origin' });
        loadUsersList();
      });
    });
  }

  function openAdminModal() {
    const modal = ensureAdminModal();
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    loadUsersList();
  }

  document.addEventListener('DOMContentLoaded', initAuthAndPermissions);
})();
