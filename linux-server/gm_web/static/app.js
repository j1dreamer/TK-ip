(() => {
  const loginScreen = document.getElementById('login-screen');
  const app = document.getElementById('gm-app');
  const loginForm = document.getElementById('login-form');
  const loginError = document.getElementById('login-error');
  const searchForm = document.getElementById('search-form');
  const searchInput = document.getElementById('search-query');
  const results = document.getElementById('results');
  const resultCount = document.getElementById('result-count');
  const profilePanel = document.getElementById('profile-panel');
  const operatorName = document.getElementById('operator-name');
  const toast = document.getElementById('toast');
  let csrf = '';
  let selectedId = null;
  let original = null;
  let toastTimer = null;

  const fields = [
    ['level', 'Cấp độ', 1, 10000],
    ['exp', 'Kinh nghiệm', 0, 2147483647],
    ['gold', 'Vàng', 0, 2147483647],
    ['food', 'Lương thực', 0, 2147483647],
    ['friendpoint', 'Điểm bạn bè', 0, 2147483647],
    ['mallpoint', 'Điểm cửa hàng', 0, 2147483647],
    ['vip', 'VIP', 0, 255],
    ['stamina', 'Thể lực', 0, 32767],
    ['lock_time', 'Khóa đến · Unix time', 0, 2147483647],
    ['no_speaking_time', 'Cấm chat đến · Unix time', 0, 2147483647],
  ];

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (options.body) headers.set('Content-Type', 'application/json');
    if (csrf && options.method && options.method !== 'GET') headers.set('X-CSRF-Token', csrf);
    const response = await fetch(path, {
      ...options, headers, credentials: 'same-origin', cache: 'no-store',
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || `Yêu cầu lỗi (${response.status})`);
    return body;
  }

  function showToast(message, isError = false) {
    toast.textContent = message;
    toast.classList.toggle('error', isError);
    toast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('visible'), 3200);
  }

  function showApp(username, token) {
    csrf = token || '';
    operatorName.textContent = username || '';
    loginScreen.classList.add('is-hidden');
    app.classList.remove('is-hidden');
  }

  function showLogin() {
    csrf = '';
    app.classList.add('is-hidden');
    loginScreen.classList.remove('is-hidden');
  }

  function setEmptyResults(title, subtitle) {
    results.replaceChildren();
    const box = document.createElement('div');
    box.className = 'empty-state';
    const mark = document.createElement('span');
    mark.className = 'empty-mark';
    mark.setAttribute('aria-hidden', 'true');
    mark.textContent = '⌕';
    const strong = document.createElement('strong');
    strong.textContent = title;
    const note = document.createElement('span');
    note.textContent = subtitle;
    box.append(mark, strong, note);
    results.append(box);
  }

  function addCell(parent, className, value) {
    const node = document.createElement('span');
    node.className = className;
    node.textContent = value == null || value === '' ? '—' : String(value);
    parent.append(node);
    return node;
  }

  function renderResults(players) {
    resultCount.textContent = String(players.length);
    results.replaceChildren();
    if (!players.length) {
      setEmptyResults('Không tìm thấy người chơi', 'Thử tìm bằng tên, tài khoản hoặc ID khác.');
      return;
    }
    for (const player of players) {
      const row = document.createElement('article');
      row.className = `player-row${Number(player.player_id) === Number(selectedId) ? ' selected' : ''}`;
      const main = document.createElement('div');
      main.className = 'player-main';
      addCell(main, 'player-name', player.name);
      addCell(main, 'player-meta', `#${player.player_id} · ${player.account}`);
      const stats = document.createElement('span');
      stats.className = 'player-stats';
      stats.textContent = `Cấp ${player.level ?? 0} · VIP ${player.vip ?? 0}`;
      const open = document.createElement('button');
      open.type = 'button';
      open.className = 'player-open';
      open.textContent = 'Mở hồ sơ';
      open.addEventListener('click', () => loadPlayer(player.player_id));
      row.append(main, stats, open);
      results.append(row);
    }
  }

  function valueOrZero(value) {
    return value === null || value === undefined || value === '' ? 0 : Number(value);
  }

  function renderPlayer(player) {
    selectedId = Number(player.player_id);
    original = Object.fromEntries(fields.map(([key]) => [key, valueOrZero(player[key])]));
    profilePanel.replaceChildren();

    const head = document.createElement('header');
    head.className = 'profile-head';
    const identity = document.createElement('div');
    identity.className = 'profile-identity';
    const kicker = document.createElement('p');
    kicker.className = 'section-kicker';
    kicker.textContent = 'Hồ sơ nhân vật';
    const name = document.createElement('h2');
    name.id = 'profile-title';
    name.textContent = player.name || '(Chưa đặt tên)';
    const account = document.createElement('div');
    account.className = 'profile-account';
    account.textContent = player.account || '';
    identity.append(kicker, name, account);
    const id = document.createElement('span');
    id.className = 'player-id';
    id.textContent = `ID ${player.player_id}`;
    head.append(identity, id);

    const summary = document.createElement('div');
    summary.className = 'profile-summary';
    const chips = [
      ['Tạo lúc', player.created_at],
      ['Đăng nhập', player.last_login],
      ['Đăng xuất', player.last_logout],
      ['Hạng PvP', player.pvp_rank],
    ];
    for (const [label, value] of chips) {
      const chip = document.createElement('span');
      chip.className = 'summary-chip';
      chip.append(document.createTextNode(`${label} `));
      const bold = document.createElement('b');
      bold.textContent = value == null || value === 0 ? '—' : String(value);
      chip.append(bold);
      summary.append(chip);
    }

    const editTitle = document.createElement('div');
    editTitle.className = 'edit-title';
    const titleGroup = document.createElement('div');
    const h3 = document.createElement('h3');
    h3.textContent = 'Chỉ số nhân vật';
    const hint = document.createElement('p');
    hint.textContent = 'Chỉ lưu những mục bạn đã thay đổi.';
    titleGroup.append(h3, hint);
    editTitle.append(titleGroup);

    const grid = document.createElement('div');
    grid.className = 'field-grid';
    for (const [key, label, min, max] of fields) {
      const field = document.createElement('div');
      field.className = 'field';
      const labelNode = document.createElement('label');
      labelNode.htmlFor = `field-${key}`;
      labelNode.textContent = label;
      const input = document.createElement('input');
      input.type = 'number';
      input.id = `field-${key}`;
      input.name = key;
      input.min = String(min);
      input.max = String(max);
      input.step = '1';
      input.inputMode = 'numeric';
      input.value = String(original[key]);
      const micro = document.createElement('span');
      micro.className = 'field-hint';
      micro.textContent = `${min.toLocaleString('vi-VN')} đến ${max.toLocaleString('vi-VN')}`;
      field.append(labelNode, input, micro);
      grid.append(field);
    }

    const actions = document.createElement('div');
    actions.className = 'profile-actions';
    const note = document.createElement('small');
    note.textContent = 'Ghi trực tiếp vào database; hãy thử trên nhân vật đang offline trước.';
    const save = document.createElement('button');
    save.type = 'button';
    save.className = 'button button-primary';
    save.textContent = 'Lưu chỉ số';
    save.disabled = true;
    save.addEventListener('click', () => savePlayer(save));
    actions.append(note, save);
    grid.addEventListener('input', () => { save.disabled = !getChanges(grid).valid; });
    grid.addEventListener('change', () => { save.disabled = !getChanges(grid).valid; });

    profilePanel.append(head, summary, editTitle, grid, actions);
    refreshSelectedRow();
  }

  function getChanges(grid) {
    const changes = {};
    let hasChanges = false;
    let hasInvalid = false;
    for (const [key, label, min, max] of fields) {
      const input = grid.querySelector(`[name="${key}"]`);
      const value = Number(input.value);
      input.setCustomValidity('');
      if (!input.value || !Number.isSafeInteger(value) || value < min || value > max) {
        input.setCustomValidity(`${label}: nhập số nguyên từ ${min} đến ${max}.`);
        hasInvalid = true;
        continue;
      }
      if (value !== original[key]) {
        changes[key] = value;
        hasChanges = true;
      }
    }
    return { changes, valid: !hasInvalid && hasChanges };
  }

  async function savePlayer(button) {
    const grid = profilePanel.querySelector('.field-grid');
    if (!grid) return;
    const { changes, valid } = getChanges(grid);
    if (!valid) {
      grid.querySelector(':invalid')?.reportValidity();
      return;
    }
    const changedLabels = fields.filter(([key]) => Object.prototype.hasOwnProperty.call(changes, key)).map(([, label]) => label);
    if (!window.confirm(`Lưu thay đổi: ${changedLabels.join(', ')}?`)) return;
    button.disabled = true;
    button.textContent = 'Đang lưu…';
    try {
      const result = await api(`/gm/api/player/${selectedId}`, {
        method: 'PATCH', body: JSON.stringify(changes),
      });
      renderPlayer(result.player);
      const q = searchInput.value.trim();
      if (q.length >= 2) await runSearch(q, false);
      showToast('Đã lưu chỉ số người chơi.');
    } catch (error) {
      button.disabled = false;
      button.textContent = 'Lưu chỉ số';
      showToast(error.message, true);
    }
  }

  function refreshSelectedRow() {
    for (const row of results.querySelectorAll('.player-row')) row.classList.remove('selected');
    const buttons = results.querySelectorAll('.player-open');
    for (const button of buttons) {
      const row = button.closest('.player-row');
      const meta = row?.querySelector('.player-meta')?.textContent || '';
      if (meta.startsWith(`#${selectedId} ·`)) row.classList.add('selected');
    }
  }

  async function loadPlayer(playerId) {
    profilePanel.innerHTML = '<div class="loading">Đang tải hồ sơ…</div>';
    try {
      const result = await api(`/gm/api/player/${encodeURIComponent(playerId)}`);
      renderPlayer(result.player);
    } catch (error) {
      profilePanel.replaceChildren();
      const empty = document.createElement('div');
      empty.className = 'empty-profile';
      const title = document.createElement('h2');
      title.textContent = 'Không tải được hồ sơ';
      const note = document.createElement('p');
      note.textContent = error.message;
      empty.append(title, note);
      profilePanel.append(empty);
      showToast(error.message, true);
    }
  }

  async function runSearch(query, showMessage = true) {
    results.innerHTML = '<div class="loading">Đang tìm hồ sơ…</div>';
    try {
      const result = await api(`/gm/api/players?q=${encodeURIComponent(query)}`);
      renderResults(result.players || []);
      if (!result.players?.length && showMessage) showToast('Không tìm thấy người chơi.');
    } catch (error) {
      setEmptyResults('Tìm kiếm chưa hoàn tất', error.message);
      resultCount.textContent = '—';
      showToast(error.message, true);
    }
  }

  loginForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    loginError.textContent = '';
    const submit = loginForm.querySelector('button[type="submit"]');
    submit.disabled = true;
    submit.textContent = 'Đang xác thực…';
    try {
      const result = await api('/gm/api/login', {
        method: 'POST',
        body: JSON.stringify({
          username: loginForm.elements.username.value,
          password: loginForm.elements.password.value,
        }),
      });
      loginForm.elements.password.value = '';
      showApp(result.username, result.csrf);
      searchInput.focus();
    } catch (error) {
      loginError.textContent = error.message;
    } finally {
      submit.disabled = false;
      submit.textContent = 'Vào bàn điều hành';
    }
  });

  searchForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const query = searchInput.value.trim();
    if (query.length < 2) {
      searchInput.setCustomValidity('Nhập ít nhất 2 ký tự.');
      searchInput.reportValidity();
      return;
    }
    searchInput.setCustomValidity('');
    runSearch(query);
  });

  document.getElementById('logout-button').addEventListener('click', async () => {
    try { await api('/gm/api/logout', { method: 'POST', body: '{}' }); } catch (_) { /* session may have expired */ }
    showLogin();
    loginForm.elements.username.focus();
  });

  api('/gm/api/session').then((session) => {
    if (session.authenticated) showApp(session.username, session.csrf);
    else loginForm.elements.username.focus();
  }).catch(() => { loginError.textContent = 'Không kết nối được GM server.'; });
})();
