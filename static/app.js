const form = document.getElementById("configForm");
const flash = document.getElementById("flash");
const doctorResults = document.getElementById("doctorResults");
const systemInfo = document.getElementById("systemInfo");
const loginOutput = document.getElementById("loginOutput");
const loginBadge = document.getElementById("loginBadge");
const loginHint = document.getElementById("loginHint");
const customerList = document.getElementById("customerList");
const ticketSummary = document.getElementById("ticketSummary");
const ticketPriceSelect = document.getElementById("ticketPriceSelect");

let currentTicket = null;
let currentCustomers = [];

function showFlash(message, type = "success") {
  flash.hidden = false;
  flash.className = `flash ${type}`;
  flash.textContent = message;
}

function readForm() {
  const formData = new FormData(form);
  return {
    mode: formData.get("mode") || "qr",
    item_query: formData.get("item_query") || "",
    login_id: formData.get("login_id") || "",
    login_password: formData.get("login_password") || "",
    item_id: formData.get("item_id") || "",
    viewer: formData.get("viewer") || "",
    buy_nums: formData.get("buy_nums") || "",
    ticket_price: formData.get("ticket_price") || "",
    driver_path: formData.get("driver_path") || "",
  };
}

function setMode(mode) {
  const qrChecked = mode !== "account";
  form.elements.modeQr.checked = qrChecked;
  form.elements.modeAccount.checked = !qrChecked;
  document.getElementById("accountField").style.display = qrChecked ? "none" : "";
  document.getElementById("passwordField").style.display = qrChecked ? "none" : "";
}

function writeForm(config) {
  setMode(config.mode || "qr");
  form.elements.item_query.value = config.item_query || "";
  form.elements.login_id.value = config.login_id || "";
  form.elements.login_password.value = config.login_password || "";
  form.elements.item_id.value = config.item_id || "";
  form.elements.buy_nums.value = config.buy_nums || "";
  form.elements.ticket_price.value = config.ticket_price || "";
  form.elements.viewer.value = Array.isArray(config.viewer) ? config.viewer.join("\n") : "";
  form.elements.viewer_summary.value = Array.isArray(config.viewer) ? config.viewer.join("、") : "";
  form.elements.driver_path.value = config.driver_path || "";
}

function renderSystemInfo(system) {
  const rows = [
    ["默认驱动", system.default_driver_path || "未发现"],
    ["Node", system.node_path || "未发现"],
    ["浏览器候选", (system.browser_candidates || []).join("\n") || "未发现"],
  ];
  systemInfo.innerHTML = rows
    .map(([label, value]) => `<dt>${label}</dt><dd>${String(value).replace(/\n/g, "<br>")}</dd>`)
    .join("");
}

function renderDoctorReport(report) {
  if (!report || report.length === 0) {
    doctorResults.className = "report-list empty-state";
    doctorResults.textContent = "还没有运行体检";
    return;
  }

  doctorResults.className = "report-list";
  doctorResults.innerHTML = report
    .map(
      (item) => `
        <div class="report-item">
          <div><span class="pill ${item.ok ? "ok" : "fail"}">${item.ok ? "OK" : "FAIL"}</span></div>
          <div>
            <strong>${item.name}</strong>
            <span>${item.detail}</span>
          </div>
        </div>
      `
    )
    .join("");
}

function renderLoginStatus(status) {
  const cookiesValid = Boolean(status && status.cookies_valid);
  const running = Boolean(status && status.running);
  loginBadge.textContent = running ? "扫码中" : (cookiesValid ? "已登录" : "未登录");
  loginBadge.className = `status-badge ${running || cookiesValid ? "running" : "idle"}`;
  loginHint.textContent = running
    ? "请在弹出的 Chrome 窗口中完成扫码"
    : (cookiesValid ? "已检测到有效 cookies，可以加载购票人并继续选票" : "还没有检测到有效登录态");
  loginOutput.textContent = status && status.output ? status.output : "等待扫码登录…";
}

function renderCombinedStatus(status, loginStatus) {
  if (loginStatus && loginStatus.running) {
    renderLoginStatus(loginStatus);
    return;
  }
  if (status && status.running) {
    renderLoginStatus({running: true, output: status.output, cookies_valid: loginStatus ? loginStatus.cookies_valid : false});
    return;
  }
  if (loginStatus && loginStatus.output) {
    renderLoginStatus(loginStatus);
    return;
  }
  renderLoginStatus(loginStatus);
}

