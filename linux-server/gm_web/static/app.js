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
  let selectedGiftHero = null;
  let giftHeroCatalog = null;
  let giftRewards = [];
  let equipmentStages = [];
  let worldbossConfig = null;
  let worldbossItemSearchTimer = null;
  let activeEventItemInput = null;
  let worldbossLoaded = false;
  let lootConfig = null;
  let lootGroupData = null;
  let lootLoaded = false;
  let selectedLootFile = 'drop';
  let selectedLootCategory = '';
  let selectedLootGroupId = '';
  let lootItemSearchTimer = null;
  let lootItemCatalog = null;
  let lootHeroCatalog = null;
  let activeLootRow = null;
  let shopsConfig = null;
  let shopsLoaded = false;
  let selectedShopId = null;
  let selectedShopGroupId = '';
  let shopGroupData = null;
  let shopSearchTimer = null;
  let shopItemCatalog = null;
  let shopHeroCatalog = null;
  let activeShopRow = null;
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

  function gameIcon(iconId, className, fallback = '✦') {
    const frame = document.createElement('span');
    frame.className = className;
    frame.setAttribute('aria-hidden', 'true');
    const numericId = Number(iconId);
    if (Number.isInteger(numericId) && numericId > 0) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 64 64');
      svg.classList.add('game-icon-visual');
      const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
      use.setAttribute('href', `/gm/assets/game-icons.svg#game-icon-${numericId}`);
      svg.append(use);
      frame.append(svg);
    } else {
      frame.textContent = fallback;
    }
    return frame;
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

    const heroPanel = document.createElement('section');
    heroPanel.className = 'hero-grant-panel';
    const heroHeading = document.createElement('div');
    heroHeading.className = 'hero-grant-heading';
    const heroTitle = document.createElement('h3');
    heroTitle.textContent = 'Danh sách tướng';
    const heroCounts = document.createElement('p');
    heroCounts.className = 'hero-grant-counts';
    heroCounts.textContent = 'Đang tải roster…';
    const heroMeta = document.createElement('div');
    heroMeta.className = 'hero-grant-meta';
    const heroOnlineStatus = document.createElement('p');
    heroOnlineStatus.className = 'hero-online-status is-unknown';
    heroOnlineStatus.textContent = 'Đang kiểm tra trạng thái…';
    const heroRefresh = document.createElement('button');
    heroRefresh.type = 'button';
    heroRefresh.className = 'button button-quiet hero-online-refresh';
    heroRefresh.textContent = 'Kiểm tra lại';
    heroRefresh.addEventListener('click', () => loadHeroRoster(player.player_id, heroPanel));
    heroMeta.append(heroOnlineStatus, heroCounts, heroRefresh);
    heroHeading.append(heroTitle, heroMeta);
    const heroList = document.createElement('div');
    heroList.className = 'hero-grant-list';
    const evolveTools = document.createElement('div');
    evolveTools.className = 'hero-evolve-tools';
    const evolveSelect = document.createElement('select');
    evolveSelect.className = 'hero-evolve-select';
    evolveSelect.setAttribute('aria-label', 'Chọn tướng để nâng phẩm');
    const evolveButton = document.createElement('button');
    evolveButton.type = 'button';
    evolveButton.className = 'button button-secondary';
    evolveButton.textContent = 'Nâng phẩm tướng này';
    evolveButton.disabled = true;
    const evolveAllButton = document.createElement('button');
    evolveAllButton.type = 'button';
    evolveAllButton.className = 'button button-secondary';
    evolveAllButton.textContent = 'Nâng tất cả tướng đang có';
    evolveAllButton.disabled = true;
    const evolveHint = document.createElement('small');
    evolveHint.className = 'hero-evolve-hint';
    evolveHint.textContent = 'Trạng thái online được suy luận từ login/logout cuối; bấm Kiểm tra lại sau khi người chơi thoát game. Nâng EV giữ nguyên cấp, sao, đồ, kỹ năng và skin.';
    const refreshControl = document.createElement('label');
    refreshControl.className = 'hero-refresh-control';
    const refreshCheckbox = document.createElement('input');
    refreshCheckbox.type = 'checkbox';
    const refreshLabel = document.createElement('span');
    refreshLabel.textContent = 'Khởi động lại game core sau khi nâng để nạp ngay (ngắt kết nối toàn máy chủ)';
    refreshControl.append(refreshCheckbox, refreshLabel);
    evolveTools.append(evolveSelect, evolveButton, evolveAllButton, evolveHint, refreshControl);
    const heroAction = document.createElement('button');
    heroAction.type = 'button';
    heroAction.className = 'button button-primary hero-grant-action';
    heroAction.textContent = 'Đang tải…';
    heroAction.disabled = true;
    heroPanel.append(heroHeading, heroList, evolveTools, heroAction);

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

    profilePanel.append(head, summary, heroPanel, editTitle, grid, actions);
    loadHeroRoster(player.player_id, heroPanel);
    refreshSelectedRow();
  }

  async function loadHeroRoster(playerId, panel) {
    const counts = panel.querySelector('.hero-grant-counts');
    const list = panel.querySelector('.hero-grant-list');
    const button = panel.querySelector('.hero-grant-action');
    const evolveSelect = panel.querySelector('.hero-evolve-select');
    const evolveButton = panel.querySelector('.hero-evolve-tools .button-secondary');
    const evolveAllButton = panel.querySelectorAll('.hero-evolve-tools .button-secondary')[1];
    const onlineStatus = panel.querySelector('.hero-online-status');
    const refreshButton = panel.querySelector('.hero-online-refresh');
    try {
      const result = await api(`/gm/api/player/${encodeURIComponent(playerId)}/heroes`);
      if (!panel.isConnected) return;
      const isConfirmedOffline = result.online_status === 'offline';
      const statusCopy = {
        offline: 'Offline theo login/logout',
        online: 'Có vẻ đang online · khóa nâng',
        unknown: 'Chưa xác nhận offline · khóa nâng',
      };
      onlineStatus.textContent = statusCopy[result.online_status] || statusCopy.unknown;
      onlineStatus.className = `hero-online-status is-${result.online_status || 'unknown'}`;
      refreshButton.disabled = false;
      counts.textContent = `${result.owned}/${result.total} đã có · ${result.pending} đang chờ trong thư · ${result.missing} còn thiếu`;
      list.replaceChildren();
      for (const hero of result.heroes || []) {
        const item = document.createElement('span');
        item.className = `hero-grant-item is-${hero.status}`;
        item.textContent = hero.name;
        list.append(item);
      }
      const ownedHeroes = (result.heroes || []).filter(hero => hero.status === 'owned');
      const upgradeable = ownedHeroes.filter(hero => Number.isInteger(Number(hero.max_evolve))
        && Number(hero.evolve || 0) < Number(hero.max_evolve));
      evolveSelect.replaceChildren();
      const placeholder = document.createElement('option');
      placeholder.value = '';
      placeholder.textContent = ownedHeroes.length ? 'Chọn tướng đã sở hữu' : 'Chưa có tướng để nâng';
      evolveSelect.append(placeholder);
      for (const hero of ownedHeroes) {
        const option = document.createElement('option');
        option.value = String(hero.id);
        const current = Number(hero.evolve || 0);
        const cap = Number(hero.max_evolve);
        option.textContent = Number.isInteger(cap)
          ? `${hero.name} · EV ${current} → ${cap}`
          : `${hero.name} · chưa có bậc EV trong cấu hình`;
        option.disabled = !Number.isInteger(cap) || current >= cap;
        evolveSelect.append(option);
      }
      evolveSelect.disabled = !isConfirmedOffline;
      evolveButton.disabled = !isConfirmedOffline || upgradeable.length === 0;
      evolveButton.textContent = 'Nâng phẩm tướng này';
      evolveAllButton.disabled = !isConfirmedOffline || upgradeable.length === 0;
      evolveAllButton.textContent = upgradeable.length
        ? `Nâng tất cả tướng đang có (${upgradeable.length})`
        : 'Đã ở bậc EV tối đa';
      evolveSelect.onchange = () => {
        const chosen = ownedHeroes.find(hero => String(hero.id) === evolveSelect.value);
        evolveButton.disabled = !isConfirmedOffline || !chosen || !Number.isInteger(Number(chosen.max_evolve))
          || Number(chosen.evolve || 0) >= Number(chosen.max_evolve);
      };
      const runEvolve = async (payload, promptText, pendingButton) => {
        const refreshNow = refreshCheckbox.checked;
        const confirmText = refreshNow
          ? `${promptText}\n\nGame core sẽ khởi động lại và ngắt kết nối TẤT CẢ người chơi để nạp dữ liệu mới. Chỉ tiếp tục nếu chấp nhận việc ngắt kết nối toàn máy chủ.`
          : promptText;
        if (!window.confirm(confirmText)) return;
        evolveButton.disabled = true;
        evolveAllButton.disabled = true;
        pendingButton.textContent = 'Đang nâng…';
        try {
          const changed = await api(`/gm/api/player/${encodeURIComponent(playerId)}/heroes`, {
            method: 'POST', body: JSON.stringify({ ...payload, confirm: true, refresh_now: refreshNow }),
          });
          const refreshed = changed.refresh_status === 'restarted'
            ? ' Game core đã nạp lại dữ liệu.'
            : changed.refresh_status === 'failed'
              ? ' Chưa nạp lại được ngay; thay đổi đã lưu trong DB.'
              : changed.refresh_status === 'no_changes'
                ? ' Không có thay đổi nên không restart.'
                : '';
          showToast(`Đã nâng ${changed.upgraded.length} tướng lên bậc EV tối đa; bỏ qua ${changed.skipped}.${refreshed}`,
            changed.refresh_status === 'failed');
          await loadHeroRoster(playerId, panel);
        } catch (error) {
          showToast(error.message, true);
          await loadHeroRoster(playerId, panel);
        }
      };
      evolveButton.onclick = () => {
        const hero = ownedHeroes.find(item => String(item.id) === evolveSelect.value);
        if (!hero) return;
        runEvolve({ action: 'upgrade_one', hero_id: hero.id },
          `Nâng ${hero.name} từ EV ${Number(hero.evolve || 0)} lên EV ${hero.max_evolve}? Chỉ thao tác khi người chơi đã thoát game.`,
          evolveButton);
      };
      evolveAllButton.onclick = () => runEvolve({ action: 'upgrade_all' },
        `Nâng ${upgradeable.length} tướng đang sở hữu lên bậc EV tối đa? Chỉ thao tác khi người chơi đã thoát game.`,
        evolveAllButton);
      if (result.missing > 0) {
        button.disabled = false;
        button.textContent = `Gửi ${result.missing} tướng còn thiếu`;
        button.onclick = async () => {
          if (!window.confirm(`Gửi ${result.missing} tướng chưa có cho ${profilePanel.querySelector('.profile-account')?.textContent || 'tài khoản này'} qua thư trong game?`)) return;
          button.disabled = true;
          button.textContent = 'Đang gửi…';
          try {
            const sent = await api(`/gm/api/player/${encodeURIComponent(playerId)}/heroes`, {
              method: 'POST', body: JSON.stringify({ confirm: true }),
            });
            showToast(`Đã gửi ${sent.sent} tướng trong ${sent.mails} thư.`);
            await loadHeroRoster(playerId, panel);
          } catch (error) {
            button.disabled = false;
            button.textContent = 'Thử gửi lại';
            showToast(error.message, true);
          }
        };
      } else {
        button.disabled = true;
        button.textContent = result.pending > 0 ? 'Đã gửi đủ, kiểm tra thư trong game' : `Đã có đủ ${result.total} tướng`;
        button.onclick = null;
      }
    } catch (error) {
      if (!panel.isConnected) return;
      counts.textContent = 'Không tải được danh sách tướng.';
      button.disabled = true;
      button.textContent = 'Roster chưa sẵn sàng';
      onlineStatus.textContent = 'Không tải được trạng thái online';
      onlineStatus.className = 'hero-online-status is-unknown';
      refreshButton.disabled = false;
      evolveSelect.disabled = true;
      evolveButton.disabled = true;
      evolveAllButton.disabled = true;
      showToast(error.message, true);
    }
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
          if (reward.type === 'hero') return `Tướng ${reward.name || `#${reward.hero_id}`}`;
          if (reward.type === 'diamonds') return `Kim cương × ${reward.amount}`;
          if (reward.type === 'mail_diamonds') return `Kim cương qua thư × ${reward.amount}`;
          if (reward.type === 'vip_exp') return `Kim cương tăng VIP × ${reward.amount}`;
          if (reward.type === 'player_exp') return `Kinh nghiệm × ${reward.amount}`;
          if (reward.type === 'skill_points') return `Điểm kỹ năng × ${reward.amount}`;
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
        option.append(gameIcon(item.icon_id, 'gift-item-icon'));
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
        : reward.type === 'hero'
          ? `Tướng · ${reward.name || `#${reward.hero_id}`}`
          : `${({ diamonds: 'Kim cương', mail_diamonds: 'Kim cương qua thư', vip_exp: 'Kim cương tăng VIP', player_exp: 'Kinh nghiệm người chơi', skill_points: 'Điểm kỹ năng' })[reward.type] || 'Phần thưởng'} × ${reward.amount}`;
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

  function renderWorldbossSchedule() {
    const selected = Number(document.getElementById('worldboss-id').value);
    const isStone = selected === 6;
    document.getElementById('worldboss-reward-search').classList.toggle('is-hidden', isStone);
    document.querySelector('#worldboss-form button[type="submit"]').textContent = isStone ? 'Lưu lịch Người Đá' : 'Lưu lịch và phần thưởng Baron';
    const boss = worldbossConfig?.bosses?.find((entry) => Number(entry.id) === selected);
    if (!boss) return;
    document.getElementById('worldboss-open').value = boss.open_time;
    document.getElementById('worldboss-close').value = boss.close_time;
  }

  function renderWorldbossRewards() {
    const target = document.getElementById('worldboss-rewards');
    target.replaceChildren();
    const isStone = Number(document.getElementById('worldboss-id').value) === 6;
    const visibleTemplateIds = isStone ? new Set([6, 7]) : new Set([0, 1]);
    for (const template of (worldbossConfig?.templates || []).filter((entry) => visibleTemplateIds.has(Number(entry.id)))) {
      const panel = document.createElement('section');
      panel.className = 'panel event-reward-panel';
      const heading = document.createElement('div');
      heading.className = 'panel-heading';
      const headingCopy = document.createElement('div');
      headingCopy.className = 'event-reward-heading';
      const title = document.createElement('h3');
      title.textContent = template.label;
      const description = document.createElement('p');
      description.className = 'event-reward-description';
      description.textContent = template.description || '';
      headingCopy.append(title, description);
      heading.append(headingCopy);
      const list = document.createElement('div');
      list.className = 'event-reward-list';
      for (const reward of template.rows || []) {
        const row = document.createElement('div');
        row.className = 'event-reward-row';
        row.dataset.templateId = String(template.id);
        row.dataset.rankrange = reward.rankrange;
        const rank = document.createElement('strong');
        const [rankStart, rankEnd] = String(reward.rankrange).split(',').map(Number);
        rank.textContent = rankStart === rankEnd ? `Hạng ${rankStart}` : `Hạng ${rankStart}–${rankEnd}`;
        if (!template.editable) {
          row.classList.add('event-reward-readonly');
          const bonusField = document.createElement('div');
          bonusField.className = 'event-reward-bonus';
          const bonusLabel = document.createElement('small');
          bonusLabel.textContent = 'Phần thưởng';
          const bonusList = document.createElement('div');
          bonusList.className = 'event-reward-badges';
          for (const item of reward.display_rewards || []) {
            const badge = document.createElement('span');
            badge.className = 'event-reward-badge';
            badge.textContent = item.label;
            bonusList.append(badge);
          }
          bonusField.append(bonusLabel, bonusList);
          row.append(rank, bonusField);
          list.append(row);
          continue;
        }
        const goldField = document.createElement('div'); goldField.className = 'event-reward-field';
        const goldLabel = document.createElement('label');
        goldLabel.textContent = 'Vàng';
        const gold = document.createElement('input');
        gold.type = 'number'; gold.min = '0'; gold.max = '2147483647'; gold.step = '1';
        gold.value = String(reward.gold); gold.dataset.rewardField = 'gold';
        goldField.append(goldLabel, gold);
        const itemField = document.createElement('div'); itemField.className = 'event-reward-field';
        const itemLabel = document.createElement('label');
        itemLabel.textContent = 'ID vật phẩm';
        const itemId = document.createElement('input');
        itemId.type = 'number'; itemId.min = '0'; itemId.max = '65535'; itemId.step = '1';
        itemId.value = String(reward.item_id); itemId.dataset.rewardField = 'item_id';
        itemId.addEventListener('focus', () => { activeEventItemInput = itemId; });
        const itemName = document.createElement('small');
        itemName.className = 'event-item-name';
        itemName.textContent = reward.item_name || `Vật phẩm #${reward.item_id}`;
        itemField.append(itemLabel, itemId, itemName);
        const quantityField = document.createElement('div'); quantityField.className = 'event-reward-field';
        const quantityLabel = document.createElement('label');
        quantityLabel.textContent = 'Số lượng';
        const quantity = document.createElement('input');
        quantity.type = 'number'; quantity.min = '1'; quantity.max = '32767'; quantity.step = '1';
        quantity.value = String(reward.quantity); quantity.dataset.rewardField = 'quantity';
        quantityField.append(quantityLabel, quantity);
        row.append(rank, goldField, itemField, quantityField);
        if (reward.bonus_rewards?.length) {
          const bonusField = document.createElement('div');
          bonusField.className = 'event-reward-bonus';
          const bonusLabel = document.createElement('small');
          bonusLabel.textContent = 'Quà kèm theo';
          const bonusList = document.createElement('div');
          bonusList.className = 'event-reward-badges';
          for (const bonus of reward.bonus_rewards) {
            const badge = document.createElement('span');
            badge.className = 'event-reward-badge';
            if (bonus.type === 7) {
              badge.textContent = `${bonus.item_name || `Vật phẩm #${bonus.x}`} × ${bonus.y}`;
            } else {
              badge.textContent = bonus.label || `Quà loại ${bonus.type} · mã ${bonus.x} × ${bonus.y}`;
            }
            bonusList.append(badge);
          }
          bonusField.append(bonusLabel, bonusList);
          row.append(bonusField);
        }
        list.append(row);
      }
      panel.append(heading, list);
      target.append(panel);
    }
  }

  async function loadWorldboss() {
    const status = document.getElementById('worldboss-status');
    status.textContent = 'Đang tải cấu hình sự kiện…';
    try {
      worldbossConfig = await api('/gm/api/worldboss');
      renderWorldbossSchedule();
      renderWorldbossRewards();
      worldbossLoaded = true;
      status.textContent = `${worldbossConfig.game_core_active ? 'Game core đang chạy.' : 'Game core hiện không chạy.'} Lịch hiển thị theo giờ Việt Nam (UTC+7).`;
    } catch (error) {
      worldbossLoaded = false;
      status.textContent = error.message;
    }
  }

  async function loadEventItemCatalog(query) {
    const matches = document.getElementById('event-item-matches');
    const normalized = query.trim();
    matches.replaceChildren();
    if (!normalized) return;
    if (normalized.length === 1 && !/^\d$/.test(normalized)) return;
    try {
      const result = await api(`/gm/api/item-catalog?q=${encodeURIComponent(normalized)}`);
      if (document.getElementById('event-item-search').value.trim() !== normalized) return;
      for (const item of result.items || []) {
        const option = document.createElement('button');
        option.type = 'button'; option.className = 'gift-item-match'; option.setAttribute('role', 'option');
        option.append(gameIcon(item.icon_id, 'gift-item-icon'));
        const label = document.createElement('span'); label.textContent = `#${item.item_id} · ${item.name}`;
        option.append(label);
        option.addEventListener('click', () => {
          if (!activeEventItemInput?.isConnected) {
            showToast('Chọn ô ID vật phẩm của một phần thưởng trước.', true);
            return;
          }
          activeEventItemInput.value = String(item.item_id);
          const name = activeEventItemInput.parentElement.querySelector('.event-item-name');
          if (name) name.textContent = item.name;
          matches.replaceChildren();
        });
        matches.append(option);
      }
      if (!result.items?.length) {
        const note = document.createElement('p'); note.className = 'muted'; note.textContent = 'Không tìm thấy vật phẩm.';
        matches.append(note);
      }
    } catch (error) {
      const note = document.createElement('p'); note.className = 'muted'; note.textContent = error.message;
      matches.append(note);
    }
  }

  async function submitWorldboss(action) {
    const status = document.getElementById('worldboss-status');
    const saveButton = document.querySelector('#worldboss-form button[type="submit"]');
    const applyButton = document.getElementById('worldboss-apply');
    if (!worldbossLoaded) {
      showToast('Chưa tải được cấu hình sự kiện.', true);
      return;
    }
    let body;
    if (action === 'restart') {
      if (!window.confirm('Khởi động lại game core? Người đang chơi hoặc ở trong trận sẽ bị ngắt kết nối.')) return;
      body = { action: 'restart' };
    } else {
      const openTime = document.getElementById('worldboss-open').value;
      const closeTime = document.getElementById('worldboss-close').value;
      const rows = [...document.querySelectorAll('.event-reward-row')]
        .filter((row) => row.querySelector('[data-reward-field="gold"]'))
        .map((row) => ({
        template_id: Number(row.dataset.templateId), rankrange: row.dataset.rankrange,
        gold: Number(row.querySelector('[data-reward-field="gold"]').value),
        item_id: Number(row.querySelector('[data-reward-field="item_id"]').value),
        quantity: Number(row.querySelector('[data-reward-field="quantity"]').value),
        }));
      if (!openTime || !closeTime || rows.some((row) => Object.values(row).some((value) => typeof value === 'number' && !Number.isSafeInteger(value)))) {
        showToast('Kiểm tra lại giờ và các số trong phần thưởng.', true);
        return;
      }
      body = { action: 'update', boss_id: Number(document.getElementById('worldboss-id').value),
        open_time: openTime, close_time: closeTime, rewards: rows,
        restart_now: document.getElementById('worldboss-restart').checked };
    }
    saveButton.disabled = true; applyButton.disabled = true;
    status.textContent = action === 'restart' ? 'Đang khởi động lại game core…' : 'Đang lưu lịch và phần thưởng…';
    try {
      const result = await api('/gm/api/worldboss', { method: 'POST', body: JSON.stringify(body) });
      status.textContent = result.message || 'Đã cập nhật cấu hình.';
      if (result.saved) {
        const boss = worldbossConfig.bosses.find((entry) => Number(entry.id) === Number(body.boss_id));
        if (boss) { boss.open_time = body.open_time; boss.close_time = body.close_time; }
        for (const template of worldbossConfig.templates) for (const reward of template.rows) {
          const updated = body.rewards.find((row) => Number(row.template_id) === Number(template.id) && row.rankrange === reward.rankrange);
          if (updated) Object.assign(reward, updated);
        }
      }
      if (typeof result.game_core_active === 'boolean') worldbossConfig.game_core_active = result.game_core_active;
      showToast(result.message || 'Đã cập nhật sự kiện.');
    } catch (error) {
      status.textContent = error.message;
      showToast(error.message, true);
    } finally {
      saveButton.disabled = false; applyButton.disabled = false;
    }
  }

  const lootCategoryOptions = {
    drop: [
      {id: 'friend', label: 'Rương tình bạn'},
      {id: 'gold', label: 'Rương vàng'},
      {id: 'diamond', label: 'Rương kim cương'},
      {id: 'other', label: 'Rương khác'},
    ],
    turntableitem: [
      {id: 'bronze', label: 'Vòng quay đồng'},
      {id: 'silver', label: 'Vòng quay bạc'},
      {id: 'activity', label: 'Vòng quay sự kiện'},
      {id: 'mixed', label: 'Vòng quay nhiều loại'},
      {id: 'other', label: 'Vòng quay khác'},
    ],
  };

  function lootCategoryForGroup(file, group) {
    if (group.category) return String(group.category);
    const id = Number(group.id);
    const label = String(group.label || '').toLowerCase();
    if (file === 'drop') {
      if ([10, 17, 20].includes(id) || /friend|友情|友情抽/.test(label)) return 'friend';
      if ([11, 18, 21].includes(id) || /gold|金币/.test(label)) return 'gold';
      if ((id >= 12 && id <= 32) || /diamond|钻石/.test(label)) return 'diamond';
      return 'other';
    }
    if (id >= 1 && id <= 9) return 'bronze';
    if (id >= 10 && id <= 18) return 'silver';
    if (id >= 19 && id <= 23) return 'activity';
    const tableIds = (group.table_ids || []).map(Number);
    if (tableIds.length === 1) return ({0: 'bronze', 1: 'silver', 4: 'activity'})[tableIds[0]] || 'other';
    if (tableIds.length > 1) return 'mixed';
    return 'other';
  }

  function lootCategoryLabel(file, category) {
    return (lootCategoryOptions[file] || []).find((item) => item.id === category)?.label || 'Nhóm khác';
  }

  function lootGroupTitle(file, group) {
    const category = lootCategoryForGroup(file, group);
    if (file === 'drop') return `${lootCategoryLabel(file, category)} · nhóm ${group.id}`;
    const role = ({display: 'Nội dung hiển thị', pool: 'Nhóm tỉ lệ', reward: 'Phần thưởng'})[group.role] || 'Nhóm thưởng';
    const tableNames = (group.table_ids || []).map((id) => {
      const wheelName = ({0: 'đồng', 1: 'bạc', 4: 'sự kiện'})[Number(id)] || 'khác';
      return `${wheelName} ${id}`;
    });
    const linkedTable = tableNames.length ? ` · vòng ${tableNames.join(', ')}` : '';
    return `${lootCategoryLabel(file, category)} · ${role}${linkedTable} · nhóm ${group.id}`;
  }

  function lootEditReason(group) {
    const reason = String(group.edit_reason || '');
    const translations = {
      'Drop group has no rows': 'Nhóm không có dòng thưởng.',
      'Group exceeds the safe editor row limit': 'Nhóm vượt quá 512 dòng nên đang khóa chỉnh sửa an toàn.',
      'A drop row is missing rate, type or value': 'Có dòng thưởng thiếu tỉ lệ hoặc dữ liệu.',
      'A drop row contains a non-numeric value': 'Có dòng thưởng chứa giá trị không phải số.',
    };
    return translations[reason] || (reason ? `Lý do: ${reason}` : 'Nhóm này chưa hỗ trợ chỉnh sửa an toàn.');
  }

  function lootGroupsForFile(file) {
    if (!lootConfig) return [];
    return file === 'drop' ? (lootConfig.chest_groups || []) : (lootConfig.wheel_groups || []);
  }

  function renderLootSourceButtons() {
    const chestGroups = lootGroupsForFile('drop');
    const wheelGroups = lootGroupsForFile('turntableitem');
    document.getElementById('loot-source-count-drop').textContent = `${chestGroups.length} nhóm`;
    document.getElementById('loot-source-count-wheel').textContent = `${wheelGroups.length} nhóm`;
    document.querySelectorAll('.loot-source-button').forEach((button) => {
      const active = button.dataset.file === selectedLootFile;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
    });
    renderWheelSettings();
  }

  function wheelInputDate(value) {
    const match = String(value || '').match(/^(\d{4})\/(\d{2})\/(\d{2}) (\d{2}):(\d{2})(?::\d{2})?$/);
    return match ? `${match[1]}-${match[2]}-${match[3]}T${match[4]}:${match[5]}` : '';
  }

  function wheelWindowDates(value) {
    const [startDate, startTime, endDate, endTime] = String(value || '').split(' ');
    return {
      start: wheelInputDate(`${startDate || ''} ${startTime || ''}`),
      end: wheelInputDate(`${endDate || ''} ${endTime || ''}`),
    };
  }

  function wheelDisplayWindow(value) {
    const window = wheelWindowDates(value);
    const format = (dateTime) => {
      const [date, time] = dateTime.split('T');
      const [year, month, day] = date.split('-');
      return `${day}/${month}/${year} ${time}`;
    };
    return window.start && window.end
      ? `${format(window.start)} – ${format(window.end)}`
      : 'Không giới hạn';
  }

  function renderWheelSettings() {
    const panel = document.getElementById('wheel-settings-panel');
    panel.classList.toggle('is-hidden', selectedLootFile !== 'turntableitem');
    const cards = document.getElementById('wheel-mode-cards');
    cards.replaceChildren();
    const wheels = lootConfig?.wheel_tables || [];
    const ticketLabels = {5: 'Vé đồng', 6: 'Vé bạc', 9: 'Vé sự kiện'};
    const eventWheel = wheels.find((wheel) => Number(wheel.id) === 4);
    for (const wheel of wheels) {
      const card = document.createElement('article');
      card.className = 'wheel-mode-card';
      const heading = document.createElement('div');
      heading.className = 'wheel-mode-card-heading';
      const title = document.createElement('strong');
      title.textContent = wheel.category_label || `Vòng quay ${wheel.id}`;
      const state = document.createElement('span');
      state.className = `wheel-mode-state${wheel.id === 4 && wheel.wheel_open !== true ? ' is-closed' : ''}`;
      state.textContent = Number(wheel.id) !== 4 ? 'Có cấu hình' : (wheel.wheel_open ? 'Đang mở' : 'Đang đóng');
      heading.append(title, state);
      const ticket = document.createElement('p');
      const ticketLabel = ticketLabels[Number(wheel.ticket_token_id)] || 'Vé quay';
      ticket.textContent = `${ticketLabel}: x1 = 1 vé · x10 = 10 vé · pool vé #${wheel.ticket_pool_group ?? '—'}`;
      const diamond = document.createElement('p');
      const cost = Number(wheel.diamond_cost_per_draw);
      const costX10 = Number(wheel.diamond_cost_x10);
      diamond.textContent = Number.isSafeInteger(cost) && Number.isSafeInteger(costX10)
        ? `Kim cương: x1 ${cost.toLocaleString('vi-VN')} · x10 ${costX10.toLocaleString('vi-VN')} · pool theo số lượt #${(wheel.diamond_pool_groups || []).join(' / ') || '—'}`
        : 'Kim cương: chưa có cấu hình giá';
      const requirement = document.createElement('small');
      requirement.textContent = `Mở từ cấp ${wheel.min_level}.`;
      const jackpot = document.createElement('small');
      jackpot.textContent = wheel.jackpot_enabled
        ? `Jackpot bật · pool #${(wheel.jackpot_pool_groups || []).join(' / ') || '—'}`
        : 'Jackpot tắt';
      if (wheel.count_cut?.length) {
        diamond.textContent += ` · mốc ${wheel.count_cut.join(' / ')}`;
      }
      card.append(heading, ticket, diamond, requirement, jackpot);
      if (Number(wheel.id) === 4) {
        const windowText = document.createElement('small');
        windowText.className = 'wheel-mode-window';
        windowText.textContent = `Lịch quay: ${wheelDisplayWindow(wheel.time_window)}`;
        card.append(windowText);
      }
      cards.append(card);
    }
    if (eventWheel) {
      const eventWindow = wheelWindowDates(eventWheel.time_window);
      document.getElementById('wheel-start').value = eventWindow.start;
      document.getElementById('wheel-end').value = eventWindow.end;
      document.getElementById('wheel-settings-status').textContent = eventWheel.wheel_open
        ? `Vòng quay sự kiện đang mở. Lịch client hiển thị: ${wheelDisplayWindow(eventWheel.showtime_window)}.`
        : `Vòng quay sự kiện đang đóng vì lịch hiện tại đã hết hạn hoặc chưa bắt đầu. Vé sự kiện: TOKEN_9.`;
    } else {
      document.getElementById('wheel-start').value = '';
      document.getElementById('wheel-end').value = '';
      document.getElementById('wheel-settings-status').textContent = 'Không tìm thấy cấu hình vòng quay sự kiện.';
    }
  }

  function renderLootCategoryOptions(preferredCategory = '') {
    const file = selectedLootFile;
    const groups = lootGroupsForFile(file);
    const present = new Set(groups.map((group) => lootCategoryForGroup(file, group)));
    const definitions = lootCategoryOptions[file] || [];
    const choices = definitions.filter((choice) => choice.id !== 'other' || present.has('other'))
      .filter((choice) => !['activity', 'mixed'].includes(choice.id) || present.has(choice.id));
    const target = document.getElementById('loot-category-tabs');
    target.replaceChildren();
    for (const choice of choices) {
      const count = groups.filter((group) => lootCategoryForGroup(file, group) === choice.id).length;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'loot-category-button';
      button.dataset.category = choice.id;
      button.setAttribute('aria-pressed', 'false');
      button.disabled = count === 0;
      const name = document.createElement('span');
      name.textContent = choice.label;
      const total = document.createElement('small');
      total.textContent = String(count);
      button.append(name, total);
      button.addEventListener('click', () => {
        selectedLootCategory = choice.id;
        selectedLootGroupId = '';
        renderLootCategoryOptions(choice.id);
        renderLootGroupOptions();
      });
      target.append(button);
    }
    const preferred = choices.find((choice) => choice.id === preferredCategory);
    const chosen = preferred || choices.find((choice) => present.has(choice.id)) || choices[0];
    selectedLootCategory = chosen ? chosen.id : '';
    target.querySelectorAll('.loot-category-button').forEach((button) => {
      const active = button.dataset.category === selectedLootCategory;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
    });
  }

  async function loadLootIndex() {
    const status = document.getElementById('loot-status');
    status.textContent = 'Đang tải nhóm rương và vòng quay…';
    try {
      lootConfig = await api('/gm/api/loot-config');
      lootLoaded = true;
      renderLootSourceButtons();
      renderLootCategoryOptions();
      renderLootGroupOptions();
      status.textContent = `${lootConfig.game_core_active ? 'Game core đang chạy.' : 'Game core hiện không chạy.'} Thay đổi cấu hình cần restart để áp dụng.`;
    } catch (error) {
      lootLoaded = false;
      document.getElementById('loot-group-note').textContent = error.message;
      status.textContent = error.message;
    }
  }

  function renderLootGroupOptions(preferredId = '') {
    const file = selectedLootFile;
    const category = selectedLootCategory;
    const allGroups = lootGroupsForFile(file);
    const groups = allGroups.filter((group) => lootCategoryForGroup(file, group) === category);
    const target = document.getElementById('loot-group-list');
    target.replaceChildren();
    for (const group of groups) {
      const disabled = group.editable === false;
      const reason = disabled ? lootEditReason(group) : '';
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'loot-group-card';
      button.dataset.groupId = String(group.id);
      button.disabled = disabled;
      button.title = disabled ? reason : lootGroupTitle(file, group);
      button.setAttribute('aria-pressed', 'false');
      const name = document.createElement('strong');
      name.textContent = file === 'drop' ? `Nhóm rương ${group.id}` : `${({display: 'Hiển thị', pool: 'Tỉ lệ', reward: 'Quà'})[group.role] || 'Pool'} ${group.id}`;
      const details = document.createElement('small');
      details.textContent = lootGroupTitle(file, group);
      const counts = document.createElement('span');
      counts.className = 'loot-group-card-stats';
      counts.textContent = `${group.row_count} dòng · tổng tỉ lệ ${group.rate_total}`;
      button.append(name, details, counts);
      if (disabled) {
        const lock = document.createElement('small');
        lock.className = 'loot-group-card-lock';
        lock.textContent = 'Đang khóa chỉnh sửa an toàn';
        button.append(lock);
      }
      button.addEventListener('click', () => {
        if (button.disabled) return;
        selectedLootGroupId = String(group.id);
        renderLootGroupOptions(selectedLootGroupId);
      });
      target.append(button);
    }
    const preferred = groups.find((group) => String(group.id) === String(preferredId) && group.editable !== false);
    const selected = groups.find((group) => String(group.id) === selectedLootGroupId && group.editable !== false);
    const chosen = preferred || selected || groups.find((group) => group.editable !== false);
    selectedLootGroupId = chosen ? String(chosen.id) : '';
    target.querySelectorAll('.loot-group-card').forEach((button) => {
      const active = button.dataset.groupId === selectedLootGroupId;
      button.classList.toggle('is-selected', active);
      button.setAttribute('aria-pressed', String(active));
    });
    if (chosen) {
      if (String(chosen.id) !== String(lootGroupData?.id) || file !== lootGroupData?.file) loadLootGroup(chosen.id);
    } else {
      lootGroupData = null;
      document.getElementById('loot-rows').replaceChildren();
      document.getElementById('loot-item-picker').classList.add('is-hidden');
      const blocked = allGroups.find((group) => lootCategoryForGroup(file, group) === category);
      const note = blocked
        ? `Nhóm đang hiển thị nhưng chưa hỗ trợ chỉnh sửa an toàn. ${lootEditReason(blocked)}`
        : file === 'drop'
          ? 'Loại rương này chưa có pool đang hoạt động trong cấu hình.'
          : 'Chưa tìm thấy nhóm vòng quay đang hoạt động trong mục này.';
      document.getElementById('loot-group-note').textContent = note;
    }
  }

  async function loadLootGroup(groupId) {
    const file = selectedLootFile;
    const selectedId = String(groupId);
    const status = document.getElementById('loot-group-note');
    status.textContent = 'Đang tải phần thưởng…';
    activeLootRow = null;
    try {
      const result = await api(`/gm/api/loot-config?file=${encodeURIComponent(file)}&id=${encodeURIComponent(groupId)}`);
      if (selectedLootFile !== file || selectedLootGroupId !== selectedId) return;
      lootGroupData = result;
      renderLootRows();
    } catch (error) {
      if (selectedLootFile !== file || selectedLootGroupId !== selectedId) return;
      lootGroupData = null;
      document.getElementById('loot-rows').replaceChildren();
      status.textContent = error.message;
    }
  }

  function lootTypeName(type) {
    return ({1: 'Vàng', 2: 'Thức ăn', 3: 'Điểm tình bạn', 4: 'Kim cương',
      5: 'Cấp độ', 6: 'Kinh nghiệm', 7: 'Vật phẩm', 8: 'Tướng', 9: 'Nhiệm vụ',
      34: 'Nhóm thưởng phụ', 43: 'Điểm vòng quay'})[type] || `Loại phần thưởng ${type}`;
  }

  function lootRowGlyph(type) {
    return ({1: '🪙', 2: '🍖', 3: '🤝', 4: '💎', 5: '⬆', 6: '✨',
      7: '✦', 8: '⚔', 9: '📜', 34: '🎁', 43: '🎡'})[type] || '◆';
  }

  function renderLootRows() {
    const target = document.getElementById('loot-rows');
    const note = document.getElementById('loot-group-note');
    const picker = document.getElementById('loot-item-picker');
    target.replaceChildren();
    if (!lootGroupData) {
      note.textContent = 'Chọn một nhóm để xem phần thưởng.';
      picker.classList.add('is-hidden');
      return;
    }
    const displayOnly = lootGroupData.role === 'display';
    const file = lootGroupData.file || selectedLootFile;
    const groupMeta = lootGroupsForFile(file).find((group) => Number(group.id) === Number(lootGroupData.id)) || lootGroupData;
    const title = lootGroupTitle(file, {...groupMeta, ...lootGroupData});
    note.textContent = displayOnly
      ? `${title} · sửa biểu tượng và mô tả; tỉ lệ và phần thưởng giữ nguyên.`
      : `${title} · ${lootGroupData.rows.length} dòng · tổng tỉ lệ phải giữ ở ${lootGroupData.rate_total}.`;
    for (const row of lootGroupData.rows) {
      const index = lootGroupData.rows.indexOf(row);
      const card = document.createElement('div');
      card.className = 'loot-row';
      card.dataset.index = String(index);
      card.dataset.type = String(row.type);
      card.dataset.originalRate = String(row.rate);
      card.dataset.originalX = String(row.x);
      card.dataset.originalY = row.y === null ? '' : String(row.y);
      card.dataset.originalIcon = row.icon === null ? '' : String(row.icon);
      card.dataset.originalDesc = row.desc || '';

      const heading = document.createElement('div');
      heading.className = 'loot-row-heading';
      const icon = gameIcon(row.icon_id, `loot-entry-icon is-type-${row.type}`, lootRowGlyph(row.type));
      heading.append(icon);

      const title = document.createElement('strong');
      title.className = 'loot-entry-title';
      title.textContent = `${index + 1}. ${row.reward_name || `${lootTypeName(row.type)} · #${row.x}`}`;
      heading.append(title);
      const typeNote = document.createElement('small');
      typeNote.className = 'loot-entry-type';
      typeNote.textContent = `${lootTypeName(row.type)} · loại ${row.type}${row.y === null ? '' : ` · y ${row.y}`}`;
      heading.append(typeNote);
      card.append(heading);

      const addField = (label, name, value, options = {}) => {
        const wrap = document.createElement('label');
        wrap.className = `loot-field${options.full ? ' loot-description-field' : ''}`;
        if (name === 'rate') wrap.classList.add('loot-rate-field');
        wrap.textContent = label;
        const input = document.createElement('input');
        input.type = options.text ? 'text' : 'number';
        input.dataset.field = name;
        input.value = value === null || value === undefined ? '' : String(value);
        if (!options.text) { input.min = '0'; input.step = '1'; }
        if (options.text) input.maxLength = 120;
        input.disabled = Boolean(options.disabled);
        wrap.append(input);
        card.append(wrap);
        return input;
      };

      addField('Tỉ lệ', 'rate', row.rate, {disabled: displayOnly});
      const xLabel = row.type === 7 ? 'Vật phẩm ID' : row.type === 8 ? 'Tướng ID' :
        row.type === 34 ? 'Nhóm ID' : row.type === 4 ? 'Số kim cương' :
          row.type === 1 ? 'Số vàng' : 'Giá trị x';
      addField(xLabel, 'x', row.x, {disabled: displayOnly});
      if (row.y !== null) addField(row.type === 8 ? 'Cấp tướng (y)' : 'Số lượng (y)', 'y', row.y, {disabled: displayOnly});
      if (displayOnly) {
        addField('Icon hiển thị', 'icon', row.icon, {text: false});
        addField('Mô tả trên vòng', 'desc', row.desc || '', {text: true, full: true});
      }
      card.addEventListener('click', () => {
        activeLootRow = index;
        target.querySelectorAll('.loot-row').forEach((entry) => entry.classList.toggle('is-selected', entry === card));
        const activeType = Number(card.dataset.type);
        const catalogType = activeType === 7 ? 'item' : activeType === 8 ? 'hero' : '';
        picker.classList.toggle('is-hidden', displayOnly || !catalogType);
        if (catalogType) {
          document.getElementById('loot-item-search').value = '';
          loadLootCatalog(catalogType, '');
        }
      });
      target.append(card);
    }
    const firstItem = lootGroupData.role !== 'display'
      ? lootGroupData.rows.findIndex((row) => row.type === 7) : -1;
    const active = firstItem >= 0 ? firstItem : (lootGroupData.rows.length ? 0 : null);
    if (active !== null) target.querySelector(`.loot-row[data-index="${active}"]`)?.click();
    else picker.classList.add('is-hidden');
  }

  async function loadLootCatalog(type, query) {
    const matches = document.getElementById('loot-item-matches');
    const search = document.getElementById('loot-item-search');
    const label = document.getElementById('loot-catalog-label');
    const normalized = query.trim().toLocaleLowerCase();
    const isHero = type === 'hero';
    label.textContent = isHero ? 'Chọn tướng cho dòng đang chọn' : 'Chọn vật phẩm cho dòng đang chọn';
    search.placeholder = isHero ? 'Lọc theo tên tướng hoặc ID' : 'Lọc theo tên vật phẩm hoặc ID';
    matches.setAttribute('aria-label', isHero ? 'Danh sách tướng' : 'Danh sách vật phẩm');
    matches.replaceChildren();
    try {
      let entries = isHero ? lootHeroCatalog : lootItemCatalog;
      if (!entries) {
        const result = isHero
          ? await api('/gm/api/hero-equipment')
          : await api('/gm/api/item-catalog?q=');
        entries = isHero ? (result.heroes || []) : (result.items || []);
        if (isHero) lootHeroCatalog = entries;
        else lootItemCatalog = entries;
      }
      if (search.value.trim().toLocaleLowerCase() !== normalized) return;
      const idKey = isHero ? 'id' : 'item_id';
      const filtered = entries.filter((entry) => !normalized ||
        String(entry[idKey]).includes(normalized) || entry.name.toLocaleLowerCase().includes(normalized));
      for (const entry of filtered) {
        const id = Number(entry[idKey]);
        const option = document.createElement('button');
        option.type = 'button';
        option.className = 'loot-catalog-card';
        option.setAttribute('role', 'option');
        option.setAttribute('aria-label', `${entry.name}, ID ${id}`);
        const icon = gameIcon(entry.icon_id, `loot-catalog-icon${isHero ? ' is-hero' : ''}`, isHero ? '⚔' : '✦');
        const name = document.createElement('span');
        name.className = 'loot-catalog-name';
        name.textContent = entry.name;
        const itemId = document.createElement('small');
        itemId.textContent = `#${id}`;
        option.append(icon, name, itemId);
        option.addEventListener('click', () => {
          const card = document.querySelector(`.loot-row[data-index="${activeLootRow}"]`);
          const input = card?.querySelector('[data-field="x"]');
          const expectedType = isHero ? 8 : 7;
          if (!input || Number(card.dataset.type) !== expectedType) {
            showToast(isHero ? 'Chọn một dòng tướng trước.' : 'Chọn một dòng vật phẩm trước.', true);
            return;
          }
          input.value = String(id);
          const rowIcon = card.querySelector('.loot-entry-icon');
          rowIcon?.replaceWith(gameIcon(entry.icon_id, `loot-entry-icon is-type-${expectedType}`, isHero ? '⚔' : '✦'));
          const title = card.querySelector('strong');
          if (title) title.textContent = `${Number(activeLootRow) + 1}. ${entry.name}`;
          card.dataset.selectedCatalogName = entry.name;
          matches.querySelectorAll('.loot-catalog-card').forEach((tile) => tile.classList.toggle('is-picked', tile === option));
        });
        matches.append(option);
      }
      if (!filtered.length) {
        const note = document.createElement('p');
        note.className = 'muted loot-catalog-empty';
        note.textContent = isHero ? 'Không tìm thấy tướng.' : 'Không tìm thấy vật phẩm.';
        matches.append(note);
      }
    } catch (error) {
      const note = document.createElement('p'); note.className = 'muted'; note.textContent = error.message;
      matches.append(note);
    }
  }

  async function submitLoot(action) {
    const status = document.getElementById('loot-status');
    const saveButton = document.querySelector('#loot-save-form button[type="submit"]');
    const applyButton = document.getElementById('loot-apply');
    if (!lootLoaded) { showToast('Chưa tải được cấu hình rương và vòng quay.', true); return; }
    let body;
    if (action === 'restart') {
      if (!window.confirm('Khởi động lại game core? Người đang chơi hoặc ở trong trận sẽ bị ngắt kết nối.')) return;
      body = {action: 'restart'};
    } else {
      if (!lootGroupData) { showToast('Chọn một nhóm thưởng trước.', true); return; }
      const displayOnly = lootGroupData.role === 'display';
      const rows = [...document.querySelectorAll('#loot-rows .loot-row')].map((card) => {
        const value = (field) => card.querySelector(`[data-field="${field}"]`)?.value;
        const yValue = value('y');
        return {
          index: Number(card.dataset.index),
          type: Number(card.dataset.type),
          rate: displayOnly ? Number(card.dataset.originalRate) : Number(value('rate')),
          x: displayOnly ? Number(card.dataset.originalX) : Number(value('x')),
          y: card.dataset.originalY === '' ? null : (displayOnly ? Number(card.dataset.originalY) : Number(yValue)),
          icon: displayOnly ? Number(value('icon')) : (card.dataset.originalIcon === '' ? null : Number(card.dataset.originalIcon)),
          desc: displayOnly ? String(value('desc') || '') : card.dataset.originalDesc,
        };
      });
      const numberValues = rows.flatMap((row) => [row.rate, row.x, row.y, row.icon].filter((value) => value !== null));
      if (numberValues.some((value) => !Number.isSafeInteger(value))) {
        showToast('Kiểm tra lại rate, ID, số lượng và icon.', true);
        return;
      }
      body = {action: 'update', file: lootGroupData.file, group_id: lootGroupData.id,
        rows, restart_now: document.getElementById('loot-restart').checked};
    }
    const savedFile = body.file;
    const savedGroupId = String(body.group_id);
    saveButton.disabled = true; applyButton.disabled = true;
    status.textContent = action === 'restart' ? 'Đang khởi động lại game core…' : 'Đang lưu nhóm thưởng…';
    try {
      const result = await api('/gm/api/loot-config', {method: 'POST', body: JSON.stringify(body)});
      status.textContent = result.message || 'Đã cập nhật cấu hình.';
      if (result.saved && savedFile && selectedLootFile === savedFile &&
          selectedLootGroupId === savedGroupId) {
        await loadLootGroup(savedGroupId);
      }
      if (typeof result.game_core_active === 'boolean' && lootConfig) lootConfig.game_core_active = result.game_core_active;
      showToast(result.message || 'Đã cập nhật cấu hình.');
    } catch (error) {
      status.textContent = error.message;
      showToast(error.message, true);
    } finally {
      saveButton.disabled = false; applyButton.disabled = false;
    }
  }

  const shopKindFallbacks = {
    0: 'Shop thường',
    3: 'Shop Xếp Hạng', 4: 'Shop Băng Vương', 7: 'Shop Đỉnh Cao',
  };

  async function loadShopIndex() {
    const note = document.getElementById('shop-group-note');
    note.textContent = 'Đang đọc cấu hình shop…';
    try {
      shopsConfig = await api('/gm/api/shop-config');
      shopsLoaded = true;
      if (!selectedShopId || !shopsConfig.shops.some((shop) => Number(shop.id) === Number(selectedShopId))) {
        selectedShopId = Number(shopsConfig.shops[0]?.id || 3);
      }
      renderShopBrowser();
      note.textContent = shopsConfig.game_core_active
        ? 'Đã đọc các nhóm hàng từ cấu hình game.'
        : 'Đã đọc cấu hình; game core hiện đang tắt.';
      const firstGroup = shopsConfig.shops.find((shop) => Number(shop.id) === Number(selectedShopId))?.groups || [];
      const valid = firstGroup.find((group) => group.editable !== false);
      if (valid && (!shopGroupData || Number(shopGroupData.id) !== Number(valid.id))) await loadShopGroup(valid.id);
    } catch (error) {
      shopsLoaded = false;
      note.textContent = error.message;
      showToast(error.message, true);
    }
  }

  function renderShopBrowser() {
    if (!shopsConfig) return;
    const kinds = document.getElementById('shop-kind-list');
    const groups = document.getElementById('shop-group-list');
    kinds.replaceChildren();
    groups.replaceChildren();
    for (const shop of shopsConfig.shops || []) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `shop-kind-button${Number(shop.id) === Number(selectedShopId) ? ' is-active' : ''}`;
      button.textContent = shop.label || shopKindFallbacks[shop.id] || `Shop ${shop.id}`;
      button.setAttribute('aria-pressed', String(Number(shop.id) === Number(selectedShopId)));
      button.addEventListener('click', () => {
        selectedShopId = Number(shop.id);
        selectedShopGroupId = '';
        shopGroupData = null;
        renderShopBrowser();
        document.getElementById('shop-rows').replaceChildren();
        const empty = document.createElement('div'); empty.className = 'empty-state';
        empty.textContent = 'Chọn một nhóm hàng để xem và chỉnh sửa.';
        document.getElementById('shop-rows').append(empty);
        document.getElementById('shop-rows-title').textContent = 'Chọn một nhóm hàng';
      });
      kinds.append(button);
    }
    const shop = (shopsConfig.shops || []).find((item) => Number(item.id) === Number(selectedShopId));
    const list = shop?.groups || [];
    if (!list.length) {
      const empty = document.createElement('p'); empty.className = 'muted shop-no-groups';
      empty.textContent = 'Shop này chưa có nhóm hàng khả dụng trong mall.xml.';
      groups.append(empty);
    }
    for (const group of list) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `shop-group-button${String(group.id) === String(selectedShopGroupId) ? ' is-active' : ''}`;
      button.disabled = group.editable === false;
      const title = document.createElement('strong'); title.textContent = `Nhóm ${group.id}`;
      const detail = document.createElement('small');
      const levels = (group.vip_levels || []).map((value) => value.replace('vip', 'VIP ')).join(', ');
      detail.textContent = `${group.row_count} món${levels ? ` · ${levels}` : ''}${group.edit_reason ? ` · ${group.edit_reason}` : ''}`;
      button.append(title, detail);
      button.addEventListener('click', () => loadShopGroup(group.id));
      groups.append(button);
    }
  }

  async function loadShopGroup(groupId) {
    const note = document.getElementById('shop-group-note');
    note.textContent = `Đang tải nhóm ${groupId}…`;
    selectedShopGroupId = String(groupId);
    try {
      shopGroupData = await api(`/gm/api/shop-config?id=${encodeURIComponent(groupId)}`);
      renderShopBrowser();
      renderShopRows();
      note.textContent = `${shopGroupData.rows.length} món trong nhóm ${groupId}.`;
      document.getElementById('shop-status').textContent = `Đang chỉnh ${shopGroupData.label} · nhóm ${groupId}.`;
    } catch (error) {
      shopGroupData = null;
      document.getElementById('shop-rows').replaceChildren();
      note.textContent = error.message;
      showToast(error.message, true);
    }
  }

  function renderShopRows() {
    const target = document.getElementById('shop-rows');
    target.replaceChildren();
    if (!shopGroupData) return;
    document.getElementById('shop-rows-title').textContent = `${shopGroupData.label} · nhóm ${shopGroupData.id}`;
    for (const [index, row] of shopGroupData.rows.entries()) {
      const card = document.createElement('article');
      card.className = 'shop-row';
      card.dataset.index = String(index);
      card.dataset.type = String(row.type);
      card.dataset.cost = String(row.cost);
      const heading = document.createElement('div'); heading.className = 'shop-row-heading';
      const icon = gameIcon(row.icon_id, `shop-game-icon is-type-${row.type}`, row.type === 8 ? '⚔' : (row.type === 7 ? '✦' : '•'));
      const titleWrap = document.createElement('div'); titleWrap.className = 'shop-row-title-wrap';
      const title = document.createElement('strong'); title.className = 'shop-row-title';
      title.textContent = row.reward_name || `${row.type === 8 ? 'Tướng' : 'Vật phẩm'} #${row.x}`;
      titleWrap.append(title);
      const sub = document.createElement('small'); sub.className = 'shop-row-subtitle';
      sub.textContent = `${row.type === 8 ? 'Tướng' : (row.type === 7 ? 'Vật phẩm' : `Loại ${row.type}`)} · ID ${row.x}`;
      titleWrap.append(sub);
      heading.append(icon, titleWrap);
      card.append(heading);

      const addNumber = (label, key, value, min = 0, max = 2147483647) => {
        const wrap = document.createElement('label'); wrap.className = 'shop-field';
        const caption = document.createElement('span'); caption.textContent = label;
        const input = document.createElement('input'); input.type = 'number';
        input.min = String(min); input.max = String(max); input.step = '1';
        input.value = String(value); input.dataset.field = key; input.inputMode = 'numeric';
        wrap.append(caption, input); card.append(wrap);
      };
      const prizeWrap = document.createElement('div'); prizeWrap.className = 'shop-field shop-prize-field';
      const prizeCaption = document.createElement('span'); prizeCaption.textContent = row.type === 8 ? 'ID tướng' : 'ID vật phẩm';
      const prizeControl = document.createElement('div'); prizeControl.className = 'shop-prize-control';
      const prizeInput = document.createElement('input'); prizeInput.type = 'number';
      prizeInput.min = '0'; prizeInput.max = '65535'; prizeInput.value = String(row.x);
      prizeInput.dataset.field = 'x'; prizeInput.inputMode = 'numeric';
      const pick = document.createElement('button'); pick.type = 'button'; pick.className = 'shop-pick-button';
      pick.textContent = 'Chọn quà'; pick.dataset.index = String(index);
      pick.disabled = ![7, 8].includes(Number(row.type));
      prizeControl.append(prizeInput, pick); prizeWrap.append(prizeCaption, prizeControl); card.append(prizeWrap);
      addNumber(row.type === 8 ? 'Số sao' : 'Số lượng', 'y', row.y, 0, row.type === 8 ? 255 : 32767);
      addNumber('Tỉ lệ', 'rate', row.rate);
      addNumber('Tồn kho', 'count', row.count, 0, 32767);
      const currency = document.createElement('div'); currency.className = 'shop-currency-note';
      currency.textContent = `Giá · ${row.currency_name || `loại tiền ${row.cost}`}`;
      card.append(currency);
      addNumber('Giá', 'costx', row.costx);
      target.append(card);
    }
    document.getElementById('shop-item-picker').classList.add('is-hidden');
  }

  async function loadShopCatalog(type, query = '') {
    const target = document.getElementById('shop-item-matches');
    target.replaceChildren();
    const hero = Number(type) === 8;
    try {
      let entries;
      if (hero) {
        if (!shopHeroCatalog) shopHeroCatalog = (await api('/gm/api/hero-equipment')).heroes;
        entries = shopHeroCatalog;
      } else {
        const data = await api(`/gm/api/item-catalog?q=${encodeURIComponent(query)}`);
        entries = data.items;
      }
      const folded = String(query || '').trim().toLocaleLowerCase();
      if (hero && folded) entries = entries.filter((entry) => String(entry.id).includes(folded) || entry.name.toLocaleLowerCase().includes(folded));
      for (const entry of entries.slice(0, 120)) {
        const button = document.createElement('button'); button.type = 'button';
        button.className = 'shop-catalog-card'; button.setAttribute('role', 'option');
        const badge = gameIcon(entry.icon_id, `shop-catalog-icon${hero ? ' is-hero' : ''}`, hero ? '⚔' : '✦');
        const name = document.createElement('strong'); name.textContent = entry.name;
        const id = document.createElement('small'); id.textContent = `#${hero ? entry.id : entry.item_id}`;
        button.append(badge, name, id);
        button.addEventListener('click', () => {
          const card = document.querySelector(`.shop-row[data-index="${activeShopRow}"]`);
          if (!card) return;
          const pickedId = hero ? entry.id : entry.item_id;
          card.querySelector('[data-field="x"]').value = String(pickedId);
          const rowIcon = card.querySelector('.shop-game-icon');
          rowIcon?.replaceWith(gameIcon(entry.icon_id, `shop-game-icon is-type-${hero ? 8 : 7}`, hero ? '⚔' : '✦'));
          card.querySelector('.shop-row-title').textContent = entry.name;
          card.querySelector('.shop-row-subtitle').textContent = `${hero ? 'Tướng' : 'Vật phẩm'} · ID ${pickedId}`;
          document.getElementById('shop-item-picker').classList.add('is-hidden');
        });
        target.append(button);
      }
      if (!entries.length) {
        const empty = document.createElement('p'); empty.className = 'muted'; empty.textContent = 'Không tìm thấy kết quả.';
        target.append(empty);
      }
    } catch (error) {
      const message = document.createElement('p'); message.className = 'muted'; message.textContent = error.message;
      target.append(message);
    }
  }

  async function submitShop(action) {
    const status = document.getElementById('shop-status');
    const saveButton = document.querySelector('#shop-save-form button[type="submit"]');
    const applyButton = document.getElementById('shop-apply');
    if (!shopsLoaded) { showToast('Chưa tải được cấu hình cửa hàng.', true); return; }
    const restartNow = action === 'restart' || document.getElementById('shop-restart').checked;
    if (restartNow && !window.confirm('Khởi động lại game core? Người đang chơi hoặc ở trong trận sẽ bị ngắt kết nối.')) return;
    let body;
    if (action === 'restart') body = {action: 'restart'};
    else {
      if (!shopGroupData) { showToast('Chọn một nhóm hàng trước.', true); return; }
      const rows = [...document.querySelectorAll('#shop-rows .shop-row')].map((card) => {
        const value = (key) => Number(card.querySelector(`[data-field="${key}"]`)?.value);
        return {index: Number(card.dataset.index), type: Number(card.dataset.type), cost: Number(card.dataset.cost),
          x: value('x'), y: value('y'), rate: value('rate'), count: value('count'), costx: value('costx')};
      });
      if (rows.some((row) => Object.values(row).some((value) => !Number.isSafeInteger(value)))) {
        showToast('Kiểm tra lại ID quà, tỉ lệ, số lượng, tồn kho và giá.', true); return;
      }
      body = {action: 'update', group_id: Number(shopGroupData.id), rows, restart_now: restartNow};
    }
    saveButton.disabled = true; applyButton.disabled = true;
    status.textContent = action === 'restart' ? 'Đang khởi động lại game core…' : 'Đang lưu nhóm hàng…';
    try {
      const result = await api('/gm/api/shop-config', {method: 'POST', body: JSON.stringify(body)});
      status.textContent = result.message || 'Đã cập nhật cấu hình shop.';
      if (result.saved && body.group_id) await loadShopGroup(body.group_id);
      showToast(result.message || 'Đã cập nhật cấu hình shop.');
    } catch (error) {
      status.textContent = error.message;
      showToast(error.message, true);
    } finally {
      saveButton.disabled = false; applyButton.disabled = false;
    }
  }

  async function submitWheelSchedule(event) {
    event.preventDefault();
    const startTime = document.getElementById('wheel-start').value;
    const endTime = document.getElementById('wheel-end').value;
    const restartNow = document.getElementById('wheel-restart').checked;
    const status = document.getElementById('wheel-settings-status');
    const button = document.querySelector('#wheel-schedule-form button[type="submit"]');
    if (!startTime || !endTime || new Date(startTime).getTime() >= new Date(endTime).getTime()) {
      showToast('Giờ đóng vòng quay sự kiện phải sau giờ mở.', true);
      return;
    }
    if (restartNow && !window.confirm('Khởi động lại game core? Người đang chơi hoặc ở trong trận sẽ bị ngắt kết nối.')) return;
    button.disabled = true;
    status.textContent = 'Đang lưu lịch vòng quay sự kiện…';
    try {
      const result = await api('/gm/api/loot-config', {
        method: 'POST',
        body: JSON.stringify({action: 'wheel_schedule', wheel_id: 4,
          start_time: startTime, end_time: endTime, restart_now: restartNow}),
      });
      await loadLootIndex();
      status.textContent = result.message || 'Đã lưu lịch vòng quay sự kiện.';
      showToast(result.message || 'Đã lưu lịch vòng quay sự kiện.');
    } catch (error) {
      status.textContent = error.message;
      showToast(error.message, true);
    } finally {
      button.disabled = false;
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
  const eventView = document.getElementById('events-view');
  const lootView = document.getElementById('loot-view');
  const shopsView = document.getElementById('shops-view');
  document.querySelectorAll('.gm-tab').forEach((tab) => tab.addEventListener('click', () => {
    const isGift = tab.dataset.view === 'gift-codes';
    const isEvents = tab.dataset.view === 'events';
    const isLoot = tab.dataset.view === 'loot';
    const isShops = tab.dataset.view === 'shops';
    document.querySelectorAll('.gm-tab').forEach((item) => item.classList.toggle('is-active', item === tab));
    playerView.classList.toggle('is-hidden', isGift || isEvents || isLoot || isShops);
    giftView.classList.toggle('is-hidden', !isGift);
    eventView.classList.toggle('is-hidden', !isEvents);
    lootView.classList.toggle('is-hidden', !isLoot);
    shopsView.classList.toggle('is-hidden', !isShops);
    document.getElementById('page-title').textContent = isGift ? 'Mã quà tặng' :
      (isEvents ? 'Sự kiện' : (isLoot ? 'Rương & vòng quay' : (isShops ? 'Cửa hàng' : 'Người chơi')));
    if (isGift) {
      loadItemCatalog();
      loadGiftHistory();
    }
    if (isEvents && !worldbossLoaded) loadWorldboss();
    if (isLoot && !lootLoaded) loadLootIndex();
    if (isShops && !shopsLoaded) loadShopIndex();
  }));

  const giftForm = document.getElementById('gift-form');
  const equipmentHero = document.getElementById('equipment-hero');
  const equipmentStage = document.getElementById('equipment-stage');
  const equipmentResult = document.getElementById('equipment-result');
  async function loadEquipmentHeroes() {
    try {
      const data = await api('/gm/api/hero-equipment');
      equipmentHero.replaceChildren(new Option('Chọn tướng', ''));
      for (const hero of data.heroes) equipmentHero.add(new Option(hero.name, hero.id));
    } catch (error) { equipmentResult.textContent = error.message; }
  }
  equipmentHero.addEventListener('focus', () => {
    if (equipmentHero.options.length === 1) loadEquipmentHeroes();
  });
  equipmentHero.addEventListener('change', async () => {
    equipmentStages = [];
    equipmentResult.textContent = '';
    equipmentStage.replaceChildren(new Option('Chọn bậc', ''));
    if (!equipmentHero.value) return;
    try {
      const data = await api(`/gm/api/hero-equipment?id=${encodeURIComponent(equipmentHero.value)}`);
      equipmentStages = data.stages;
      for (const stage of equipmentStages) equipmentStage.add(new Option(`Bậc ${stage.stage}`, stage.stage));
    } catch (error) { equipmentResult.textContent = error.message; }
  });
  equipmentStage.addEventListener('change', () => {
    const stage = equipmentStages.find((entry) => String(entry.stage) === equipmentStage.value);
    equipmentResult.textContent = stage ? stage.items.map((item) => `#${item.item_id} ${item.name} × ${item.quantity}`).join(' · ') : '';
  });
  document.getElementById('equipment-add').addEventListener('click', () => {
    const stage = equipmentStages.find((entry) => String(entry.stage) === equipmentStage.value);
    if (!stage || !stage.items.length) { showToast('Hãy chọn bậc có trang bị.', true); return; }
    const updated = giftRewards.map((item) => ({...item}));
    for (const item of stage.items) {
      const existing = updated.find((entry) => entry.type === 'item' && entry.item_id === item.item_id);
      if (existing) existing.quantity += item.quantity;
      else updated.push({type: 'item', ...item});
    }
    if (updated.length > 12 || updated.some((item) => item.quantity > 32767)) {
      showToast('Mã quà tối đa 12 loại; hãy tạo thêm mã.', true); return;
    }
    giftRewards = updated;
    renderGiftRewards();
    showToast('Đã thêm trang bị vào mã quà.');
  });
  const giftType = document.getElementById('gift-reward-type');
  const giftItemPicker = document.getElementById('gift-item-picker');
  const giftHeroPicker = document.getElementById('gift-hero-picker');
  const giftHeroSelect = document.getElementById('gift-hero-select');
  const giftRewardAmount = document.getElementById('gift-reward-amount');
  const giftCodeCount = document.getElementById('gift-code-count');
  const giftRewardAmountLabel = document.querySelector('label[for="gift-reward-amount"]');
  async function loadGiftHeroes() {
    if (giftHeroCatalog) return giftHeroCatalog;
    const data = await api('/gm/api/hero-equipment');
    giftHeroCatalog = data.heroes || [];
    giftHeroSelect.replaceChildren(new Option('Chọn tướng', ''));
    for (const hero of giftHeroCatalog) giftHeroSelect.add(new Option(hero.name, hero.id));
    return giftHeroCatalog;
  }
  giftType.addEventListener('change', async () => {
    const isItem = giftType.value === 'item';
    const isHero = giftType.value === 'hero';
    giftItemPicker.classList.toggle('is-hidden', !isItem);
    giftHeroPicker.classList.toggle('is-hidden', !isHero);
    giftRewardAmountLabel.classList.toggle('is-hidden', isHero);
    giftRewardAmount.classList.toggle('is-hidden', isHero);
    giftRewardAmount.max = isItem || giftType.value === 'skill_points' ? '32767' : '2147483647';
    giftRewardAmount.value = '1';
    if (isHero) {
      try { await loadGiftHeroes(); }
      catch (error) { showToast(error.message, true); }
    }
  });
  giftHeroSelect.addEventListener('change', () => {
    const hero = giftHeroCatalog?.find((entry) => String(entry.id) === giftHeroSelect.value);
    selectedGiftHero = hero ? { hero_id: Number(hero.id), name: hero.name } : null;
  });
  document.getElementById('gift-item-search').addEventListener('input', (event) => {
    selectedGiftItem = null;
    clearTimeout(itemSearchTimer);
    const query = event.currentTarget.value;
    itemSearchTimer = setTimeout(() => loadItemCatalog(query), 180);
  });
  document.getElementById('gift-add-reward').addEventListener('click', () => {
    const amount = Number(giftRewardAmount.value);
    if ((giftType.value !== 'hero' && (!Number.isSafeInteger(amount) || amount < 1))
        || giftRewards.length >= 12) {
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
    } else if (giftType.value === 'hero') {
      if (!selectedGiftHero) {
        showToast('Hãy chọn tướng.', true);
        return;
      }
      if (giftRewards.some((reward) => reward.type === 'hero' && reward.hero_id === selectedGiftHero.hero_id)) {
        showToast('Tướng này đã có trong gói quà.', true);
        return;
      }
      giftRewards.push({ type: 'hero', ...selectedGiftHero });
    } else {
      const type = giftType.value;
      if (!['diamonds', 'mail_diamonds', 'vip_exp', 'player_exp', 'skill_points'].includes(type)) {
        showToast('Loại phần thưởng này chưa khả dụng.', true);
        return;
      }
      const existing = giftRewards.find((reward) => reward.type === type);
      if (existing) {
        const max = type === 'skill_points' ? 32767 : 2147483647;
        if (existing.amount + amount > max) {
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
  document.getElementById('gift-preset-tanthulol').addEventListener('click', () => {
    const presetItems = [
      [180, 'Đá Hồn Garen', 1000],
      [196, 'Đá Hồn Jarvan IV', 1000],
      [200, 'Đá Hồn Xin Zhao', 1000],
      [168, 'Cuộn Sách Kinh Nghiệm Nhỏ', 10],
      [169, 'Cuộn Sách Kinh Nghiệm Vừa', 5],
      [173, 'Thỏi Vàng', 10],
    ];
    giftRewards = [
      { type: 'hero', hero_id: 1, name: 'Garen' },
      { type: 'hero', hero_id: 17, name: 'Jarvan IV' },
      { type: 'hero', hero_id: 21, name: 'Xin Zhao' },
      ...presetItems.map(([item_id, name, quantity]) => ({
        type: 'item', item_id, name, quantity,
      })),
      { type: 'vip_exp', amount: 15000 },
      { type: 'mail_diamonds', amount: 88000 },
    ];
    document.getElementById('gift-custom-code').value = 'TANTHULOL';
    giftCodeCount.value = '1';
    giftCodeCount.disabled = true;
    document.getElementById('gift-max-claims').value = '1000000';
    document.getElementById('gift-expiry').value = '0';
    renderGiftRewards();
    showToast('Đã nạp gói. Kiểm tra phần thưởng rồi bấm “Tạo mã”.');
  });
  document.getElementById('gift-custom-code').addEventListener('input', (event) => {
    if (event.currentTarget.value.trim()) giftCodeCount.value = '1';
    giftCodeCount.disabled = Boolean(event.currentTarget.value.trim());
  });

  document.getElementById('worldboss-id').addEventListener('change', () => {
    renderWorldbossSchedule();
    renderWorldbossRewards();
  });
  document.getElementById('event-item-search').addEventListener('input', (event) => {
    clearTimeout(worldbossItemSearchTimer);
    const query = event.currentTarget.value;
    worldbossItemSearchTimer = setTimeout(() => loadEventItemCatalog(query), 180);
  });
  document.getElementById('worldboss-form').addEventListener('submit', (event) => {
    event.preventDefault();
    submitWorldboss('update');
  });
  document.getElementById('worldboss-apply').addEventListener('click', () => submitWorldboss('restart'));

  document.querySelectorAll('.loot-source-button').forEach((button) => {
    button.addEventListener('click', () => {
      if (selectedLootFile === button.dataset.file) return;
      selectedLootFile = button.dataset.file;
      selectedLootGroupId = '';
      renderLootSourceButtons();
      renderLootCategoryOptions();
      renderLootGroupOptions();
    });
  });
  document.getElementById('loot-item-search').addEventListener('input', (event) => {
    clearTimeout(lootItemSearchTimer);
    const query = event.currentTarget.value;
    const activeCard = document.querySelector(`.loot-row[data-index="${activeLootRow}"]`);
    const type = Number(activeCard?.dataset.type) === 8 ? 'hero' : 'item';
    lootItemSearchTimer = setTimeout(() => loadLootCatalog(type, query), 120);
  });
  document.getElementById('loot-save-form').addEventListener('submit', (event) => {
    event.preventDefault();
    submitLoot('update');
  });
  document.getElementById('wheel-schedule-form').addEventListener('submit', submitWheelSchedule);
  document.getElementById('loot-apply').addEventListener('click', () => submitLoot('restart'));
  document.getElementById('shop-save-form').addEventListener('submit', (event) => {
    event.preventDefault(); submitShop('update');
  });
  document.getElementById('shop-apply').addEventListener('click', () => submitShop('restart'));
  document.getElementById('shop-item-search').addEventListener('input', (event) => {
    clearTimeout(shopSearchTimer);
    const row = shopGroupData?.rows?.[Number(activeShopRow)];
    if (!row) return;
    const query = event.currentTarget.value;
    shopSearchTimer = setTimeout(() => loadShopCatalog(row.type, query), 160);
  });
  document.getElementById('shop-rows').addEventListener('click', (event) => {
    const button = event.target.closest('.shop-pick-button');
    if (!button) return;
    activeShopRow = Number(button.dataset.index);
    const row = shopGroupData?.rows?.[activeShopRow];
    if (!row) return;
    const picker = document.getElementById('shop-item-picker');
    picker.classList.remove('is-hidden');
    const search = document.getElementById('shop-item-search');
    search.value = '';
    document.getElementById('shop-catalog-label').textContent = row.type === 8
      ? 'Chọn tướng trong danh sách' : 'Chọn vật phẩm trong danh sách';
    loadShopCatalog(row.type, '');
    picker.scrollIntoView({behavior: 'smooth', block: 'nearest'});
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
      rewards: giftRewards.map(({ type, item_id, quantity, amount, hero_id }) => {
        if (type === 'item') return { type, item_id, quantity };
        if (type === 'hero') return { type, hero_id };
        return { type, amount };
      }),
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

