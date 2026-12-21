"use strict";

const $ = (selector) => document.querySelector(selector);
const root = $("#app"),
  dialog = $("#dialog"),
  tip = $("#tip"),
  notice = $("#notice");
const pages = {
  home: ["LayoutDashboard", "Обзор"],
  requests: ["ClipboardList", "Заявки"],
  clients: ["Users", "Клиенты"],
  accounts: ["Wallet", "Счета"],
  entries: ["ArrowLeftRight", "Операции"],
  report: ["ChartColumn", "Отчёты"],
  events: ["History", "Журнал действий"],
};
const roles = { operator: "Оператор", manager: "Руководитель" };
const kindIcons = {
  transfer: "ArrowLeftRight",
  deposit: "ArrowDownRight",
  withdraw: "ArrowUpRight",
  block: "Lock",
  unblock: "ShieldCheck",
  close: "CircleX",
  open: "Wallet",
};
const tones = {
  deposit: "mint",
  transfer: "blue",
  withdraw: "orange",
  open: "violet",
  unblock: "mint",
  block: "red",
  close: "red",
};
const state = { days: "7", filters: {}, query: "", page: 0, view: "home" };
let data = {},
  me,
  session,
  toastTimer,
  seq = 0;
const operator = () => me.role === "operator";
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const ic = (name, size = 18) =>
  `<svg aria-hidden="true" class="icon" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><use href="/icons.svg#${name}"/></svg>`;
