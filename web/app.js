(() => {
  "use strict";

  const STORAGE_OWN = "flipscope.own.v2";
  const STORAGE_OWN_OLD = "flipscope.user-listings.v1";
  const STORAGE_SOURCE = "flipscope.source.v2";
  const RESULT_FILTERS_DEFAULT = Object.freeze({
    minPrice: "", maxPrice: "", minBattery: "", photo: false, delivery: false, favorites: false, sort: "smart",
  });

  const MODELS = [
    {
      id: "iphone17pro", query: "iPhone 17 Pro", name: "iPhone 17 Pro",
      spec: "256 GB · Cosmic Orange", img: "/assets/phones/iphone17pro.webp", photo: false,
      badges: [{ text: "2025", purple: true }, { text: "фото", purple: false }],
    },
    {
      id: "galaxys25ultra", query: "Galaxy S25 Ultra", name: "Galaxy S25 Ultra",
      spec: "256 GB · Titanium Silverblue", img: "/assets/phones/galaxy-s25-ultra.jpg", photo: true,
      badges: [{ text: "2025", purple: true }, { text: "фото", purple: false }],
    },
    {
      id: "iphone16pro", query: "iPhone 16 Pro", name: "iPhone 16 Pro",
      spec: "256 GB · Desert Titanium", img: "/assets/phones/iphone16pro.jpg", photo: true,
      badges: [{ text: "2024", purple: true }, { text: "фото", purple: false }],
    },
    {
      id: "s24ultra", query: "Galaxy S24 Ultra", name: "Galaxy S24 Ultra",
      spec: "256 GB · Titanium", img: "/assets/phones/galaxy-s24-ultra.webp", photo: false,
      badges: [{ text: "2024", purple: true }, { text: "фото", purple: false }],
    },
    {
      id: "iphone15", query: "iPhone 15 Pro", name: "iPhone 15 Pro",
      spec: "256 GB · Titanium", img: "/assets/phones/iphone15-front.png", photo: false,
      badges: [{ text: "2023", purple: true }, { text: "3D-рендер", purple: false }],
    },
    {
      id: "iphone15promax", query: "iPhone 15 Pro Max", name: "iPhone 15 Pro Max",
      spec: "256 GB · Natural Titanium", img: "/assets/phones/iphone15promax.webp", photo: false,
      badges: [{ text: "2023", purple: true }, { text: "фото", purple: false }],
    },
  ];

  const TIER_LABEL = { HOT: "Выгодно", CHECK: "Проверить", RISK: "Риск", WATCH: "Наблюдать", SKIP: "Пропуск" };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const state = {
    usage: { used: 0, limit: 5, remaining: 5, subscribed: false },
    usageReady: false,
    justUsedIndex: -1,
    source: "demo",
    sourceTouched: false,
    sources: { demo: 35, avito: 0 },
    avitoMeta: {},
    config: {
      contact_telegram: "", contact_whatsapp: "", contact_vk: "",
      card_number: "", card_holder: "", price_30: 149, price_90: 399,
    },
    own: readOwn(),
    deals: [],
    matched: 0,
    visible: 0,
    tierCounts: {},
    filter: "ALL",
    hasSearched: false,
    lastQuery: "",
    lastSource: "demo",
    lastCity: "",
    city: "",
    onlyCity: false,
    totalCities: 0,
    loading: false,
    pendingQuery: null,
    resultFilters: { ...RESULT_FILTERS_DEFAULT },
    profileTab: "login",
  };

  const STORAGE_CITY = "flipscope.city.v1";
  const STORAGE_ONLY_CITY = "flipscope.onlyCity.v1";
  const STORAGE_SESSION = "flipscope.session.v1";
  const STORAGE_ACCOUNT = "flipscope.account.v1";
  const STORAGE_FAVORITES = "flipscope.favorites.v1";
  const lightbox = { photos: [], index: 0, alt: "" };

  const favorites = readFavorites();

  const cabinet = {
    tab: "deals",
    deals: [],
    summary: { total: 0, active: 0, sold: 0, profit_total: 0, avg_profit: 0, invested: 0 },
    watch: [],
    watchTotal: 0,
    newMatches: 0,
    tgLinked: false,
    tgAvailable: false,
    loaded: false,
    loading: false,
  };

  function readFavorites() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORAGE_FAVORITES) || "[]");
      return new Set(Array.isArray(raw) ? raw.filter((item) => typeof item === "string") : []);
    } catch {
      return new Set();
    }
  }

  function saveFavorites() {
    try {
      localStorage.setItem(STORAGE_FAVORITES, JSON.stringify([...favorites]));
    } catch { /* ignore */ }
  }

  function dealFavKey(id) { return `deal:${id}`; }
  function modelFavKey(label) { return `model:${label}`; }

  function toggleFavorite(key) {
    let active;
    if (favorites.has(key)) {
      favorites.delete(key);
      active = false;
      toast("Убрано из избранного.");
    } else {
      favorites.add(key);
      active = true;
      toast("Добавлено в избранное");
    }
    saveFavorites();
    return active;
  }

  function sessionToken() {
    try { return localStorage.getItem(STORAGE_SESSION) || ""; } catch { return ""; }
  }

  function setSessionToken(token) {
    try {
      if (token) localStorage.setItem(STORAGE_SESSION, token);
      else localStorage.removeItem(STORAGE_SESSION);
    } catch { /* ignore */ }
  }

  function readCachedAccount() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORAGE_ACCOUNT) || "null");
      return raw && typeof raw === "object" && raw.login ? raw : null;
    } catch { return null; }
  }

  function saveCachedAccount(usage) {
    try {
      const account = usage?.account;
      if (account && account.login) {
        localStorage.setItem(STORAGE_ACCOUNT, JSON.stringify({
          login: account.login,
          subscribed: Boolean(usage.subscribed),
          subscribed_until: usage.subscribed_until || null,
          plan: usage.plan || null,
          revoked: Boolean(usage.revoked),
          devices: account.devices ?? 1,
          max_devices: account.max_devices ?? 5,
        }));
      } else {
        localStorage.removeItem(STORAGE_ACCOUNT);
      }
    } catch { /* ignore */ }
  }

  function restoreCachedSession() {
    // Мгновенно показываем вход по последнему известному аккаунту, пока сервер отвечает.
    if (!sessionToken()) return false;
    const cached = readCachedAccount();
    if (!cached) return false;
    state.usage = {
      ...state.usage,
      subscribed: Boolean(cached.subscribed),
      subscribed_until: cached.subscribed_until || null,
      revoked: Boolean(cached.revoked),
      revoked_at: null,
      revoked_reason: "",
      plan: cached.plan || null,
      remaining: cached.subscribed ? 0 : Number(state.usage.remaining ?? 0),
      used: Number(state.usage.used ?? 0),
      limit: Number(state.usage.limit ?? 5),
      account: {
        login: cached.login,
        subscribed: Boolean(cached.subscribed),
        subscribed_until: cached.subscribed_until || null,
        plan: cached.plan || "",
        devices: cached.devices ?? 1,
        max_devices: cached.max_devices ?? 5,
        expired: false,
        revoked: Boolean(cached.revoked),
        revoked_at: null,
        revoked_reason: "",
      },
    };
    return true;
  }

  function apiFetch(url, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = sessionToken();
    if (token) headers.set("X-FS-Session", token);
    return fetch(url, { ...options, headers });
  }

  // --- УТИЛИТЫ -------------------------------------------------------------
  function readOwn() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORAGE_OWN));
      if (Array.isArray(raw)) return raw;
      const old = JSON.parse(localStorage.getItem(STORAGE_OWN_OLD));
      return Array.isArray(old) ? old : [];
    } catch {
      return [];
    }
  }

  function saveOwn() {
    try {
      localStorage.setItem(STORAGE_OWN, JSON.stringify(state.own));
    } catch {
      toast("Не удалось сохранить выборку: браузер ограничил хранилище.");
    }
  }

  function escapeHtml(value = "") {
    return String(value).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  function icon(name, cls = "ic") {
    return `<svg class="${cls}" aria-hidden="true"><use href="/assets/icons/ui.svg#i-${name}"></use></svg>`;
  }

  function money(value, withSign = false) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    const amount = Math.round(Number(value));
    const formatted = `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(Math.abs(amount))} ₽`;
    if (!withSign) return amount < 0 ? `−${formatted}` : formatted;
    return `${amount > 0 ? "+" : amount < 0 ? "−" : ""}${formatted}`;
  }

  function percent(value, digits = 1) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    return Number(value).toLocaleString("ru-RU", { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function plural(value, one, few, many) {
    const mod10 = value % 10;
    const mod100 = value % 100;
    if (mod10 === 1 && mod100 !== 11) return one;
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
    return many;
  }

  function wait(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  let toastTimer = 0;
  function toast(message) {
    const element = $("#toast");
    element.textContent = message;
    element.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => element.classList.remove("show"), 3600);
  }

  function isSafeListingUrl(value) {
    if (!value) return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && (url.hostname === "avito.ru" || url.hostname.endsWith(".avito.ru"));
    } catch {
      return false;
    }
  }

  function avitoPhotoUrl(value) {
    if (!value) return "";
    try {
      const url = new URL(value);
      if (url.protocol !== "https:") return "";
      const host = url.hostname.toLowerCase();
      if (!(host === "img.avito.st" || host.endsWith(".img.avito.st"))) return "";
      return url.href;
    } catch {
      return "";
    }
  }

  function listingPhotos(listing) {
    const extra = listing?.extra || {};
    const rawList = listing?.photos || extra.photos;
    const source = Array.isArray(rawList) ? rawList.slice() : [];
    source.push(listing?.photo, extra.photo);
    const result = [];
    for (const item of source) {
      const url = avitoPhotoUrl(item);
      if (url && !result.includes(url)) result.push(url);
      if (result.length >= 4) break;
    }
    return result;
  }

  function photoImgHtml(url, alt, className = "") {
    return `<img class="${className}" src="${escapeHtml(url)}" alt="${escapeHtml(alt || "Фото объявления")}" loading="lazy" decoding="async" referrerpolicy="no-referrer" draggable="false" onerror="this.onerror=null;this.closest('.has-photo')?.classList.remove('has-photo');this.remove();" />`;
  }

  function configImage(config) {
    const text = String(config || "").toLowerCase();
    if (text.includes("iphone 17 pro")) return { src: "/assets/phones/iphone17pro.webp", photo: false };
    if (text.includes("galaxy s25 ultra")) return { src: "/assets/phones/galaxy-s25-ultra.jpg", photo: true };
    if (text.includes("iphone 16 pro")) return { src: "/assets/phones/iphone16pro.jpg", photo: true };
    if (text.includes("iphone 15 pro max")) return { src: "/assets/phones/iphone15promax.webp", photo: false };
    if (text.includes("iphone 15 pro")) return { src: "/assets/phones/iphone15-front.png", photo: false };
    if (text.includes("iphone 14 pro")) return { src: "/assets/phones/iphone14pro.jpg", photo: true };
    if (text.includes("galaxy s24 ultra")) return { src: "/assets/phones/galaxy-s24-ultra.webp", photo: false };
    if (text.includes("galaxy s23")) return { src: "/assets/phones/galaxy-s23.jpg", photo: true };
    if (text.includes("iphone 13")) return { src: "/assets/phones/iphone13.png", photo: false };
    return null;
  }

  function thumbHtml(deal, className = "deal-thumb") {
    const photos = listingPhotos(deal.listing || {});
    if (photos.length) {
      const id = escapeHtml(deal.listing?.id || "");
      return `<div class="${className} photo has-photo"><span class="generic-phone"></span>${photoImgHtml(photos[0], deal.config || "Смартфон")}<button type="button" class="deal-photo-btn" data-open-photos="${id}" aria-label="Смотреть все фото">${photos.length} фото</button></div>`;
    }
    const image = configImage(deal.config);
    if (!image) return `<div class="${className}"><span class="generic-phone"></span></div>`;
    return `<div class="${className} ${image.photo ? "photo" : ""}"><img src="${image.src}" alt="${escapeHtml(deal.config || "Смартфон")}" loading="lazy" decoding="async" draggable="false" /></div>`;
  }

  // --- МОДАЛЬНЫЕ ОКНА ------------------------------------------------------
  function openDialog(dialog) {
    if (!dialog) return;
    $$("dialog[open]").forEach((other) => {
      if (other !== dialog) other.close();
    });
    if (!dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    }
    document.body.classList.add("modal-open");
  }

  function closeDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
    syncModalClass();
  }

  function syncModalClass() {
    document.body.classList.toggle("modal-open", $$("dialog[open]").length > 0);
  }

  // --- МОДЕЛИ (КАРТОЧКИ) ---------------------------------------------------
  function renderModels() {
    const grid = $("#models-grid");
    grid.innerHTML = MODELS.map((model) => `
      <button type="button" class="model-card" data-model="${model.id}" data-query="${escapeHtml(model.query)}" style="--mx:50%;--my:40%" aria-label="${escapeHtml(model.name)} — найти выгодные предложения">
        <span class="model-thumb ${model.photo ? "photo" : ""}">
          <img src="${model.img}" alt="${escapeHtml(model.name)}" loading="lazy" draggable="false" />
        </span>
        <span class="model-info">
          <b>${escapeHtml(model.name)}</b>
          <small>${escapeHtml(model.spec)}</small>
          <span class="model-badges">
            ${model.badges.map((badge) => `<span class="${badge.hot ? "hot" : badge.purple ? "purple" : ""}">${escapeHtml(badge.text)}</span>`).join("")}
          </span>
        </span>
        <span class="model-arrow" aria-hidden="true">${icon("arrow-up-right", "ic ic-sm")}</span>
      </button>`).join("");
    bindModelCards();
  }

  function bindModelCards() {
    $$(".model-card").forEach((card) => {
      card.addEventListener("click", () => {
        const model = MODELS.find((item) => item.id === card.dataset.model);
        if (!model) return;
        selectModel(model);
      });
    });
  }

  function selectModel(model) {
    $$(".model-card").forEach((card) => card.classList.toggle("is-selected", card.dataset.model === model.id));
    $("#search-input").value = model.query;
    updateClearButton();
    runSearch(model.query);
  }

  // --- ИСТОЧНИК И СВОИ ОБЪЯВЛЕНИЯ -----------------------------------------
  function updateOwnCounters() {
    const count = state.own.length;
    $("#own-count").textContent = count;
    $("#source-own-count").textContent = count;
    const demoCount = Number(state.sources.demo ?? 35);
    const avitoCount = Number(state.sources.avito ?? 0);
    const demoEl = $("#source-demo-count");
    if (demoEl) demoEl.textContent = demoCount;
    const avitoEl = $("#source-avito-count");
    if (avitoEl) avitoEl.textContent = avitoCount;
    const avitoBtn = $("#source-avito-btn");
    if (avitoBtn) avitoBtn.hidden = avitoCount <= 0;
  }

  function liveNoteText() {
    const count = Number(state.sources.avito ?? 0);
    const meta = state.avitoMeta || {};
    let when = "";
    if (meta.collected_at) {
      const date = new Date(meta.collected_at);
      if (!Number.isNaN(date.getTime())) {
        when = `, сбор ${date.toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`;
      }
    }
    const place = meta.city && meta.city !== "Россия" ? meta.city : "все города";
    const queries = Array.isArray(meta.queries) && meta.queries.length ? ` Запросов: ${meta.queries.length}.` : "";
    return `Авито live: ${count} б/у объявлений 2018–2026 (${place}${when}).${queries} Снимок через ваш Chrome, не автообновление.`;
  }

  function updateFreshness() {
    const el = $("#freshness");
    if (!el) return;
    const count = Number(state.sources.avito ?? 0);
    const iso = state.avitoMeta?.collected_at;
    if (!count || !iso) {
      el.textContent = "";
      return;
    }
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) {
      el.textContent = `база: ${new Intl.NumberFormat("ru-RU").format(count)} объявлений`;
      return;
    }
    const when = date.toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    el.textContent = `● база обновлена ${when}`;
  }

  function updateSourceUI() {
    $$(".source-btn").forEach((button) => {
      const active = button.dataset.source === state.source;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", String(active));
    });
    updateOwnCounters();
    updateFreshness();
    const note = $("#search-note-text");
    if (state.source === "own") {
      note.textContent = countText();
    } else if (state.source === "avito") {
      note.textContent = liveNoteText();
    } else {
      note.textContent = "Демо-режим: 35 синтетических объявлений для проверки логики. Это не реальные лоты Авито.";
    }
    const cityNow = activeCity();
    if (cityNow) note.textContent = `${note.textContent} Фильтр: только ${cityNow}.`;
  }

  function countText() {
    const count = state.own.length;
    if (!count) return "Своя выборка пуста. Добавь минимум 4 похожих телефона одной модели и памяти — тогда анализатор сможет оценить рынок.";
    return `Своя выборка: ${count} ${plural(count, "объявление", "объявления", "объявлений")}. Для оценки рынка нужно минимум 4 похожих телефона одной модели и памяти.`;
  }

  function setSource(source, options = {}) {
    state.sourceTouched = true;
    if (source === "avito" && !(Number(state.sources.avito) > 0)) {
      toast("Живая выборка Авито пока пуста.");
      return false;
    }
    if (source === "own" && !state.own.length) {
      openOwnModal();
      if (!options.silent) toast("Сначала добавь объявления в свою выборку.");
      return false;
    }
    state.source = source;
    try { localStorage.setItem(STORAGE_SOURCE, source); } catch { /* ignore */ }
    updateSourceUI();
    if (!options.silent) {
      toast(source === "own"
        ? "Источник переключён на твои объявления. Нажми «Найти выгодные»."
        : source === "avito"
          ? "Источник — живая выборка Авито. Нажми «Найти выгодные»."
          : "Источник — демо-база. Нажми «Найти выгодные».");
    }
    return true;
  }

  function openOwnModal() {
    renderOwnList();
    openDialog($("#own-modal"));
    setTimeout(() => $("#listing-form input[name=title]")?.focus(), 60);
  }

  function renderOwnList() {
    const list = $("#own-list");
    const empty = $("#own-empty");
    if (!state.own.length) {
      list.innerHTML = "";
      list.classList.add("hidden");
      empty.classList.remove("hidden");
    } else {
      empty.classList.add("hidden");
      list.classList.remove("hidden");
      list.innerHTML = state.own.map((item) => `
        <div class="own-item">
          <div class="own-item-main">
            <b>${escapeHtml(item.title || "Без названия")}</b>
            <small>${escapeHtml(money(item.price))}${item.city ? ` · ${escapeHtml(item.city)}` : ""}${item.url ? " · есть ссылка" : ""}</small>
          </div>
          <button type="button" class="own-delete" data-delete-own="${escapeHtml(item.id)}" aria-label="Удалить объявление" title="Удалить">${icon("x", "ic ic-sm")}</button>
        </div>`).join("");
    }
    updateOwnCounters();
  }

  function addOwnListing(payload) {
    const row = {
      id: `manual-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      title: String(payload.title || "").trim(),
      price: Math.round(Number(payload.price)),
      description: String(payload.description || "").trim(),
      url: String(payload.url || "").trim(),
      city: String(payload.city || "").trim(),
      source: "manual",
      posted_minutes_ago: 0,
    };
    if (payload.seller_rating !== "" && payload.seller_rating !== null && payload.seller_rating !== undefined) {
      const rating = Number(payload.seller_rating);
      if (Number.isFinite(rating)) row.seller_rating = Math.max(0, Math.min(5, rating));
    }
    if (payload.seller_reviews !== "" && payload.seller_reviews !== null && payload.seller_reviews !== undefined) {
      const reviews = Number(payload.seller_reviews);
      if (Number.isFinite(reviews) && reviews >= 0) row.seller_reviews = Math.round(reviews);
    }
    state.own.unshift(row);
    saveOwn();
    renderOwnList();
    updateSourceUI();
    return row;
  }

  function handleListingSubmit(event) {
    event.preventDefault();
    const form = $("#listing-form");
    if (!form.reportValidity()) return;
    const data = new FormData(form);
    const title = String(data.get("title") || "").trim();
    const price = Number(data.get("price"));
    const url = String(data.get("url") || "").trim();
    if (!title || !Number.isFinite(price) || price <= 0) {
      toast("Укажи название телефона и корректную цену.");
      return;
    }
    if (url && !isSafeListingUrl(url)) {
      toast("Ссылка должна вести на страницу объявления на avito.ru (https).");
      return;
    }
    addOwnListing({
      title, price, url,
      description: data.get("description"),
      city: data.get("city"),
      seller_rating: data.get("seller_rating"),
      seller_reviews: data.get("seller_reviews"),
    });
    form.reset();
    closeDialog($("#own-modal"));
    if (state.source !== "own") {
      state.source = "own";
      try { localStorage.setItem(STORAGE_SOURCE, "own"); } catch { /* ignore */ }
      updateSourceUI();
    }
    const count = state.own.length;
    toast(count < 4
      ? `Добавлено. В выборке ${count} ${plural(count, "объявление", "объявления", "объявлений")}. Для оценки рынка нужно минимум 4 похожих телефона.`
      : "Добавлено в твою выборку. Нажми «Найти выгодные».");
    $("#search-input").value = "";
    updateClearButton();
    $("#search-input").focus({ preventScroll: true });
  }

  function deleteOwnListing(id) {
    state.own = state.own.filter((item) => String(item.id) !== String(id));
    saveOwn();
    renderOwnList();
    updateSourceUI();
    if (state.source === "own" && !state.own.length) {
      state.source = "demo";
      try { localStorage.setItem(STORAGE_SOURCE, "demo"); } catch { /* ignore */ }
      updateSourceUI();
      toast("Выборка опустела — вернул демо-базу.");
    } else {
      toast("Объявление удалено.");
    }
  }

  async function importJsonFile(file) {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const rows = Array.isArray(parsed) ? parsed : parsed.listings;
      if (!Array.isArray(rows) || !rows.length) throw new Error("В JSON нужен непустой массив объявлений или поле listings.");
      if (rows.length > 2000) throw new Error("Можно импортировать не более 2000 объявлений.");
      const cleaned = rows.map((row, index) => {
        if (!row || typeof row !== "object") throw new Error(`Строка ${index + 1}: ожидался объект.`);
        const title = String(row.title || "").trim();
        const price = Number(row.price);
        if (!title || !Number.isFinite(price) || price <= 0) throw new Error(`Строка ${index + 1}: нужны поля title и price (цена > 0).`);
        const url = String(row.url || "").trim();
        const item = {
          id: String(row.id || `import-${Date.now()}-${index}`),
          title,
          price: Math.round(price),
          description: String(row.description || "").trim(),
          city: String(row.city || "").trim(),
          url: isSafeListingUrl(url) ? url : "",
          source: "import",
          posted_minutes_ago: 0,
        };
        if (row.seller_rating !== undefined && row.seller_rating !== null && Number.isFinite(Number(row.seller_rating))) item.seller_rating = Number(row.seller_rating);
        if (row.seller_reviews !== undefined && row.seller_reviews !== null && Number.isFinite(Number(row.seller_reviews))) item.seller_reviews = Math.round(Number(row.seller_reviews));
        if (row.posted_minutes_ago !== undefined && Number.isFinite(Number(row.posted_minutes_ago))) item.posted_minutes_ago = Number(row.posted_minutes_ago);
        return item;
      });
      state.own = cleaned;
      saveOwn();
      renderOwnList();
      state.source = "own";
      try { localStorage.setItem(STORAGE_SOURCE, "own"); } catch { /* ignore */ }
      updateSourceUI();
      closeDialog($("#own-modal"));
      toast(`Импортировано ${cleaned.length} ${plural(cleaned.length, "объявление", "объявления", "объявлений")}. Теперь нажми «Найти выгодные».`);
      $("#search-input").focus({ preventScroll: true });
    } catch (error) {
      toast(error.message || "Не удалось прочитать JSON-файл.");
    } finally {
      $("#file-input").value = "";
    }
  }

  // --- ЛИМИТ И ПОДПИСКА ----------------------------------------------------
  function formatDate(iso, short = false) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    if (short) return date.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" });
    return date.toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });
  }

  function revokedState(usage) {
    if (!usage || !usage.revoked) return null;
    return {
      reason: String(usage.revoked_reason || "").trim(),
      at: usage.revoked_at || "",
    };
  }

  function updateHeroStats() {
    const listings = Number(state.sources?.avito || 0);
    const models = Number(catalog.totalModels || catalog.models.length || 0);
    const cities = Number(state.totalCities || 0);
    const fmt = (value) => new Intl.NumberFormat("ru-RU").format(value);
    const listingsEl = $("#hero-stat-listings");
    const modelsEl = $("#hero-stat-models");
    const citiesEl = $("#hero-stat-cities");
    if (listingsEl && listings) listingsEl.textContent = fmt(listings);
    if (modelsEl && models) modelsEl.textContent = fmt(models);
    if (citiesEl && cities) citiesEl.textContent = fmt(cities);
  }

  function renderUsage() {
    const usage = state.usage;
    const limit = usage.limit || 5;
    const subscribed = Boolean(usage.subscribed);
    const revoked = revokedState(usage);
    const remaining = subscribed ? Infinity : Math.max(0, Number(usage.remaining ?? Math.max(0, limit - usage.used)));
    const used = Number(usage.used || 0);
    const empty = !subscribed && (remaining <= 0 || Boolean(revoked));
    const until = subscribed ? usage.subscribed_until : null;
    const untilShort = until ? formatDate(until, true) : "";
    const untilFull = until ? formatDate(until) : "";

    const pill = $("#quota-pill");
    pill.classList.toggle("is-empty", empty && !revoked);
    pill.classList.toggle("is-revoked", Boolean(revoked));
    pill.classList.toggle("is-unlimited", subscribed);
    $("#quota-text").textContent = subscribed
      ? (until ? `Безлимит до ${untilShort}` : "Безлимит активен")
      : revoked
        ? "Подписка отозвана"
        : `Осталось ${remaining} из ${limit}`;

    const box = $("#quota-box");
    box.classList.toggle("is-empty", empty && !revoked);
    box.classList.toggle("is-revoked", Boolean(revoked));
    box.classList.toggle("is-unlimited", subscribed);
    const dots = $("#quota-dots");
    if (subscribed) {
      dots.innerHTML = `<span class="infinity" aria-hidden="true">∞</span>`;
      $("#quota-title").textContent = "Безлимит активен";
      $("#quota-sub").textContent = until ? `подписка до ${untilFull}` : "все поиски доступны";
    } else if (revoked) {
      dots.innerHTML = `<span class="infinity revoked" aria-hidden="true">×</span>`;
      $("#quota-title").textContent = "Подписка отозвана владельцем";
      $("#quota-sub").textContent = revoked.reason ? `причина: ${revoked.reason}` : "доступ остановлен — напиши владельцу";
    } else {
      dots.innerHTML = Array.from({ length: limit }, (_, index) => {
        const free = index < remaining;
        const justUsed = index === state.justUsedIndex;
        return `<i class="${free ? "free" : ""} ${justUsed ? "just-used" : ""}"></i>`;
      }).join("");
      $("#quota-title").textContent = remaining > 0 ? `${remaining} из ${limit} бесплатно` : "Бесплатные поиски закончились";
      $("#quota-sub").textContent = remaining > 0
        ? (used === 0 ? "первый поиск уже доступен" : `использовано ${used} · осталось ${remaining}`)
        : "оформи подписку, чтобы продолжить";
    }

    const button = $("#search-button");
    const label = $("#search-button-label");
    button.classList.toggle("is-locked", empty && !state.loading);
    if (!state.loading) {
      label.textContent = revoked ? "Подписка отозвана" : empty ? "Открыть безлимит" : "Найти выгодные";
    }
    const headerCta = $("#header-cta");
    headerCta.innerHTML = subscribed
      ? `Найти выгодные <span>${icon("arrow-up-right", "ic ic-sm")}</span>`
      : revoked
        ? `Подписка отозвана <span>${icon("arrow-up-right", "ic ic-sm")}</span>`
        : empty ? `Открыть безлимит <span>${icon("arrow-up-right", "ic ic-sm")}</span>` : `Найти выгодные <span>${icon("arrow-up-right", "ic ic-sm")}</span>`;
    state.justUsedIndex = -1;
    renderProTools();
    updateHeroStats();
  }

  function setLoadingUI(loading) {
    const button = $("#search-button");
    button.classList.toggle("is-loading", loading);
    button.classList.remove("is-locked");
    $("#search-button-label").textContent = loading ? "Сканирую…" : "Найти выгодные";
  }

  function orderContact(days) {
    const config = state.config || {};
    const numericDays = Number(days) === 90 ? 90 : 30;
    const price = numericDays === 90 ? (Number(config.price_90) || 399) : (Number(config.price_30) || 149);
    const message = `Хочу подписку FlipScope на ${numericDays} дней (${price} ₽)`;
    const encoded = encodeURIComponent(message);
    if (config.contact_telegram) {
      const user = String(config.contact_telegram).replace(/^@/, "").trim();
      if (user) return { url: `https://t.me/${encodeURIComponent(user)}?text=${encoded}`, message, days: numericDays, price };
    }
    if (config.contact_whatsapp) {
      const digits = String(config.contact_whatsapp).replace(/\D/g, "");
      if (digits) return { url: `https://wa.me/${digits}?text=${encoded}`, message, days: numericDays, price };
    }
    if (config.contact_vk && /^https?:\/\//i.test(config.contact_vk)) {
      return { url: config.contact_vk, message, days: numericDays, price };
    }
    return null;
  }

  function updatePaywall() {
    const usage = state.usage;
    const config = state.config || {};
    const limit = usage.limit || 5;
    const used = Math.min(limit, Number(usage.used || 0));
    const subscribed = Boolean(usage.subscribed);
    const revoked = revokedState(usage);
    const remaining = subscribed ? 0 : Math.max(0, Number(usage.remaining || 0));
    const until = subscribed ? usage.subscribed_until : null;
    const price30 = Number(config.price_30) || 149;
    const price90 = Number(config.price_90) || 399;

    $("#paywall-dots").innerHTML = Array.from({ length: limit }, (_, index) => `<i class="${index >= used ? "free" : ""}"></i>`).join("");
    $("#paywall-used-text").textContent = `${used} / ${limit}`;
    $("#paywall-eyebrow").textContent = subscribed
      ? "Подписка активна"
      : revoked
        ? "Подписка отозвана владельцем"
        : remaining <= 0
          ? "Бесплатные поиски закончились"
          : "Подписка FlipScope";
    $("#paywall-title").innerHTML = subscribed
      ? "Безлимит активен<span>.</span>"
      : revoked
        ? "Подписка отозвана<span>.</span>"
        : "Открой безлимит<span>.</span>";
    $("#paywall-intro").textContent = subscribed
      ? (until ? `Подписка активна до ${formatDate(until)}. Хочешь продлить — напиши владельцу и активируй новый код.` : "Безлимит активен. Хочешь продлить — напиши владельцу и активируй новый код.")
      : revoked
        ? `Владелец отозвал подписку${revoked.reason ? `: ${revoked.reason}` : ""}${revoked.at ? ` (${formatDate(revoked.at)})` : ""}. Доступ к безлимиту остановлен. Если считаешь, что это ошибка, свяжись с владельцем — он сможет выдать новый код.`
        : remaining <= 0
          ? `Ты использовал все ${limit} бесплатных поисков. Подписка открывает неограниченный поиск по базе, разборы сделок и свою выборку.`
          : `Осталось ${remaining} из ${limit} бесплатных поисков. Подписку можно оформить вручную: написать владельцу, перевести оплату на карту и активировать код.`;

    const status = $("#paywall-status");
    status.classList.toggle("is-revoked", Boolean(revoked) && !subscribed);
    if (subscribed) {
      status.innerHTML = `<b>Подписка активна${until ? ` до ${formatDate(until)}` : ""}</b><span>${usage.plan === "DEMO" ? "Демо-безлимит включён для проверки." : "Поиски без ограничений. Новый код продлит срок."}</span>`;
      status.classList.remove("hidden");
    } else if (revoked) {
      status.innerHTML = `<b>Доступ остановлен владельцем${revoked.at ? ` · ${formatDate(revoked.at)}` : ""}</b><span>${revoked.reason ? `Причина: ${escapeHtml(revoked.reason)}. ` : ""}Напиши владельцу, если хочешь восстановить подписку новым кодом.</span>`;
      status.classList.remove("hidden");
    } else {
      status.classList.add("hidden");
      status.innerHTML = "";
    }

    $("#plan-price-30").textContent = price30;
    $("#plan-price-90").textContent = price90;
    $("#plan-permonth").textContent = `${Math.round(price90 / 3)} ₽ в месяц`;
    const save90 = $("#plan-save-90");
    if (save90) {
      const diff = price30 * 3 - price90;
      save90.textContent = diff > 0 ? `Экономия ${diff} ₽` : "Выгоднее помесячной оплаты";
    }
    const btn30 = document.querySelector('[data-order-plan="30"]');
    const btn90 = document.querySelector('[data-order-plan="90"]');
    if (btn30) btn30.innerHTML = `Заказать за ${price30} ₽ <b aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</b>`;
    if (btn90) btn90.innerHTML = `Заказать за ${price90} ₽ <b aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</b>`;

    const contacts = [];
    const sample = orderContact(30);
    if (sample) {
      if (config.contact_telegram) {
        contacts.push(`<a class="order-contact" href="${escapeHtml(sample.url)}" target="_blank" rel="noopener noreferrer">Связаться с владельцем</a>`);
      } else if (config.contact_whatsapp) {
        contacts.push(`<a class="order-contact" href="${escapeHtml(sample.url)}" target="_blank" rel="noopener noreferrer">Связаться с владельцем</a>`);
      } else {
        contacts.push(`<a class="order-contact" href="${escapeHtml(sample.url)}" target="_blank" rel="noopener noreferrer">Связаться с владельцем</a>`);
      }
      if (config.contact_telegram && config.contact_whatsapp) {
        const digits = String(config.contact_whatsapp).replace(/\D/g, "");
        if (digits) contacts.push(`<a class="order-contact secondary" href="https://wa.me/${digits}?text=${encodeURIComponent(sample.message)}" target="_blank" rel="noopener noreferrer">WhatsApp</a>`);
      }
      if (config.contact_vk && /^https?:\/\//i.test(config.contact_vk)) {
        contacts.push(`<a class="order-contact secondary" href="${escapeHtml(config.contact_vk)}" target="_blank" rel="noopener noreferrer">ВКонтакте ${icon("external", "ic ic-sm")}</a>`);
      }
    } else {
      contacts.push('<div class="order-contact-empty">Контакт для заказа пока не указан. Владелец может добавить Telegram или WhatsApp в админке (/admin).</div>');
    }
    $("#order-contacts").innerHTML = contacts.join("");

    const cardBox = $("#order-card");
    if (config.card_number) {
      cardBox.classList.remove("hidden");
      $("#order-card-number").textContent = config.card_number;
      $("#order-card-holder").textContent = config.card_holder || "";
    } else {
      cardBox.classList.add("hidden");
      $("#order-card-number").textContent = "";
      $("#order-card-holder").textContent = "";
    }
  }

  function openPaywall(message) {
    updatePaywall();
    openDialog($("#paywall-modal"));
    if (message) toast(message);
  }

  function openOrderContact(days) {
    const target = orderContact(days);
    if (!target) {
      toast("Владелец ещё не указал контакт для заказа. Добавь Telegram или WhatsApp в /admin.");
      return;
    }
    window.open(target.url, "_blank", "noopener,noreferrer");
    toast(`Открыл чат. Напиши: «${target.message}»`);
  }

  async function copyCardNumber() {
    const number = state.config?.card_number;
    if (!number) return;
    try {
      await navigator.clipboard.writeText(number);
      toast("Номер карты скопирован.");
    } catch {
      toast("Не удалось скопировать — выдели номер карты вручную.");
    }
  }

  function renderProfile() {
    const usage = state.usage || {};
    const account = usage.account && usage.account.login ? usage.account : null;
    const loggedIn = Boolean(account);
    const subscribed = Boolean(usage.subscribed);
    const revoked = revokedState(usage);
    const limit = usage.limit || 5;
    const used = Math.min(limit, Number(usage.used || 0));
    const remaining = subscribed ? 0 : Math.max(0, Number(usage.remaining ?? Math.max(0, limit - used)));
    const until = subscribed ? usage.subscribed_until : null;
    const plan = usage.plan || "";

    const card = $("#profile-status-card");
    if (!card) return;
    card.classList.toggle("is-active", subscribed);
    card.classList.toggle("is-revoked", Boolean(revoked) && !subscribed);
    const button = $("#profile-button");
    if (button) button.classList.toggle("is-subscribed", subscribed);
    $("#profile-avatar").textContent = (account && account.login ? String(account.login).trim().charAt(0).toUpperCase() : "Г") || "Г";
    $("#profile-status-badge").textContent = subscribed ? "Вы в плюсе" : revoked ? "Подписка отозвана" : "Без подписки";
    $("#profile-status-icon").innerHTML = subscribed ? icon("check") : revoked ? icon("alert") : icon("info");
    const titleEl = $("#profile-title");
    if (titleEl) {
      titleEl.innerHTML = subscribed
        ? "Вы в подписке<span>.</span>"
        : revoked
          ? "Подписка отозвана<span>.</span>"
          : loggedIn
            ? "Профиль<span>.</span>"
            : "Вход и регистрация<span>.</span>";
    }
    const profileContact = orderContact(subscribed ? 90 : 30);
    const profileContactBtn = $("#profile-contact-btn");
    if (profileContactBtn) {
      if (profileContact) {
        profileContactBtn.href = profileContact.url;
        profileContactBtn.classList.remove("hidden");
      } else {
        profileContactBtn.classList.add("hidden");
      }
    }

    // Аккаунт и защита подписки
    const profileLabel = $(".profile-label");
    if (profileLabel) profileLabel.textContent = loggedIn ? "Профиль" : "Войти";
    if (button) {
      button.title = loggedIn ? "Профиль и подписка" : "Войти в аккаунт или зарегистрироваться";
      button.setAttribute("aria-label", loggedIn ? "Профиль и подписка" : "Войти в аккаунт или зарегистрироваться");
    }
    const accountLabel = $("#profile-account-label");
    if (accountLabel) {
      accountLabel.textContent = loggedIn
        ? `Вы вошли: ${account.login} · устройств ${account.devices ?? 1} из ${account.max_devices ?? 1}`
        : "Вы не вошли в аккаунт · гостевой доступ";
    }
    const accountBar = $("#profile-account-bar");
    if (accountBar) accountBar.classList.toggle("is-account", loggedIn);
    $("#profile-logout-btn")?.classList.toggle("hidden", !loggedIn);
    $("#profile-tabs")?.classList.toggle("hidden", loggedIn);
    const tab = loggedIn ? "login" : (state.profileTab === "register" ? "register" : "login");
    $$("#profile-tabs [data-profile-tab]").forEach((btn) => {
      const active = btn.dataset.profileTab === tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    $("#profile-login-panel")?.classList.toggle("hidden", loggedIn || tab !== "login");
    $("#profile-register-panel")?.classList.toggle("hidden", loggedIn || tab !== "register");
    $("#profile-renew-box")?.classList.toggle("hidden", !loggedIn);

    const keyTitle = $("#profile-key-title");
    const keyHint = $("#profile-key-hint");
    if (loggedIn && revoked) {
      if (keyTitle) keyTitle.textContent = "Восстановить доступ";
      if (keyHint) keyHint.textContent = `Подписка аккаунта ${account.login} отозвана владельцем. Новый код владельца восстановит доступ — просто введи его ниже, пароль не нужен. Если отзыв был ошибкой, напиши владельцу.`;
    } else if (loggedIn) {
      if (keyTitle) keyTitle.textContent = "Продлить подписку";
      if (keyHint) keyHint.textContent = `Новый ключ владельца продлит подписку аккаунта ${account.login} от текущей даты окончания — пароль вводить не нужно. Код одноразовый и привязывается к этому аккаунту.`;
    }

    if (subscribed) {
      const daysLeft = until ? Math.max(0, Math.ceil((new Date(until).getTime() - Date.now()) / 86400000)) : null;
      const untilPart = until
        ? `Подписка активна до ${formatDate(until)}${daysLeft !== null ? ` (осталось ${daysLeft} ${plural(daysLeft, "день", "дня", "дней")})` : ""}.`
        : "Демо-безлимит активен.";
      const accountPart = loggedIn ? ` Аккаунт: ${account.login}.` : "";
      $("#profile-status-text").textContent = `Вы в плюсе: поиски без ограничений. ${untilPart}${plan && plan !== "DEMO" ? ` Тариф: ${plan}.` : ""}${accountPart}`;
      $("#profile-metric-access").textContent = until ? formatDate(until, true) : "Бессрочно";
      $("#profile-metric-searches").textContent = "∞ безлимит";
      $("#profile-metric-status").textContent = "В плюсе";
      $("#profile-metric-status").classList.remove("danger");
      $("#profile-metric-status").classList.add("highlight");
      $("#profile-buy-btn").textContent = "Продлить подписку";
    } else if (revoked) {
      const accountPart = loggedIn ? ` Аккаунт: ${account.login}.` : "";
      $("#profile-status-text").textContent = `Владелец отозвал подписку${revoked.reason ? `: ${revoked.reason}` : ""}${revoked.at ? ` (${formatDate(revoked.at)})` : ""}. Доступ к безлимиту остановлен.${accountPart} Если это ошибка — напиши владельцу: он сможет выдать новый код и восстановить доступ.`;
      $("#profile-metric-access").textContent = "Закрыт";
      $("#profile-metric-searches").textContent = "—";
      $("#profile-metric-status").textContent = "Отозвана";
      $("#profile-metric-status").classList.remove("highlight");
      $("#profile-metric-status").classList.add("danger");
      $("#profile-buy-btn").textContent = "Оформить заново";
    } else {
      const expiredPart = loggedIn && account.expired ? ` Подписка аккаунта ${account.login} закончилась — продли её новым кодом.` : "";
      $("#profile-status-text").textContent = (remaining > 0
        ? `Вы не в подписке. Осталось ${remaining} из ${limit} бесплатных поисков. После лимита доступен поиск по подписке — оформи её у владельца или введи ключ активации.`
        : "Вы не в подписке. Бесплатные поиски закончились. Оформи подписку у владельца или введи ключ активации.") + expiredPart;
      $("#profile-metric-access").textContent = `${remaining} из ${limit}`;
      $("#profile-metric-searches").textContent = `исп. ${used}`;
      $("#profile-metric-status").textContent = remaining > 0 ? "Бесплатно" : "Лимит";
      $("#profile-metric-status").classList.remove("highlight");
      $("#profile-metric-status").classList.remove("danger");
      $("#profile-buy-btn").textContent = "Оформить подписку";
    }
  }

  function setFormError(id, message) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = message || "";
    el.classList.toggle("hidden", !message);
  }

  function setAuthButtonLoading(button, loading, loadingText = "Подождите…") {
    if (!button) return;
    if (loading) {
      if (!button.dataset.normalLabel) button.dataset.normalLabel = button.textContent;
      button.textContent = loadingText;
      button.disabled = true;
    } else {
      button.textContent = button.dataset.normalLabel || button.textContent;
      button.disabled = false;
    }
  }

  function setPasswordVisible(inputId, visible) {
    const input = document.getElementById(inputId);
    if (!input) return;
    input.type = visible ? "text" : "password";
    const btn = document.querySelector(`[data-pass-toggle="${inputId}"]`);
    if (btn) {
      btn.classList.toggle("active", visible);
      btn.setAttribute("aria-label", visible ? "Скрыть пароль" : "Показать пароль");
      btn.title = visible ? "Скрыть пароль" : "Показать пароль";
      btn.innerHTML = icon(visible ? "eye-off" : "eye");
    }
  }

  function setProfileTab(tab, options = {}) {
    state.profileTab = tab === "register" ? "register" : "login";
    renderProfile();
    if (!options.keepError) {
      setFormError("login-error", "");
      setFormError("register-error", "");
    }
  }

  function openProfile(tab) {
    const loggedIn = Boolean(state.usage?.account?.login);
    if (!loggedIn && (tab === "login" || tab === "register")) state.profileTab = tab;
    if (!loggedIn && !state.profileTab) state.profileTab = "login";
    setFormError("login-error", "");
    setFormError("register-error", "");
    setFormError("renew-error", "");
    renderProfile();
    openDialog($("#profile-modal"));
    setTimeout(() => {
      if (loggedIn) $("#profile-code-input-renew")?.focus();
      else if (state.profileTab === "register") $("#profile-code-input")?.focus();
      else $("#profile-login-name")?.focus();
    }, 80);
  }

  async function activateCodeValue(rawCode, inputEl, options = {}) {
    const code = String(rawCode || "").trim();
    if (!code) {
      toast("Введи код активации или DEMO.");
      return;
    }
    try {
      const response = await apiFetch("/api/activate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (data.need_credentials) {
          closeDialog($("#paywall-modal"));
          const profileInput = $("#profile-code-input");
          if (profileInput) profileInput.value = code;
          openProfile("register");
          setTimeout(() => {
            setFormError("register-error", "Код сохранён. Осталось придумать логин и пароль — и аккаунт готов.");
            $("#profile-login-input")?.focus();
          }, 120);
          return;
        }
        throw new Error(data.error || "Не удалось активировать код");
      }
      if (data.session) setSessionToken(data.session);
      state.usage = data.usage;
      saveCachedAccount(state.usage);
      state.justUsedIndex = -1;
      if (inputEl) inputEl.value = "";
      renderUsage();
      updatePaywall();
      renderProfile();
      syncCabinetAfterAuth();
      if (!options.fromProfile) closeDialog($("#paywall-modal"));
      const login = data.account?.login || "";
      toast(data.promo
        ? "Демо-безлимит активирован. Поиски без ограничений."
        : data.migrated
          ? `Подписка перенесена в аккаунт ${login}. Войди с любого устройства — доступ сохранится.`
          : `Код активирован: ${data.plan || "подписка"}. Подписка привязана к аккаунту ${login}.`);
    } catch (error) {
      const message = error.message || "Неверный код";
      if (options.fromProfile) setFormError("register-error", message);
      toast(message);
      if (inputEl) inputEl.select();
    }
  }

  async function loginAccount(event) {
    event.preventDefault();
    const login = $("#profile-login-name").value.trim();
    const password = $("#profile-login-pass").value;
    setFormError("login-error", "");
    if (!login || !password) {
      setFormError("login-error", "Введи логин и пароль.");
      (login ? $("#profile-login-pass") : $("#profile-login-name"))?.focus();
      return;
    }
    const btn = $("#login-submit-btn");
    setAuthButtonLoading(btn, true, "Входим…");
    try {
      const response = await apiFetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ login, password }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось войти");
      if (data.session) setSessionToken(data.session);
      state.usage = data.usage;
      saveCachedAccount(state.usage);
      state.justUsedIndex = -1;
      state.profileTab = "login";
      $("#profile-login-pass").value = "";
      setFormError("login-error", "");
      renderUsage();
      updatePaywall();
      renderProfile();
      syncCabinetAfterAuth();
      const name = data.usage?.account?.login || login;
      toast(`Вы вошли как ${name}. ${data.usage?.subscribed ? "Подписка активна." : data.usage?.revoked ? "Подписка отозвана владельцем." : "Подписка аккаунта не активна — продли её кодом."}`);
    } catch (error) {
      const message = error.message || "Не удалось войти";
      setFormError("login-error", message);
      toast(message);
      $("#profile-login-pass")?.focus();
    } finally {
      setAuthButtonLoading(btn, false);
    }
  }

  async function registerAccount(event) {
    event.preventDefault();
    const input = $("#profile-code-input");
    const code = input?.value.trim() || "";
    const login = $("#profile-login-input")?.value.trim() || "";
    const password = $("#profile-password-input")?.value || "";
    const password2 = $("#profile-password2-input")?.value || "";
    setFormError("register-error", "");
    if (!code) {
      setFormError("register-error", "Введи код активации, который выдал владелец. Для проверки интерфейса можно ввести DEMO в окне подписки.");
      input?.focus();
      return;
    }
    if (/^demo$/i.test(code)) {
      activateCodeValue("DEMO", input, { fromProfile: true });
      return;
    }
    if (!/^[a-zA-Z0-9_.@-]{3,32}$/.test(login)) {
      setFormError("register-error", "Логин: 3–32 символа, латиница, цифры и _ . @ -");
      $("#profile-login-input")?.focus();
      return;
    }
    if (password.length < 6 || password.length > 72) {
      setFormError("register-error", "Пароль должен быть от 6 до 72 символов.");
      $("#profile-password-input")?.focus();
      return;
    }
    if (password !== password2) {
      setFormError("register-error", "Пароли не совпадают — проверь повтор пароля.");
      $("#profile-password2-input")?.focus();
      return;
    }
    const btn = $("#register-submit-btn");
    setAuthButtonLoading(btn, true, "Создаём аккаунт…");
    try {
      const response = await apiFetch("/api/activate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, login, password, register: true }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось создать аккаунт");
      if (data.session) setSessionToken(data.session);
      state.usage = data.usage;
      saveCachedAccount(state.usage);
      state.justUsedIndex = -1;
      state.profileTab = "login";
      if (input) input.value = "";
      ["#profile-login-input", "#profile-password-input", "#profile-password2-input", "#profile-login-pass"].forEach((selector) => {
        const field = $(selector);
        if (field) field.value = "";
      });
      const showPass = $("#profile-show-pass");
      if (showPass?.checked) {
        showPass.checked = false;
        setPasswordVisible("profile-password-input", false);
        setPasswordVisible("profile-password2-input", false);
      }
      setFormError("register-error", "");
      renderUsage();
      updatePaywall();
      renderProfile();
      syncCabinetAfterAuth();
      const name = data.account?.login || login;
      toast(`Аккаунт ${name} создан! Подписка активирована до ${data.usage?.subscribed_until ? formatDate(data.usage.subscribed_until) : "…"}.`);
    } catch (error) {
      const message = error.message || "Не удалось создать аккаунт";
      setFormError("register-error", message);
      toast(message);
    } finally {
      setAuthButtonLoading(btn, false);
    }
  }

  async function renewSubscription(event) {
    event.preventDefault();
    const input = $("#profile-code-input-renew");
    const code = input?.value.trim() || "";
    setFormError("renew-error", "");
    if (!code) {
      setFormError("renew-error", "Введи код продления, который выдал владелец.");
      input?.focus();
      return;
    }
    const btn = $("#renew-submit-btn");
    setAuthButtonLoading(btn, true, "Продлеваем…");
    try {
      const response = await apiFetch("/api/activate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось продлить подписку");
      state.usage = data.usage;
      saveCachedAccount(state.usage);
      state.justUsedIndex = -1;
      if (input) input.value = "";
      setFormError("renew-error", "");
      renderUsage();
      updatePaywall();
      renderProfile();
      syncCabinetAfterAuth();
      const until = data.usage?.subscribed_until ? ` до ${formatDate(data.usage.subscribed_until)}` : "";
      toast(`Подписка продлена${until}.`);
    } catch (error) {
      const message = error.message || "Не удалось продлить подписку";
      setFormError("renew-error", message);
      toast(message);
    } finally {
      setAuthButtonLoading(btn, false);
    }
  }

  async function logoutAccount() {
    try {
      const response = await apiFetch("/api/logout", { method: "POST" });
      const data = await response.json().catch(() => ({}));
      setSessionToken("");
      saveCachedAccount(null);
      if (data.usage) state.usage = data.usage;
      state.justUsedIndex = -1;
      state.profileTab = "login";
      ["#profile-login-pass", "#profile-login-input", "#profile-password-input", "#profile-password2-input", "#profile-code-input", "#profile-code-input-renew"].forEach((selector) => {
        const field = $(selector);
        if (field) field.value = "";
      });
      ["login-error", "register-error", "renew-error"].forEach((id) => setFormError(id, ""));
      renderUsage();
      updatePaywall();
      renderProfile();
      syncCabinetAfterAuth();
      toast("Вы вышли из аккаунта на этом устройстве.");
    } catch {
      toast("Не удалось выйти. Попробуй ещё раз.");
    }
  }

  function activateCode(event) {
    event.preventDefault();
    const input = $("#promo-input");
    activateCodeValue(input.value, input);
  }

  // --- ПОИСК ---------------------------------------------------------------
  function updateClearButton() {
    $("#clear-input").classList.toggle("hidden", !$("#search-input").value);
  }

  function showScanning(query) {
    const results = $("#results");
    results.hidden = false;
    results.classList.add("is-scanning");
    $("#results-title").textContent = "Сканируем предложения…";
    $("#results-subtitle").textContent = query
      ? `Ищем «${query}» и сравниваем похожие телефоны в выборке.`
      : "Сравниваем все телефоны в выборке и считаем доход.";
    $("#result-stats").classList.add("hidden");
    $("#deal-list").classList.add("hidden");
    $("#no-results").classList.add("hidden");
    $("#skipped-note").classList.add("hidden");
    $("#insight-card").classList.add("hidden");
    $("#scan-skeleton").classList.remove("hidden");
    requestAnimationFrame(() => results.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  function stopScanning() {
    $("#results").classList.remove("is-scanning");
    $("#scan-skeleton").classList.add("hidden");
  }

  async function runSearch(rawQuery) {
    if (state.loading) return;
    const query = String(rawQuery ?? $("#search-input").value).trim().slice(0, 120);

    if (state.source === "own" && !state.own.length) {
      openOwnModal();
      toast("Сначала добавь объявления в свою выборку.");
      return;
    }
    if (!state.usage.subscribed && state.usage.remaining <= 0) {
      openPaywall();
      return;
    }

    const previousUsed = Number(state.usage.used || 0);
    state.loading = true;
    state.pendingQuery = query;
    setLoadingUI(true);
    showScanning(query);
    const startedAt = performance.now();

    try {
      const payload = {
        query,
        source: state.source,
        city: activeCity() || undefined,
        listings: state.source === "own" ? state.own : undefined,
      };
      const response = await apiFetch("/api/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));

      if (response.status === 402 || data.error === "free_limit_reached") {
        if (data.usage) state.usage = data.usage;
        state.loading = false;
        setLoadingUI(false);
        stopScanning();
        renderUsage();
        restoreAfterFailedSearch();
        openPaywall(data.message || "Бесплатные поиски закончились.");
        return;
      }
      if (!response.ok) throw new Error(data.error || "Не удалось выполнить поиск");

      const elapsed = performance.now() - startedAt;
      if (elapsed < 650) await wait(650 - elapsed);

      const previousQuery = state.lastQuery;
      const previousDeals = state.deals;
      void previousQuery;

      state.usage = data.usage || state.usage;
      state.justUsedIndex = data.usage && data.usage.used > previousUsed ? Math.max(0, (data.usage.remaining ?? 0)) : -1;
      const seenDeals = new Set();
      state.deals = (data.deals || []).filter((deal) => {
        const listing = deal.listing || {};
        const key = [deal.config || "", listing.price, listing.city, listing.title].join("|");
        if (seenDeals.has(key)) return false;
        seenDeals.add(key);
        return true;
      });
      state.matched = Number(data.matched || 0);
      state.visible = Number(data.visible || 0);
      state.tierCounts = data.tier_counts || {};
      state.filter = "ALL";
      resetResultFilters(true);
      state.hasSearched = true;
      state.lastQuery = query;
      state.lastSource = state.source;
      state.lastCity = data.city || "";
      renderResults();
      renderUsage();
      if (state.visible === 0 && state.matched === 0) {
        toast("Совпадений нет — этот поиск не списал бесплатный лимит.");
      }
      void previousDeals;
    } catch (error) {
      stopScanning();
      restoreAfterFailedSearch();
      toast(error.message || "Не удалось выполнить поиск. Проверь, что локальный сервер запущен.");
    } finally {
      state.loading = false;
      setLoadingUI(false);
      renderUsage();
    }
  }

  function restoreAfterFailedSearch() {
    if (state.hasSearched) {
      renderResults();
    } else {
      $("#results").hidden = true;
    }
  }

  // --- ФИЛЬТРЫ И СОРТИРОВКА РЕЗУЛЬТАТОВ -------------------------------------
  function hasActiveResultFilters() {
    const f = state.resultFilters;
    return Boolean(f.minPrice || f.maxPrice || f.minBattery || f.photo || f.delivery || f.favorites || (f.sort && f.sort !== "smart"));
  }

  function syncResultFilterInputs() {
    const f = state.resultFilters;
    const set = (selector, value) => {
      const el = $(selector);
      if (!el) return;
      if (el.type === "checkbox") el.checked = Boolean(value);
      else el.value = value ?? "";
    };
    set("#rf-min-price", f.minPrice);
    set("#rf-max-price", f.maxPrice);
    set("#rf-min-battery", f.minBattery);
    set("#rf-photo", f.photo);
    set("#rf-delivery", f.delivery);
    set("#rf-favorites", f.favorites);
    set("#rf-sort", f.sort || "smart");
    updateResultFiltersUI();
  }

  function updateResultFiltersUI() {
    $("#rf-reset")?.classList.toggle("hidden", !hasActiveResultFilters());
  }

  function readResultFiltersFromUI() {
    const f = state.resultFilters;
    const num = (selector) => {
      const raw = $(selector)?.value?.trim() || "";
      if (!raw) return "";
      const value = Number(raw);
      return Number.isFinite(value) && value >= 0 ? String(Math.floor(value)) : "";
    };
    f.minPrice = num("#rf-min-price");
    f.maxPrice = num("#rf-max-price");
    f.minBattery = $("#rf-min-battery")?.value || "";
    f.photo = Boolean($("#rf-photo")?.checked);
    f.delivery = Boolean($("#rf-delivery")?.checked);
    f.favorites = Boolean($("#rf-favorites")?.checked);
    f.sort = $("#rf-sort")?.value || "smart";
    updateResultFiltersUI();
  }

  function resetResultFilters(silent = false) {
    state.resultFilters = { ...RESULT_FILTERS_DEFAULT };
    syncResultFilterInputs();
    if (!silent) renderDeals();
  }

  function dealHasPhoto(deal) {
    const listing = deal.listing || {};
    return listingPhotos(listing).length > 0;
  }

  function dealDiscount(deal) {
    const market = Number(deal.adjusted_market || deal.market_base || 0);
    const price = Number(deal.listing?.price || 0);
    return market > 0 ? (market - price) / market : 0;
  }

  function dealPassesResultFilters(deal) {
    const f = state.resultFilters;
    const listing = deal.listing || {};
    const price = Number(listing.price || 0);
    if (f.minPrice !== "" && price < Number(f.minPrice)) return false;
    if (f.maxPrice !== "" && price > Number(f.maxPrice)) return false;
    if (f.minBattery !== "") {
      const battery = Number(deal.flags?.battery_pct);
      if (!Number.isFinite(battery) || battery < Number(f.minBattery)) return false;
    }
    if (f.photo && !dealHasPhoto(deal)) return false;
    if (f.delivery && !(deal.delivery || listing.delivery || {}).available) return false;
    if (f.favorites && !favorites.has(dealFavKey(listing.id))) return false;
    return true;
  }

  function sortedDeals(deals) {
    const sort = state.resultFilters.sort || "smart";
    if (sort === "smart") return deals;
    const price = (deal) => Number(deal.listing?.price || 0);
    const profit = (deal) => Number(deal.profit || 0);
    const roi = (deal) => Number(deal.roi || 0);
    const copy = [...deals];
    if (sort === "profit") copy.sort((a, b) => profit(b) - profit(a));
    else if (sort === "roi") copy.sort((a, b) => roi(b) - roi(a));
    else if (sort === "discount") copy.sort((a, b) => dealDiscount(b) - dealDiscount(a));
    else if (sort === "price_asc") copy.sort((a, b) => price(a) - price(b));
    else if (sort === "price_desc") copy.sort((a, b) => price(b) - price(a));
    return copy;
  }

  // --- РЕЗУЛЬТАТЫ ----------------------------------------------------------
  function renderResults() {
    const results = $("#results");
    results.hidden = false;
    stopScanning();
    $("#result-stats").classList.remove("hidden");
    $("#deal-list").classList.remove("hidden");
    $("#insight-card").classList.remove("hidden");

    const counts = { ALL: 0, HOT: 0, CHECK: 0, RISK: 0, WATCH: 0, SKIP: 0 };
    for (const deal of state.deals) {
      counts.ALL += 1;
      if (counts[deal.tier] !== undefined) counts[deal.tier] += 1;
    }
    const visibleCount = counts.ALL - counts.SKIP;
    const sourceLabel = state.lastSource === "own"
      ? "своя выборка"
      : state.lastSource === "avito"
        ? "Авито live (снимок)"
        : "демо-база";
    $("#results-title").textContent = state.lastQuery
      ? `Найдено по запросу «${state.lastQuery}»`
      : "Все предложения из выборки";
    const cityNote = state.lastSource === "avito" && state.lastCity ? ` · город: ${state.lastCity}` : "";
    $("#results-subtitle").textContent = `${sourceLabel}${cityNote} · проверено ${state.matched} ${plural(state.matched, "объявление", "объявления", "объявлений")} · прошли отбор ${visibleCount}`;

    // Фильтры
    $$("#filter-chips button").forEach((button) => {
      const key = button.dataset.filter;
      const value = key === "ALL" ? visibleCount : (counts[key] || 0);
      const countEl = button.querySelector("span");
      if (countEl) countEl.textContent = value;
      button.classList.toggle("active", key === state.filter);
    });

    // Статистика
    const hotDeals = state.deals.filter((deal) => deal.tier === "HOT");
    const profitBase = hotDeals.length ? hotDeals : state.deals.filter((deal) => deal.tier !== "SKIP" && Number(deal.profit) > 0);
    const avgProfit = profitBase.length ? profitBase.reduce((sum, deal) => sum + Number(deal.profit || 0), 0) / profitBase.length : 0;
    animateNumber($("#rstat-visible"), visibleCount, (n) => String(n));
    animateNumber($("#rstat-hot"), counts.HOT, (n) => String(n));
    animateNumber($("#rstat-skip"), counts.SKIP, (n) => String(n));
    if (profitBase.length) animateNumber($("#rstat-margin"), avgProfit, (n) => money(n));
    else $("#rstat-margin").textContent = "—";

    renderDeals();
    renderInsight();
    markResultsRevealed();
  }

  function shortSkipReason(deal) {
    const reason = String(deal.skip_reason || "");
    if (reason.startsWith("доход ниже порога") || reason.startsWith("маржа ниже порога")) return "доход ниже порога";
    if (reason.startsWith("мало данных о рынке")) return "мало данных о рынке";
    if (reason.includes("запчаст") || reason.includes("дефект")) return "дефект или запчасти";
    if (reason.includes("реплика") || reason.includes("копия")) return "реплика";
    if (reason.includes("аксессуар")) return "аксессуар";
    if (reason.includes("распознать")) return "не распознана модель";
    if (reason.includes("оценить рынок")) return "не удалось оценить рынок";
    if (reason.includes("только обмен")) return "только обмен";
    if (reason.includes("продано")) return "уже продано";
    if (reason.includes("приманка")) return "цена-приманка";
    return "не прошло отбор";
  }

  function autoSkippedDeals(visibleDeals, skippedDeals) {
    // Базовые модели иногда целиком не проходят порог дохода. Чтобы они не пропадали
    // из поиска, показываем по 2 лучших отсеянных лота для моделей без выгодных лотов.
    const visibleLabels = new Set(visibleDeals.map((deal) => String(deal.config || deal.listing?.title || "")));
    const groups = new Map();
    for (const deal of skippedDeals) {
      const label = String(deal.config || deal.listing?.title || "");
      if (visibleLabels.has(label)) continue;
      const list = groups.get(label) || [];
      list.push(deal);
      groups.set(label, list);
    }
    const out = [];
    for (const list of groups.values()) {
      list.sort((a, b) => (Number(b.profit ?? -1e9) - Number(a.profit ?? -1e9)) || (Number(a.listing?.price || 0) - Number(b.listing?.price || 0)));
      out.push(...list.slice(0, 2));
    }
    return out;
  }

  function dealTags(deal) {
    const flags = deal.flags || {};
    const listing = deal.listing || {};
    const tags = [];
    if (state.lastSource === "demo") tags.push({ text: "Демо", kind: "demo" });
    if (state.lastSource === "avito") tags.push({ text: "Avito", kind: "live" });
    if (deal.tier === "SKIP") tags.unshift({ text: `пропуск: ${shortSkipReason(deal)}`, kind: "alert" });
    const priceDrop = Number(deal.price_drop || 0);
    if (priceDrop > 0) tags.push({ text: `↓ подешевел на ${money(priceDrop)}`, kind: "drop" });
    if (flags.battery_pct) tags.push({ text: `АКБ ${flags.battery_pct}%`, kind: Number(flags.battery_pct) < 86 ? "alert" : "good" });
    if (flags.has_box) tags.push({ text: "комплект", kind: "good" });
    if (flags.is_refurb) tags.push({ text: "замена деталей", kind: "alert" });
    if (flags.is_esim_only) tags.push({ text: "eSIM only", kind: "alert" });
    if (flags.prepay_text) tags.push({ text: "предоплата", kind: "alert" });
    if (deal.risk_level === "high" && !flags.prepay_text) tags.push({ text: "высокий риск", kind: "alert" });
    const delivery = deal.delivery || listing.delivery || {};
    if (delivery.available) tags.push({ text: delivery.avito ? "Авито Доставка" : "доставка", kind: "good" });
    const condition = String(listing.extra?.condition || listing.condition || "").trim();
    if (condition && !/^б\/?у$/i.test(condition) && condition.toLowerCase() !== "бу") tags.push({ text: condition.slice(0, 20), kind: "" });
    const sellerBits = [];
    if (listing.seller_rating !== null && listing.seller_rating !== undefined) sellerBits.push(`${Number(listing.seller_rating).toFixed(1)} ★`);
    if (listing.seller_reviews !== null && listing.seller_reviews !== undefined) sellerBits.push(`${listing.seller_reviews} отз.`);
    if (sellerBits.length) {
      const trusted = Number(listing.seller_reviews ?? 0) >= 5 && Number(listing.seller_rating ?? 0) >= 4.5;
      tags.push({ text: `продавец ${sellerBits.join(" · ")}`, kind: trusted ? "good" : "" });
    }
    if (listing.city) tags.push({ text: listing.city, kind: "" });
    return tags.slice(0, 5);
  }

  function dealHtml(deal, index) {
    const listing = deal.listing || {};
    const config = deal.config || "Модель не распознана";
    const score = Math.max(0, Math.min(100, Number(deal.score || 0)));
    const tags = dealTags(deal).map((tag) => `<span class="tag ${tag.kind}">${escapeHtml(tag.text)}</span>`).join("");
    const profitNegative = Number(deal.profit) < 0 ? "negative" : "";
    const subtitleBits = [listing.title || "", listing.city || ""].filter(Boolean).join(" · ");
    const favorite = favorites.has(dealFavKey(listing.id));
    return `
      <article class="deal-card tier-${escapeHtml(deal.tier)}" tabindex="0" role="button" data-detail-id="${escapeHtml(listing.id)}" style="--d:${Math.min(index * 55, 330)}ms" aria-label="${escapeHtml(config)} — открыть разбор">
        ${thumbHtml(deal)}
        <div class="deal-body">
          <div class="deal-top">
            <span class="tier-badge tier-${escapeHtml(deal.tier)}">${TIER_LABEL[deal.tier] || deal.tier}</span>
            <span class="deal-title">${escapeHtml(config)}</span>
            <button type="button" class="fav-btn ${favorite ? "active" : ""}" data-fav-key="${escapeHtml(dealFavKey(listing.id))}" aria-pressed="${favorite}" aria-label="${favorite ? "Убрать из избранного" : "В избранное"}" title="${favorite ? "Убрать из избранного" : "В избранное"}">${icon("heart")}</button>
          </div>
          <div class="deal-sub">${escapeHtml(subtitleBits)}</div>
          <div class="deal-tags">${tags}</div>
        </div>
        <div class="deal-numbers">
          <span class="deal-price">${money(listing.price)}</span>
          <span class="deal-market">рынок ${money(deal.adjusted_market || deal.market_base)}</span>
          <span class="deal-profit ${profitNegative}">${money(deal.profit, true)} доход</span>
          <span class="deal-roi">ROI ${percent(deal.roi, 1)} · ${score.toFixed(0)}/100</span>
        </div>
        <div class="deal-progress"><i style="width:${score}%"></i></div>
      </article>`;
  }

  function renderDeals() {
    const list = $("#deal-list");
    const noResults = $("#no-results");
    const actions = $(".no-results-actions", noResults);
    const visibleDeals = state.deals.filter((deal) => deal.tier !== "SKIP");
    const skippedAll = state.deals.filter((deal) => deal.tier === "SKIP");
    const visibleBase = visibleDeals.filter(dealPassesResultFilters);
    const skippedBase = skippedAll.filter(dealPassesResultFilters);
    let filtered;
    let extraSkipped = [];
    if (state.filter === "SKIP") {
      filtered = sortedDeals(skippedBase);
    } else {
      const visibleFiltered = visibleBase.filter((deal) => state.filter === "ALL" || deal.tier === state.filter);
      filtered = sortedDeals(visibleFiltered);
      if (state.filter === "ALL") {
        extraSkipped = autoSkippedDeals(visibleBase, skippedBase);
        filtered = [...filtered, ...extraSkipped];
      }
    }
    const note = $("#skipped-note");
    updateResultFiltersUI();

    if (filtered.length) {
      list.innerHTML = filtered.map(dealHtml).join("");
      list.classList.remove("hidden");
      noResults.classList.add("hidden");
    } else {
      list.innerHTML = "";
      list.classList.add("hidden");
      noResults.classList.remove("hidden");
      if (state.matched === 0) {
        $("#no-results-title").textContent = state.lastQuery ? `По запросу «${state.lastQuery}» ничего не найдено` : "В выборке нет объявлений";
        $("#no-results-text").textContent = state.lastSource === "own"
          ? "Проверь названия: модель и память должны быть в тексте. Для оценки рынка нужно минимум 4 похожих телефона."
          : state.lastSource === "avito"
            ? (state.lastCity
              ? `В городе «${state.lastCity}» по этому запросу ничего не нашлось. Выбери «Все города» в фильтре или измени запрос.`
              : "В живом снимке Авито нет подходящих лотов по этому запросу. Проверь название модели или выбери «Все города» в фильтре.")
            : "Попробуй другую модель или более короткий запрос — например, «iPhone 15» или «Samsung».";
        actions.classList.remove("hidden");
        $("#no-results-demo").classList.toggle("hidden", state.source === "demo");
      } else if (visibleBase.length === 0 && skippedBase.length === 0) {
        $("#no-results-title").textContent = "Под фильтры ничего не подошло";
        $("#no-results-text").textContent = "Ослабь диапазон цены или АКБ, сними галочки «с фото» / «доставка» / «избранное» — или сбрось фильтры.";
        actions.classList.add("hidden");
      } else if (state.filter === "SKIP") {
        $("#no-results-title").textContent = "Отсеянных лотов нет";
        $("#no-results-text").textContent = "По этому запросу и фильтрам все найденные объявления прошли отбор. Переключи фильтр на «Все».";
        actions.classList.add("hidden");
      } else {
        $("#no-results-title").textContent = "В этой категории пусто";
        $("#no-results-text").textContent = "Среди найденных предложений нет подходящих под выбранный фильтр. Переключи фильтр на «Все» или сбрось дополнительные фильтры.";
        actions.classList.add("hidden");
      }
    }

    // Пояснение по отсеянным
    if (skippedAll.length && (filtered.length || state.matched > 0)) {
      const reasonCounts = new Map();
      for (const deal of skippedAll) {
        const reason = shortSkipReason(deal);
        reasonCounts.set(reason, (reasonCounts.get(reason) || 0) + 1);
      }
      const top = [...reasonCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4);
      const reasonsText = top.map(([reason, count]) => `${reason}${count > 1 ? ` ×${count}` : ""}`).join(", ");
      const extraNote = extraSkipped.length
        ? ` Базовые модели без выгодных лотов показаны выше с пометкой «Пропуск» (${extraSkipped.length}).`
        : "";
      note.innerHTML = `<b>${skippedAll.length} ${plural(skippedAll.length, "объявление", "объявления", "объявлений")} не прошли отбор</b> — почему: ${escapeHtml(reasonsText)}.${extraNote}`;
      note.classList.remove("hidden");
    } else {
      note.classList.add("hidden");
    }
  }

  function renderInsight() {
    const body = $("#insight-body");
    const card = $("#insight-card");
    const leader = state.deals.find((deal) => deal.tier === "HOT")
      || state.deals.find((deal) => deal.tier === "CHECK")
      || state.deals.find((deal) => deal.tier === "WATCH");
    if (!leader) {
      card.classList.add("hidden");
      body.innerHTML = "";
      return;
    }
    card.classList.remove("hidden");
    const listing = leader.listing || {};
    const image = configImage(leader.config);
    const photos = listingPhotos(listing);
    const base = Number(leader.market_base || 0);
    const adj = Number(leader.adjusted_market || base);
    const price = Number(listing.price || 0);
    const ratio = adj > 0 ? price / adj : 1;
    const marker = Math.max(4, Math.min(96, ratio * 82));
    const spread = adj > 0 ? 1 - price / adj : 0;
    const imageMarkup = photos.length
      ? `<div class="insight-phone photo has-photo"><span class="generic-phone"></span>${photoImgHtml(photos[0], leader.config || "Смартфон")}</div>`
      : image
        ? `<div class="insight-phone ${image.photo ? "photo" : ""}"><img src="${image.src}" alt="${escapeHtml(leader.config || "Смартфон")}" draggable="false" /></div>`
        : `<div class="insight-phone"><span class="generic-phone"></span></div>`;
    body.innerHTML = `
      ${imageMarkup}
      <div class="insight-name">${escapeHtml(leader.config || listing.title || "Предложение")}</div>
      <div class="insight-sub">${escapeHtml(listing.city || "Город не указан")} · ${TIER_LABEL[leader.tier] || leader.tier} · скоринг ${Number(leader.score || 0).toFixed(0)}/100</div>
      <div class="insight-band">
        <div class="ib-head"><span>Цена лота против рынка</span><b>${spread >= 0 ? "−" : "+"}${Math.abs(spread * 100).toFixed(0)}%</b></div>
        <div class="ib-track">
          <i class="ib-fill" style="width:${marker}%"></i>
          <b class="ib-marker ask" style="left:${marker}%"></b>
          <b class="ib-marker market"></b>
        </div>
        <div class="ib-labels"><span>${money(price)}</span><span>рынок ${money(adj)}</span></div>
      </div>
      <div class="insight-metrics">
        <div class="im"><small>ЦЕНА</small><b>${money(listing.price)}</b></div>
        <div class="im"><small>ПРОДАЖА</small><b>${money(leader.resale)}</b></div>
        <div class="im"><small>ДОХОД</small><b class="${Number(leader.profit) > 0 ? "good" : ""}">${money(leader.profit, true)}</b></div>
      </div>
      <div class="insight-actions">
        <button type="button" class="btn btn-lime" data-detail-id="${escapeHtml(listing.id)}">Открыть разбор <b aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</b></button>
      </div>`;
  }

  function markResultsRevealed() {
    requestAnimationFrame(() => {
      $$("#results .reveal").forEach((element, index) => {
        element.style.transitionDelay = `${Math.min(index * 55, 260)}ms`;
        element.classList.add("in");
      });
    });
  }

  function animateNumber(element, to, formatter, duration = 750) {
    if (!element) return;
    cancelAnimationFrame(element._anim || 0);
    const start = performance.now();
    const target = Number(to) || 0;
    const step = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      element.textContent = formatter(progress < 1 ? Math.round(target * eased) : target);
      if (progress < 1) element._anim = requestAnimationFrame(step);
      else element.textContent = formatter(target);
    };
    element._anim = requestAnimationFrame(step);
  }

  // --- ДЕТАЛЬНЫЙ РАЗБОР ----------------------------------------------------
  function openDetail(id) {
    const deal = state.deals.find((item) => String(item.listing?.id) === String(id));
    if (!deal) return;
    const listing = deal.listing || {};
    currentDetailId = String(listing.id || id || "");
    const positive = deal.reasons || [];
    const warnings = deal.warnings || [];
    const canOpen = isSafeListingUrl(listing.url);
    const tierLabel = TIER_LABEL[deal.tier] || deal.tier;
    const image = configImage(deal.config);
    const photos = listingPhotos(listing);
    detailPhotos = photos;
    let thumb;
    if (photos.length) {
      const mainUrl = escapeHtml(photos[0]);
      const alt = escapeHtml(deal.config || "Смартфон");
      const strip = photos.length > 1
        ? `<div class="detail-thumbs">${photos.map((url, index) => `<button type="button" class="detail-thumb-btn ${index === 0 ? "active" : ""}" data-gallery-src="${escapeHtml(url)}" aria-label="Фото ${index + 1}"><img src="${escapeHtml(url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" draggable="false" /></button>`).join("")}</div>`
        : "";
      thumb = `<div class="detail-gallery"><div class="detail-thumb photo has-photo"><span class="generic-phone"></span><img id="detail-main-photo" class="zoomable" src="${mainUrl}" alt="${alt}" title="Нажми, чтобы открыть фото" decoding="async" referrerpolicy="no-referrer" draggable="false" onerror="this.onerror=null;this.closest('.has-photo')?.classList.remove('has-photo');this.remove();" /><span class="detail-zoom-hint">увеличить</span></div>${strip}</div>`;
    } else if (image) {
      thumb = `<div class="detail-thumb ${image.photo ? "photo" : ""}"><img src="${image.src}" alt="${escapeHtml(deal.config || "Смартфон")}" loading="lazy" decoding="async" /></div>`;
    } else {
      thumb = `<div class="detail-thumb"><span class="generic-phone"></span></div>`;
    }
    const extra = listing.extra || {};
    const flags = deal.flags || {};
    const facts = [];
    if (photos.length) facts.push(["Фото", `${photos.length} шт. — нажми, чтобы увеличить`]);
    if (extra.condition) facts.push(["Состояние", String(extra.condition)]);
    const sellerBits = [];
    if (listing.seller_rating !== null && listing.seller_rating !== undefined) sellerBits.push(`${Number(listing.seller_rating).toFixed(1)} ★`);
    if (listing.seller_reviews !== null && listing.seller_reviews !== undefined) sellerBits.push(`${listing.seller_reviews} отз.`);
    if (sellerBits.length) facts.push(["Продавец", sellerBits.join(" · ")]);
    const priceDrop = Number(deal.price_drop || 0);
    if (priceDrop > 0) facts.push(["Цена снижена", `было ${money(deal.price_before)} → −${money(priceDrop)}`]);
    if (flags.battery_pct) facts.push(["АКБ", `${flags.battery_pct}%`]);
    if (flags.has_box) facts.push(["Комплект", "есть коробка"]);
    if (flags.is_esim_only) facts.push(["SIM", "только eSIM"]);
    if (flags.is_refurb) facts.push(["Детали", "замена деталей"]);
    const delivery = deal.delivery || {};
    if (delivery.label && delivery.label !== "Не указана") facts.push(["Доставка", delivery.label]);
    if (/обмен|мена\b|бартер/i.test(`${listing.title || ""} ${listing.description || ""}`)) facts.push(["Обмен", "рассматривает"]);
    if (listing.city) facts.push(["Город", listing.city]);
    const factsHtml = facts.length
      ? `<div class="detail-facts">${facts.map(([key, value]) => `<div><small>${escapeHtml(key)}</small><b>${escapeHtml(String(value))}</b></div>`).join("")}</div>`
      : "";
    const planHtml = listing.price
      ? `<div class="detail-plan">
          <span>Купить <b>${money(listing.price)}</b></span><i aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</i>
          <span>Расходы <b>${money(deal.costs)}</b></span><i aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</i>
          <span>Продать <b>${money(deal.resale)}</b></span><i aria-hidden="true">${icon("arrow-right", "ic ic-sm")}</i>
          <span class="${Number(deal.profit) > 0 ? "good" : "bad"}">Доход <b>${money(deal.profit, true)}</b></span>
        </div>`
      : "";
    $("#detail-content").innerHTML = `
      <div class="modal-head">
        <div class="eyebrow small">Разбор объявления</div>
        <button type="button" class="modal-close" data-close="detail-modal" aria-label="Закрыть">${icon("x")}</button>
      </div>
      <div class="detail-hero">
        ${thumb}
        <div class="detail-head-main">
          <span class="tier-badge tier-${escapeHtml(deal.tier)}">${tierLabel}</span>
          <h2>${escapeHtml(deal.config || listing.title || "Объявление")}</h2>
          <div class="detail-sub">${escapeHtml(listing.city || "Город не указан")}${state.lastSource === "demo" ? " · демо-данные" : ""}${deal.risk_level ? ` · риск: ${escapeHtml(({ low: "низкий", medium: "средний", high: "высокий" })[deal.risk_level] || deal.risk_level)}` : ""}</div>
        </div>
        <div class="detail-price"><b>${money(listing.price)}</b><small>цена в объявлении</small></div>
      </div>
      ${factsHtml}
      <div class="detail-metrics">
        <div class="detail-metric"><small>МЕДИАНА РЫНКА</small><b>${money(deal.market_base)}</b></div>
        <div class="detail-metric"><small>С ПОПРАВКАМИ</small><b>${money(deal.adjusted_market)}</b></div>
        <div class="detail-metric"><small>ДОХОД / ROI</small><b style="color:${Number(deal.profit) > 0 ? "var(--lime)" : "var(--red)"}">${money(deal.profit, true)} · ${percent(deal.roi, 1)}</b></div>
      </div>
      ${planHtml}
      <div class="detail-description">${escapeHtml(listing.title || "")}${listing.description ? `\n\n${escapeHtml(listing.description)}` : ""}</div>
      <div class="detail-reasons">
        ${positive.map((item) => `<div class="good">${escapeHtml(item)}</div>`).join("")}
        ${warnings.map((item) => `<div class="warn">${escapeHtml(item)}</div>`).join("")}
        ${deal.skip_reason ? `<div class="warn">${escapeHtml(deal.skip_reason)}</div>` : ""}
        ${!positive.length && !warnings.length && !deal.skip_reason ? "<div>Дополнительных пояснений нет.</div>" : ""}
      </div>
      ${renderDetailTools(deal)}
      <div class="detail-actions">
        <button type="button" class="btn btn-ghost" data-add-journal="${escapeHtml(listing.id)}">${icon("plus", "ic ic-sm")} В мои сделки</button>
        <button type="button" class="btn btn-ghost" data-share-deal="${escapeHtml(listing.id)}">${icon("copy", "ic ic-sm")} Поделиться</button>
        <button type="button" class="btn btn-ghost detail-fav ${favorites.has(dealFavKey(listing.id)) ? "active" : ""}" data-fav-key="${escapeHtml(dealFavKey(listing.id))}" aria-pressed="${favorites.has(dealFavKey(listing.id))}">${icon("heart")} ${favorites.has(dealFavKey(listing.id)) ? "В избранном" : "В избранное"}</button>
        <button type="button" class="btn btn-ghost" data-close="detail-modal">Закрыть</button>
        ${canOpen ? `<a class="btn btn-lime" href="${escapeHtml(listing.url)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : ""}
      </div>`;
    openDialog($("#detail-modal"));
  }

  // --- REVEAL / SCROLL / GLOW ----------------------------------------------
  function setupReveal() {
    const elements = $$(".reveal");
    if (!("IntersectionObserver" in window)) {
      elements.forEach((element) => element.classList.add("in"));
      return;
    }
    const observer = new IntersectionObserver((entries, obs) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          obs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: "0px 0px -32px 0px" });
    elements.forEach((element) => {
      if (element.closest("#results")) return;
      observer.observe(element);
    });
  }

  function setupScrollProgress() {
    const bar = $("#scroll-progress-bar");
    let ticking = false;
    const update = () => {
      ticking = false;
      const scrollable = document.documentElement.scrollHeight - window.innerHeight;
      const progress = scrollable > 0 ? Math.min(1, Math.max(0, window.scrollY / scrollable)) : 0;
      bar.style.width = `${(progress * 100).toFixed(1)}%`;
    };
    window.addEventListener("scroll", () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(update);
      }
    }, { passive: true });
    update();
  }

  // --- СИГНАЛЫ МОНИТОРА -----------------------------------------------------
  function renderAlerts(data) {
    const strip = $("#alerts-strip");
    if (!strip) return;
    const alerts = Array.isArray(data?.alerts) ? data.alerts : [];
    if (!alerts.length) {
      strip.classList.add("hidden");
      return;
    }
    const telegram = Boolean(data.telegram_configured);
    $("#alerts-hint").textContent = telegram
      ? "Telegram подключён — новые сигналы приходят в чат"
      : "Telegram не настроен (добавь токен в .env) — сигналы показаны здесь";
    const seenAlerts = new Set();
    const ordered = [...alerts]
      .sort((a, b) => (a.kind === "HOT" ? 0 : 1) - (b.kind === "HOT" ? 0 : 1))
      .filter((alert) => {
        const key = `${alert.title}|${alert.price}|${alert.city || ""}`;
        if (seenAlerts.has(key)) return false;
        seenAlerts.add(key);
        return true;
      });
    $("#alerts-count").textContent = ordered.length;
    $("#alerts-grid").innerHTML = ordered.slice(0, 6).map((alert) => {
      const hot = alert.kind === "HOT";
      const safeUrl = isSafeListingUrl(alert.url) ? alert.url : "";
      const time = alert.created_at
        ? new Date(alert.created_at).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
        : "";
      return `
        <article class="alert-card ${hot ? "alert-hot" : "alert-check"}">
          <div class="alert-top">
            <span class="alert-kind">${hot ? `${icon("trending-up", "ic ic-sm")} Не упустить` : `${icon("alert", "ic ic-sm")} Проверить`}</span>
            <span class="alert-time">${escapeHtml(time)}</span>
          </div>
          <b class="alert-title">${escapeHtml(alert.title || "Лот")}</b>
          <div class="alert-row"><strong>${money(alert.price)}</strong><span>рынок ${money(alert.market)}</span></div>
          <div class="alert-margin">${money(alert.profit, true)} доход · ROI ${percent(alert.roi, 1)}</div>
          <div class="alert-actions">
            <button type="button" class="alert-search" data-search-alert="${escapeHtml(alert.title || "")}">Показать в поиске</button>
            ${safeUrl ? `<a class="alert-link" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : ""}
          </div>
        </article>`;
    }).join("");
    strip.classList.remove("hidden");
  }

  async function loadAlerts() {
    try {
      const response = await apiFetch("/api/alerts");
      if (!response.ok) return;
      renderAlerts(await response.json());
    } catch {
      /* алерты не критичны для загрузки страницы */
    }
  }

  // --- КАТАЛОГ РЕСЕЛА ------------------------------------------------------
  const CATALOG_PAGE = 24;
  const catalog = {
    models: [], brands: [], total: 0, brand: "", query: "", city: "", shown: CATALOG_PAGE,
    sort: "popular", minPrice: "", maxPrice: "", favoritesOnly: false,
  };
  const proState = { oppLoaded: false, oppLoading: false, compareQuery: "", compareItems: [], compareSelected: new Set(), compareMeta: null };
  let currentDetailId = "";
  let detailPhotos = [];
  let activeViewer = null;
  let catalogRequestId = 0;

  // «Мой город» запоминается отдельно, а переключатель «Только мой город»
  // решает, применять ли его к поиску, каталогу, обмену и топу возможностей.
  function activeCity() {
    return state.onlyCity && state.city ? state.city : "";
  }

  function updateOnlyCityUI() {
    const button = $("#only-city-toggle");
    if (!button) return;
    const active = Boolean(activeCity());
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
    button.title = !state.city
      ? "Сначала выбери свой город в списке рядом"
      : active
        ? `Фильтр включён: только ${state.city}. Нажми, чтобы искать по всем городам.`
        : `Мой город: ${state.city}. Нажми, чтобы искать только по нему.`;
  }

  function syncCitySelects() {
    const shown = activeCity();
    ["#city-select", "#catalog-city"].forEach((selector) => {
      const select = $(selector);
      if (!select) return;
      if (state.city && ![...select.options].some((option) => option.value === state.city)) {
        const option = document.createElement("option");
        option.value = state.city;
        option.textContent = state.city;
        select.appendChild(option);
      }
      select.value = shown;
    });
    updateOnlyCityUI();
  }

  function setCity(city, options = {}) {
    const value = String(city || "").trim().slice(0, 80);
    const previous = state.city;
    state.city = value;
    state.onlyCity = Boolean(value);
    try {
      localStorage.setItem(STORAGE_CITY, value);
      localStorage.setItem(STORAGE_ONLY_CITY, state.onlyCity ? "1" : "0");
    } catch { /* ignore */ }
    // На демо-базе фильтр города почти всегда пуст — сразу переключаем на живой Авито.
    if (value && state.source === "demo" && Number(state.sources.avito) > 0) {
      setSource("avito", { silent: true });
    }
    syncCitySelects();
    updateSourceUI();
    const exCity = $("#ex-city");
    if (exCity && (!exCity.value || exCity.value === previous)) exCity.value = value || exCity.value;
    if (!options.silent) {
      toast(value
        ? `Мой город: ${value}. Ищем только там — каталог, поиск и обмен.`
        : "Показываем все города России. Мой город можно вернуть кнопкой «Только мой город».");
    }
    const oppCity = $("#opp-city");
    if (oppCity) oppCity.textContent = `Город: ${activeCity() || "все города"}`;
    if (!options.skipCatalog) loadCatalog();
    if (isPro()) {
      proState.oppLoaded = false;
      loadOpportunities(true);
      if (proState.compareQuery) runCompare(proState.compareQuery);
    }
  }

  function toggleOnlyCity() {
    if (!state.city) {
      const select = $("#city-select");
      if (select) select.focus();
      toast("Сначала выбери свой город в списке рядом — он запомнится.");
      return;
    }
    state.onlyCity = !state.onlyCity;
    try { localStorage.setItem(STORAGE_ONLY_CITY, state.onlyCity ? "1" : "0"); } catch { /* ignore */ }
    if (state.onlyCity && state.source === "demo" && Number(state.sources.avito) > 0) {
      setSource("avito", { silent: true });
    }
    syncCitySelects();
    updateSourceUI();
    const oppCity = $("#opp-city");
    if (oppCity) oppCity.textContent = `Город: ${activeCity() || "все города"}`;
    toast(state.onlyCity
      ? `Только мой город: ${state.city}.`
      : `Все города России. Мой город (${state.city}) сохранён — включить можно той же кнопкой.`);
    loadCatalog();
    if (isPro()) {
      proState.oppLoaded = false;
      loadOpportunities(true);
      if (proState.compareQuery) runCompare(proState.compareQuery);
    }
  }

  async function loadCatalog() {
    const requestId = ++catalogRequestId;
    const city = activeCity();
    try {
      const query = `limit=2000${city ? `&city=${encodeURIComponent(city)}` : ""}`;
      const response = await apiFetch(`/api/catalog?${query}`);
      if (!response.ok) throw new Error("catalog");
      const data = await response.json();
      if (requestId !== catalogRequestId) return;
      catalog.models = Array.isArray(data.models) ? data.models : [];
      catalog.brands = Array.isArray(data.brands) ? data.brands : [];
      catalog.total = Number(data.total_listings || 0);
      catalog.city = data.city || "";
      if (!city) catalog.totalModels = Number(data.models_total || catalog.models.length || 0);
      updateHeroStats();
      const datalist = $("#compare-models");
      if (datalist) {
        const names = [...new Set(catalog.models.map((model) => model.label.replace(/\s+\d+\s*(GB|TB)$/i, "")))];
        datalist.innerHTML = names.map((name) => `<option value="${escapeHtml(name)}"></option>`).join("");
      }
      renderBrandChips();
      renderCatalog();
    } catch {
      if (requestId === catalogRequestId) $("#catalog-summary").textContent = "Каталог временно недоступен — обнови страницу.";
    }
  }

  function catalogHasActiveFilters() {
    return Boolean(catalog.brand || catalog.query || activeCity() || catalog.minPrice !== "" || catalog.maxPrice !== "" || catalog.favoritesOnly);
  }

  function filteredCatalog() {
    const tokens = catalog.query.toLowerCase().replace(/ё/g, "е").split(/\s+/).filter(Boolean);
    const min = catalog.minPrice !== "" ? Number(catalog.minPrice) : null;
    const max = catalog.maxPrice !== "" ? Number(catalog.maxPrice) : null;
    const list = catalog.models.filter((model) => {
      if (catalog.brand && model.brand !== catalog.brand) return false;
      if (catalog.favoritesOnly && !favorites.has(modelFavKey(model.label))) return false;
      const price = Number(model.median_price || 0);
      const priceFilter = (min !== null && Number.isFinite(min)) || (max !== null && Number.isFinite(max));
      if (priceFilter && model.low_confidence) return false;
      if (min !== null && Number.isFinite(min) && price < min) return false;
      if (max !== null && Number.isFinite(max) && price > max) return false;
      const text = model.label.toLowerCase().replace(/ё/g, "е");
      return tokens.every((token) => text.includes(token));
    });
    const priceKey = (model) => (model.low_confidence ? null : Number(model.median_price || 0));
    const byPrice = (a, b) => {
      const pa = priceKey(a), pb = priceKey(b);
      if (pa === null && pb === null) return 0;
      if (pa === null) return 1;
      if (pb === null) return -1;
      return pa - pb;
    };
    if (catalog.sort === "price_asc") list.sort(byPrice);
    else if (catalog.sort === "price_desc") list.sort((a, b) => byPrice(b, a));
    else if (catalog.sort === "count") list.sort((a, b) => Number(b.count || 0) - Number(a.count || 0));
    else if (catalog.sort === "cities") list.sort((a, b) => Number(b.cities || 0) - Number(a.cities || 0));
    return list;
  }

  function renderBrandChips() {
    const total = catalog.brands.reduce((sum, brand) => sum + Number(brand.count || 0), 0);
    const chips = [{ name: "", count: total, label: "Все" }, ...catalog.brands.map((brand) => ({ name: brand.name, count: brand.count, label: brand.name }))];
    $("#brand-chips").innerHTML = chips.map((chip) => `<button type="button" class="brand-chip ${chip.name === catalog.brand ? "active" : ""}" role="tab" aria-selected="${chip.name === catalog.brand}" data-brand="${escapeHtml(chip.name)}">${escapeHtml(chip.label)} <span>${chip.count}</span></button>`).join("");
  }

  function renderCatalog() {
    const list = filteredCatalog();
    const shown = list.slice(0, catalog.shown);
    const cityLabel = catalog.city ? `город ${catalog.city}` : "все города России";
    if (catalog.city) {
      const cityListings = catalog.models.reduce((sum, model) => sum + Number(model.count || 0), 0);
      $("#catalog-summary").textContent = `Город ${catalog.city}: моделей ${list.length} из ${catalog.models.length} · объявлений ${cityListings}`;
    } else {
      $("#catalog-summary").textContent = `Моделей: ${list.length} из ${catalog.models.length} · объявлений в базе: ${catalog.total} · ${cityLabel}`;
    }
    $("#catalog-grid").innerHTML = shown.map(renderCatalogCard).join("");
    const empty = list.length === 0;
    $("#catalog-empty").classList.toggle("hidden", !empty);
    if (empty) {
      const hasFilters = catalogHasActiveFilters();
      const cityNow = activeCity();
      $("#catalog-empty-title").textContent = cityNow ? `В городе ${cityNow} ничего не нашлось` : "Ничего не нашли";
      $("#catalog-empty-text").textContent = hasFilters
        ? (cityNow ? "Попробуй сбросить город, цену или бренд — в других городах России эта модель точно есть." : "Попробуй изменить цену, бренд или запрос — например, «x300» или «redmi».")
        : "Попробуй короче: например, «x300» или «redmi».";
    }
    $("#catalog-reset").classList.toggle("hidden", !catalogHasActiveFilters());
    const favCount = catalog.models.reduce((sum, model) => sum + (favorites.has(modelFavKey(model.label)) ? 1 : 0), 0);
    const favToggle = $("#catalog-fav-toggle");
    if (favToggle) {
      favToggle.classList.toggle("active", catalog.favoritesOnly);
      favToggle.setAttribute("aria-pressed", String(catalog.favoritesOnly));
    }
    const favCountEl = $("#catalog-fav-count");
    if (favCountEl) favCountEl.textContent = String(catalog.favoritesOnly ? list.length : favCount);
    $("#catalog-more-wrap").classList.toggle("hidden", list.length <= shown.length);
  }

  function renderCatalogCard(model, index) {
    const image = configImage(model.label);
    const avitoPhoto = avitoPhotoUrl(model.photo);
    const thumb = avitoPhoto
      ? `<div class="cat-thumb photo has-photo"><span class="generic-phone"></span>${photoImgHtml(avitoPhoto, model.label)}</div>`
      : image
        ? `<div class="cat-thumb ${image.photo ? "photo" : ""}"><img src="${image.src}" alt="${escapeHtml(model.label)}" loading="lazy" decoding="async" draggable="false" /></div>`
        : '<div class="cat-thumb"><span class="generic-phone"></span></div>';
    const storage = model.storage_gb >= 1024 ? `${model.storage_gb / 1024} TB` : `${model.storage_gb} GB`;
    const count = `${model.count} ${plural(model.count, "объявление", "объявления", "объявлений")}`;
    const cities = `${model.cities} ${plural(model.cities, "город", "города", "городов")}`;
    const label = escapeHtml(model.label);
    const name = escapeHtml(model.label.replace(/\s+\d+\s*(GB|TB)$/i, ""));
    const cheapest = model.min_price && model.min_price >= model.median_price * 0.3 ? `<span>от ${money(model.min_price)}</span>` : "";
    const favKey = modelFavKey(model.label);
    const favorite = favorites.has(favKey);
    return `<article class="cat-card" style="--d:${Math.min(index * 20, 240)}ms">
      <button type="button" class="cat-fav-btn ${favorite ? "active" : ""}" data-fav-key="${escapeHtml(favKey)}" aria-pressed="${favorite}" aria-label="${favorite ? "Убрать модель из избранного" : "Добавить модель в избранное"}" title="${favorite ? "Убрать из избранного" : "В избранное"}">${icon("heart")}</button>
      ${thumb}
      <div class="cat-brand">${escapeHtml(model.brand)} · ${storage}</div>
      <h3>${name}</h3>
      <div class="cat-price">${model.low_confidence ? '<b class="cat-price-na">мало данных</b><span>цена по запросу</span>' : `<b>${money(model.median_price)}</b>${cheapest}`}</div>
      <div class="cat-meta">${count} · ${cities}</div>
      <div class="cat-actions">
        <button type="button" class="cat-search" data-cat-search="${label}">Найти лоты</button>
        <button type="button" class="cat-exchange" data-cat-exchange="${label}" title="Хочу получить на обмен" aria-label="Хочу получить на обмен">${icon("repeat", "ic ic-sm")}</button>
        <button type="button" class="cat-compare" data-cat-compare="${label}" title="Сравнить варианты (по подписке)" aria-label="Сравнить варианты (по подписке)">${icon("compare", "ic ic-sm")}</button>
        ${model.model3d ? `<button type="button" class="cat-3d" data-model3d="${escapeHtml(model.model3d)}" data-model-title="${label}">3D</button>` : ""}
      </div>
    </article>`;
  }

  function searchCatalogModel(label) {
    if (!setSource("avito", { silent: true })) return;
    $("#search-input").value = label;
    updateClearButton();
    runSearch(label);
  }

  function wantOnExchange(label) {
    if (label) $("#ex-wanted").value = label;
    const details = $("#exchange-details");
    if (details) details.open = true;
    $("#exchange").scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => $("#ex-give").focus({ preventScroll: true }), 420);
  }

  function closeViewer() {
    if (activeViewer) {
      activeViewer.dispose();
      activeViewer = null;
    }
    $("#viewer-stage").innerHTML = "";
  }

  async function openViewer(modelUrl, title) {
    const stage = $("#viewer-stage");
    $("#viewer-title").innerHTML = `${escapeHtml(title)}<span>.</span>`;
    $("#viewer-note").textContent = "";
    closeViewer();
    stage.innerHTML = '<div class="viewer-loading">Загружаем 3D-модель…</div>';
    openDialog($("#viewer-modal"));
    try {
      const { createViewer } = await import("/viewer3d.js");
      if (!$("#viewer-modal").open) return;
      activeViewer = createViewer(stage, modelUrl, (status) => {
        const loading = stage.querySelector(".viewer-loading");
        if (status === "ready") {
          loading?.remove();
          $("#viewer-note").textContent = "модель загружена";
        } else if (loading) {
          loading.textContent = "Не удалось загрузить 3D-модель. Попробуй позже.";
        }
      });
    } catch {
      stage.innerHTML = '<div class="viewer-loading">3D-просмотр недоступен в этом браузере.</div>';
    }
  }

  // --- PRO-ИНСТРУМЕНТЫ: сравнение вариантов и топ возможностей --------------
  function isPro() {
    return Boolean(state.usage?.subscribed);
  }

  function handleProGate(data) {
    if (data?.usage) state.usage = data.usage;
    renderUsage();
    updatePaywall();
    renderProfile();
    openPaywall(data?.message || "Инструмент доступен по подписке FlipScope.");
  }

  function renderProTools() {
    const compareCard = $("#compare-card");
    const oppCard = $("#opp-card");
    if (!compareCard || !oppCard) return;
    const pro = isPro();
    compareCard.classList.toggle("is-locked", !pro);
    oppCard.classList.toggle("is-locked", !pro);
    $("#compare-locked")?.classList.toggle("hidden", pro);
    $("#compare-body")?.classList.toggle("hidden", !pro);
    $("#opp-locked")?.classList.toggle("hidden", pro);
    $("#opp-body")?.classList.toggle("hidden", !pro);
    $("#compare-lock")?.classList.toggle("hidden", pro);
    $("#opp-lock")?.classList.toggle("hidden", pro);
    const status = $("#pro-status");
    if (status) {
      status.classList.toggle("is-pro", pro);
      status.textContent = pro
        ? (state.usage?.account?.login ? `Подписка активна · ${state.usage.account.login}` : "Подписка активна — инструменты открыты")
        : state.usage?.revoked ? "Подписка отозвана — инструменты недоступны" : "Доступно по подписке";
    }
    const cityLabel = $("#opp-city");
    if (cityLabel) cityLabel.textContent = `Город: ${activeCity() || "все города"}`;
    if (pro) {
      if (!proState.oppLoaded) loadOpportunities(false);
    } else {
      proState.oppLoaded = false;
      proState.oppLoading = false;
      const list = $("#opp-list");
      if (list) list.innerHTML = "";
    }
  }

  function shortThumb(item, cls = "cmp-thumb") {
    const photo = avitoPhotoUrl(item.photo);
    if (photo) return `<div class="${cls} has-photo"><span class="generic-phone"></span>${photoImgHtml(photo, item.config || item.title || "Телефон")}</div>`;
    const image = configImage(item.config);
    if (image) return `<div class="${cls}"><img src="${image.src}" alt="${escapeHtml(item.config || "Смартфон")}" loading="lazy" decoding="async" draggable="false" /></div>`;
    return `<div class="${cls}"><span class="generic-phone"></span></div>`;
  }

  function sellerText(item) {
    const bits = [];
    if (item.seller_rating !== null && item.seller_rating !== undefined) bits.push(`${Number(item.seller_rating).toFixed(1)} ★`);
    if (item.seller_reviews !== null && item.seller_reviews !== undefined) bits.push(`${item.seller_reviews} отз.`);
    return bits.length ? bits.join(" · ") : "нет данных";
  }

  async function loadOpportunities(force = false) {
    if (!isPro()) return;
    if (proState.oppLoading) return;
    if (proState.oppLoaded && !force) return;
    proState.oppLoading = true;
    const list = $("#opp-list");
    if (list) list.innerHTML = '<div class="opp-empty">Считаем лучшие возможности…</div>';
    try {
      const params = new URLSearchParams();
      params.set("limit", "9");
      if (activeCity()) params.set("city", activeCity());
      const budget = $("#opp-budget")?.value || "";
      if (budget) params.set("max_price", budget);
      const response = await apiFetch(`/api/opportunities?${params.toString()}`);
      const data = await response.json().catch(() => ({}));
      if (response.status === 403) {
        // Если пользователь уже вышел из аккаунта, пока запрос был в пути, не открываем
        // окно подписки поверх формы входа/регистрации.
        if (isPro()) handleProGate(data);
        return;
      }
      if (!response.ok) throw new Error(data.error || "Не удалось загрузить возможности");
      proState.oppLoaded = true;
      renderOpportunities(data);
    } catch (error) {
      proState.oppLoaded = false;
      if (list) list.innerHTML = `<div class="opp-empty">${escapeHtml(error.message || "Не удалось загрузить возможности")}</div>`;
    } finally {
      proState.oppLoading = false;
    }
  }

  function renderOpportunities(data) {
    const list = $("#opp-list");
    if (!list) return;
    const items = Array.isArray(data.items) ? data.items : [];
    if (!items.length) {
      list.innerHTML = '<div class="opp-empty">Под выбранные фильтры пока нет выгодных лотов. Попробуй другой бюджет или сбрось город.</div>';
      return;
    }
    list.innerHTML = items.map((item, index) => {
      const url = isSafeListingUrl(item.url) ? item.url : "";
      const delivery = item.delivery || {};
      const tags = [];
      if (delivery.available) tags.push(`<span class="tag good">${escapeHtml(delivery.avito ? "Авито Доставка" : "доставка")}</span>`);
      if (delivery.pickup && !delivery.available) tags.push('<span class="tag">самовывоз</span>');
      if (item.condition) tags.push(`<span class="tag">${escapeHtml(String(item.condition).slice(0, 18))}</span>`);
      if (item.seller_rating !== null && item.seller_rating !== undefined) tags.push(`<span class="tag">${Number(item.seller_rating).toFixed(1)} ★${item.seller_reviews !== null && item.seller_reviews !== undefined ? ` · ${item.seller_reviews} отз.` : ""}</span>`);
      const market = item.market ? `рынок ${money(item.market)}${item.savings_pct !== null && item.savings_pct !== undefined ? ` (−${item.savings_pct}%)` : ""}` : "";
      const roi = item.roi !== null && item.roi !== undefined ? `ROI ${percent(item.roi, 0)}` : "";
      return `<article class="opp-card tier-${escapeHtml(item.tier || "SKIP")}" style="animation-delay:${Math.min(index * 40, 280)}ms">
        ${shortThumb(item)}
        <div class="opp-main">
          <div class="opp-title">${escapeHtml(item.config || item.title || "Лот")}</div>
          <div class="opp-sub">${escapeHtml([item.city, market].filter(Boolean).join(" · "))}</div>
          <div class="opp-tags">${tags.join("")}</div>
          ${url ? `<a class="opp-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : ""}
        </div>
        <div class="opp-nums">
          <b>${money(item.price)}</b>
          <strong>${money(item.profit, true)} доход</strong>
          <small>${roi}${item.invested ? ` · вложить ${money(item.invested)}` : ""}</small>
        </div>
      </article>`;
    }).join("");
  }

  async function runCompare(rawQuery) {
    if (!isPro()) {
      openPaywall();
      return;
    }
    const query = String(rawQuery ?? $("#compare-query").value).trim().slice(0, 120);
    if (!query) {
      toast("Укажи модель телефона, например Galaxy S25 Ultra.");
      return;
    }
    const hint = $("#compare-hint");
    const pick = $("#compare-pick");
    const wrap = $("#compare-table-wrap");
    hint.textContent = "Ищем варианты…";
    pick.innerHTML = "";
    wrap.classList.add("hidden");
    try {
      const response = await apiFetch("/api/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, city: activeCity() || "" }),
      });
      const data = await response.json().catch(() => ({}));
      if (response.status === 403) {
        if (isPro()) handleProGate(data);
        return;
      }
      if (!response.ok) throw new Error(data.error || "Не удалось сравнить варианты");
      proState.compareQuery = query;
      proState.compareMeta = { query, city: data.city || "", total: Number(data.total || 0) };
      proState.compareItems = Array.isArray(data.items) ? data.items : [];
      proState.compareSelected = new Set(proState.compareItems.slice(0, Math.min(3, proState.compareItems.length)).map((item) => item.id));
      if (!proState.compareItems.length) {
        hint.textContent = `По запросу «${query}»${activeCity() ? ` в городе ${activeCity()}` : ""} ничего не нашлось. Попробуй другое название модели или сбрось город.`;
        return;
      }
      renderCompare();
    } catch (error) {
      hint.textContent = error.message || "Не удалось сравнить варианты";
    }
  }

  function renderCompare() {
    const pick = $("#compare-pick");
    const wrap = $("#compare-table-wrap");
    const table = $("#compare-table");
    const hint = $("#compare-hint");
    const items = proState.compareItems;
    const selectedIds = proState.compareSelected;
    if (!items.length) {
      pick.innerHTML = "";
      wrap.classList.add("hidden");
      return;
    }
    pick.innerHTML = items.map((item) => {
      const selected = selectedIds.has(item.id);
      const tier = item.tier || "SKIP";
      const badge = tier !== "SKIP" ? `<span class="tier-badge tier-${escapeHtml(tier)}">${TIER_LABEL[tier] || tier}</span>` : '<span class="tag">лот из базы</span>';
      const delivery = item.delivery || {};
      const deliveryText = delivery.label && delivery.label !== "Не указана" ? delivery.label : "доставка не указана";
      const profit = item.profit;
      const profitHtml = profit !== null && profit !== undefined
        ? `<div class="cmp-cand-profit ${Number(profit) < 0 ? "negative" : ""}">${money(profit, true)} доход${item.roi !== null && item.roi !== undefined ? ` · ROI ${percent(item.roi, 0)}` : ""}</div>`
        : "";
      return `<button type="button" class="cmp-cand ${selected ? "is-selected" : ""}" data-compare-id="${escapeHtml(item.id)}" aria-pressed="${selected}">
        ${shortThumb(item)}
        <div class="cmp-cand-body">
          <div class="cmp-cand-top">${badge}<b>${money(item.price)}</b></div>
          <div class="cmp-cand-title">${escapeHtml(item.config || item.title || "Лот")}</div>
          <div class="cmp-cand-meta">${escapeHtml([item.city, item.condition, deliveryText].filter(Boolean).join(" · "))}</div>
          <div class="cmp-cand-meta">${item.market ? `рынок ${money(item.market)} · ` : ""}${escapeHtml("продавец " + sellerText(item))}</div>
          ${profitHtml}
        </div>
      </button>`;
    }).join("");
    const selected = items.filter((item) => selectedIds.has(item.id));
    const meta = proState.compareMeta;
    const metaText = meta ? `Найдено ${meta.total} ${plural(meta.total, "вариант", "варианта", "вариантов")}${meta.city ? ` · город ${meta.city}` : ""}.` : "";
    if (selected.length < 2) {
      wrap.classList.add("hidden");
      hint.textContent = `${metaText} Отметь ${selected.length === 0 ? "2–4 варианта" : "ещё один вариант"}, чтобы построить таблицу сравнения.`;
      return;
    }
    hint.textContent = `${metaText} Сравниваем ${selected.length} из 4 — нажми на карточку, чтобы изменить выбор.`;
    table.innerHTML = buildCompareTable(selected);
    wrap.classList.remove("hidden");
  }

  function buildCompareTable(selected) {
    const prices = selected.map((item) => Number(item.price || 0));
    const minPrice = Math.min(...prices);
    const maxProfit = Math.max(...selected.map((item) => (item.profit === null || item.profit === undefined ? -Infinity : Number(item.profit))));
    const maxRoi = Math.max(...selected.map((item) => (item.roi === null || item.roi === undefined ? -Infinity : Number(item.roi))));
    const maxBattery = Math.max(...selected.map((item) => Number(item.battery_pct ?? -1)));
    const head = `<thead><tr><th>Сравнение</th>${selected.map((item) => `<th><div class="cmp-head">${shortThumb(item, "cmp-head-thumb")}<div><b>${escapeHtml(item.config || item.title || "Лот")}</b><small>${escapeHtml([item.city, item.condition].filter(Boolean).join(" · "))}</small></div></div></th>`).join("")}</tr></thead>`;
    const cell = (content, cls = "") => `<td class="${cls}">${content}</td>`;
    const row = (label, cells) => `<tr><td>${label}</td>${cells.join("")}</tr>`;
    const rows = [];
    rows.push(row("Цена", selected.map((item) => {
      const price = Number(item.price || 0);
      const diff = price - minPrice;
      const note = diff === 0 ? "<small>самый дешёвый</small>" : `<small>+${money(diff)} к самому дешёвому</small>`;
      return cell(money(price) + note, diff === 0 ? "best" : "");
    })));
    rows.push(row("Рынок", selected.map((item) => cell(item.market ? money(item.market) : "—"))));
    rows.push(row("Ниже рынка", selected.map((item) => cell(item.savings_pct !== null && item.savings_pct !== undefined ? `${item.savings_pct > 0 ? "−" : "+"}${Math.abs(item.savings_pct)}%` : "—", Number(item.savings_pct) >= 20 ? "best" : ""))));
    rows.push(row("Доход", selected.map((item) => cell(item.profit !== null && item.profit !== undefined ? money(item.profit, true) : "—", item.profit !== null && item.profit !== undefined && Number(item.profit) === maxProfit && maxProfit > 0 ? "best" : ""))));
    rows.push(row("ROI", selected.map((item) => cell(item.roi !== null && item.roi !== undefined ? percent(item.roi, 1) : "—", item.roi !== null && item.roi !== undefined && Number(item.roi) === maxRoi && maxRoi > 0 ? "best" : ""))));
    rows.push(row("Вложить всего", selected.map((item) => cell(money(item.invested)))));
    rows.push(row("Состояние", selected.map((item) => cell(escapeHtml(item.condition || "—")))));
    rows.push(row("Доставка", selected.map((item) => {
      const delivery = item.delivery || {};
      return cell(escapeHtml(delivery.label || "Не указана"), delivery.avito ? "best" : delivery.available ? "good" : "");
    })));
    rows.push(row("Продавец", selected.map((item) => {
      const good = Number(item.seller_reviews ?? 0) >= 5 && Number(item.seller_rating ?? 0) >= 4.5;
      return cell(escapeHtml(sellerText(item)), good ? "best" : "");
    })));
    rows.push(row("АКБ", selected.map((item) => cell(item.battery_pct ? `${Number(item.battery_pct)}%` : "—", item.battery_pct && Number(item.battery_pct) === maxBattery ? "best" : ""))));
    rows.push(row("Комплект", selected.map((item) => cell(item.has_box ? "есть коробка/комплект" : "—"))));
    rows.push(row("SIM", selected.map((item) => cell(item.is_esim_only ? "только eSIM" : "обычная SIM"))));
    rows.push(row("Риск", selected.map((item) => {
      const risk = item.risk_level === "high" ? "высокий" : item.risk_level === "medium" ? "средний" : "низкий";
      if (item.tier === "SKIP") {
        const note = String(item.skip_reason || "низкий доход или мало данных для оценки").slice(0, 72);
        return cell(`${escapeHtml(TIER_LABEL.SKIP || "Пропуск")}<small>${escapeHtml(note)}</small>`);
      }
      return cell(`${escapeHtml(TIER_LABEL[item.tier] || item.tier || "—")}<small>риск: ${escapeHtml(risk)}</small>`);
    })));
    rows.push(row("Объявление", selected.map((item) => {
      const url = isSafeListingUrl(item.url) ? item.url : "";
      return cell(url ? `<a class="cmp-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : "—");
    })));
    return head + `<tbody>${rows.join("")}</tbody>`;
  }

  const CHECKLIST_ITEMS = [
    ["imei", "IMEI/серийник совпадает с коробкой и системой"],
    ["account", "iCloud / Google-аккаунт снят, телефон не заблокирован"],
    ["network", "SIM и eSIM работают, сеть и звонки есть"],
    ["screen", "Экран без битых пикселей, полос и пятен"],
    ["cameras", "Камеры, вспышка и Face ID / сканер работают"],
    ["battery", "АКБ держит заряд, износ не критичный"],
    ["body", "Корпус без критичных вмятин и следов влаги"],
    ["kit", "Комплект: зарядка, коробка, чек — как в объявлении"],
  ];
  const CHECKLIST_STORAGE = "flipscope.checklists.v1";

  function readChecklists() {
    try {
      const raw = JSON.parse(localStorage.getItem(CHECKLIST_STORAGE) || "{}");
      return raw && typeof raw === "object" ? raw : {};
    } catch {
      return {};
    }
  }

  function saveChecklists(data) {
    try { localStorage.setItem(CHECKLIST_STORAGE, JSON.stringify(data)); } catch { /* ignore */ }
  }

  function haggleMessage(deal) {
    const listing = deal.listing || {};
    const config = deal.config || listing.title || "телефон";
    const price = Math.max(0, Number(listing.price || 0));
    const offer = price > 1000 ? Math.max(500, Math.round((price * 0.93) / 500) * 500) : price;
    const market = deal.adjusted_market || deal.market_base;
    const marketPart = market && market > price ? ` По рынку похожие сейчас около ${money(market)}.` : "";
    return `Здравствуйте! Интересует ${config} за ${money(price)}.${marketPart} Готов забрать сегодня и проверить на месте, если IMEI и аккаунт чистые, всё как в объявлении. Рассмотрю ${money(offer)} при быстрой сделке?`;
  }

  function renderDetailTools(deal) {
    const id = String(deal.listing?.id || "deal");
    if (!isPro()) {
      return `<div class="detail-locked">
        <div><b>Чек-лист осмотра и сообщение для торга — ${icon("lock", "ic ic-sm")} по подписке</b><span>Отмечай проверки при встрече, сохраняй заметки по лоту и копируй готовое сообщение продавцу с аргументом по цене.</span></div>
        <button type="button" class="btn btn-lime" data-open-paywall>Открыть по подписке</button>
      </div>`;
    }
    const stored = readChecklists()[id] || {};
    const checks = stored.checks && typeof stored.checks === "object" ? stored.checks : {};
    const done = CHECKLIST_ITEMS.filter(([key]) => Boolean(checks[key])).length;
    const items = CHECKLIST_ITEMS.map(([key, label]) => `<label class="checklist-item"><input type="checkbox" data-checklist-item="${key}" ${checks[key] ? "checked" : ""} /><span>${escapeHtml(label)}</span></label>`).join("");
    return `<div class="detail-tools" data-detail-tools="${escapeHtml(id)}">
      <div class="detail-tools-head"><b>Чек-лист осмотра при встрече</b><span id="checklist-progress">Проверено ${done} из ${CHECKLIST_ITEMS.length}</span></div>
      <div class="checklist-grid">${items}</div>
      <textarea class="checklist-note" data-checklist-note maxlength="600" placeholder="Заметка по лоту: что проверить, что сказал продавец, до какой цены торговаться…">${escapeHtml(stored.note || "")}</textarea>
      <div class="detail-tools-actions">
        <small>Чек-лист и заметка сохраняются в этом браузере</small>
        <button type="button" class="btn btn-ghost btn-sm" data-copy-haggle="${escapeHtml(haggleMessage(deal))}">Скопировать сообщение для торга</button>
      </div>
    </div>`;
  }

  // --- ЛАЙТБОКС ФОТО (просмотр без перехода на Авито) -----------------------
  function renderLightbox() {
    const { photos, index, alt } = lightbox;
    const image = $("#lightbox-img");
    if (!image || !photos.length) return;
    image.src = photos[index];
    image.alt = alt || "Фото объявления";
    $("#lightbox-counter").textContent = `${index + 1} / ${photos.length}`;
    const multiple = photos.length > 1;
    $("#lightbox-prev").classList.toggle("hidden", !multiple);
    $("#lightbox-next").classList.toggle("hidden", !multiple);
    $("#lightbox-thumbs").innerHTML = photos.map((url, i) => `<button type="button" class="lightbox-thumb ${i === index ? "active" : ""}" data-lightbox-index="${i}" aria-label="Фото ${i + 1}"><img src="${escapeHtml(url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" draggable="false" /></button>`).join("");
  }

  function openLightbox(photos, index = 0, alt = "") {
    const list = (Array.isArray(photos) ? photos : []).map(avitoPhotoUrl).filter(Boolean);
    if (!list.length) return;
    lightbox.photos = list;
    lightbox.index = Math.max(0, Math.min(Number(index) || 0, list.length - 1));
    lightbox.alt = alt || "Фото объявления";
    renderLightbox();
    const box = $("#lightbox");
    box.classList.remove("hidden");
    // Лайтбокс — тоже <dialog>: showModal() поднимает его в верхний слой поверх карточки лота.
    if (typeof box.showModal === "function") {
      if (!box.open) box.showModal();
    } else {
      box.setAttribute("open", "");
    }
    document.body.classList.add("lightbox-open");
    $("#lightbox-close").focus({ preventScroll: true });
  }

  function closeLightbox() {
    const box = $("#lightbox");
    if (box) {
      if (box.open && typeof box.close === "function") box.close();
      else box.removeAttribute("open");
      box.classList.add("hidden");
    }
    document.body.classList.remove("lightbox-open");
  }

  function stepLightbox(delta) {
    const count = lightbox.photos.length;
    if (count < 2) return;
    lightbox.index = (lightbox.index + delta + count) % count;
    renderLightbox();
  }

  // --- РАЗДЕЛ ОБМЕН ---------------------------------------------------------
  async function loadCities() {
    try {
      const response = await apiFetch("/api/cities");
      if (!response.ok) return;
      const data = await response.json();
      const cities = Array.isArray(data.cities) ? data.cities : [];
      state.totalCities = Number(data.total || cities.length || 0);
      updateHeroStats();
      const list = $("#city-options");
      if (list) list.innerHTML = cities.map((city) => `<option value="${escapeHtml(city)}"></option>`).join("");
      const optionsHtml = ['<option value="">Все города</option>', ...cities.map((city) => `<option value="${escapeHtml(city)}">${escapeHtml(city)}</option>`)].join("");
      ["#city-select", "#catalog-city"].forEach((selector) => {
        const select = $(selector);
        if (select) select.innerHTML = optionsHtml;
      });
      syncCitySelects();
      const input = $("#ex-city");
      if (input && !input.value) {
        let saved = "";
        try { saved = localStorage.getItem("flipscope.exchangeCity") || ""; } catch { /* ignore */ }
        input.value = saved || state.city || (cities.includes("Москва") ? "Москва" : (cities[0] || ""));
      }
    } catch {
      /* автодополнение города не критично */
    }
  }

  function renderExchangeOffer(offer, index) {
    const tier = offer.tier || "SKIP";
    const tierBadge = ["HOT", "CHECK", "WATCH", "RISK"].includes(tier)
      ? `<span class="tier-badge tier-${escapeHtml(tier)}">${TIER_LABEL[tier] || tier}</span>`
      : "";
    const exchangeBadge = offer.exchange_ready ? '<span class="ex-badge">Готов к обмену</span>' : "";
    const safeUrl = isSafeListingUrl(offer.url) ? offer.url : "";
    let topup = "";
    if (offer.topup !== null && offer.topup !== undefined) {
      const value = Number(offer.topup);
      if (value > 0) topup = `<div class="ex-topup">Доплата с твоей стороны ≈ ${money(value)}</div>`;
      else if (value < 0) topup = `<div class="ex-topup seller">Продавец может доплатить тебе ≈ ${money(-value)}</div>`;
      else topup = '<div class="ex-topup">Ровный обмен</div>';
    }
    const rating = offer.seller_rating !== null && offer.seller_rating !== undefined ? `${Number(offer.seller_rating).toFixed(1)} ★` : "";
    const reviews = offer.seller_reviews !== null && offer.seller_reviews !== undefined ? `${offer.seller_reviews} отз.` : "";
    const seller = [rating, reviews].filter(Boolean).join(" · ");
    const description = String(offer.description || "").trim();
    const photo = avitoPhotoUrl(offer.photo);
    const image = configImage(offer.config);
    const media = photo
      ? `<div class="ex-offer-media has-photo"><span class="generic-phone"></span>${photoImgHtml(photo, offer.config || offer.title || "Телефон")}</div>`
      : image
        ? `<div class="ex-offer-media ${image.photo ? "photo" : ""}"><img src="${image.src}" alt="${escapeHtml(offer.config || "Смартфон")}" loading="lazy" decoding="async" draggable="false" /></div>`
        : `<div class="ex-offer-media"><span class="generic-phone"></span></div>`;
    return `<article class="ex-offer" style="animation-delay:${Math.min(index * 45, 260)}ms">
      <div class="ex-offer-main">
        ${media}
        <div class="ex-offer-info">
          <div class="ex-offer-top">${exchangeBadge}${tierBadge}${offer.condition ? `<span class="ex-cond">${escapeHtml(offer.condition)}</span>` : ""}</div>
          <h4>${escapeHtml(offer.config || offer.title || "Телефон")}</h4>
          <div class="ex-price-row"><b>${money(offer.price)}</b>${offer.market ? `<span>рынок ${money(offer.market)}</span>` : ""}</div>
        </div>
      </div>
      ${topup}
      ${description ? `<p class="ex-desc">${escapeHtml(description)}</p>` : ""}
      <div class="ex-meta">${escapeHtml(offer.city || "")}${seller ? ` · продавец ${escapeHtml(seller)}` : ""}</div>
      <div class="ex-actions">${safeUrl ? `<a class="ex-link" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : ""}</div>
    </article>`;
  }

  function renderExchangeResults(data) {
    const box = $("#exchange-results");
    const offers = Array.isArray(data.offers) ? data.offers : [];
    const my = data.my || {};
    const city = data.city || "";
    const summary = [];
    if (my.estimated_value) {
      summary.push(`<span class="ex-pill">Твой телефон: <b>${escapeHtml(my.config || my.title || "")}</b> · ${escapeHtml(data.condition || "")} ≈ <b>${money(my.estimated_value)}</b></span>`);
    } else {
      summary.push(`<span class="ex-pill">Твой телефон: <b>${escapeHtml(my.title || "")}</b> · оценка недоступна</span>`);
    }
    summary.push(`<span class="ex-pill">Хочу: <b>${escapeHtml(data.wanted || "")}</b></span>`);
    summary.push(`<span class="ex-pill lime">${escapeHtml(city)} · найдено ${Number(data.total_city || 0)}</span>`);
    let html = `<div class="ex-summary">${summary.join("")}</div>`;
    if (!my.estimated_value) {
      html += '<div class="ex-empty" style="margin-bottom:9px;padding:10px 12px;">Оценка твоего телефона пока недоступна: в базе мало похожих объявлений. Подходящие варианты по желаемой модели показаны ниже.</div>';
    }
    if (!offers.length) {
      const other = Number(data.other_cities || 0);
      html += `<div class="ex-empty"><b>В городе «${escapeHtml(city)}» пока нет подходящих предложений</b>Попробуй изменить название желаемого телефона (например, без указания памяти) или выбрать другой город.${other > 0 ? ` Похожие лоты есть в других городах: ${other}.` : ""}</div>`;
    } else {
      html += `<div class="ex-offers">${offers.map(renderExchangeOffer).join("")}</div>`;
      if (Number(data.total_city || 0) > offers.length) {
        html += `<div class="ex-price-note" style="margin-top:8px;">Показаны первые ${offers.length} из ${data.total_city} — уточни запрос, чтобы сузить выборку.</div>`;
      }
    }
    box.innerHTML = html;
    box.classList.remove("hidden");
  }

  async function handleExchange(event) {
    event.preventDefault();
    const give = $("#ex-give").value.trim();
    const wanted = $("#ex-wanted").value.trim();
    const city = $("#ex-city").value.trim();
    const condition = $("#ex-condition").value;
    if (!give || !wanted || !city) {
      toast("Заполни: свой телефон, желаемый телефон и город.");
      return;
    }
    const button = $("#exchange-submit");
    const box = $("#exchange-results");
    button.classList.add("is-loading");
    button.innerHTML = "Ищем обмен…";
    box.classList.remove("hidden");
    box.innerHTML = '<div class="ex-empty">Ищем подходящие предложения в твоём городе…</div>';
    try {
      const response = await apiFetch("/api/exchange", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ my_title: give, condition, wanted, city }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось подобрать обмен");
      try { localStorage.setItem("flipscope.exchangeCity", city); } catch { /* ignore */ }
      renderExchangeResults(data);
    } catch (error) {
      box.innerHTML = `<div class="ex-empty"><b>Не удалось найти обмен</b>${escapeHtml(error.message || "Попробуй ещё раз")}</div>`;
      toast(error.message || "Не удалось найти обмен");
    } finally {
      button.classList.remove("is-loading");
      button.innerHTML = `Найти обмен <b aria-hidden="true">${icon("repeat", "ic ic-sm")}</b>`;
    }
  }

  // --- ЗАГРУЗКА ПОЛЬЗОВАТЕЛЯ ------------------------------------------------
  // --- КАБИНЕТ: МОИ СДЕЛКИ И НАБЛЮДЕНИЕ --------------------------------------
  const JOURNAL_STATUS_LABEL = { bought: "Купил", repair: "В ремонте", selling: "Продаю", sold: "Продан", canceled: "Отменена" };

  function isLoggedIn() {
    return Boolean(state.usage?.account?.login);
  }

  function journalDate(value) {
    if (!value) return "";
    try { return new Date(value).toLocaleDateString("ru-RU", { day: "numeric", month: "short" }); } catch { return ""; }
  }

  function renderJournal() {
    const summary = cabinet.summary || {};
    const setText = (id, value) => { const el = $(id); if (el) el.textContent = value; };
    setText("#js-active", String(summary.active ?? 0));
    setText("#js-sold", String(summary.sold ?? 0));
    const profit = Number(summary.profit_total || 0);
    const profitEl = $("#js-profit");
    if (profitEl) {
      profitEl.textContent = money(profit, true);
      profitEl.classList.toggle("bad", profit < 0);
      profitEl.classList.toggle("good", profit >= 0);
    }
    setText("#js-invested", money(summary.invested ?? 0));
    const list = $("#journal-list");
    const empty = $("#journal-empty");
    const items = cabinet.deals || [];
    if (!list || !empty) return;
    if (!items.length) {
      list.innerHTML = "";
      empty.classList.remove("hidden");
    } else {
      empty.classList.add("hidden");
      list.innerHTML = items.map((item) => {
        const status = JOURNAL_STATUS_LABEL[item.status] ? item.status : "bought";
        let profitHtml = "";
        if (item.profit === null || item.profit === undefined) {
          if (item.status !== "sold" && item.sell_price !== null && item.sell_price !== undefined) profitHtml = `<span>План продажи: <b>${money(item.sell_price)}</b></span>`;
        } else {
          profitHtml = `<span class="j-profit ${item.profit < 0 ? "bad" : ""}">${item.profit >= 0 ? "Прибыль" : "Убыток"}: ${money(item.profit, true)}${item.roi !== null && item.roi !== undefined ? ` · ROI ${percent(item.roi, 0)}` : ""}</span>`;
        }
        const meta = [item.city ? escapeHtml(item.city) : "", journalDate(item.created_at)].filter(Boolean).join(" · ");
        return `<article class="journal-item">
          <div class="journal-item-top">
            <b>${escapeHtml(item.title)}</b>
            <span class="journal-status st-${escapeHtml(status)}">${escapeHtml(JOURNAL_STATUS_LABEL[status])}</span>
          </div>
          <div class="journal-item-nums">
            <span>Купил: <b>${money(item.buy_price)}</b></span>
            <span>Расходы: <b>${money(item.extra_costs)}</b></span>
            ${item.sell_price !== null && item.sell_price !== undefined ? `<span>Продал: <b>${money(item.sell_price)}</b></span>` : ""}
            ${profitHtml}
          </div>
          ${item.note ? `<div class="journal-item-note">${escapeHtml(item.note)}</div>` : ""}
          <div class="journal-item-actions">
            ${status !== "sold" ? `<button type="button" class="watch-mini-btn" data-journal-sold="${escapeHtml(item.id)}">Отметить проданной</button>` : ""}
            <button type="button" class="watch-mini-btn" data-journal-edit="${escapeHtml(item.id)}">Изменить</button>
            <button type="button" class="watch-mini-btn danger" data-journal-delete="${escapeHtml(item.id)}">Удалить</button>
          </div>
          ${meta ? `<div class="journal-item-note">${meta}</div>` : ""}
        </article>`;
      }).join("");
    }
    const count = $("#cabinet-deals-count");
    if (count) count.textContent = String(items.length);
  }

  function renderWatch() {
    const items = cabinet.watch || [];
    const list = $("#watch-list");
    const empty = $("#watch-empty");
    const count = $("#cabinet-watch-count");
    if (count) count.textContent = String(items.length);
    const tgTitle = $("#watch-tg-title");
    const tgText = $("#watch-tg-text");
    const tgBtn = $("#watch-tg-btn");
    if (tgTitle && tgText && tgBtn) {
      if (!cabinet.tgAvailable) {
        tgTitle.textContent = "Уведомления в Telegram";
        tgText.textContent = "Бот ещё не подключён владельцем. Совпадения по наблюдению будут видны здесь, на сайте.";
        tgBtn.classList.add("hidden");
      } else if (cabinet.tgLinked) {
        tgTitle.textContent = "Telegram подключён";
        tgText.textContent = "Совпадения по наблюдению приходят в личные сообщения. Отключить можно командой /stop в боте.";
        tgBtn.classList.remove("hidden");
        tgBtn.textContent = "Переподключить";
      } else {
        tgTitle.textContent = "Уведомления в Telegram";
        tgText.textContent = "Нажми «Подключить Telegram» и запусти бота — совпадения по наблюдению придут в личные сообщения.";
        tgBtn.classList.remove("hidden");
        tgBtn.textContent = "Подключить Telegram";
      }
    }
    if (!list || !empty) return;
    if (!items.length) {
      list.innerHTML = "";
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    list.innerHTML = items.map((item) => {
      const matches = item.matches || [];
      const limitBits = [];
      if (item.max_price) limitBits.push(`до ${money(item.max_price)}`);
      if (item.city) limitBits.push(escapeHtml(item.city));
      const matchesHtml = matches.length
        ? matches.map((m) => {
          const metaBits = [m.city ? escapeHtml(m.city) : "", m.market ? `рынок ${money(m.market)}` : ""].filter(Boolean).join(" · ");
          const profit = Number(m.profit || 0);
          const profitBit = m.profit !== null && m.profit !== undefined ? `<span>доход ${money(profit, true)}</span>` : "";
          return `<div class="watch-match">
            <div>
              <b>${escapeHtml(m.title || "Лот")}</b>
              <small>${metaBits}</small>
            </div>
            <div class="watch-match-nums">
              <b>${money(m.price)}</b>
              ${profitBit}
            </div>
            <div class="watch-match-actions">
              <button type="button" data-watch-search="${escapeHtml(m.title || item.query)}">Показать в поиске</button>
              ${m.url ? `<a href="${escapeHtml(m.url)}" target="_blank" rel="noopener noreferrer">Открыть на Авито ${icon("external", "ic ic-sm")}</a>` : ""}
            </div>
          </div>`;
        }).join("")
        : '<div class="watch-no-matches">Сейчас подходящих лотов нет — пришлём уведомление, когда появятся.</div>';
      const totalNote = item.matches_total > matches.length ? `<div class="watch-no-matches">Показаны первые ${matches.length} из ${item.matches_total} совпадений.</div>` : "";
      return `<article class="watch-item">
        <div class="watch-item-head">
          <b>${escapeHtml(item.query)}</b>
          ${limitBits.length ? `<span class="watch-limit">${limitBits.join(" · ")}</span>` : ""}
          ${item.new_count ? `<span class="watch-new">+${item.new_count} новых</span>` : ""}
          <div class="watch-item-actions">
            <button type="button" class="watch-mini-btn" data-watch-edit="${escapeHtml(item.id)}">Изменить</button>
            <button type="button" class="watch-mini-btn danger" data-watch-delete="${escapeHtml(item.id)}">Удалить</button>
          </div>
        </div>
        ${matchesHtml}
        ${totalNote}
      </article>`;
    }).join("");
  }

  function renderCabinet() {
    const loggedIn = isLoggedIn();
    $("#cabinet-guest")?.classList.toggle("hidden", loggedIn);
    $("#cabinet-body")?.classList.toggle("hidden", !loggedIn);
    const tab = cabinet.tab === "watch" ? "watch" : "deals";
    $$("[data-cabinet-tab]").forEach((btn) => {
      const active = btn.dataset.cabinetTab === tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    $("#cabinet-deals-panel")?.classList.toggle("hidden", tab !== "deals");
    $("#cabinet-watch-panel")?.classList.toggle("hidden", tab !== "watch");
    const title = $("#cabinet-title");
    if (title) title.innerHTML = tab === "watch" ? "Наблюдение за ценами<span>.</span>" : "Мои сделки<span>.</span>";
    if (loggedIn) {
      renderJournal();
      renderWatch();
    }
  }

  function updateCabinetBadge() {
    const count = isLoggedIn() ? Number(cabinet.summary?.active || 0) : 0;
    ["#cabinet-count", "#cabinet-count-mobile"].forEach((selector) => {
      const badge = $(selector);
      if (!badge) return;
      badge.textContent = String(count);
      badge.classList.toggle("hidden", !count);
    });
  }

  function syncJournalFormVisibility(open) {
    const form = $("#journal-form");
    const btn = $("#journal-add-btn");
    if (!form || !btn) return;
    const mobile = window.matchMedia("(max-width: 700px)").matches;
    btn.classList.toggle("hidden", !mobile);
    if (!mobile) {
      form.classList.remove("hidden");
      return;
    }
    const isOpen = open === undefined ? !form.classList.contains("hidden") : Boolean(open);
    form.classList.toggle("hidden", !isOpen);
    btn.textContent = isOpen ? "Свернуть форму" : "+ Добавить сделку";
  }

  async function loadCabinet() {
    if (!isLoggedIn()) {
      cabinet.deals = [];
      cabinet.watch = [];
      cabinet.loaded = false;
      cabinet.summary = { total: 0, active: 0, sold: 0, profit_total: 0, avg_profit: 0, invested: 0 };
      updateCabinetBadge();
      renderCabinet();
      return;
    }
    if (cabinet.loading) return;
    cabinet.loading = true;
    try {
      const [journalResp, watchResp] = await Promise.all([apiFetch("/api/journal"), apiFetch("/api/watchlist")]);
      if (journalResp.status === 401 || watchResp.status === 401) {
        cabinet.deals = [];
        cabinet.watch = [];
        cabinet.loaded = false;
      } else {
        const journal = await journalResp.json().catch(() => ({}));
        const watch = await watchResp.json().catch(() => ({}));
        if (journalResp.ok) {
          cabinet.deals = Array.isArray(journal.items) ? journal.items : [];
          cabinet.summary = journal.summary || cabinet.summary;
        }
        if (watchResp.ok) {
          cabinet.watch = Array.isArray(watch.items) ? watch.items : [];
          cabinet.watchTotal = Number(watch.total_matches || 0);
          cabinet.newMatches = Number(watch.new_matches || 0);
          cabinet.tgLinked = Boolean(watch.telegram_linked);
          cabinet.tgAvailable = Boolean(watch.telegram_available);
        }
        cabinet.loaded = true;
      }
    } catch {
      /* кабинет не критичен для загрузки страницы */
    } finally {
      cabinet.loading = false;
      updateCabinetBadge();
      if ($("#cabinet-modal")?.open) renderCabinet();
    }
  }

  function openCabinet(tab) {
    cabinet.tab = tab === "watch" ? "watch" : "deals";
    renderCabinet();
    if (cabinet.tab === "deals") syncJournalFormVisibility(Boolean($("#journal-id")?.value));
    openDialog($("#cabinet-modal"));
    if (isLoggedIn()) loadCabinet();
  }

  function resetJournalForm() {
    $("#journal-id").value = "";
    $("#journal-title").value = "";
    $("#journal-status").value = "bought";
    $("#journal-buy").value = "";
    $("#journal-extra").value = "";
    $("#journal-sell").value = "";
    $("#journal-note").value = "";
    const title = $("#journal-form-title");
    if (title) title.textContent = "Добавить сделку";
    const submit = $("#journal-submit");
    if (submit) submit.textContent = "Добавить сделку";
    $("#journal-cancel")?.classList.add("hidden");
    setFormError("journal-error", "");
    syncJournalFormVisibility(false);
  }

  function fillJournalForm(item) {
    $("#journal-id").value = item.id || "";
    $("#journal-title").value = item.title || "";
    $("#journal-status").value = JOURNAL_STATUS_LABEL[item.status] ? item.status : "bought";
    $("#journal-buy").value = item.buy_price ?? "";
    $("#journal-extra").value = item.extra_costs ?? "";
    $("#journal-sell").value = item.sell_price ?? "";
    $("#journal-note").value = item.note || "";
    const title = $("#journal-form-title");
    if (title) title.textContent = "Изменить сделку";
    const submit = $("#journal-submit");
    if (submit) submit.textContent = "Сохранить изменения";
    $("#journal-cancel")?.classList.remove("hidden");
    setFormError("journal-error", "");
    syncJournalFormVisibility(true);
    setTimeout(() => $("#journal-form")?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 60);
  }

  async function handleJournalSubmit(event) {
    event.preventDefault();
    const id = $("#journal-id").value.trim();
    const title = $("#journal-title").value.trim();
    const status = $("#journal-status").value || "bought";
    const buyRaw = $("#journal-buy").value.trim();
    const extraRaw = $("#journal-extra").value.trim();
    const sellRaw = $("#journal-sell").value.trim();
    setFormError("journal-error", "");
    if (!title) {
      setFormError("journal-error", "Укажи модель или название сделки.");
      $("#journal-title")?.focus();
      return;
    }
    if (status === "sold" && sellRaw === "") {
      setFormError("journal-error", "Укажи цену продажи, чтобы закрыть сделку.");
      $("#journal-sell")?.focus();
      return;
    }
    const existing = cabinet.deals.find((x) => x.id === id);
    const submit = $("#journal-submit");
    setAuthButtonLoading(submit, true, "Сохраняем…");
    try {
      const response = await apiFetch("/api/journal/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: id || undefined,
          title,
          status,
          buy_price: buyRaw === "" ? 0 : Number(buyRaw),
          extra_costs: extraRaw === "" ? 0 : Number(extraRaw),
          sell_price: sellRaw === "" ? null : Number(sellRaw),
          city: existing?.city || "",
          note: $("#journal-note").value.trim(),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось сохранить сделку");
      cabinet.deals = Array.isArray(data.items) ? data.items : cabinet.deals;
      cabinet.summary = data.summary || cabinet.summary;
      const wasEdit = Boolean(id);
      resetJournalForm();
      renderJournal();
      updateCabinetBadge();
      toast(wasEdit ? "Сделка обновлена." : (status === "sold" ? "Сделка закрыта — прибыль посчитана." : "Сделка добавлена в журнал."));
    } catch (error) {
      setFormError("journal-error", error.message || "Не удалось сохранить сделку");
    } finally {
      setAuthButtonLoading(submit, false);
    }
  }

  async function deleteJournalDeal(id) {
    const item = cabinet.deals.find((x) => x.id === id);
    if (!item) return;
    if (!window.confirm(`Удалить сделку «${item.title}» из журнала?`)) return;
    try {
      const response = await apiFetch("/api/journal/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось удалить сделку");
      cabinet.deals = Array.isArray(data.items) ? data.items : [];
      cabinet.summary = data.summary || cabinet.summary;
      if ($("#journal-id")?.value === id) resetJournalForm();
      renderJournal();
      updateCabinetBadge();
      toast("Сделка удалена.");
    } catch (error) {
      toast(error.message || "Не удалось удалить сделку");
    }
  }

  async function addDealFromDetail(dealId) {
    const deal = state.deals.find((item) => String(item.listing?.id) === String(dealId));
    if (!deal) return;
    if (!isLoggedIn()) {
      openCabinet("deals");
      toast("Войди в аккаунт — после входа лот можно добавить в сделки.");
      return;
    }
    const listing = deal.listing || {};
    try {
      const response = await apiFetch("/api/journal/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: deal.config || listing.title || "Телефон",
          status: "bought",
          buy_price: Number(listing.price || 0),
          extra_costs: 0,
          sell_price: null,
          city: listing.city || "",
          note: [listing.city || "", listing.url || ""].filter(Boolean).join(" · ").slice(0, 500),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось добавить сделку");
      cabinet.deals = Array.isArray(data.items) ? data.items : cabinet.deals;
      cabinet.summary = data.summary || cabinet.summary;
      updateCabinetBadge();
      openCabinet("deals");
      renderJournal();
      toast("Лот добавлен в «Мои сделки». Отметь статус, когда продашь.");
    } catch (error) {
      toast(error.message || "Не удалось добавить сделку");
    }
  }

  function shareDeal(dealId) {
    const deal = state.deals.find((item) => String(item.listing?.id) === String(dealId));
    if (!deal) return;
    const listing = deal.listing || {};
    const lines = [
      `${deal.config || listing.title || "Телефон"} — ${money(listing.price)}`,
      deal.adjusted_market || deal.market_base ? `Рынок: ${money(deal.adjusted_market || deal.market_base)}` : "",
      `Доход: ${money(deal.profit, true)} · ROI ${percent(deal.roi, 1)}`,
      listing.city ? `Город: ${listing.city}` : "",
      listing.url ? `Объявление: ${listing.url}` : "",
      `FlipScope: ${location.origin}/`,
    ].filter(Boolean);
    const text = lines.join("\n");
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => toast("Описание лота скопировано — можно вставить в чат.")).catch(() => toast("Не удалось скопировать — попробуй ещё раз."));
    } else {
      toast("Буфер обмена недоступен в этом браузере.");
    }
  }

  async function handleWatchSubmit(event) {
    event.preventDefault();
    const id = $("#watch-id").value.trim();
    const query = $("#watch-query").value.trim();
    const maxRaw = $("#watch-max-price").value.trim();
    const city = $("#watch-city").value.trim();
    setFormError("watch-error", "");
    if (query.length < 2) {
      setFormError("watch-error", "Укажи модель или запрос — например, Vivo X300 Pro.");
      $("#watch-query")?.focus();
      return;
    }
    const submit = $("#watch-submit");
    setAuthButtonLoading(submit, true, "Сохраняем…");
    try {
      const response = await apiFetch("/api/watchlist/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: id || undefined, query, max_price: maxRaw === "" ? 0 : Number(maxRaw), city }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось сохранить наблюдение");
      $("#watch-id").value = "";
      $("#watch-query").value = "";
      $("#watch-max-price").value = "";
      $("#watch-city").value = "";
      await loadCabinet();
      toast("Наблюдение сохранено — покажем подходящие лоты и пришлём уведомление, когда появится дешевле.");
    } catch (error) {
      setFormError("watch-error", error.message || "Не удалось сохранить наблюдение");
    } finally {
      setAuthButtonLoading(submit, false);
      const wsubmit = $("#watch-submit");
      if (wsubmit && !wsubmit.disabled) wsubmit.textContent = "Следить";
    }
  }

  async function deleteWatchItem(id) {
    try {
      const response = await apiFetch("/api/watchlist/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось удалить наблюдение");
      await loadCabinet();
      toast("Наблюдение удалено.");
    } catch (error) {
      toast(error.message || "Не удалось удалить наблюдение");
    }
  }

  async function connectWatchTelegram() {
    try {
      const response = await apiFetch("/api/watchlist/telegram-link", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Не удалось подключить Telegram");
      window.open(data.url, "_blank", "noopener,noreferrer");
      toast("Открыл бота в Telegram — нажми «Запустить», и уведомления подключены.");
      setTimeout(() => { if (isLoggedIn()) loadCabinet(); }, 7000);
      setTimeout(() => { if (isLoggedIn()) loadCabinet(); }, 16000);
    } catch (error) {
      toast(error.message || "Не удалось подключить Telegram");
    }
  }

  function handleForgotPassword() {
    const login = $("#profile-login-name")?.value?.trim() || "";
    const config = state.config || {};
    const message = `Здравствуйте! Забыл(а) пароль от FlipScope${login ? `. Логин: ${login}` : ""}. Помогите восстановить доступ.`;
    const encoded = encodeURIComponent(message);
    if (config.contact_telegram) {
      const user = String(config.contact_telegram).replace(/^@/, "").trim();
      if (user) {
        window.open(`https://t.me/${encodeURIComponent(user)}?text=${encoded}`, "_blank", "noopener,noreferrer");
        toast("Открыл чат с владельцем — отправь сообщение.");
        return;
      }
    }
    if (config.contact_whatsapp) {
      const digits = String(config.contact_whatsapp).replace(/\D/g, "");
      if (digits) {
        window.open(`https://wa.me/${digits}?text=${encoded}`, "_blank", "noopener,noreferrer");
        toast("Открыл WhatsApp владельца — отправь сообщение.");
        return;
      }
    }
    toast("Напиши владельцу в Telegram — он сбросит пароль и выдаст новый.");
  }

  function syncCabinetAfterAuth() {
    cabinet.loaded = false;
    if (isLoggedIn()) {
      loadCabinet();
    } else {
      cabinet.deals = [];
      cabinet.watch = [];
      cabinet.summary = { total: 0, active: 0, sold: 0, profit_total: 0, avg_profit: 0, invested: 0 };
      updateCabinetBadge();
      if ($("#cabinet-modal")?.open) renderCabinet();
    }
  }

  async function loadConfig() {
    try {
      const response = await apiFetch("/api/config");
      if (!response.ok) return;
      const data = await response.json();
      state.config = { ...state.config, ...data };
    } catch {
      /* остаются значения по умолчанию */
    }
  }

  async function loadUsage() {
    try {
      const response = await apiFetch("/api/usage");
      const data = await response.json();
      if (data.usage) state.usage = data.usage;
      // Сессия завершена (истёк лимит устройств или код отозван) — чистим локальный токен.
      if (response.ok) {
        if (data.usage?.account) saveCachedAccount(data.usage);
        else if (sessionToken()) {
          setSessionToken("");
          saveCachedAccount(null);
        }
      }
      if (data.sources && typeof data.sources === "object") {
        state.sources = {
          demo: Number(data.sources.demo ?? state.sources.demo),
          avito: Number(data.sources.avito ?? state.sources.avito),
        };
      }
      state.avitoMeta = data.avito_meta && typeof data.avito_meta === "object" ? data.avito_meta : {};
      state.usageReady = true;
      updateFreshness();
      if (!state.sourceTouched) {
        const saved = localStorage.getItem(STORAGE_SOURCE);
        let next = saved;
        if (next === "own" && !state.own.length) next = null;
        if (next === "avito" && !(Number(state.sources.avito) > 0)) next = null;
        if (!["demo", "avito", "own"].includes(next)) {
          next = Number(state.sources.avito) > 0 ? "avito" : "demo";
        }
        state.source = next;
        try { localStorage.setItem(STORAGE_SOURCE, next); } catch { /* ignore */ }
        updateSourceUI();
      }
      renderUsage();
      if (state.usage?.account?.login) syncCabinetAfterAuth();
    } catch {
      state.usageReady = true;
      toast("Не удалось связаться с сервером. Запусти run.bat и обнови страницу.");
    }
  }

  function scrollToSearchAndFocus() {
    const input = $("#search-input");
    $("#search").scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => {
      input.focus({ preventScroll: true });
      input.select();
    }, 420);
  }

  // --- СОБЫТИЯ -------------------------------------------------------------
  function bindEvents() {
    $("#search-form").addEventListener("submit", (event) => {
      event.preventDefault();
      runSearch($("#search-input").value.trim());
    });
    $("#search-input").addEventListener("input", updateClearButton);
    $("#clear-input").addEventListener("click", () => {
      const input = $("#search-input");
      input.value = "";
      updateClearButton();
      input.focus();
    });

    $("#quick-chips").addEventListener("click", (event) => {
      const chip = event.target.closest("[data-query]");
      if (!chip) return;
      const query = chip.dataset.query;
      $("#search-input").value = query;
      updateClearButton();
      const model = MODELS.find((item) => item.query === query);
      if (model) {
        $$(".model-card").forEach((card) => card.classList.toggle("is-selected", card.dataset.model === model.id));
      }
      runSearch(query);
    });

    $$(".source-btn").forEach((button) => {
      button.addEventListener("click", () => setSource(button.dataset.source));
    });

    document.addEventListener("click", (event) => {
      // Лайтбокс фото — обрабатываем первым, пока он открыт.
      if (!event.target.closest("#lightbox")?.classList.contains("hidden")) {
        if (event.target.closest("#lightbox-close") || event.target.id === "lightbox" || event.target.id === "lightbox-stage") {
          closeLightbox();
          return;
        }
        if (event.target.closest("#lightbox-prev")) {
          stepLightbox(-1);
          return;
        }
        if (event.target.closest("#lightbox-next")) {
          stepLightbox(1);
          return;
        }
        const lightboxThumb = event.target.closest("[data-lightbox-index]");
        if (lightboxThumb) {
          lightbox.index = Number(lightboxThumb.dataset.lightboxIndex) || 0;
          renderLightbox();
          return;
        }
      }
      const openCabinetBtn = event.target.closest("[data-open-cabinet]");
      if (openCabinetBtn) {
        openCabinet();
        return;
      }
      const cabinetTabBtn = event.target.closest("[data-cabinet-tab]");
      if (cabinetTabBtn) {
        cabinet.tab = cabinetTabBtn.dataset.cabinetTab === "watch" ? "watch" : "deals";
        renderCabinet();
        if (cabinet.tab === "deals") syncJournalFormVisibility(Boolean($("#journal-id")?.value));
        return;
      }
      if (event.target.closest("#journal-add-btn")) {
        const form = $("#journal-form");
        if (form && form.classList.contains("hidden")) {
          syncJournalFormVisibility(true);
          $("#journal-title")?.focus();
        } else {
          resetJournalForm();
        }
        return;
      }
      if (event.target.closest("#cabinet-login-btn")) {
        closeDialog($("#cabinet-modal"));
        openProfile("login");
        return;
      }
      const addJournalBtn = event.target.closest("[data-add-journal]");
      if (addJournalBtn) {
        addDealFromDetail(addJournalBtn.dataset.addJournal);
        return;
      }
      const shareDealBtn = event.target.closest("[data-share-deal]");
      if (shareDealBtn) {
        shareDeal(shareDealBtn.dataset.shareDeal);
        return;
      }
      const journalEditBtn = event.target.closest("[data-journal-edit]");
      if (journalEditBtn) {
        const item = cabinet.deals.find((x) => x.id === journalEditBtn.dataset.journalEdit);
        if (item) fillJournalForm(item);
        return;
      }
      const journalSoldBtn = event.target.closest("[data-journal-sold]");
      if (journalSoldBtn) {
        const item = cabinet.deals.find((x) => x.id === journalSoldBtn.dataset.journalSold);
        if (item) {
          fillJournalForm(item);
          $("#journal-status").value = "sold";
          $("#journal-sell")?.focus();
        }
        return;
      }
      const journalDeleteBtn = event.target.closest("[data-journal-delete]");
      if (journalDeleteBtn) {
        deleteJournalDeal(journalDeleteBtn.dataset.journalDelete);
        return;
      }
      const watchEditBtn = event.target.closest("[data-watch-edit]");
      if (watchEditBtn) {
        const item = cabinet.watch.find((x) => x.id === watchEditBtn.dataset.watchEdit);
        if (item) {
          $("#watch-id").value = item.id || "";
          $("#watch-query").value = item.query || "";
          $("#watch-max-price").value = item.max_price || "";
          $("#watch-city").value = item.city || "";
          $("#watch-submit").textContent = "Сохранить";
        }
        return;
      }
      const watchDeleteBtn = event.target.closest("[data-watch-delete]");
      if (watchDeleteBtn) {
        deleteWatchItem(watchDeleteBtn.dataset.watchDelete);
        return;
      }
      const watchSearchBtn = event.target.closest("[data-watch-search]");
      if (watchSearchBtn) {
        const query = watchSearchBtn.dataset.watchSearch || "";
        closeDialog($("#cabinet-modal"));
        $("#search-input").value = query;
        updateClearButton();
        runSearch(query);
        return;
      }
      const favBtn = event.target.closest("[data-fav-key]");
      if (favBtn) {
        event.preventDefault();
        const key = favBtn.dataset.favKey;
        const active = toggleFavorite(key);
        $$("[data-fav-key]").forEach((el) => {
          if (el.dataset.favKey !== key) return;
          el.classList.toggle("active", active);
          el.setAttribute("aria-pressed", String(active));
          el.setAttribute("aria-label", active ? "Убрать из избранного" : "В избранное");
          el.title = active ? "Убрать из избранного" : "В избранное";
          if (el.classList.contains("detail-fav")) el.innerHTML = `${icon("heart")} ${active ? "В избранном" : "В избранное"}`;
        });
        if (key.startsWith("deal:")) renderDeals();
        else if (key.startsWith("model:")) renderCatalog();
        return;
      }
      const photosButton = event.target.closest("[data-open-photos]");
      if (photosButton) {
        const deal = state.deals.find((item) => String(item.listing?.id) === String(photosButton.dataset.openPhotos));
        if (deal) openLightbox(listingPhotos(deal.listing || {}), 0, deal.config || "Телефон");
        return;
      }
      const mainPhoto = event.target.closest("#detail-main-photo");
      if (mainPhoto) {
        const galleryPhotos = $$(".detail-thumb-btn").map((button) => button.dataset.gallerySrc).filter(Boolean);
        // Если фото одно (миниатюр нет) — всё равно открываем просмотр по клику на главное фото.
        const fallbackPhotos = detailPhotos.length ? detailPhotos : [mainPhoto.getAttribute("src") || mainPhoto.src].filter(Boolean);
        const list = galleryPhotos.length ? galleryPhotos : fallbackPhotos;
        const activeIndex = $$(".detail-thumb-btn").findIndex((button) => button.classList.contains("active"));
        if (list.length) openLightbox(list, Math.max(0, activeIndex), mainPhoto.alt || "Фото объявления");
        return;
      }
      const openOwn = event.target.closest("[data-open-own]");
      if (openOwn) {
        openOwnModal();
        return;
      }
      const openAbout = event.target.closest("[data-open-about]");
      if (openAbout) {
        openDialog($("#about-modal"));
        return;
      }
      const openExchange = event.target.closest("[data-open-exchange]");
      if (openExchange) {
        wantOnExchange();
        return;
      }
      const galleryBtn = event.target.closest("[data-gallery-src]");
      if (galleryBtn) {
        const main = $("#detail-main-photo");
        const container = galleryBtn.closest(".detail-gallery")?.querySelector(".detail-thumb");
        if (main && container) {
          main.src = galleryBtn.dataset.gallerySrc;
          container.classList.add("has-photo");
          if (!main.isConnected) container.appendChild(main);
        }
        $$(".detail-thumb-btn").forEach((item) => item.classList.toggle("active", item === galleryBtn));
        return;
      }
      const catSearch = event.target.closest("[data-cat-search]");
      if (catSearch) {
        searchCatalogModel(catSearch.dataset.catSearch);
        return;
      }
      const catExchange = event.target.closest("[data-cat-exchange]");
      if (catExchange) {
        wantOnExchange(catExchange.dataset.catExchange);
        return;
      }
      const catCompare = event.target.closest("[data-cat-compare]");
      if (catCompare) {
        const label = catCompare.dataset.catCompare || "";
        const input = $("#compare-query");
        if (input) input.value = label;
        $("#pro-tools")?.scrollIntoView({ behavior: "smooth", block: "start" });
        if (isPro()) runCompare(label);
        else toast("Сравнение вариантов доступно по подписке — открой PRO-инструменты.");
        return;
      }
      const profileTabBtn = event.target.closest("[data-profile-tab]");
      if (profileTabBtn) {
        const tab = profileTabBtn.dataset.profileTab === "register" ? "register" : "login";
        setProfileTab(tab);
        setTimeout(() => (tab === "register" ? $("#profile-code-input") : $("#profile-login-name"))?.focus(), 0);
        return;
      }
      const openProfileTab = event.target.closest("[data-open-profile-tab]");
      if (openProfileTab) {
        closeDialog($("#paywall-modal"));
        openProfile(openProfileTab.dataset.openProfileTab);
        return;
      }
      const passToggle = event.target.closest("[data-pass-toggle]");
      if (passToggle) {
        const inputId = passToggle.dataset.passToggle;
        const field = document.getElementById(inputId);
        if (field) setPasswordVisible(inputId, field.type === "password");
        return;
      }
      const paywallOpenBtn = event.target.closest("[data-open-paywall]");
      if (paywallOpenBtn) {
        if ($("#profile-modal")?.open) closeDialog($("#profile-modal"));
        openPaywall();
        return;
      }
      const haggleBtn = event.target.closest("[data-copy-haggle]");
      if (haggleBtn) {
        const text = haggleBtn.dataset.copyHaggle || "";
        if (text) {
          if (navigator.clipboard?.writeText) {
            navigator.clipboard.writeText(text).then(() => toast("Сообщение для торга скопировано.")).catch(() => toast("Не удалось скопировать — попробуй ещё раз."));
          } else {
            toast("Буфер обмена недоступен в этом браузере.");
          }
        }
        return;
      }
      const cat3d = event.target.closest("[data-model3d]");
      if (cat3d) {
        openViewer(cat3d.dataset.model3d, cat3d.dataset.modelTitle || "Модель");
        return;
      }
      const claim = event.target.closest("[data-detail-id]");
      if (claim) {
        openDetail(claim.dataset.detailId);
        return;
      }
      const close = event.target.closest("[data-close]");
      if (close) {
        closeDialog(document.getElementById(close.dataset.close));
        return;
      }
      const deleteButton = event.target.closest("[data-delete-own]");
      if (deleteButton) {
        deleteOwnListing(deleteButton.dataset.deleteOwn);
        return;
      }
      const alertSearch = event.target.closest("[data-search-alert]");
      if (alertSearch) {
        const query = alertSearch.dataset.searchAlert || "";
        $("#search-input").value = query;
        updateClearButton();
        runSearch(query);
      }
    });

    $("#listing-form").addEventListener("submit", handleListingSubmit);
    $("#import-json-btn").addEventListener("click", () => $("#file-input").click());
    $("#file-input").addEventListener("change", (event) => importJsonFile(event.target.files?.[0]));

    $("#filter-chips").addEventListener("click", (event) => {
      const button = event.target.closest("[data-filter]");
      if (!button) return;
      state.filter = button.dataset.filter;
      $$("#filter-chips button").forEach((item) => item.classList.toggle("active", item === button));
      renderDeals();
      if (state.filter !== "ALL") {
        const firstCard = $(".deal-card");
        if (firstCard) firstCard.focus({ preventScroll: true });
      }
    });

    const onResultFilterChange = () => {
      readResultFiltersFromUI();
      renderDeals();
    };
    $("#result-filters").addEventListener("input", onResultFilterChange);
    $("#result-filters").addEventListener("change", onResultFilterChange);
    $("#rf-reset").addEventListener("click", (event) => {
      event.preventDefault();
      resetResultFilters();
      toast("Фильтры результатов сброшены.");
    });

    document.addEventListener("keydown", (event) => {
      if ((event.key === "Enter" || event.key === " ") && event.target.matches?.(".deal-card")) {
        event.preventDefault();
        openDetail(event.target.dataset.detailId);
      }
    });
    document.addEventListener("keydown", (event) => {
      const box = $("#lightbox");
      if (!box || box.classList.contains("hidden")) return;
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeLightbox();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        stepLightbox(-1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        stepLightbox(1);
      }
    }, true);

    $("#search-again").addEventListener("click", scrollToSearchAndFocus);
    $("#header-cta").addEventListener("click", () => {
      if (!state.usage.subscribed && state.usage.remaining <= 0) openPaywall();
      else scrollToSearchAndFocus();
    });
    $("#quota-pill").addEventListener("click", () => openPaywall());
    $("#no-results-demo").addEventListener("click", () => {
      if (!setSource("demo", { silent: true })) return;
      $("#search-input").value = "";
      updateClearButton();
      runSearch("");
    });

    $("#exchange-form").addEventListener("submit", handleExchange);
    $("#catalog-search").addEventListener("input", (event) => {
      catalog.query = event.target.value.trim().slice(0, 60);
      catalog.shown = CATALOG_PAGE;
      renderCatalog();
    });
    const updateCatalogPriceFilters = () => {
      const readPrice = (selector) => {
        const raw = $(selector)?.value?.trim() || "";
        if (!raw) return "";
        const value = Number(raw);
        return Number.isFinite(value) && value >= 0 ? String(Math.floor(value)) : "";
      };
      catalog.minPrice = readPrice("#catalog-min-price");
      catalog.maxPrice = readPrice("#catalog-max-price");
      catalog.shown = CATALOG_PAGE;
      renderCatalog();
    };
    $("#catalog-min-price").addEventListener("input", updateCatalogPriceFilters);
    $("#catalog-max-price").addEventListener("input", updateCatalogPriceFilters);
    $("#catalog-sort").addEventListener("change", (event) => {
      catalog.sort = event.target.value || "popular";
      catalog.shown = CATALOG_PAGE;
      renderCatalog();
    });
    $("#catalog-fav-toggle").addEventListener("click", () => {
      catalog.favoritesOnly = !catalog.favoritesOnly;
      catalog.shown = CATALOG_PAGE;
      renderCatalog();
      if (catalog.favoritesOnly && !filteredCatalog().length) toast("В избранном пока нет моделей — нажми на сердечко в карточке каталога.");
    });
    ["#city-select", "#catalog-city"].forEach((selector) => {
      $(selector).addEventListener("change", (event) => setCity(event.target.value));
    });
    $("#only-city-toggle").addEventListener("click", toggleOnlyCity);
    $("#compare-form").addEventListener("submit", (event) => {
      event.preventDefault();
      runCompare($("#compare-query").value);
    });
    $("#compare-pick").addEventListener("click", (event) => {
      const card = event.target.closest("[data-compare-id]");
      if (!card) return;
      const id = card.dataset.compareId;
      const selected = proState.compareSelected;
      if (selected.has(id)) {
        selected.delete(id);
      } else {
        if (selected.size >= 4) {
          toast("Можно сравнить не больше 4 вариантов — сними один из выбранных.");
          return;
        }
        selected.add(id);
      }
      renderCompare();
    });
    $("#opp-budget").addEventListener("change", () => {
      proState.oppLoaded = false;
      loadOpportunities(true);
    });
    $("#opp-refresh").addEventListener("click", () => {
      proState.oppLoaded = false;
      loadOpportunities(true);
    });
    document.addEventListener("change", (event) => {
      if (!event.target.matches?.("[data-checklist-item]") || !isPro() || !currentDetailId) return;
      const store = readChecklists();
      const entry = store[currentDetailId] || { checks: {}, note: "" };
      entry.checks = entry.checks && typeof entry.checks === "object" ? entry.checks : {};
      entry.checks[event.target.dataset.checklistItem] = event.target.checked;
      store[currentDetailId] = entry;
      saveChecklists(store);
      const done = CHECKLIST_ITEMS.filter(([key]) => Boolean(entry.checks[key])).length;
      const progress = $("#checklist-progress");
      if (progress) progress.textContent = `Проверено ${done} из ${CHECKLIST_ITEMS.length}`;
    });
    document.addEventListener("input", (event) => {
      if (!event.target.matches?.("[data-checklist-note]") || !isPro() || !currentDetailId) return;
      const store = readChecklists();
      const entry = store[currentDetailId] || { checks: {}, note: "" };
      entry.note = event.target.value;
      store[currentDetailId] = entry;
      saveChecklists(store);
    });
    $("#catalog-reset").addEventListener("click", () => {
      catalog.brand = "";
      catalog.query = "";
      catalog.minPrice = "";
      catalog.maxPrice = "";
      catalog.sort = "popular";
      catalog.favoritesOnly = false;
      catalog.shown = CATALOG_PAGE;
      $("#catalog-search").value = "";
      $("#catalog-min-price").value = "";
      $("#catalog-max-price").value = "";
      $("#catalog-sort").value = "popular";
      state.city = "";
      setCity("", { silent: true });
      renderBrandChips();
      renderCatalog();
    });
    // Лайтбокс: закрытие по фону, свайп на телефоне.
    $("#lightbox").addEventListener("click", (event) => {
      if (event.target.id === "lightbox" || event.target.id === "lightbox-stage") closeLightbox();
    });
    let swipeStartX = null;
    const lightboxStage = $("#lightbox-stage");
    lightboxStage.addEventListener("pointerdown", (event) => { swipeStartX = event.clientX; });
    lightboxStage.addEventListener("pointerup", (event) => {
      if (swipeStartX === null) return;
      const dx = event.clientX - swipeStartX;
      swipeStartX = null;
      if (Math.abs(dx) > 40) stepLightbox(dx < 0 ? 1 : -1);
    });
    $("#brand-chips").addEventListener("click", (event) => {
      const chip = event.target.closest("[data-brand]");
      if (!chip) return;
      catalog.brand = chip.dataset.brand;
      catalog.shown = CATALOG_PAGE;
      renderBrandChips();
      renderCatalog();
    });
    $("#catalog-more").addEventListener("click", () => {
      catalog.shown += CATALOG_PAGE;
      renderCatalog();
    });
    $("#viewer-modal").addEventListener("close", closeViewer);
    $("#lightbox").addEventListener("close", () => {
      $("#lightbox")?.classList.add("hidden");
      document.body.classList.remove("lightbox-open");
    });
    $("#exchange-details").addEventListener("toggle", (event) => {
      if (event.target.open) $("#ex-give").focus({ preventScroll: true });
    });
    $("#profile-button").addEventListener("click", () => openProfile());
    $("#profile-code-form").addEventListener("submit", registerAccount);
    $("#account-login-form").addEventListener("submit", loginAccount);
    $("#profile-renew-form").addEventListener("submit", renewSubscription);
    $("#profile-logout-btn").addEventListener("click", logoutAccount);
    $("#profile-show-pass").addEventListener("change", (event) => {
      const show = Boolean(event.target.checked);
      setPasswordVisible("profile-password-input", show);
      setPasswordVisible("profile-password2-input", show);
    });
    $("#profile-modal").addEventListener("input", (event) => {
      if (event.target.closest("#account-login-form")) setFormError("login-error", "");
      else if (event.target.closest("#profile-code-form")) setFormError("register-error", "");
      else if (event.target.closest("#profile-renew-form")) setFormError("renew-error", "");
    });
    $("#profile-buy-btn").addEventListener("click", () => {
      closeDialog($("#profile-modal"));
      openPaywall();
    });

    $("#journal-form").addEventListener("submit", handleJournalSubmit);
    $("#journal-form").addEventListener("input", () => setFormError("journal-error", ""));
    $("#journal-status").addEventListener("change", () => setFormError("journal-error", ""));
    $("#journal-cancel").addEventListener("click", resetJournalForm);
    $("#watch-form").addEventListener("submit", handleWatchSubmit);
    $("#watch-form").addEventListener("input", () => setFormError("watch-error", ""));
    $("#watch-tg-btn").addEventListener("click", connectWatchTelegram);
    $("#profile-cabinet-btn").addEventListener("click", () => {
      closeDialog($("#profile-modal"));
      openCabinet("deals");
    });
    $("#forgot-password-btn").addEventListener("click", handleForgotPassword);

    $("#promo-form").addEventListener("submit", activateCode);
    document.addEventListener("click", (event) => {
      const orderButton = event.target.closest("[data-order-plan]");
      if (orderButton) {
        openOrderContact(orderButton.dataset.orderPlan);
        return;
      }
      if (event.target.closest("#copy-card")) copyCardNumber();
    });

    $$("dialog.modal").forEach((dialog) => {
      dialog.addEventListener("close", syncModalClass);
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) closeDialog(dialog);
      });
    });
  }

  async function init() {
    try {
      state.city = localStorage.getItem(STORAGE_CITY) || "";
      const savedOnly = localStorage.getItem(STORAGE_ONLY_CITY);
      state.onlyCity = savedOnly === null ? Boolean(state.city) : savedOnly === "1" && Boolean(state.city);
    } catch { state.city = ""; state.onlyCity = false; }
    const savedSource = localStorage.getItem(STORAGE_SOURCE);
    state.source = savedSource === "own" && state.own.length
      ? "own"
      : savedSource === "avito"
        ? "avito"
        : "demo";
    renderModels();
    renderOwnList();
    updateSourceUI();
    const restoredSession = restoreCachedSession();
    renderUsage();
    if (restoredSession) renderProfile();
    bindEvents();
    setupReveal();
    setupScrollProgress();
    // Все стартовые запросы идут параллельно — страница открывается быстрее.
    await Promise.all([loadConfig(), loadUsage(), loadAlerts(), loadCities(), loadCatalog()]);
    renderProfile();
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => { /* PWA не критична */ });
    }
  }

  init();
})();
