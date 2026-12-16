(() => {
  const loginScreen = document.getElementById('login-screen');
  const app = document.getElementById('gm-app');
  const loginForm = document.getElementById('login-form');
  const loginError = document.getElementById('login-error');
  const searchForm = document.getElementById('search-form');
  const searchInput = document.getElementById('search-query');
  const results = document.getElementById('results');
  const resultCount = document.getElementById('result-count');
  const resultTitle = document.getElementById('results-title');
  const pageLabel = document.getElementById('players-page');
  const totalLabel = document.getElementById('players-total');
  const profilePanel = document.getElementById('profile-panel');
  const operatorName = document.getElementById('operator-name');
  const toast = document.getElementById('toast');
  let csrf = '';
  let selectedId = null;
  let original = null;
  let currentPage = 1;
  let currentQuery = '';
  let itemCatalogQuery = '';
  let itemSearchTimer = null;
  let selectedGiftItem = null;
  let giftRewards = [];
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

  function renderResults(result) {
    const players = result.players || [];
    currentPage = Number(result.page || 1);
    resultCount.textContent = String(players.length);
    resultTitle.textContent = result.query ? 'Kết quả tài khoản' : 'Toàn bộ tài khoản';
    pageLabel.textContent = `Trang ${currentPage}`;
    totalLabel.textContent = `Tổng ${Number(result.total || 0).toLocaleString('vi-VN')} tài khoản · mỗi trang ${Number(result.page_size || 50)} tài khoản.`;
    document.getElementById('players-prev').disabled = currentPage <= 1;
    document.getElementById('players-next').disabled = currentPage * Number(result.page_size || 50) >= Number(result.total || 0);
    results.replaceChildren();
    if (!players.length) {
      setEmptyResults('Không tìm thấy người chơi', 'Thử tìm bằng tên, tài khoản hoặc ID khác.');
      return;
    }
    for (const player of players) {
      const row = document.createElement('article');
      const hasCharacter = player.player_id !== null && player.player_id !== undefined;
      row.className = `player-row${hasCharacter && Number(player.player_id) === Number(selectedId) ? ' selected' : ''}`;
      const main = document.createElement('div');
      main.className = 'player-main';
      addCell(main, 'player-name', hasCharacter ? player.name : 'Tài khoản chưa tạo nhân vật');
      addCell(main, 'player-meta', hasCharacter ? `#${player.player_id} · ${player.account}` : `Tài khoản · ${player.account}`);
      const stats = document.createElement('span');
      stats.className = 'player-stats';
      stats.textContent = hasCharacter ? `Cấp ${player.level ?? 0} · VIP ${player.vip ?? 0}` : 'Chưa có nhân vật';
      const open = document.createElement('button');
      open.type = 'button';
      open.className = 'player-open';
      open.textContent = hasCharacter ? 'Mở hồ sơ' : 'Chưa có hồ sơ';
      open.disabled = !hasCharacter;
      if (hasCharacter) open.addEventListener('click', () => loadPlayer(player.player_id));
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
      await runSearch(currentQuery, currentPage, false);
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

  async function runSearch(query = currentQuery, page = 1, showMessage = true) {
    currentQuery = query;
    results.innerHTML = '<div class="loading">Đang tìm hồ sơ…</div>';
    try {
      const result = await api(`/gm/api/players?q=${encodeURIComponent(query)}&page=${page}`);
      renderResults(result);
      if (!result.players?.length && showMessage) showToast('Không tìm thấy người chơi.');
    } catch (error) {
      setEmptyResults('Tìm kiếm chưa hoàn tất', error.message);
      resultCount.textContent = '—';
      showToast(error.message, true);
    }
  }

  async function loadGiftHistory() {
    const history = document.getElementById('gift-code-history');
    history.replaceChildren();
    try {
      const result = await api('/gm/api/gift-codes');
      const codes = result.gift_codes || [];
      if (!codes.length) {
        const empty = document.createElement('p');
        empty.className = 'muted';
        empty.textContent = 'Chưa có mã quà tặng.';
        history.append(empty);
        return;
      }
      const stateText = { 'dang dung': 'Đang dùng', 'da du luot': 'Đã hết lượt', 'het han': 'Hết hạn' };
      for (const code of codes) {
        const row = document.createElement('div');
        row.className = 'gift-history-row';
        const main = document.createElement('div');
        const hint = document.createElement('strong');
        hint.textContent = `••••••${code.code_hint}`;
        const detail = document.createElement('span');
        const rewardText = (code.rewards || []).map((reward) => {
          if (reward.type === 'item') return `${reward.name || `#${reward.item_id}`} × ${reward.quantity}`;
          if (reward.type === 'diamonds') return `Kim cương × ${reward.amount}`;
          if (reward.type === 'player_exp') return `Kinh nghiệm × ${reward.amount}`;
          return 'Phần thưởng không xác định';
        }).join(' · ');
        detail.textContent = `${rewardText || 'Không có phần thưởng'} · ${code.claim_count}/${code.max_claims} lượt`;
        const state = document.createElement('small');
        state.textContent = `${stateText[code.state] || code.state} · ${code.created_at || ''}`;
        main.append(hint, detail, state);
        row.append(main);
        history.append(row);
      }
    } catch (error) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = error.message;
      history.append(note);
    }
  }

  async function loadItemCatalog(query = '') {
    const matches = document.getElementById('gift-item-matches');
    itemCatalogQuery = query;
    matches.replaceChildren();
    if (!query.trim()) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = 'Nhập tên hoặc ID để tìm vật phẩm.';
      matches.append(note);
      return;
    }
    if (query.trim().length === 1 && !/^\d$/.test(query.trim())) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = 'Nhập thêm ký tự để tìm.';
      matches.append(note);
      return;
    }
    try {
      const result = await api(`/gm/api/item-catalog?q=${encodeURIComponent(query.trim())}`);
      if (itemCatalogQuery !== query) return;
      for (const item of result.items || []) {
        const option = document.createElement('button');
        option.type = 'button';
        option.className = 'gift-item-match';
        option.setAttribute('role', 'option');
        const label = document.createElement('span');
        label.textContent = `#${item.item_id} · ${item.name}`;
        option.append(label);
        option.addEventListener('click', () => {
          selectedGiftItem = item;
          document.getElementById('gift-item-search').value = `#${item.item_id} · ${item.name}`;
          matches.replaceChildren();
        });
        matches.append(option);
      }
      if (!result.items?.length) {
        const note = document.createElement('p');
        note.className = 'muted';
        note.textContent = 'Không tìm thấy vật phẩm.';
        matches.append(note);
      }
    } catch (error) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = error.message;
      matches.append(note);
    }
  }

  function renderGiftRewards() {
    const list = document.getElementById('gift-reward-list');
    list.replaceChildren();
    giftRewards.forEach((reward, index) => {
      const row = document.createElement('div');
      row.className = 'gift-reward-row';
      const label = document.createElement('span');
      label.textContent = reward.type === 'item'
        ? `#${reward.item_id} · ${reward.name} × ${reward.quantity}`
        : `${reward.type === 'diamonds' ? 'Kim cương' : 'Kinh nghiệm người chơi'} × ${reward.amount}`;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'button button-quiet';
      remove.textContent = 'Bỏ';
      remove.addEventListener('click', () => {
        giftRewards = giftRewards.filter((_, rewardIndex) => rewardIndex !== index);
        renderGiftRewards();
      });
      row.append(label, remove);
      list.append(row);
    });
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
      runSearch('', 1, false);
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
    if (query.length === 1) {
      searchInput.setCustomValidity('Nhập ít nhất 2 ký tự hoặc để trống để xem toàn bộ.');
      searchInput.reportValidity();
      return;
    }
    searchInput.setCustomValidity('');
    runSearch(query, 1);
  });

  document.getElementById('all-players-button').addEventListener('click', () => {
    searchInput.value = '';
    searchInput.setCustomValidity('');
    runSearch('', 1);
  });
  document.getElementById('players-prev').addEventListener('click', () => {
    if (currentPage > 1) runSearch(currentQuery, currentPage - 1, false);
  });
  document.getElementById('players-next').addEventListener('click', () => {
    runSearch(currentQuery, currentPage + 1, false);
  });

  const playerView = document.getElementById('players-view');
  const giftView = document.getElementById('gift-codes-view');
  document.querySelectorAll('.gm-tab').forEach((tab) => tab.addEventListener('click', () => {
    const isGift = tab.dataset.view === 'gift-codes';
    document.querySelectorAll('.gm-tab').forEach((item) => item.classList.toggle('is-active', item === tab));
    playerView.classList.toggle('is-hidden', isGift);
    giftView.classList.toggle('is-hidden', !isGift);
    document.getElementById('page-title').textContent = isGift ? 'Mã quà tặng' : 'Người chơi';
    if (isGift) {
      loadItemCatalog();
      loadGiftHistory();
    }
  }));

  const giftForm = document.getElementById('gift-form');
  const giftType = document.getElementById('gift-reward-type');
  const giftItemPicker = document.getElementById('gift-item-picker');
  const giftRewardAmount = document.getElementById('gift-reward-amount');
  const giftCodeCount = document.getElementById('gift-code-count');
  giftType.addEventListener('change', () => {
    const isItem = giftType.value === 'item';
    giftItemPicker.classList.toggle('is-hidden', !isItem);
    giftRewardAmount.max = isItem ? '32767' : '2147483647';
    giftRewardAmount.value = '1';
  });
  document.getElementById('gift-item-search').addEventListener('input', (event) => {
    selectedGiftItem = null;
    clearTimeout(itemSearchTimer);
    const query = event.currentTarget.value;
    itemSearchTimer = setTimeout(() => loadItemCatalog(query), 180);
  });
  document.getElementById('gift-add-reward').addEventListener('click', () => {
    const amount = Number(giftRewardAmount.value);
    if (!Number.isSafeInteger(amount) || amount < 1 || giftRewards.length >= 12) {
      showToast('Số lượng không hợp lệ hoặc đã đủ 12 phần thưởng.', true);
      return;
    }
    if (giftType.value === 'item') {
      if (!selectedGiftItem) {
        showToast('Hãy chọn vật phẩm trong kết quả tìm kiếm.', true);
        return;
      }
      const existing = giftRewards.find((reward) => reward.type === 'item' && reward.item_id === selectedGiftItem.item_id);
      if (existing) {
        if (existing.quantity + amount > 32767) {
          showToast('Tổng số lượng vật phẩm vượt giới hạn.', true);
          return;
        }
        existing.quantity += amount;
      } else {
        giftRewards.push({ type: 'item', item_id: selectedGiftItem.item_id,
          name: selectedGiftItem.name, quantity: amount });
      }
    } else {
      const type = giftType.value;
      if (!['diamonds', 'player_exp'].includes(type)) {
        showToast('Loại phần thưởng này chưa khả dụng.', true);
        return;
      }
      const existing = giftRewards.find((reward) => reward.type === type);
      if (existing) {
        if (existing.amount + amount > 2147483647) {
          showToast('Tổng phần thưởng vượt giới hạn.', true);
          return;
        }
        existing.amount += amount;
      } else {
        giftRewards.push({ type, amount });
      }
    }
    renderGiftRewards();
  });
  document.getElementById('gift-custom-code').addEventListener('input', (event) => {
    if (event.currentTarget.value.trim()) giftCodeCount.value = '1';
    giftCodeCount.disabled = Boolean(event.currentTarget.value.trim());
  });

  giftForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button[type="submit"]');
    if (!giftRewards.length) {
      showToast('Thêm ít nhất một phần thưởng trước khi tạo mã.', true);
      return;
    }
    const body = {
      custom_code: document.getElementById('gift-custom-code').value.trim(),
      count: Number(giftCodeCount.value),
      max_claims: Number(form.elements.max_claims.value),
      expires_in_days: Number(form.elements.expires_in_days.value),
      rewards: giftRewards.map(({ type, item_id, quantity, amount }) =>
        type === 'item' ? { type, item_id, quantity } : { type, amount }),
    };
    button.disabled = true;
    button.textContent = 'Đang tạo…';
    try {
      const result = await api('/gm/api/gift-codes', { method: 'POST', body: JSON.stringify(body) });
      const list = document.getElementById('gift-code-results');
      list.replaceChildren();
      for (const code of result.codes || []) {
        const row = document.createElement('div');
        row.className = 'gift-code-row';
        const value = document.createElement('code');
        value.textContent = code;
        const copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'button button-quiet';
        copy.textContent = 'Chép mã';
        copy.addEventListener('click', async () => {
          await navigator.clipboard.writeText(code);
          showToast('Đã chép mã.');
        });
        row.append(value, copy);
        list.append(row);
      }
      const codeLabel = body.custom_code ? ` mã ${body.custom_code.toUpperCase()}` : ` ${result.codes?.length || 0} mã`;
      document.getElementById('gift-code-note').textContent = `Đã tạo${codeLabel} với ${giftRewards.length} phần thưởng. Hãy lưu mã; mã đầy đủ chỉ hiện một lần.`;
      if (body.custom_code) {
        document.getElementById('gift-custom-code').value = '';
        giftCodeCount.disabled = false;
      }
      await loadGiftHistory();
      showToast('Đã tạo mã quà tặng.');
    } catch (error) {
      showToast(error.message, true);
    } finally {
      button.disabled = false;
      button.textContent = 'Tạo mã';
    }
  });

  document.getElementById('logout-button').addEventListener('click', async () => {
    try { await api('/gm/api/logout', { method: 'POST', body: '{}' }); } catch (_) { /* session may have expired */ }
    showLogin();
    loginForm.elements.username.focus();
  });

  api('/gm/api/session').then((session) => {
    if (session.authenticated) {
      showApp(session.username, session.csrf);
      runSearch('', 1, false);
    }
    else loginForm.elements.username.focus();
  }).catch(() => { loginError.textContent = 'Không kết nối được GM server.'; });
})();
