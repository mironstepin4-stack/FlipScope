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
    const tgToken = $("#set-tg-token");
    if (tgToken) {
      tgToken.value = "";
      tgToken.placeholder = settings.telegram_token_set ? "Токен сохранён — оставь пустым, чтобы не менять" : "123456789:AA…";
    }
    const tgState = $("#tg-token-state");
    if (tgState) tgState.textContent = settings.telegram_token_set ? "токен сохранён" : "не задан";
    const tgChannel = $("#set-tg-channel");
    if (tgChannel) tgChannel.value = settings.telegram_channel || "";
    const digestEnabled = $("#set-tg-digest-enabled");
    if (digestEnabled) digestEnabled.checked = settings.tg_digest_enabled !== false;
    const digestMinutes = $("#set-tg-digest-minutes");
    if (digestMinutes) digestMinutes.value = settings.tg_digest_minutes || 180;
    const digestLimit = $("#set-tg-digest-limit");
    if (digestLimit) digestLimit.value = settings.tg_digest_limit || 5;
  }

  function renderDigest(digest) {
    const box = $("#tg-digest-status");
    if (!box) return;
    const d = digest || {};
    const lines = [];
    lines.push(d.enabled === false
      ? "Автоподборка: <b>выключена</b>."
      : `Автоподборка: <b>включена</b>, раз в ${Number(d.minutes || 180)} мин, до ${Number(d.limit || 5)} лотов.`);
    if (d.last_sent_at) {
      lines.push(`Последняя подборка: <b>${escapeHtml(formatDate(d.last_sent_at))}</b> (${Number(d.last_count || 0)} шт.)`);
    } else {
      lines.push("Подборка ещё не отправлялась.");
    }
    box.innerHTML = lines.join("<br>");
  }

  let snapshotTimer = 0;

  function renderSnapshot(snapshot) {
    const meta = $("#snapshot-meta");
    if (!meta) return;
    const update = (snapshot && snapshot.update) || {};
    const lines = [];
    lines.push(`<div>Лотов в базе: <b>${Number(snapshot.count || 0).toLocaleString("ru-RU")}</b> · запросов: <b>${Number(snapshot.queries || 0)}</b></div>`);
    lines.push(`<div>Снимок собран: <b>${escapeHtml(formatDate(snapshot.collected_at) || "—")}</b></div>`);
    lines.push(`<div>Кэши: каталог — <b>${snapshot.catalog_cache ? "готов" : "пересобирается"}</b>, разбор — <b>${snapshot.deals_cache ? "готов" : "пересобирается"}</b></div>`);
    if (update && update.at) {
      const sourceLabel = update.source === "upload" ? "загрузка снимка" : update.source === "monitor" ? "монитор" : (update.source || "обновление");
      let line = `<div>Последнее обновление: <b>${escapeHtml(formatDate(update.at))}</b> (${escapeHtml(sourceLabel)})`;
      if (update.warming) line += ` — <b>идёт пересчёт…</b>`;
      else if (update.finished_at) line += ` — готово за ${Number(update.duration || 0)} с, алертов: ${Number(update.alerts || 0)}`;
      line += "</div>";
      lines.push(line);
      if (update.error) lines.push(`<div class="err">Ошибка: ${escapeHtml(update.error)}</div>`);
    }
    const totals = [];
    if (overview && overview.journal_total !== undefined) totals.push(`сделок в журналах: <b>${overview.journal_total}</b>`);
    if (overview && overview.watch_total !== undefined) totals.push(`наблюдений: <b>${overview.watch_total}</b>`);
    if (totals.length) lines.push(`<small>${totals.join(" · ")} · пользователи: ${Number((overview.stats || {}).accounts || 0)}</small>`);
    meta.innerHTML = lines.join("");
    if (update.warming) startSnapshotPolling();
  }

  function startSnapshotPolling() {
    if (snapshotTimer) return;
    snapshotTimer = setInterval(async () => {
      try {
        const response = await fetch("/api/admin/overview", { headers: { "Accept": "application/json" } });
        if (!response.ok) return;
        overview = await response.json();
        renderSnapshot(overview.snapshot || {});
        const stats = overview.stats || {};
        $("#stat-subs").textContent = stats.active_subscriptions ?? 0;
        $("#stat-codes").textContent = stats.codes_active ?? 0;
        $("#stat-used").textContent = stats.codes_used ?? 0;
        $("#stat-clients").textContent = stats.total_clients ?? 0;
        if (!(overview.snapshot && overview.snapshot.update && overview.snapshot.update.warming)) {
          clearInterval(snapshotTimer);
          snapshotTimer = 0;
          toast("База обновлена: каталог и разбор готовы");
        }
      } catch { /* повторим на следующем тике */ }
    }, 3000);
  }

  async function saveTelegramSettings(showToast) {
    const token = $("#set-tg-token").value.trim();
    const channel = $("#set-tg-channel").value.trim();
    const body = { telegram_channel: channel };
    if (token) body.telegram_bot_token = token;
    const digestEnabled = $("#set-tg-digest-enabled");
    if (digestEnabled) body.tg_digest_enabled = digestEnabled.checked;
    const digestMinutes = $("#set-tg-digest-minutes");
    if (digestMinutes && digestMinutes.value !== "") body.tg_digest_minutes = Number(digestMinutes.value);
    const digestLimit = $("#set-tg-digest-limit");
    if (digestLimit && digestLimit.value !== "") body.tg_digest_limit = Number(digestLimit.value);
    const data = await api("/api/admin/settings", { method: "POST", body });
    if (overview) overview.settings = data.settings;
    renderSettings(data.settings);
    if (showToast) toast("Настройки Telegram сохранены");
    return data.settings;
  }

  async function handleTelegramSave(event) {
    event.preventDefault();
    const status = $("#tg-status");
    try {
      const settings = await saveTelegramSettings(true);
      if (status) {
        status.textContent = settings.telegram_token_set && settings.telegram_channel
          ? `Сохранено: канал ${settings.telegram_channel}. Нажми «Проверить отправку», чтобы убедиться, что бот может писать в канал.`
          : "Сохранено, но для отправки нужны и токен бота, и канал.";
      }
    } catch (error) {
      if (status) status.textContent = error.message || "Не удалось сохранить Telegram";
      toast(error.message || "Не удалось сохранить Telegram");
    }
  }

  async function handleTelegramTest() {
    const status = $("#tg-status");
    const btn = $("#tg-test-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Проверяем…"; }
    try {
      await saveTelegramSettings(false);
      await api("/api/admin/telegram/test", { method: "POST", body: {} });
      if (status) status.textContent = "Тестовое сообщение отправлено в канал — проверь Telegram.";
      toast("Тест отправлен в Telegram-канал");
    } catch (error) {
      if (status) status.textContent = error.message || "Не удалось отправить тест";
      toast(error.message || "Не удалось отправить тест");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Проверить отправку"; }
    }
  }

  async function handleTelegramDigest() {
    const status = $("#tg-status");
    const btn = $("#tg-digest-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Отправляем…"; }
    try {
      await saveTelegramSettings(false);
      const data = await api("/api/admin/telegram/digest", { method: "POST", body: {} });
      if (Number(data.sent || 0) > 0) {
        const titles = Array.isArray(data.titles) ? data.titles.slice(0, 3).join(", ") : "";
        const text = `Подборка из ${data.sent} лотов отправлена в канал${titles ? ": " + titles : ""}.`;
        if (status) status.textContent = text;
        toast("Подборка отправлена в Telegram-канал");
      } else {
        const text = data.message || "Новых горячих лотов нет — все уже отправлены.";
        if (status) status.textContent = text;
        toast(text);
      }
      try {
        overview = await api("/api/admin/overview");
        if (overview && overview.digest) renderDigest(overview.digest);
      } catch { /* не критично */ }
    } catch (error) {
      if (status) status.textContent = error.message || "Не удалось отправить подборку";
      toast(error.message || "Не удалось отправить подборку");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Отправить подборку горячих лотов сейчас"; }
    }
  }

  function handleSnapshotFile(event) {
    const file = event.target.files && event.target.files[0];
    const label = $("#snapshot-file-label");
    const upload = $("#snapshot-upload");
    if (!file) {
      if (label) label.textContent = "Файл не выбран";
      if (upload) upload.disabled = true;
      return;
    }
    if (label) label.textContent = `Выбран файл: ${file.name} · ${(file.size / 1048576).toFixed(1)} МБ`;
    if (upload) upload.disabled = false;
    const status = $("#snapshot-status");
    if (status) status.textContent = "";
  }

  async function handleSnapshotUpload() {
    const input = $("#snapshot-file");
    const file = input.files && input.files[0];
    if (!file) return;
    const btn = $("#snapshot-upload");
    const status = $("#snapshot-status");
    btn.disabled = true;
    btn.textContent = "Загружаем…";
    if (status) status.textContent = "Сжимаем и отправляем снимок на сервер…";
    try {
      let body;
      const headers = { "Content-Type": "application/json" };
      if (typeof CompressionStream === "function") {
        const stream = file.stream().pipeThrough(new CompressionStream("gzip"));
        body = await new Response(stream).blob();
        headers["Content-Encoding"] = "gzip";
      } else {
        body = await file.text();
      }
      if (status) status.textContent = `Отправляем ${(Number(body.size || 0) / 1048576).toFixed(1)} МБ на сервер…`;
      const response = await fetch("/api/admin/snapshot", { method: "POST", headers, body });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `Ошибка загрузки (${response.status})`);
      if (status) {
        status.textContent = `${data.message || "Снимок загружен."} Лотов: ${Number(data.total || 0).toLocaleString("ru-RU")}, новых: ${data.added}, обновлено: ${data.updated}, кандидатов на алерты: ${data.candidates}.`;
      }
      toast("Снимок загружен — база обновляется в фоне");
      input.value = "";
      $("#snapshot-file-label").textContent = "Файл не выбран";
      overview = await api("/api/admin/overview");
      renderOverview();
    } catch (error) {
      if (status) status.textContent = error.message || "Не удалось загрузить снимок";
      toast(error.message || "Не удалось загрузить снимок");
    } finally {
      btn.textContent = "Загрузить";
      btn.disabled = !(input.files && input.files[0]);
    }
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
    renderSnapshot(overview.snapshot || {});
    renderDigest(overview.digest || {});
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
    $("#telegram-form").addEventListener("submit", handleTelegramSave);
    $("#tg-test-btn").addEventListener("click", handleTelegramTest);
    $("#tg-digest-btn").addEventListener("click", handleTelegramDigest);
    $("#snapshot-pick").addEventListener("click", () => $("#snapshot-file").click());
    $("#snapshot-file").addEventListener("change", handleSnapshotFile);
    $("#snapshot-upload").addEventListener("click", handleSnapshotUpload);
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
