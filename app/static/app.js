const API = "/api/v1";

const SERVICE_LABELS = {
  cold_water: "Холодная вода",
  hot_water: "Горячая вода",
  electricity: "Электроэнергия",
  gas: "Газ",
  heating: "Отопление",
};

const BILLING_MODE_LABELS = {
  meter: "По счётчику",
  area: "По площади (м²)",
  per_resident: "По числу жильцов",
};

const STATUS_META = {
  paid: { label: "Оплачена", cls: "badge-paid" },
  partial: { label: "Частично", cls: "badge-partial" },
  unpaid: { label: "Не оплачена", cls: "badge-unpaid" },
};

const state = {
  accounts: [],
  meters: [],
  tariffs: [],
  invoices: [],
  readings: [],
  stats: null,
  lastMeterValue: null,
};

function fmtMoney(val) {
  const num = Number(val || 0);
  return `${num.toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ₸`;
}

function fmtQty(val) {
  const num = Number(val || 0);
  return num.toLocaleString("ru-RU", { minimumFractionDigits: 0, maximumFractionDigits: 3 });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message, isError = false) {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast${isError ? " error" : ""}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = typeof data.detail === "string" ? data.detail : `Ошибка запроса (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

function accountMap() {
  return Object.fromEntries(state.accounts.map((a) => [a.id, a]));
}

function meterMap() {
  return Object.fromEntries(state.meters.map((m) => [m.id, m]));
}

/* --- Загрузка всех данных --- */
async function refreshAll() {
  try {
    const statusFilter = document.getElementById("filter-invoice-status").value;
    const search = document.getElementById("account-search").value.trim();

    const invoiceQuery = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    const accountQuery = search ? `?search=${encodeURIComponent(search)}` : "";

    const [stats, accounts, meters, tariffs, invoices, readings] = await Promise.all([
      apiFetch("/stats"),
      apiFetch(`/accounts${accountQuery}`),
      apiFetch("/meters"),
      apiFetch("/tariffs"),
      apiFetch(`/invoices${invoiceQuery}`),
      apiFetch("/readings"),
    ]);

    state.stats = stats;
    state.accounts = accounts;
    state.meters = meters;
    state.tariffs = tariffs;
    state.invoices = invoices;
    state.readings = readings;

    renderKpi();
    renderBreakdown();
    renderInvoices();
    renderAccounts();
    renderTariffs();
    renderReadingsTable();
    populateSelects();
  } catch (err) {
    showToast(err.message, true);
  }
}

/* --- Рендеринг --- */
function renderKpi() {
  const s = state.stats;
  if (!s) return;
  document.getElementById("kpi-accounts").textContent = `${s.active_accounts} / ${s.accounts_total}`;
  document.getElementById("kpi-meters").textContent = `Приборов учёта: ${s.meters_total}`;
  document.getElementById("kpi-billed").textContent = fmtMoney(s.total_billed);
  document.getElementById("kpi-invoices-count").textContent = `Всего квитанций: ${s.invoices_total}`;
  document.getElementById("kpi-paid").textContent = fmtMoney(s.total_paid);
  document.getElementById("kpi-progress").style.width = `${Math.min(100, s.collection_rate_percent)}%`;
  document.getElementById("kpi-rate").textContent = `Собираемость: ${s.collection_rate_percent}%`;
  document.getElementById("kpi-debt").textContent = fmtMoney(s.total_debt);
  document.getElementById("kpi-unpaid").textContent =
    `Не оплачено: ${s.invoices_unpaid} · Частично: ${s.invoices_partial}`;
}

function renderBreakdown() {
  const root = document.getElementById("service-breakdown");
  const list = state.stats?.by_service || [];
  if (!list.length) {
    root.innerHTML = `<p class="muted">Квитанции ещё не сформированы.</p>`;
    return;
  }
  const maxVal = Math.max(...list.map((i) => Number(i.total_amount)), 1);
  root.innerHTML = list
    .map((item) => {
      const pct = Math.round((Number(item.total_amount) / maxVal) * 100);
      return `
        <div class="breakdown-item">
          <div class="breakdown-row">
            <strong>${escapeHtml(item.service_title)}</strong>
            <span>${fmtMoney(item.total_amount)}</span>
          </div>
          <div class="breakdown-bar-bg">
            <div class="breakdown-bar" style="width: ${pct}%"></div>
          </div>
          <span class="muted">Объём: ${fmtQty(item.total_quantity)} ${escapeHtml(item.unit)}</span>
        </div>
      `;
    })
    .join("");
}

function renderInvoices() {
  const tbody = document.getElementById("invoices-tbody");
  if (!state.invoices.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty">Квитанций пока нет. Передайте показания и нажмите «Сформировать за месяц».</td></tr>`;
    return;
  }
  const accs = accountMap();
  tbody.innerHTML = state.invoices
    .map((inv) => {
      const acc = accs[inv.account_id];
      const st = STATUS_META[inv.status] || { label: inv.status, cls: "badge-neutral" };
      const payBtn =
        inv.status !== "paid"
          ? `<button class="btn btn-primary btn-sm" data-pay-invoice="${inv.id}">Оплатить</button>`
          : "";
      return `
        <tr>
          <td><strong>${escapeHtml(inv.invoice_number)}</strong></td>
          <td>${acc ? `${escapeHtml(acc.account_number)} · ${escapeHtml(acc.owner_name)}` : `#${inv.account_id}`}</td>
          <td>${escapeHtml(inv.period)}</td>
          <td>${escapeHtml(inv.due_date)}</td>
          <td class="num">${fmtMoney(inv.total_amount)}</td>
          <td class="num"><strong>${fmtMoney(inv.balance_due)}</strong></td>
          <td><span class="badge ${st.cls}">${st.label}</span></td>
          <td class="num">
            <div class="actions-cell">
              <button class="btn btn-secondary btn-sm" data-view-invoice="${inv.id}">Детали</button>
              ${payBtn}
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderAccounts() {
  const tbody = document.getElementById("accounts-tbody");
  if (!state.accounts.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">Лицевых счетов не найдено.</td></tr>`;
    return;
  }
  const metersByAcc = {};
  for (const m of state.meters) {
    (metersByAcc[m.account_id] ||= []).push(m);
  }
  tbody.innerHTML = state.accounts
    .map((acc) => {
      const ms = metersByAcc[acc.id] || [];
      const meterBadges = ms.length
        ? ms
            .map(
              (m) =>
                `<span class="badge badge-neutral" title="${escapeHtml(m.serial_number)}">${escapeHtml(
                  SERVICE_LABELS[m.service_type] || m.service_type
                )}</span>`
            )
            .join(" ")
        : `<span class="muted">Нет счётчиков</span>`;
      return `
        <tr>
          <td><strong>${escapeHtml(acc.account_number)}</strong></td>
          <td>${escapeHtml(acc.owner_name)}</td>
          <td>${escapeHtml(acc.address)}</td>
          <td class="num">${fmtQty(acc.area_sqm)} м²</td>
          <td class="num">${acc.residents_count}</td>
          <td>${meterBadges}</td>
          <td class="num">
            <button class="btn btn-secondary btn-sm" data-gen-account="${acc.id}">Начислить</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderTariffs() {
  const tbody = document.getElementById("tariffs-tbody");
  if (!state.tariffs.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">Тарифы не настроены.</td></tr>`;
    return;
  }
  tbody.innerHTML = state.tariffs
    .map(
      (t) => `
      <tr>
        <td><strong>${escapeHtml(t.title)}</strong></td>
        <td>${escapeHtml(BILLING_MODE_LABELS[t.billing_mode] || t.billing_mode)}</td>
        <td>${escapeHtml(t.unit)}</td>
        <td class="num">${fmtMoney(t.rate_per_unit)}</td>
        <td class="num">${fmtMoney(t.fixed_fee)}</td>
        <td>${escapeHtml(t.effective_from)}</td>
        <td><span class="badge ${t.is_active ? "badge-paid" : "badge-unpaid"}">${
          t.is_active ? "Активен" : "Архив"
        }</span></td>
      </tr>
    `
    )
    .join("");
}

function renderReadingsTable() {
  const tbody = document.getElementById("readings-tbody");
  if (!state.readings.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty">Показания ещё не передавались.</td></tr>`;
    return;
  }
  const mMap = meterMap();
  tbody.innerHTML = state.readings
    .slice(0, 30)
    .map((r) => {
      const m = mMap[r.meter_id];
      return `
        <tr>
          <td><strong>${escapeHtml(r.period)}</strong></td>
          <td>${m ? escapeHtml(m.serial_number) : `#${r.meter_id}`}</td>
          <td>${m ? escapeHtml(SERVICE_LABELS[m.service_type] || m.service_type) : "-"}</td>
          <td class="num">${fmtQty(r.previous_value)}</td>
          <td class="num">${fmtQty(r.value)}</td>
          <td class="num"><strong>+${fmtQty(r.consumption)}</strong></td>
        </tr>
      `;
    })
    .join("");
}

function populateSelects() {
  const accOptions = state.accounts
    .map((a) => `<option value="${a.id}">${escapeHtml(a.account_number)} - ${escapeHtml(a.owner_name)}</option>`)
    .join("");

  const readingAccSelect = document.getElementById("reading-account");
  const prevAcc = readingAccSelect.value;
  readingAccSelect.innerHTML = accOptions || `<option value="">Нет лицевых счетов</option>`;
  if (prevAcc && state.accounts.some((a) => String(a.id) === prevAcc)) {
    readingAccSelect.value = prevAcc;
  }

  document.getElementById("meter-account").innerHTML = accOptions;
  updateMeterOptionsForAccount();
}

async function updateMeterOptionsForAccount() {
  const accId = Number(document.getElementById("reading-account").value);
  const meterSelect = document.getElementById("reading-meter");
  const meters = state.meters.filter((m) => m.account_id === accId && m.is_active);
  if (!meters.length) {
    meterSelect.innerHTML = `<option value="">Нет активных счётчиков</option>`;
    state.lastMeterValue = null;
    document.getElementById("reading-last-info").textContent = "У выбранного счёта нет активных приборов учёта.";
    document.getElementById("reading-delta-preview").textContent = "";
    return;
  }
  const prevMeter = meterSelect.value;
  meterSelect.innerHTML = meters
    .map(
      (m) =>
        `<option value="${m.id}">${escapeHtml(SERVICE_LABELS[m.service_type] || m.service_type)} (${escapeHtml(
          m.serial_number
        )})</option>`
    )
    .join("");
  if (prevMeter && meters.some((m) => String(m.id) === prevMeter)) {
    meterSelect.value = prevMeter;
  }
  await loadLatestReading();
}

async function loadLatestReading() {
  const meterId = document.getElementById("reading-meter").value;
  const infoBox = document.getElementById("reading-last-info");
  if (!meterId) return;
  try {
    const latest = await apiFetch(`/readings/meter/${meterId}/latest`);
    state.lastMeterValue = Number(latest.last_value);
    const periodLabel = latest.last_period ? `за ${latest.last_period}` : "начальное значение";
    infoBox.innerHTML = `Предыдущее показание (<strong>${escapeHtml(periodLabel)}</strong>): <strong>${fmtQty(
      latest.last_value
    )}</strong>`;
    updateDeltaPreview();
  } catch (err) {
    infoBox.textContent = err.message;
  }
}

function updateDeltaPreview() {
  const preview = document.getElementById("reading-delta-preview");
  const raw = document.getElementById("reading-value").value;
  if (state.lastMeterValue === null || raw === "") {
    preview.textContent = "";
    return;
  }
  const val = Number(raw);
  const delta = val - state.lastMeterValue;
  if (delta < 0) {
    preview.className = "delta-preview text-danger";
    preview.textContent = `Ошибка: значение меньше предыдущего (${fmtQty(state.lastMeterValue)})`;
  } else {
    preview.className = "delta-preview text-success";
    preview.textContent = `Расчётный расход: +${fmtQty(delta)}`;
  }
}

/* --- Модалки --- */
function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}

function closeModals() {
  document.querySelectorAll(".modal-backdrop").forEach((m) => m.classList.add("hidden"));
}

function showInvoiceDetails(invoiceId) {
  const inv = state.invoices.find((i) => i.id === invoiceId);
  if (!inv) return;
  const acc = accountMap()[inv.account_id];
  document.getElementById("detail-title").textContent = `Квитанция ${inv.invoice_number} (${inv.period})`;

  const rows = inv.items
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.service_title)}${it.meter_serial ? `<br><span class="muted">Счётчик: ${escapeHtml(it.meter_serial)}</span>` : ""}</td>
        <td class="num">${fmtQty(it.quantity)} ${escapeHtml(it.unit)}</td>
        <td class="num">${fmtMoney(it.rate_per_unit)}</td>
        <td class="num">${fmtMoney(it.fixed_fee)}</td>
        <td class="num"><strong>${fmtMoney(it.amount)}</strong></td>
      </tr>
    `
    )
    .join("");

  document.getElementById("detail-body").innerHTML = `
    <div class="info-box" style="margin-bottom: 14px;">
      <strong>Абонент:</strong> ${acc ? `${escapeHtml(acc.owner_name)} (${escapeHtml(acc.account_number)})` : `#${inv.account_id}`}<br>
      <strong>Адрес:</strong> ${acc ? escapeHtml(acc.address) : "-"}<br>
      <strong>Оплатить до:</strong> ${escapeHtml(inv.due_date)} · <strong>Итого:</strong> ${fmtMoney(inv.total_amount)} · <strong>Остаток:</strong> ${fmtMoney(inv.balance_due)}
    </div>
    <table class="data-table">
      <thead>
        <tr>
          <th>Услуга</th>
          <th class="num">Объём</th>
          <th class="num">Тариф</th>
          <th class="num">Абонплата</th>
          <th class="num">Сумма</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
  openModal("modal-invoice-detail");
}

function openPaymentModal(invoiceId) {
  const inv = state.invoices.find((i) => i.id === invoiceId);
  if (!inv) return;
  document.getElementById("payment-invoice-id").value = inv.id;
  document.getElementById("payment-amount").value = Number(inv.balance_due).toFixed(2);
  document.getElementById("payment-amount").max = Number(inv.balance_due).toFixed(2);
  document.getElementById("payment-invoice-info").innerHTML =
    `Квитанция <strong>${escapeHtml(inv.invoice_number)}</strong> за ${escapeHtml(inv.period)}<br>` +
    `Остаток к оплате: <strong>${fmtMoney(inv.balance_due)}</strong>`;
  openModal("modal-payment");
}

/* --- Обработчики событий --- */
function bindEvents() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", closeModals);
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModals();
    });
  });

  document.getElementById("filter-invoice-status").addEventListener("change", refreshAll);

  let searchTimer = null;
  document.getElementById("account-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refreshAll, 250);
  });

  document.getElementById("reading-account").addEventListener("change", updateMeterOptionsForAccount);
  document.getElementById("reading-meter").addEventListener("change", loadLatestReading);
  document.getElementById("reading-value").addEventListener("input", updateDeltaPreview);

  document.getElementById("btn-open-account-modal").addEventListener("click", () => openModal("modal-account"));
  document.getElementById("btn-open-meter-modal").addEventListener("click", () => openModal("modal-meter"));

  // Массовая генерация квитанций
  document.getElementById("btn-batch-generate").addEventListener("click", async () => {
    const period = document.getElementById("batch-period").value;
    if (!period) return;
    try {
      const res = await apiFetch("/invoices/generate-batch", {
        method: "POST",
        body: JSON.stringify({ period }),
      });
      showToast(`Сформировано квитанций: ${res.created.length}, пропущено: ${res.skipped.length}`);
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Клики по таблице квитанций
  document.getElementById("invoices-tbody").addEventListener("click", (e) => {
    const viewBtn = e.target.closest("[data-view-invoice]");
    if (viewBtn) return showInvoiceDetails(Number(viewBtn.dataset.viewInvoice));
    const payBtn = e.target.closest("[data-pay-invoice]");
    if (payBtn) return openPaymentModal(Number(payBtn.dataset.payInvoice));
  });

  // Генерация квитанции по одному счёту
  document.getElementById("accounts-tbody").addEventListener("click", async (e) => {
    const genBtn = e.target.closest("[data-gen-account]");
    if (!genBtn) return;
    const accountId = Number(genBtn.dataset.genAccount);
    const period = document.getElementById("batch-period").value || "2026-12";
    try {
      const inv = await apiFetch("/invoices/generate", {
        method: "POST",
        body: JSON.stringify({ account_id: accountId, period }),
      });
      showToast(`Квитанция ${inv.invoice_number} сформирована на ${fmtMoney(inv.total_amount)}`);
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Отправка показаний
  document.getElementById("reading-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const meterId = Number(document.getElementById("reading-meter").value);
    const period = document.getElementById("reading-period").value;
    const value = document.getElementById("reading-value").value;
    try {
      const r = await apiFetch("/readings", {
        method: "POST",
        body: JSON.stringify({ meter_id: meterId, period, value }),
      });
      showToast(`Показание за ${r.period} принято! Расход: ${fmtQty(r.consumption)}`);
      document.getElementById("reading-value").value = "";
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Внесение оплаты
  document.getElementById("payment-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const invoiceId = Number(document.getElementById("payment-invoice-id").value);
    const amount = document.getElementById("payment-amount").value;
    const paymentMethod = document.getElementById("payment-method").value;
    try {
      const res = await apiFetch(`/invoices/${invoiceId}/payments`, {
        method: "POST",
        body: JSON.stringify({ amount, payment_method: paymentMethod }),
      });
      showToast(`Оплата ${fmtMoney(res.payment.amount)} принята (${STATUS_META[res.invoice_status]?.label || res.invoice_status})`);
      closeModals();
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Создание лицевого счёта
  document.getElementById("account-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/accounts", {
        method: "POST",
        body: JSON.stringify({
          account_number: document.getElementById("acc-number").value.trim(),
          owner_name: document.getElementById("acc-owner").value.trim(),
          address: document.getElementById("acc-address").value.trim(),
          area_sqm: document.getElementById("acc-area").value,
          residents_count: Number(document.getElementById("acc-residents").value),
        }),
      });
      showToast("Лицевой счёт создан");
      e.target.reset();
      closeModals();
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Создание счётчика
  document.getElementById("meter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/meters", {
        method: "POST",
        body: JSON.stringify({
          account_id: Number(document.getElementById("meter-account").value),
          service_type: document.getElementById("meter-service").value,
          serial_number: document.getElementById("meter-serial").value.trim(),
          initial_reading: document.getElementById("meter-initial").value,
        }),
      });
      showToast("Прибор учёта зарегистрирован");
      e.target.reset();
      closeModals();
      await refreshAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  refreshAll();
});
