(() => {
  "use strict";
  const $ = (selector, root = document) => root.querySelector(selector);
  let overview = null;
  let toastTimer = 0;

  function escapeHtml(value = "") {
    return String(value).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);
  }

  function money(value) {
    const n = Number(value);
    return Number.isFinite(n) ? `${new Intl.NumberFormat("ru-RU").format(Math.round(n))} ₽` : "—";
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "—";
    return date.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function toast(message) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
  }

  async function api(url, options = {}) {
    const response = await fetch(url, {
      method: options.method || "GET",
      headers: options.body ? { "Content-Type": "application/json" } : undefined,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    let data = {};
    try { data = await response.json(); } catch { /* ignore */ }
    if (response.status === 401) {
      showLogin();
      throw new Error(data.error || "Требуется вход владельца");
    }
    if (!response.ok) throw new Error(data.error || "Ошибка запроса");
    return data;
  }

  function showLogin() {
    $("#login-view").classList.remove("hidden");
    $("#app-view").classList.add("hidden");
    $("#logout-btn").classList.add("hidden");
    overview = null;
    setTimeout(() => $("#admin-password")?.focus(), 50);
  }

  function showApp() {
    $("#login-view").classList.add("hidden");
    $("#app-view").classList.remove("hidden");
    $("#logout-btn").classList.remove("hidden");
  }

  function renderSettings(settings) {
    $("#set-telegram").value = settings.contact_telegram || "";
    $("#set-whatsapp").value = settings.contact_whatsapp || "";
    $("#set-vk").value = settings.contact_vk || "";
    $("#set-card").value = settings.card_number || "";
    $("#set-holder").value = settings.card_holder || "";
    $("#set-price30").value = settings.price_30 || 149;
    $("#set-price90").value = settings.price_90 || 399;
  }

  function codeStatusLabel(status) {
    return ({ active: "Активен", used: "Использован", expired: "Истёк", revoked: "Отозван" })[status] || status;
  }

  function renderCodes(codes) {
    const body = $("#codes-body");
    const empty = $("#codes-empty");
    if (!codes || !codes.length) {
      body.innerHTML = "";
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    body.innerHTML = codes.map((entry) => {
      const status = entry.status || "active";
      const buyer = entry.buyer || "—";
      const account = entry.login ? `<div class="muted">аккаунт: <b>${escapeHtml(entry.login)}</b></div>` : "";
      const note = entry.note ? `<div class="muted">${escapeHtml(entry.note)}</div>` : "";
      const detail = status === "used"
        ? `исп. ${formatDate(entry.used_at)}${entry.bound ? " · привязан к аккаунту" : ""}`
        : status === "active"
          ? `до ${formatDate(entry.expires_at)}`
          : status === "revoked" && entry.revoke_reason
            ? `причина: ${escapeHtml(entry.revoke_reason)}`
            : "";
      const actions = [];
      if (status === "active") {
        actions.push(`<button type="button" class="btn btn-sm" data-copy-code="${escapeHtml(entry.code)}">Копировать</button>`);
        actions.push(`<button type="button" class="btn btn-sm btn-danger" data-revoke-code="${escapeHtml(entry.code)}">Отозвать</button>`);
      } else if (status === "used") {
        actions.push(`<button type="button" class="btn btn-sm btn-danger" data-revoke-code="${escapeHtml(entry.code)}">Заблокировать</button>`);
      }
      return `<tr>
        <td><span class="code-cell">${escapeHtml(entry.code)}</span></td>
        <td>${Number(entry.days) || 0} дн.<div class="muted">${money(entry.price)}</div></td>
        <td>${escapeHtml(buyer)}${account}${note}</td>
        <td><span class="badge ${escapeHtml(status)}">${codeStatusLabel(status)}</span>${detail ? `<div class="muted">${detail}</div>` : ""}</td>
        <td class="muted">${formatDate(entry.created_at)}</td>
        <td><div class="cell-actions">${actions.join("")}</div></td>
      </tr>`;
    }).join("");
  }

  function renderOverview() {
    if (!overview) return;
    const stats = overview.stats || {};
    $("#stat-subs").textContent = stats.active_subscriptions ?? 0;
    $("#stat-codes").textContent = stats.codes_active ?? 0;
    $("#stat-used").textContent = stats.codes_used ?? 0;
    $("#stat-clients").textContent = stats.total_clients ?? 0;
    renderSettings(overview.settings || {});
    renderCodes(overview.codes || []);
  }

  async function loadOverview() {
    try {
      overview = await api("/api/admin/overview");
      showApp();
      renderOverview();
    } catch (error) {
      if (!/вход|401/i.test(error.message || "")) toast(error.message || "Не удалось загрузить кабинет");
    }
  }

  async function copyText(text, message) {
    try {
      await navigator.clipboard.writeText(text);
      toast(message || "Скопировано");
    } catch {
      toast("Не удалось скопировать — выдели вручную");
    }
  }

  async function handleLogin(event) {
    event.preventDefault();
    const errorEl = $("#login-error");
    errorEl.textContent = "";
    const password = $("#admin-password").value;
    if (!password) { errorEl.textContent = "Введи пароль"; return; }
    try {
      const response = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Неверный пароль");
      $("#admin-password").value = "";
      await loadOverview();
    } catch (error) {
      errorEl.textContent = error.message || "Неверный пароль";
    }
  }

  async function handleCreateCode(event) {
    event.preventDefault();
    const days = Number($("#code-days").value);
    const price = Number($("#code-price").value);
    const buyer = $("#code-buyer").value.trim();
    const note = $("#code-note").value.trim();
    if (!Number.isFinite(days) || days < 1 || !Number.isFinite(price) || price < 0) {
      toast("Укажи корректный срок и цену");
      return;
    }
    try {
      const data = await api("/api/admin/codes", { method: "POST", body: { days, price, buyer, note } });
      $("#new-code-box").classList.remove("hidden");
      $("#new-code-value").textContent = data.code;
      $("#new-code-meta").textContent = `${data.entry.days} дн. · ${money(data.entry.price)}${data.entry.buyer ? " · " + data.entry.buyer : ""} · действует 30 дней`;
      $("#code-buyer").value = "";
      $("#code-note").value = "";
      toast("Код создан — отправь его покупателю");
      overview = await api("/api/admin/overview");
      renderOverview();
      $("#new-code-box").classList.remove("hidden");
    } catch (error) {
      toast(error.message || "Не удалось создать код");
    }
  }

  async function handleSaveSettings(event) {
    event.preventDefault();
    const body = {
      contact_telegram: $("#set-telegram").value.trim(),
      contact_whatsapp: $("#set-whatsapp").value.trim(),
      contact_vk: $("#set-vk").value.trim(),
      card_number: $("#set-card").value.trim(),
      card_holder: $("#set-holder").value.trim(),
      price_30: Number($("#set-price30").value),
      price_90: Number($("#set-price90").value),
    };
    try {
      const data = await api("/api/admin/settings", { method: "POST", body });
      if (overview) overview.settings = data.settings;
      renderSettings(data.settings);
      toast("Настройки сохранены — покупатели уже видят их на сайте");
    } catch (error) {
      toast(error.message || "Не удалось сохранить настройки");
    }
  }

  function bind() {
    $("#login-form").addEventListener("submit", handleLogin);
    $("#code-form").addEventListener("submit", handleCreateCode);
    $("#settings-form").addEventListener("submit", handleSaveSettings);
    $("#logout-btn").addEventListener("click", async () => {
      try { await fetch("/api/admin/logout", { method: "POST" }); } catch { /* ignore */ }
      showLogin();
    });
    $("#copy-new-code").addEventListener("click", () => {
      const code = $("#new-code-value").textContent;
      if (code) copyText(code, "Код скопирован");
    });
    document.addEventListener("click", async (event) => {
      const copyButton = event.target.closest("[data-copy-code]");
      if (copyButton) {
        copyText(copyButton.dataset.copyCode, "Код скопирован");
        return;
      }
      const revokeButton = event.target.closest("[data-revoke-code]");
      if (revokeButton) {
        const code = revokeButton.dataset.revokeCode;
        const reason = prompt(
          `Отозвать код ${code}?\nЕсли он уже активирован, клиент увидит статус «Подписка отозвана» и причину, а доступ к безлимиту остановится.\n\nПричина для клиента (необязательно):`,
          ""
        );
        if (reason === null) return;
        try {
          await api("/api/admin/codes/revoke", { method: "POST", body: { code, reason: reason.trim() } });
          toast("Код отозван — клиент увидит, что подписка отозвана");
          overview = await api("/api/admin/overview");
          renderOverview();
        } catch (error) {
          toast(error.message || "Не удалось отозвать код");
        }
      }
    });
    loadOverview();
  }

  bind();
})();