function renderTicketSummary(ticket) {
  currentTicket = ticket;
  if (!ticket) {
    ticketSummary.className = "selection-box empty-state compact-empty";
    ticketSummary.textContent = "还没有加载演出信息";
    ticketPriceSelect.innerHTML = '<option value="">请先查询票档</option>';
    return;
  }

  ticketSummary.className = "selection-box";
  ticketSummary.innerHTML = `
    <dl class="ticket-summary-grid">
      <dt>演出名称</dt><dd>${ticket.title || "-"}</dd>
      <dt>商品 ID</dt><dd>${ticket.item_id || "-"}</dd>
      <dt>城市</dt><dd>${ticket.city_name || "-"}</dd>
      <dt>场馆</dt><dd>${ticket.venue_name || "-"}</dd>
      <dt>票价范围</dt><dd>${ticket.price_range || "-"}</dd>
      <dt>开售时间</dt><dd>${ticket.sell_start_time || "-"}</dd>
    </dl>
  `;

  const options = ticket.ticket_options || [];
  ticketPriceSelect.innerHTML = options.length
    ? options
        .map(
          (option) =>
            `<option value="${option.price}" data-sku-id="${option.sku_id || ""}" data-btn-text="${option.btn_text || ""}">
              ${option.price_name || option.price || "未命名票档"} / ${option.price || "-"} / ${option.btn_text || "状态未知"}
            </option>`
        )
        .join("")
    : '<option value="">当前没有可解析的票档，请换一个演出链接试试</option>';

  form.elements.item_id.value = ticket.item_id || "";
  syncTicketSelection();
}

function renderCustomers(customers, selectedNames = []) {
  currentCustomers = customers || [];
  if (!currentCustomers.length) {
    customerList.className = "selection-box empty-state compact-empty";
    customerList.textContent = "当前没有可用的常用购票人";
    updateSelectedViewers();
    return;
  }

  customerList.className = "selection-box";
  customerList.innerHTML = currentCustomers
    .map(
      (customer, index) => `
        <label class="customer-item">
          <input type="checkbox" class="customer-checkbox" value="${customer.name}" ${selectedNames.includes(customer.name) ? "checked" : ""}>
          <div>
            <div class="customer-name">${customer.name}</div>
            <div class="customer-meta">${customer.identity_type_name} · ${customer.identity_no}</div>
          </div>
        </label>
      `
    )
    .join("");

  document.querySelectorAll(".customer-checkbox").forEach((checkbox) => {
    checkbox.addEventListener("change", updateSelectedViewers);
  });
  updateSelectedViewers();
}

function updateSelectedViewers() {
  const selectedNames = Array.from(document.querySelectorAll(".customer-checkbox:checked")).map((el) => el.value);
  form.elements.viewer.value = selectedNames.join("\n");
  form.elements.viewer_summary.value = selectedNames.join("、");
  form.elements.buy_nums.value = selectedNames.length ? String(selectedNames.length) : "";
}

function syncTicketSelection() {
  const option = ticketPriceSelect.selectedOptions[0];
  form.elements.ticket_price.value = option ? option.value : "";
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const rawText = await response.text();
  let data;
  try {
    data = JSON.parse(rawText);
  } catch (error) {
    const snippet = rawText.trim().slice(0, 120) || "empty response";
    throw new Error(`服务返回了非 JSON 内容（${response.status}）：${snippet}`);
  }
  if (!response.ok) {
    throw new Error(data.message || "请求失败");
  }
  if (data.ok === false) {
    throw new Error(data.message || "请求失败");
  }
  return data;
}

async function refreshState() {
  const state = await requestJson("/api/state");
  const config = { ...state.config, mode: state.config.mode || "qr" };
  writeForm(config);
  renderSystemInfo(state.system);
  renderCombinedStatus(state.status, state.login);
}

async function saveConfig() {
  const data = await requestJson("/api/config", {
    method: "POST",
    body: JSON.stringify(readForm()),
  });
  showFlash(`配置已保存到 ${data.path}`);
}

