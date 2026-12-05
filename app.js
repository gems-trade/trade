(() => {
  "use strict";

  const tg = window.Telegram ? window.Telegram.WebApp : null;

  const state = {
    initData: "",
    user: null,
    items: [],
    activeCategory: "all",
    activeTab: "catalog",
    selectedAmount: null,
    selectedItemId: null,
  };

  const CATEGORY_LABELS = {
    all: "Все",
    gifts: "Обычные",
    rare: "Редкие",
    legendary: "Легендарные",
  };

  // ---------- DOM refs ----------
  const el = (id) => document.getElementById(id);
  const appRoot = el("app");
  const offlineScreen = el("offline-screen");
  const balanceAmountEl = el("balance-amount");
  const categoryRow = el("category-row");
  const catalogGrid = el("catalog-grid");\n  const catalogSearch = el("catalog-search");
  const catalogSkeleton = el("catalog-skeleton");
  const amountGrid = el("amount-grid");
  const customAmountWrap = el("custom-amount-wrap");
  const customAmountInput = el("custom-amount-input");
  const payBtn = el("pay-btn");
  const profileAvatar = el("profile-avatar");
  const profileName = el("profile-name");
  const profileUsername = el("profile-username");
  const statBalance = el("stat-balance");
  const statPurchases = el("stat-purchases");
  const historyList = el("history-list");
  const sheetBackdrop = el("sheet-backdrop");
  const sheetIcon = el("sheet-icon");
  const sheetName = el("sheet-name");
  const sheetDesc = el("sheet-desc");
  const sheetPrice = el("sheet-price");
  const sheetBuyBtn = el("sheet-buy-btn");
  const sheetCancelBtn = el("sheet-cancel-btn");
  const toastEl = el("toast");

  // ---------- API helper ----------
  async function api(path, body = {}) {
    const res = await fetch(path, {
      method: path === "/api/catalog" ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: path === "/api/catalog" ? undefined : JSON.stringify({ initData: state.initData, ...body }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.error || "Что-то пошло не так");
    }
    return data;
  }

  function showToast(message, type = "default") {
    toastEl.textContent = message;
    toastEl.className = "toast visible" + (type !== "default" ? " " + type : "");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => {
      toastEl.classList.remove("visible");
    }, 2600);
  }

  function hapticLight() {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred("light");
  }
  function hapticSuccess() {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred("success");
  }
  function hapticError() {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred("error");
  }

  function animateBalance(newValue) {
    const start = parseInt(balanceAmountEl.textContent, 10) || 0;
    const end = newValue;
    if (start === end) return;
    const duration = 400;
    const startTime = performance.now();
    function step(now) {
      const progress = Math.min((now - startTime) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = Math.round(start + (end - start) * eased);
      balanceAmountEl.textContent = value;
      if (progress < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // ---------- Tabs ----------
  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll("[data-screen]").forEach((screen) => {
      screen.classList.add("hidden");
    });
    el(`screen-${tabName}`).classList.remove("hidden");

    if (tabName === "profile") loadProfile();
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      hapticLight();
      switchTab(btn.dataset.tab);
    });
  });
  el("balance-pill").addEventListener("click", () => {
    hapticLight();
    switchTab("topup");
  });

  // ---------- Catalog ----------
  function renderCategories() {
    categoryRow.innerHTML = "";
    const present = new Set(["all", ...state.items.map((i) => i.category)]);
    Object.keys(CATEGORY_LABELS).forEach((cat) => {
      if (!present.has(cat)) return;
      const chip = document.createElement("button");
      chip.className = "category-chip" + (cat === state.activeCategory ? " active" : "");
      chip.textContent = CATEGORY_LABELS[cat];
      chip.addEventListener("click", () => {
        hapticLight();
        state.activeCategory = cat;
        renderCategories();
        renderCatalog();
      });
      categoryRow.appendChild(chip);
    });
  }

  function renderCatalog() {
    catalogGrid.innerHTML = "";
    const query = (catalogSearch?.value || "").trim().toLocaleLowerCase("ru");
    const items = state.items.filter((item) => {
      const categoryMatch = state.activeCategory === "all" || item.category === state.activeCategory;
      const searchMatch = !query || `${item.name} ${item.description || ""}`.toLocaleLowerCase("ru").includes(query);
      return categoryMatch && searchMatch;
    });

    if (items.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.style.gridColumn = "1 / -1";
      empty.textContent = "В этой категории пока нет товаров.";
      catalogGrid.appendChild(empty);
      return;
    }

    items.forEach((item, idx) => {
      const card = document.createElement("div");
      card.className = "item-card";
      card.style.animationDelay = `${Math.min(idx, 8) * 30}ms`;

      const outOfStock = item.stock === 0;

      const imageUrl = typeof item.image_url === "string" && /^https?:\\/\\//i.test(item.image_url)
        ? item.image_url
        : "";
      card.innerHTML = `
        <div class="item-art ${imageUrl ? "has-image" : ""}">
          ${imageUrl
            ? `<img src="${escapeHtml(imageUrl)}" alt="${escapeHtml(item.name)}" loading="lazy" />`
            : `<span class="item-icon">${escapeHtml(item.icon || "🎁")}</span>`}
          <span class="art-badge">✦</span>
        </div>
        <div class="item-info">
          <div class="item-name">${escapeHtml(item.name)}</div>
          <div class="item-meta">#${String(item.item_id).padStart(5, "0")}</div>
          <div class="item-footer">
            <span class="item-price">◆ ${item.price} ⭐</span>
            <button class="item-cart" type="button" aria-label="Открыть товар">🛒</button>
          </div>
          ${outOfStock ? '<span class="item-stock-out">нет в наличии</span>' : ""}
        </div>
      `;
      if (!outOfStock) {
        card.addEventListener("click", () => openSheet(item));
      } else {
        card.style.opacity = "0.5";
      }
      catalogGrid.appendChild(card);
    });
  }

  function escapeHtml(str) {
    const d = document.createElement("div");
    d.textContent = str;
    return d.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  catalogSearch?.addEventListener("input", renderCatalog);

  async function loadCatalog() {
    try {
      const data = await api("/api/catalog");
      state.items = data.items;
      catalogSkeleton.remove();
      renderCategories();
      renderCatalog();
    } catch (e) {
      showToast("Не удалось загрузить каталог", "error");
    }
  }

  // ---------- Item sheet ----------
  function openSheet(item) {
    state.selectedItemId = item.item_id;
    sheetIcon.textContent = item.icon;
    sheetName.textContent = item.name;
    sheetDesc.textContent = item.description;
    sheetPrice.textContent = item.price;
    sheetBackdrop.classList.remove("hidden");
    requestAnimationFrame(() => sheetBackdrop.classList.add("visible"));
    hapticLight();
  }

  function closeSheet() {
    sheetBackdrop.classList.remove("visible");
    setTimeout(() => sheetBackdrop.classList.add("hidden"), 250);
  }

  sheetCancelBtn.addEventListener("click", closeSheet);
  sheetBackdrop.addEventListener("click", (e) => {
    if (e.target === sheetBackdrop) closeSheet();
  });

  sheetBuyBtn.addEventListener("click", async () => {
    if (!state.selectedItemId) return;
    sheetBuyBtn.disabled = true;
    sheetBuyBtn.textContent = "Покупаем…";
    try {
      const data = await api("/api/buy", { item_id: state.selectedItemId });
      animateBalance(data.balance);
      state.user.balance = data.balance;
      const item = state.items.find((i) => i.item_id === state.selectedItemId);
      if (item && item.stock > 0) item.stock -= 1;
      hapticSuccess();
      showToast(`Куплено: ${data.item.name}`, "success");
      closeSheet();
      renderCatalog();
    } catch (e) {
      hapticError();
      showToast(e.message, "error");
    } finally {
      sheetBuyBtn.disabled = false;
      sheetBuyBtn.textContent = "Купить";
    }
  });

  // ---------- Top-up ----------
  amountGrid.addEventListener("click", (e) => {
    const chip = e.target.closest(".amount-chip");
    if (!chip) return;
    hapticLight();
    document.querySelectorAll(".amount-chip").forEach((c) => c.classList.remove("selected"));
    chip.classList.add("selected");

    if (chip.dataset.amount === "custom") {
      customAmountWrap.classList.remove("hidden");
      customAmountInput.focus();
      state.selectedAmount = null;
      updatePayButton();
    } else {
      customAmountWrap.classList.add("hidden");
      state.selectedAmount = parseInt(chip.dataset.amount, 10);
      updatePayButton();
    }
  });

  customAmountInput.addEventListener("input", () => {
    const val = parseInt(customAmountInput.value, 10);
    state.selectedAmount = val > 0 ? val : null;
    updatePayButton();
  });

  function updatePayButton() {
    if (state.selectedAmount && state.selectedAmount > 0) {
      payBtn.disabled = false;
      payBtn.textContent = `Оплатить ${state.selectedAmount} ⭐`;
    } else {
      payBtn.disabled = true;
      payBtn.textContent = "Выбрать сумму";
    }
  }

  payBtn.addEventListener("click", async () => {
    if (!state.selectedAmount) return;
    payBtn.disabled = true;
    const originalText = payBtn.textContent;
    payBtn.textContent = "Создаём счёт…";
    try {
      const data = await api("/api/topup", { stars: state.selectedAmount });
      if (tg && tg.openInvoice) {
        tg.openInvoice(data.link, async (status) => {
          payBtn.disabled = false;
          payBtn.textContent = originalText;
          if (status === "paid") {
            hapticSuccess();
            showToast("Баланс пополнен!", "success");
            await refreshUser();
          } else if (status === "failed") {
            showToast("Платёж не прошёл", "error");
          }
        });
      } else {
        window.open(data.link, "_blank");
        payBtn.disabled = false;
        payBtn.textContent = originalText;
      }
    } catch (e) {
      hapticError();
      showToast(e.message, "error");
      payBtn.disabled = false;
      payBtn.textContent = originalText;
    }
  });

  // ---------- Profile ----------
  async function loadProfile() {
    try {
      const data = await api("/api/profile");
      state.user = data.user;
      renderProfile(data.user, data.purchases);
    } catch (e) {
      showToast("Не удалось загрузить профиль", "error");
    }
  }

  function renderProfile(user, purchases) {
    const displayName = user.first_name || user.username || "Гость";
    profileName.textContent = displayName;
    profileUsername.textContent = user.username ? "@" + user.username : "";
    profileAvatar.textContent = displayName.trim().charAt(0).toUpperCase() || "?";
    statBalance.textContent = user.balance;
    statPurchases.textContent = purchases.length;

    historyList.innerHTML = "";
    if (purchases.length === 0) {
      historyList.innerHTML = '<div class="empty-state">Пока пусто — самое время выбрать первый подарок.</div>';
      return;
    }
    purchases.forEach((p) => {
      const row = document.createElement("div");
      row.className = "history-row";
      const date = new Date(p.created_at * 1000);
      const dateStr = date.toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
      row.innerHTML = `
        <div class="history-icon">🎁</div>
        <div class="history-info">
          <div class="history-name">${escapeHtml(p.item_name)}</div>
          <div class="history-date">${dateStr}</div>
        </div>
        <div class="history-price">-${p.price} ⭐</div>
      `;
      historyList.appendChild(row);
    });
  }

  async function refreshUser() {
    const data = await api("/api/auth");
    state.user = data.user;
    animateBalance(data.user.balance);
    if (state.activeTab === "profile") loadProfile();
  }

  // ---------- Bootstrap ----------
  async function init() {
    if (!tg || !tg.initData) {
      offlineScreen.classList.remove("hidden");
      return;
    }

    tg.ready();
    tg.expand();
    try {
      tg.setHeaderColor && tg.setHeaderColor("#0b0c10");
      tg.setBackgroundColor && tg.setBackgroundColor("#0b0c10");
      tg.disableVerticalSwipes && tg.disableVerticalSwipes();
    } catch (e) {
      /* older clients may not support these calls */
    }

    state.initData = tg.initData;

    try {
      const authData = await api("/api/auth");
      state.user = authData.user;
      appRoot.classList.remove("hidden");
      animateBalance(authData.user.balance);
      await loadCatalog();
    } catch (e) {
      offlineScreen.classList.remove("hidden");
      offlineScreen.querySelector("p").textContent =
        "Не удалось подтвердить данные Telegram. Перезапустите приложение из бота.";
    }
  }

  init();
})();