const logo = `<div class="logo"><img alt="" width="35" height="35" src="/mark.svg">BankFlow</div>`;
const id = (n) => String(n).padStart(4, "0");
const requestNo = (n) => "З-" + id(n);
const acc = (n) => (n ? "СЧ-" + id(n) : "—");
const cid = (n) => "К-" + id(n);
const rub = (n) =>
  new Intl.NumberFormat("ru-RU", {
    minimumFractionDigits: n % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(n / 100) + " ₽";
const phone = (v) =>
  v.replace(/(\+7)(\d{3})(\d{3})(\d\d)(\d\d)/, "$1 ($2) $3-$4-$5");
const dt = (s, opt) =>
  new Date(s.length === 10 ? s + "T12:00" : s)
    .toLocaleDateString(
      "ru-RU",
      opt || {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      },
    )
    .replace(" г.", "");
const init = (s) =>
  esc(
    s
      .split(" ")
      .slice(0, 2)
      .map((x) => x[0])
      .join(""),
  );
const person = (s, n) =>
  `<span class="person"><span class="avatar color${n % 5}">${init(s)}</span>${esc(s)}</span>`;
const acct = (n) => data.accounts.find((a) => a.id === +n);
const client = (n) => data.clients.find((c) => c.id === +n);
const getReq = (n) => data.requests.find((r) => r.id === +n);
const badge = (s) =>
  `<span class="badge ${s}">${session.states[s] || session.accountStates[s]}</span>`;
const btn = (key, txt, ico = "", cl = "", n = "") =>
  `<button type="button" class="btn ${cl}" data-act="${key}" data-id="${n}" aria-label="${esc(txt)}" title="${esc(txt)}">${ico ? ic(ico) : ""}${cl.includes("square") ? "" : esc(txt)}</button>`;
const file = (key, txt, args = "") =>
  `<a class="btn" href="/api/${key}.csv${args}" download>${ic("Download", 17)}${txt}</a>`;
const option = (v, title, selected) =>
  `<option value="${esc(v)}" ${String(v) === String(selected) ? "selected" : ""}>${esc(title)}</option>`;
const options = (map, sel, all) =>
  (all ? option("", all, sel) : "") +
  Object.entries(map)
    .map(([k, v]) => option(k, v, sel))
    .join("");
const period = () =>
  `<label class="period">${ic("CalendarDays", 16)}<select aria-label="Период отчёта" id="period">${options({ 7: "7 дней", 14: "14 дней", 30: "30 дней" }, state.days)}</select>${ic("ChevronDown", 15)}</label>`;
const empty = (message) =>
  `<div class="empty">${ic("Inbox", 26)}${esc(message)}</div>`;
const pair = (key, v) =>
  `<div class="pair"><span>${key}</span><b>${v}</b></div>`;
function toast(message, error = false) {
  notice.textContent = message;
  notice.className = error ? "error" : "";
  notice.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (notice.hidden = true), 4000);
}
function show(title, html, wide = false) {
  dialog.className = wide ? "wide" : "";
  dialog.innerHTML = `<header><h2 id="modal-title">${esc(title)}</h2>${btn("dismiss", "Закрыть", "X", "square flat")}</header>${html}`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
function fail(e) {
  const error = document.querySelector(
    dialog.open ? "dialog .error-box" : ".login .error-box",
  );
  if (error) {
    error.textContent = e.message;
    error.scrollIntoView({ block: "nearest" });
  } else if (me) toast(e.message, true);
  else
    root.innerHTML = `<div class="startup">${esc(e.message)} ${btn("retry", "Повторить", "RefreshCw")}</div>`;
}
async function api(path, method = "GET", payload) {
  let res;
  try {
    res = await fetch("/api/" + path, {
      method,
      headers: payload ? { "Content-Type": "application/json" } : {},
      body: payload ? JSON.stringify(payload) : undefined,
    });
  } catch {
    throw Error("Нет связи с сервером. Проверьте, запущен ли app.py.");
  }
  const body = await res.json();
  if (!res.ok) {
    if (res.status === 401 && me) {
      dialog.close();
      me = null;
      login(false);
    }
    throw Error(body.error || "Не удалось выполнить запрос.");
  }
  return body;
}
function login(reg = session.setup) {
  document.title = "Вход в BankFlow";
  root.innerHTML = `<main class="login"><section>${logo}<h1>${reg ? "Регистрация" : "Вход в систему"}</h1><p>${session.setup ? "Первая учётная запись получит роль руководителя." : "Рабочее место сотрудника отделения"}</p>
  <form data-form="${reg ? "register" : "login"}">
  ${reg ? '<label>Имя и фамилия<input name="name" minlength="2" required maxlength="50"></label>' : ""}
  <label>Электронная почта<input type="email" name="email" autocomplete="email" maxlength="120" required></label>
  <label>Пароль<input type="password" name="password" autocomplete="${reg ? "new-password" : "current-password"}" placeholder="От 8 символов" minlength="8" maxlength="128" required></label>
  <div class="error-box" role="alert"></div><button class="btn primary">${reg ? "Зарегистрироваться" : "Войти"}</button>
  ${btn(reg ? "login" : "register", reg ? "Уже есть аккаунт" : "Создать аккаунт", "", "link")}
  </form>${session.demo ? `<hr><p>Войти в учебный кабинет</p><div class="toolbar">${btn("demo", "Оператор", "UserRound", "", "operator")}${btn("demo", "Руководитель", "ShieldCheck", "", "manager")}</div>` : ""}</section></main>`;
}
function reset() {
  state.filters = {};
  state.query = "";
  state.page = 0;
}
async function start(auto = false) {
  session = await api("session");
  me = session.user;
  if (auto && session.demo && !me && !localStorage.getItem("bankflow-out"))
    me = (await api("demo", "POST", { role: "operator" })).user;
  if (!me) return login();
  const name = location.hash.substring(1);
  state.view = Object.hasOwn(pages, name) ? name : "home";
  reset();
  await reload();
}
async function reload() {
  const n = ++seq;
  const fresh = await api("state?days=" + state.days);
  if (n !== seq || !me) return;
  data = fresh;
  render();
}
function go(view, filters = {}) {
  reset();
  state.view = view;
  state.filters = filters;
  if (location.hash !== "#" + view) history.pushState(null, "", "#" + view);
  dialog.close();
  render();
  window.scrollTo(0, 0);
}
function nav() {
  const links = Object.entries(pages)
    .map(
      ([
        k,
        [icon, title],
      ]) => `${k === "entries" ? '<div class="nav-title">Учёт и контроль</div>' : ""}
    <a href="#${k}" data-act="nav" data-id="${k}" ${state.view === k ? 'aria-current="page"' : ""}>${ic(icon, 20)}<span>${title}</span>
    ${k === "requests" && pending() ? `<b>${pending()}</b>` : ""}</a>`,
    )
    .join("");
  return `<div class="backdrop" data-act="menu"></div><aside>${logo}<div class="nav-title">Отделение</div><nav>${links}</nav>
    <div class="footnav">${session.demo ? `<div class="demo"><span></span>Учебный режим</div>` : ""}${btn("help", "Как работать", "CircleHelp", "flat")}
    <button type="button" class="profile" data-act="profile"><span class="avatar">${init(me.name)}</span><span class="user">${esc(me.name)}<small>${roles[me.role]}</small></span>${ic("ChevronsUpDown", 16)}</button></div></aside>`;
}
function pending() {
  return data.requests.filter((r) => r.status === "pending").length;
}
function render() {
  tip.hidden = true;
  const v = state.view,
    title = v === "home" ? "Обзор отделения" : pages[v][1];
  document.title = title + " · BankFlow";
  const actions = {
    home: operator()
      ? btn("new", "Новая заявка", "Plus", "primary")
      : btn("queue", "К рассмотрению", "ClipboardList", "primary"),
    clients: operator()
      ? btn("new-client", "Новый клиент", "Plus", "primary")
      : "",
    accounts: operator() ? btn("open", "Открыть счёт", "Plus", "primary") : "",
    requests: operator()
      ? btn("new", "Новая заявка", "Plus", "primary")
      : btn("queue", "На рассмотрении", "Filter", "primary"),
    entries: file("entries", "Выгрузить CSV"),
    report:
      file("report", "Скачать CSV", "?days=" + state.days) +
      btn("print", "Печать", "Printer", "primary"),
  };
  const subtitle = {
    home: dt(session.today, {
      day: "numeric",
      month: "long",
      year: "numeric",
      weekday: "long",
    }),
    clients: "Карточки клиентов и связанные счета",
    accounts: "Состояние счетов и выписки",
    requests: "Регистрация и согласование операций",
    entries: "Движение по счетам после исполнения заявок",
    report: "Сводка по отделению за выбранный период",
    events: "История изменений в отделении",
  };
  root.innerHTML = `<div class="layout">${nav()}<main>
    <div class="mobile">${btn("menu", "Меню", "Menu", "square")}${logo}${btn("profile", "Профиль", "UserRound", "square")}</div>
    <header class="page"><div><h1>${title}</h1><p>${subtitle[v]}</p></div><div class="toolbar">
    ${session.demo && v === "home" ? btn("switch", operator() ? "Войти как руководитель" : "Войти как оператор", "ArrowLeftRight", "switch") : ""}
    ${btn("refresh", "Обновить", "RefreshCw", "square")}${actions[v] || ""}</div></header>
    ${v === "home" ? overview() : v === "report" ? report() : registry(v)}
    </main></div>`;
  if (v === "home" || v === "report") drawChart();
}
function card(key, icon, txt, value, tone) {
  return `<button class="card ${tone}" data-act="card" data-id="${key}"><span class="stat-head"><span class="chip">${ic(icon, 18)}</span>${txt}${ic("ArrowUpRight", 15)}</span><strong>${value}</strong></button>`;
}
function overview() {
  const funds = data.accounts.reduce((v, x) => v + x.balance, 0);
  const list = data.requests.filter((r) => r.status === "pending");
  return `<section class="stats">
    ${card("accounts", "Wallet", "Остаток на счетах", rub(funds), "total")}
    ${card("clients", "Users", "Клиенты", data.clients.length, "blue")}
    ${card("active", "Layers3", "Активные счета", data.accounts.filter((r) => r.status === "active").length, "mint")}
    ${card("queue", "Clock3", "На рассмотрении", list.length, "orange")}
  </section>${charts()}
  <section class="panel waiting"><header><h2>Заявки на рассмотрении</h2>${btn("all", "Все заявки", "ArrowRight", "link tail")}</header>
   ${list.length ? table("requests", list.slice(0, 5)) : empty("Все заявки обработаны")}</section>`;
}
function charts() {
  const r = data.report,
    total = Object.values(r.states).reduce((x, y) => x + y, 0);
  let sum = 0;
  const labels = ["approved", "pending", "rejected", "cancelled"];
  const colors = ["#3565ed", "#ffb13b", "#f36a77", "#a8b5cb"];
  let stops = labels
    .map((key, i) => {
      const start = sum;
      sum += (r.states[key] * 100) / (total || 1);
      return colors[i] + " " + start + "% " + sum + "%";
    })
    .join(", ");
  const legend = labels
    .map(
      (key, i) =>
        `<button data-act="slice" data-id="${key}" class="key"><i style="background:${colors[i]}"></i>${{ approved: "Исполнено", pending: "На рассмотрении", rejected: "Отклонено", cancelled: "Отозвано" }[key]}<b>${r.states[key]}</b></button>`,
    )
    .join("");
  return `<section class="charts">
  <article class="panel graph"><header><h2>Движение средств</h2>${period()}</header>
  <div class="legend"><span><i></i>Пополнения</span><span><i></i>Снятия</span></div>
  <div id="plot"></div></article>
  <article class="panel ring"><header><h2>Статусы заявок</h2><span class="sub">${state.days} дней</span></header>
  <div class="ring-body"><div class="donut" style="background:${total ? "conic-gradient(" + stops + ")" : "#e5e9f4"}"><div><strong>${total}</strong><small>Всего</small></div></div>
  <div class="labels">${legend}</div></div></article></section>`;
}
function drawChart() {
  const node = $("#plot");
  if (!node) return;
  const days = data.report.days,
    W = Math.max(node.clientWidth, 215),
    H = 185,
    L = 52,
    R = 14,
    B = 29,
    T = 11;
  const peak = Math.max(
    1,
    ...days.map((d) => Math.max(d.deposit, d.withdraw) / 100),
  );
  const unit = 10 ** Math.floor(Math.log10(peak / 4));
  const step = Math.ceil(peak / 4 / unit) * unit;
  const gap = (W - L - R) / (days.length - 1),
    x = (i) => L + i * gap,
    y = (v) => H - B - ((H - B - T) * v) / 100 / (4 * step);
  const short = (v) =>
    v >= 1e6
      ? v / 1e6 + " млн"
      : v >= 1e3
        ? v / 1000 + " тыс."
        : String(Number(v.toPrecision(3)));
  let lines = "",
    marks = "";
  for (let i = 0; i <= 4; i++) {
    const py = y(i * step * 100);
    lines += `<path d="M${L},${py} H${W - R}" stroke="#dfe5ee" stroke-dasharray="3 4"/><text text-anchor="end" x="${L - 10}" y="${py + 4}">${short(step * i)}</text>`;
  }
  const num = Math.min(days.length, Math.max(3, Math.floor((W - L) / 60)));
  for (let j = 0; j < num; j++) {
    const i = Math.round(((days.length - 1) * j) / (num - 1)),
      day = days[i].day.split("-");
    lines += `<text x="${x(i)}" y="${H - 4}" text-anchor="middle">${day[2]}.${day[1]}</text>`;
  }
  for (const [key, color] of [
    ["deposit", "#3468f8"],
    ["withdraw", "#0ab596"],
  ]) {
    let d = "M" + x(0) + "," + y(days[0][key]);
    days.forEach((item, i) => {
      const py = y(item[key]);
      if (i > 0)
        d += ` C${x(i - 1) + gap * 0.44} ${y(days[i - 1][key])} ${x(i) - gap * 0.44} ${py} ${x(i)} ${py}`;
      if (days.length === 7)
        marks += `<circle cx="${x(i)}" cy="${py}" r="3.7" fill="white" stroke="${color}" stroke-width="2.4"/>`;
    });
    lines += `<defs><linearGradient id="${key}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".17"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/></linearGradient></defs><path d="${d} L${x(days.length - 1)},${H - B} L${L},${H - B} Z" fill="url(#${key})"/><path d="${d}" stroke="${color}" stroke-width="2.8" fill="none" stroke-linejoin="round"/>`;
  }
  days.forEach((day, i) => {
    marks += `<rect x="${x(i) - gap / 2}" y="0" width="${gap}" height="${H}" fill="transparent" tabindex="0" data-day="${i}" aria-label="${dt(day.day, { day: "numeric", month: "long" })}. Пополнения ${rub(day.deposit)}, снятия ${rub(day.withdraw)}"/>`;
  });
  node.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">${lines}${marks}</svg>`;
}
function chartTip(e) {
  const target = e.target.closest("[data-day]");
  if (!target) {
    tip.hidden = true;
    return;
  }
  const d = data.report.days[target.dataset.day],
    box = target.getBoundingClientRect();
  tip.innerHTML = `<b>${dt(d.day, { day: "numeric", month: "long" })}</b><br>Пополнения ${rub(d.deposit)}<br>Снятия ${rub(d.withdraw)}`;
  tip.hidden = false;
  tip.style.left =
    Math.max(
      6,
      Math.min(
        innerWidth - tip.offsetWidth - 8,
        box.x + box.width / 2 - tip.offsetWidth / 2,
      ),
    ) + "px";
  tip.style.top = Math.max(5, box.top - tip.offsetHeight + 30) + "px";
}
function report() {
  const r = data.report;
  const cols = (d) =>
    ["deposit", "withdraw", "transfer"]
      .map((k) => `<td>${rub(d[k])}</td>`)
      .join("");
  return `${charts()}<section class="panel"><header><h2>Обороты по дням</h2><span class="badge ${r.mismatch ? "rejected" : "approved"}">${r.mismatch ? "Есть расхождения" : "Остатки сверены"}</span></header>
  <div class="scroll"><table><thead><tr><th>Дата</th><th>Пополнения</th><th>Снятия</th><th>Переводы</th></tr></thead>
  <tbody><tr class="totals"><td>Итого</td>${cols(r.totals)}</tr>${[...r.days]
    .reverse()
    .map(
      (d) =>
        `<tr><td>${dt(d.day, { day: "numeric", month: "long" })}</td>${cols(d)}</tr>`,
    )
    .join("")}</tbody></table></div>
  <p class="footnote">Обороты сгруппированы по дате исполнения. Внутренний перевод учтён один раз. Статусы показаны для заявок, созданных за выбранный период. Сверка сравнивает все остатки с суммой проводок по каждому счёту.</p></section>`;
}

function table(view, items) {
  const headers = {
    requests: ["Заявка", "Клиент", "Операция", "Сумма", "Статус", "Создана"],
    clients: ["Клиент", "Код", "Телефон", "Счета", "Остаток"],
    accounts: ["Счёт", "Клиент", "Остаток", "Статус", "Открыт"],
    entries: ["Время", "Операция", "Клиент", "Счёт", "Изменение", "Остаток"],
    events: ["Время", "Сотрудник", "Действие", "Клиент", "Заявка"],
  }[view];
  const rows = items
    .map((r) => {
      let key = r.id,
        act = view,
        values;
      const type = () =>
        `<span class="type"><span class="type-icon ${tones[r.kind]}">${ic(kindIcons[r.kind], 15)}</span>${session.kinds[r.kind]}</span>`;
      if (view === "requests") {
        values = [
          `<strong class="ref">${requestNo(key)}</strong>`,
          person(r.client, r.client_id),
          type(),
          `<strong>${r.amount ? rub(r.amount) : "—"}</strong>`,
          badge(r.status),
          dt(r.created_at),
        ];
      } else if (view === "clients") {
        const list = data.accounts.filter((a) => a.client_id === key);
        values = [
          person(r.name, key),
          cid(key),
          phone(r.phone),
          list.length,
          rub(list.reduce((s, a) => s + a.balance, 0)),
        ];
      } else if (view === "accounts") {
        values = [
          `<strong class="ref">${acc(key)}</strong>`,
          person(r.client, r.client_id),
          `<strong>${rub(r.balance)}</strong>`,
          badge(r.status),
          dt(r.opened_at),
        ];
      } else if (view === "entries") {
        act = "requests";
        key = r.request_id;
        values = [
          dt(r.created_at),
          type(),
          esc(r.client),
          acc(r.account_id),
          signed(r.delta),
          rub(r.balance_after),
        ];
      } else {
        key = r.request_id || r.client_id;
        act = r.request_id ? "requests" : "clients";
        values = [
          dt(r.created_at),
          esc(r.actor),
          esc(r.action),
          esc(r.client),
          r.request_id ? requestNo(key) : "—",
        ];
      }
      return `<tr data-act="${act}" data-id="${key}" tabindex="0">${values.map((v, i) => `<td data-caption="${headers[i]}">${v}</td>`).join("")}<td>${ic("ChevronRight", 16)}</td></tr>`;
    })
    .join("");
  return `<div class="scroll"><table class="data ${view}"><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}<th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function signed(n) {
  return `<b class="${n > 0 ? "positive" : "negative"}">${n > 0 ? "+" : ""}${rub(n)}</b>`;
}
function filter(key, opts, txt) {
  return `<select data-filter="${key}" aria-label="${txt}">${options(opts, state.filters[key], txt)}</select>`;
}
function registry(v) {
  let filters = "";
  if (v === "requests") {
    filters =
      filter("status", session.states, "Все статусы") +
      filter("kind", session.kinds, "Все операции") +
      filter(
        "days",
        { 7: "7 дней", 14: "14 дней", 30: "30 дней" },
        "Всё время",
      );
  }
  if (v === "accounts")
    filters = filter("status", session.accountStates, "Все статусы");
  if (v === "entries")
    filters = filter(
      "account_id",
      Object.fromEntries(data.accounts.map((a) => [a.id, acc(a.id)])),
      "Все счета",
    );
  const placeholder = {
    requests: "Номер, клиент или операция",
    clients: "ФИО, телефон или код",
    accounts: "Номер счёта или клиент",
    entries: "Номер заявки или клиент",
    events: "Сотрудник, действие или клиент",
  };
  return `<section class="panel registry"><div class="filters">
  <label class="search">${ic("Search")}<input id="search" aria-label="Поиск" type="search" autocomplete="off" placeholder="${placeholder[v]}" value="${esc(state.query)}"></label>
  ${filters}${btn("clear", "Сбросить", "RotateCcw", "square")}</div><div id="results">${results(v)}</div></section>`;
}
function results(v) {
  const f = state.filters,
    q = state.query.toLowerCase().trim();
  let list = data[v].filter((r) => {
    if (f.days && r.created_at.slice(0, 10) < data.report.days[0].day)
      return false;
    if (
      (f.kind && f.kind !== r.kind) ||
      (f.status && r.status !== f.status) ||
      (f.account_id && +f.account_id !== r.account_id)
    )
      return false;
    if (!q) return true;
    let values = [
      r.client,
      r.name,
      r.phone,
      r.recipient,
      r.note,
      r.author,
      r.action,
      r.actor,
      r.id,
      session.kinds[r.kind],
      session.states[r.status],
    ];
    if (v === "requests")
      values.push(requestNo(r.id), acc(r.account_id), acc(r.target_id));
    if (v === "accounts") values.push(acc(r.id));
    if (v === "clients") values.push(cid(r.id), phone(r.phone));
    if (r.request_id) values.push(requestNo(r.request_id), acc(r.account_id));
    return values.join(" ").toLowerCase().includes(q);
  });
  const limit = 10;
  state.page = Math.max(
    0,
    Math.min(state.page, Math.ceil(list.length / limit) - 1),
  );
  let start = state.page * limit;
  const args = new URLSearchParams(Object.entries(f).filter(([, v]) => v));
  return `<div class="listing"><span>Найдено <b>${list.length}</b></span>${!q && v === "requests" ? file("requests", "Скачать CSV", "?" + args) : ""}</div>
  ${list.length ? table(v, list.slice(start, start + limit)) : empty(q || Object.values(f).some(Boolean) ? "Записей по этим фильтрам нет" : "Пока нет записей")}
  ${
    list.length > limit
      ? `<div class="pages"><span>${start + 1}–${Math.min(start + limit, list.length)} из ${list.length}</span>
    <button class="btn square" data-act="prev" aria-label="Назад" ${!start ? "disabled" : ""}>${ic("ChevronLeft")}</button>
    <button class="btn square" data-act="next" aria-label="Далее" ${start + limit >= list.length ? "disabled" : ""}>${ic("ChevronRight")}</button></div>`
      : ""
  }`;
}
const errorBox = '<div class="error-box" role="alert"></div>';
const footer = (label) =>
  `${errorBox}<footer>${btn("dismiss", "Отмена")}<button class="btn primary" type="submit">${label}</button></footer>`;
function profile() {
  show(
    "Профиль",
    `<div class="details">${pair("Сотрудник", esc(me.name))}${pair("Роль", roles[me.role])}${pair("Почта", esc(me.email))}</div>
    ${session.demo ? `<p class="hint">Учебная база содержит вымышленных клиентов. Используйте тестовые данные.</p><div class="toolbar">${btn("demo", "Оператор", "UserRound", operator() ? "primary" : "", "operator")}${btn("demo", "Руководитель", "ShieldCheck", !operator() ? "primary" : "", "manager")}</div>` : ""}
    <footer>${btn("logout", "Выйти из системы", "LogOut", "danger")}</footer>`,
  );
}
function help() {
  show(
    "Как работать в BankFlow",
    `<section class="guide">
  <p><b>1. Оператор регистрирует клиента.</b> В разделе «Клиенты» создайте карточку и откройте её. Нажмите «Открыть счёт» и подайте заявку.</p>
  <p><b>2. Руководитель проверяет заявку.</b> Откройте её в очереди и нажмите «Подтвердить» или укажите причину отказа. В учебном режиме переключайтесь между ролями через профиль.</p>
  <p><b>3. Оператор оформляет пополнение.</b> Введите сумму в рублях, затем передайте заявку руководителю. После исполнения остаток изменится.</p>
  <p><b>4. Проверьте результат.</b> В разделе «Счета» выберите нужную строку и скачайте выписку. Для перевода появятся две записи с одним номером заявки.</p>
  ${session.demo ? "<p class='hint'>Быстрый пример. Под ролью руководителя откройте заявку З-0201 на 12 500 ₽. После подтверждения проверьте счета СЧ-0001 и СЧ-0002.</p>" : ""}</section>`,
  );
}
function editClient(n) {
  const c = client(n) || {};
  show(
    c.id ? "Изменить данные" : "Новый клиент",
    `<form data-form="client" data-id="${c.id || ""}" data-revision="${c.revision || ""}">
    <label>Фамилия и имя<input name="name" maxlength="90" value="${esc(c.name)}" placeholder="Иванов Павел" required></label>
    <label>Телефон<input name="phone" type="tel" maxlength="25" value="${esc(c.phone)}" placeholder="+7 000 000-00-00" required></label>
    <p class="hint">Используйте вымышленные данные. Номер телефона должен быть уникальным.</p>
    ${footer(c.id ? "Сохранить" : "Добавить клиента")}</form>`,
  );
}
function clientInfo(n) {
  const c = client(n),
    list = data.accounts.filter((a) => a.client_id === c.id);
  show(
    c.name,
    `<div class="details">${pair("Код клиента", cid(c.id))}${pair("Телефон", phone(c.phone))}${pair("Дата регистрации", dt(c.created_at))}</div>
  <h3>Счета клиента</h3>${list.map((a) => `<button class="item" data-act="accounts" data-id="${a.id}"><span>${acc(a.id)}</span>${badge(a.status)}<strong>${rub(a.balance)}</strong>${ic("ChevronRight", 16)}</button>`).join("") || empty("Счетов пока нет")}
  ${operator() ? `<footer>${btn("edit", "Изменить", "Pencil", "", n)}${btn("open", "Открыть счёт", "Plus", "primary", n)}</footer>` : ""}`,
  );
}
function accountInfo(n) {
  const a = acct(n),
    entries = data.entries.filter((e) => e.account_id === a.id);
  show(
    "Счёт " + acc(n),
    `<div class="details">${pair("Клиент", esc(a.client))}${pair("Статус", badge(a.status))}${pair("Дата открытия", dt(a.opened_at))}${pair("Остаток", rub(a.balance))}</div>
    <div class="toolbar action-row">${file("entries", "Выписка CSV", "?account_id=" + n)}
    ${operator() && a.status !== "closed" ? btn("for-account", "Новая заявка", "Plus", "primary", n) : ""}</div>
    <h3>Последние операции</h3>
    ${
      entries
        .slice(0, 5)
        .map(
          (e) =>
            `<button class="item" data-act="requests" data-id="${e.request_id}"><span>${session.kinds[e.kind]}<small>${dt(e.created_at)}</small></span><strong>${signed(e.delta)}</strong>${ic("ChevronRight", 16)}</button>`,
        )
        .join("") || empty("На этом счёте ещё не было движений")
    }
    ${entries.length > 5 ? btn("statement", "Все операции", "ArrowRight", "link tail", n) : ""}`,
  );
}
function requestInfo(n) {
  const r = getReq(n),
    wait = r.status === "pending";
  const history = data.events.filter((e) => e.request_id === r.id).reverse();
  const posts = data.entries
    .filter((e) => e.request_id === r.id)
    .sort((a, b) => a.id - b.id);
  show(
    "Заявка " + requestNo(n),
    `<div class="intro"><div class="type"><span class="type-icon ${tones[r.kind]}">${ic(kindIcons[r.kind], 19)}</span>${session.kinds[r.kind]}</div>${badge(r.status)}</div>
  <div class="details">${pair("Клиент", esc(r.client))}
  ${r.account_id ? pair(r.kind === "transfer" ? "Откуда" : "Счёт", acc(r.account_id)) : ""}
  ${r.target_id ? pair("Получатель", esc(r.recipient)) + pair("Куда", acc(r.target_id)) : ""}
  ${r.amount ? pair("Сумма", rub(r.amount)) : ""}
  ${r.note ? pair("Примечание", esc(r.note)) : ""}${r.reason ? pair("Причина", esc(r.reason)) : ""}</div>
  ${posts.length ? "<h3>Проводки и остатки</h3>" + posts.map((p) => `<button class="item" data-act="accounts" data-id="${p.account_id}"><span>${acc(p.account_id)}<small>Остаток ${rub(p.balance_after)}</small></span><strong>${signed(p.delta)}</strong>${ic("ChevronRight")}</button>`).join("") : ""}
  <h3>История</h3><div class="timeline">${history.map((e) => `<div><b>${esc(e.action)}</b><small>${esc(e.actor)} · ${dt(e.created_at)}</small></div>`).join("")}</div>
  ${wait ? (operator() ? (r.author_id === me.id ? `<footer>${btn("cancel", "Отозвать заявку", "RotateCcw", "danger", n)}</footer>` : "") : `${errorBox}<footer>${btn("reject", "Отклонить", "X", "danger", n)}${btn("approve", "Подтвердить", "Check", "primary", n)}</footer>`) : ""}`,
  );
}
function decision(act, n) {
  const r = getReq(n);
  const title = {
    reject: "Отклонить заявку",
    approve: "Подтвердить заявку",
    cancel: "Отозвать заявку",
  }[act];
  show(
    title + " " + requestNo(n),
    `<form data-form="decision" data-id="${n}" data-action="${act}">
    <div class="details">${pair("Операция", session.kinds[r.kind])}${pair("Клиент", esc(r.client))}${r.account_id ? pair("Счёт", acc(r.account_id)) : ""}${r.target_id ? pair("Получатель", esc(r.recipient) + " · " + acc(r.target_id)) : ""}${r.amount ? pair("Сумма", rub(r.amount)) : ""}</div>
    ${act === "reject" ? '<label>Причина отказа<textarea name="reason" maxlength="250" required placeholder="Укажите, что нужно исправить"></textarea></label>' : `<p class="hint">${act === "approve" ? "После подтверждения система сразу исполнит заявку." : "Состояние счетов и остатки не изменятся."}</p>`}
    ${footer(act === "approve" ? "Исполнить" : title)}</form>`,
  );
}

function newRequest(kind = "transfer", selected = null, c = null) {
  if (!data.clients.length) return editClient();
  if (!data.accounts.length) kind = "open";
  show(
    "Новая заявка",
    `<form data-form="request" data-nonce="${crypto.randomUUID()}">
   <label>Операция<select name="kind">${options(session.kinds, kind)}</select></label>
   <div id="conditional"></div>
   <label>Примечание<textarea name="note" maxlength="250" placeholder="Необязательно"></textarea></label>
   <small>Заявка поступит руководителю на рассмотрение.</small>${footer("Отправить заявку")}</form>`,
  );
  fields(kind, selected, c);
}
const accountOption = (a, n) =>
  option(a.id, acc(a.id) + " · " + a.client + " · " + rub(a.balance), n);
function fields(kind, n, c) {
  const active = data.accounts.filter(
    (a) =>
      a.status === (kind === "unblock" ? "blocked" : "active") &&
      (kind !== "close" || !a.balance),
  );
  const enabled =
    kind === "open" || active.length >= (kind === "transfer" ? 2 : 1);
  let html = "";
  if (kind === "open") {
    html = `<label>Клиент<select required name="client_id">${data.clients.map((x) => option(x.id, x.name + " · " + cid(x.id), c)).join("")}</select></label>`;
  } else if (!enabled) {
    html = `<p class="hint">${kind === "transfer" ? "Нужны два активных счёта." : kind === "unblock" ? "Нет заблокированных счетов." : kind === "close" ? "Нет активных счетов с нулевым остатком." : "Сначала откройте счёт."}</p>`;
  } else {
    html = `<label>${kind === "transfer" ? "Счёт отправителя" : "Счёт"}<select name="account_id" required>${active.map((a) => accountOption(a, n)).join("")}</select></label>`;
    if (kind === "transfer")
      html +=
        '<label>Счёт получателя<select name="target_id" required></select></label>';
    if (["transfer", "deposit", "withdraw"].includes(kind))
      html +=
        '<label>Сумма, ₽<input name="amount" inputmode="decimal" placeholder="0,00" maxlength="18" required></label>';
  }
  $("#conditional").innerHTML = html;
  $("#dialog button[type=submit]").disabled = !enabled;
  updateTargets();
}
function updateTargets() {
  const select = $("dialog [name=target_id]");
  if (!select) return;
  const src = +$("dialog [name=account_id]").value;
  select.innerHTML = data.accounts
    .filter((a) => a.status === "active" && a.id !== src)
    .map((a) => accountOption(a, select.value))
    .join("");
}
function toMinorUnits(value) {
  const clean = value.trim().replace(/[ \u00a0\u202f]/g, "");
  if (!/^\d{1,10}([,.]\d{1,2})?$/.test(clean))
    throw Error("Введите сумму в рублях, например 2500,50.");
  const [whole, cents = ""] = clean.split(/[,.]/);
  const result = Number(whole) * 100 + Number(cents.padEnd(2, "0"));
  if (!result) throw Error("Сумма должна быть больше нуля.");
  return result;
}
async function action(key, n) {
  switch (key) {
    case "menu":
      $(".layout").classList.toggle("expanded");
      break;
    case "refresh":
      await reload();
      toast("Данные обновлены");
      break;
    case "retry":
      return start(true);
    case "nav":
      return go(n);
    case "dismiss":
      dialog.close();
      break;
    case "help":
      return help();
    case "profile":
      return profile();
    case "switch":
      return action("demo", operator() ? "manager" : "operator");
    case "demo": {
      const result = await api("demo", "POST", { role: n });
      localStorage.removeItem("bankflow-out");
      dialog.close();
      me = result.user;
      reset();
      await reload();
      toast("Текущая роль — " + roles[me.role].toLowerCase());
      break;
    }
    case "logout":
      await api("logout", "POST", {});
      ++seq;
      dialog.close();
      me = null;
      data = {};
      localStorage.setItem("bankflow-out", "1");
      history.replaceState(null, "", "/");
      return start();
    case "login":
    case "register":
      return login(key === "register");
    case "all":
      return go("requests");
    case "queue":
      return go("requests", { status: "pending" });
    case "card":
      if (n === "queue") return action("queue");
      if (n === "active") return go("accounts", { status: "active" });
      return go(n);
    case "slice":
      return go("requests", { status: n, days: state.days });
    case "statement":
      return go("entries", { account_id: n });
    case "clear":
      reset();
      render();
      break;
    case "prev":
    case "next":
      state.page += key === "prev" ? -1 : 1;
      $("#results").innerHTML = results(state.view);
      $(".registry").scrollIntoView({ block: "start" });
      break;
    case "clients":
      return clientInfo(n);
    case "accounts":
      return accountInfo(n);
    case "requests":
      return requestInfo(n);
    case "new-client":
      return editClient();
    case "edit":
      return editClient(n);
    case "new":
      return newRequest();
    case "for-account":
      return newRequest(
        acct(n).status === "blocked" ? "unblock" : "deposit",
        n,
      );
    case "open":
      return newRequest("open", null, n);
    case "approve":
    case "reject":
    case "cancel":
      return decision(key, n);
    case "print":
      return window.print();
  }
}
async function save(form) {
  const content = Object.fromEntries(new FormData(form));
  const { id: n, form: key, nonce, action: act } = form.dataset;
  if (key === "login" || key === "register") {
    await api(key, "POST", content);
    localStorage.removeItem("bankflow-out");
    return start();
  }
  let result;
  if (key === "client") {
    if (n) content.revision = Number(form.dataset.revision);
    result = await api(
      "clients" + (n ? "/" + n : ""),
      n ? "PATCH" : "POST",
      content,
    );
  } else if (key === "request") {
    for (const k of ["account_id", "client_id", "target_id"])
      if (k in content) content[k] = Number(content[k]);
    if ("amount" in content) content.amount = toMinorUnits(content.amount);
    result = await api("requests", "POST", { ...content, nonce });
  } else if (key === "decision") {
    result = await api(`requests/${n}/decision`, "POST", {
      action: act,
      ...content,
    });
  }
  dialog.close();
  await reload();
  if (key === "client") {
    clientInfo(result.id);
    toast(n ? "Данные сохранены" : "Клиент добавлен");
  } else {
    requestInfo(result.id);
    toast(
      key === "request"
        ? "Заявка отправлена"
        : requestNo(result.id) + " · " + session.states[result.status],
    );
  }
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]");
  if (!b || b.dataset.busy) return;
  e.preventDefault();
  b.dataset.busy = "1";
  try {
    await action(b.dataset.act, b.dataset.id);
  } catch (err) {
    fail(err);
  } finally {
    delete b.dataset.busy;
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const submit = form.querySelector("button:not([type=button])");
  if (submit.disabled) return;
  submit.disabled = true;
  try {
    await save(form);
  } catch (err) {
    fail(err);
  } finally {
    submit.disabled = false;
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "search") {
    state.page = 0;
    state.query = e.target.value;
    $("#results").innerHTML = results(state.view);
  }
});
document.addEventListener("change", async (e) => {
  const el = e.target;
  if (el.name === "kind")
    fields(el.value, +$("dialog [name=account_id]")?.value);
  if (el.name === "account_id") updateTargets();
  if (el.id === "period" || el.dataset.filter === "days") {
    state.days = el.value || "7";
    if (el.dataset.filter === "days") {
      state.filters.days = el.value;
      state.page = 0;
    }
    try {
      await reload();
    } catch (err) {
      fail(err);
    }
  } else if (el.dataset.filter) {
    state.page = 0;
    state.filters[el.dataset.filter] = el.value;
    $("#results").innerHTML = results(state.view);
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") $(".layout")?.classList.remove("expanded");
  if ([" ", "Enter"].includes(e.key) && e.target.matches("tr[data-act]")) {
    e.preventDefault();
    e.target.click();
  }
});
document.addEventListener("pointerover", chartTip);
document.addEventListener("focusin", chartTip);
window.addEventListener("scroll", () => (tip.hidden = true));
window.addEventListener("resize", () => {
  tip.hidden = true;
  drawChart();
});
window.addEventListener("hashchange", () => {
  if (!me) return;
  reset();
  dialog.close();
  state.view = Object.hasOwn(pages, location.hash.slice(1))
    ? location.hash.slice(1)
    : "home";
  render();
});
start(true).catch(fail);