async function runDoctor() {
  const data = await requestJson("/api/doctor", {
    method: "POST",
    body: JSON.stringify(readForm()),
  });
  renderDoctorReport(data.report);
  showFlash(data.ok ? "体检通过，可以继续试跑。" : "体检发现问题，先看右侧结果。", data.ok ? "success" : "error");
}

async function resolveTicket(silent = false) {
  const data = await requestJson("/api/ticket/resolve", {
    method: "POST",
    body: JSON.stringify(readForm()),
  });
  renderTicketSummary(data.ticket);
  if (!silent) {
    showFlash("演出信息已加载，可以选择票档了。");
  }
}

async function loadCustomers(silent = false) {
  const data = await requestJson("/api/customers");
  const selectedNames = form.elements.viewer.value
    ? form.elements.viewer.value.split("\n").map((name) => name.trim()).filter(Boolean)
    : [];
  renderCustomers(data.customers, selectedNames);
  if (!silent) {
    showFlash("常用购票人已加载。");
  }
}

async function startRun() {
  const data = await requestJson("/api/run/start", {
    method: "POST",
    body: JSON.stringify(readForm()),
  });
  showFlash(`脚本已启动，PID ${data.pid}`);
  await refreshRunStatus();
}

async function startQrLogin() {
  const data = await requestJson("/api/login/qr/start", {
    method: "POST",
    body: JSON.stringify(readForm()),
  });
  showFlash(`扫码登录已启动，PID ${data.pid}`);
  await refreshLoginStatus();
}

async function stopQrLogin() {
  const data = await requestJson("/api/login/stop", { method: "POST", body: JSON.stringify({}) });
  showFlash(data.message);
  await refreshLoginStatus();
}

async function clearCookies() {
  const data = await requestJson("/api/login/clear", { method: "POST", body: JSON.stringify({}) });
  showFlash(data.message);
  await refreshLoginStatus();
}

async function stopRun() {
  const data = await requestJson("/api/run/stop", { method: "POST", body: JSON.stringify({}) });
  showFlash(data.message);
  await refreshRunStatus();
}

let lastStatus = null;
let lastLoginStatus = null;

async function refreshRunStatus() {
  lastStatus = await requestJson("/api/run/status");
  renderCombinedStatus(lastStatus, lastLoginStatus);
}

async function refreshLoginStatus() {
  lastLoginStatus = await requestJson("/api/login/status");
  renderCombinedStatus(lastStatus, lastLoginStatus);
}

document.getElementById("refreshStateButton").addEventListener("click", () => refreshState().catch((err) => showFlash(err.message, "error")));
document.getElementById("resolveTicketButton").addEventListener("click", () => resolveTicket().catch((err) => showFlash(err.message, "error")));
document.getElementById("saveButton").addEventListener("click", () => saveConfig().catch((err) => showFlash(err.message, "error")));
document.getElementById("doctorButton").addEventListener("click", () => runDoctor().catch((err) => showFlash(err.message, "error")));
document.getElementById("startButton").addEventListener("click", () => startRun().catch((err) => showFlash(err.message, "error")));
document.getElementById("stopButton").addEventListener("click", () => stopRun().catch((err) => showFlash(err.message, "error")));
document.getElementById("startQrButton").addEventListener("click", () => startQrLogin().catch((err) => showFlash(err.message, "error")));
document.getElementById("refreshLoginButton").addEventListener("click", () => refreshLoginStatus().catch((err) => showFlash(err.message, "error")));
document.getElementById("stopQrButton").addEventListener("click", () => stopQrLogin().catch((err) => showFlash(err.message, "error")));
document.getElementById("clearCookiesButton").addEventListener("click", () => clearCookies().catch((err) => showFlash(err.message, "error")));
document.getElementById("loadCustomersButton").addEventListener("click", () => loadCustomers().catch((err) => showFlash(err.message, "error")));
ticketPriceSelect.addEventListener("change", syncTicketSelection);

form.elements.modeQr.addEventListener("change", () => setMode("qr"));
form.elements.modeAccount.addEventListener("change", () => setMode("account"));

refreshState().catch(() => {});
setInterval(() => {
  refreshRunStatus().catch(() => {});
  refreshLoginStatus().catch(() => {});
}, 2000);
