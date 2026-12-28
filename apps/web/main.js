import "@fontsource-variable/manrope";
import "./style.css";
import {
  createElement,
  LayoutDashboard,
  FolderOpen,
  Files,
  ScanLine,
  ChartNoAxesCombined,
  CircleHelp,
  Bell,
  Search,
  Plus,
  ChevronRight,
  ArrowRight,
  ChevronDown,
  Menu,
  X,
  Clock3,
  Layers,
  TriangleAlert,
  CircleCheck,
  CalendarDays,
  SlidersHorizontal,
  FileText,
  Minus,
  ArrowLeft,
  History,
  Sparkles,
  Check,
  ClipboardList,
  UserRound,
  ArrowUpRight,
  Download,
} from "lucide";
const $ = (s) => document.querySelector(s);
const icon = (i, n = 19) =>
  createElement(i, {
    width: n,
    height: n,
    "stroke-width": 1.8,
    "aria-hidden": "true",
  }).outerHTML;
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
const btn = (a, t, c = "", label = "") =>
  `<button class="${c}" data-a="${a}" ${label ? 'aria-label="' + label + '" title="' + label + '"' : ""}>${t}</button>`;
const pages = [
  "Рабочий стол",
  "Реестр дел",
  "Документы",
  "Проверка ИИ",
  "Аналитика",
];
const symbols = [
  LayoutDashboard,
  FolderOpen,
  Files,
  ScanLine,
  ChartNoAxesCombined,
];
const states = ["Новое", "В работе", "Уточнение", "Готово", "У эксперта"];
const staff = ["Анна Смирнова", "Илья Белов", "Ольга Орлова"];
const titles = ["Заявление о ДТП", "Страховой полис", "Описание повреждений"];
const names =
  "Алексей Волков,Мария Соколова,Дмитрий Орлов,Елена Кузнецова,Михаил Петров,Ирина Лебедева,Андрей Морозов,Вера Васильева,Павел Сидоров,Олег Минин,Яна Фомина,Никита Жуков,Лев Романов,Алла Зайцева,Иван Крылов,Артур Котов,Ольга Новикова,Антон Белов,Вадим Сергеев,Олеся Попова,Юрий Власов,Максим Цветков,Виктор Носов,Руслан Рыбаков,Игорь Борисов,Анна Игнатьева,Инна Семёнова,Любовь Павлова,Лидия Фролова,Илья Исаев,Юлия Киселёва,Роман Громов".split(
    ",",
  );
const pad = (n) => String(n).padStart(2, "0");
const seed = () =>
  names
    .map((name, i) => ({
      name,
      id: "ДТП-" + String(i === 0 ? 17 : i === 16 ? 1 : i + 1).padStart(3, "0"),
      state: [
        1, 2, 1, 0, 4, 1, 2, 0, 0, 1, 1, 2, 0, 1, 4, 1, 2, 1, 3, 3, 0, 3, 2, 3,
        3, 0, 1, 3, 2, 3, 0, 3,
      ][i],
      owner: i % 3,
      day: 21 + Math.floor(i / 6),
      time: ["09:30", "10:00", "10:15", "12:00", "13:30", "15:00"][i % 6],
      docs: i % 5 === 0 || [1, 6, 11, 16, 22, 28].includes(i) ? 2 : 3,
      uncertain: [0, 2, 5, 8, 13, 16, 26].includes(i),
      date: [0, 2, 5, 8, 13, 16, 26].includes(i) ? "15.12.2025" : "15.12.2026",
      events: [],
    }))
    .map((c) => ({ ...c, docs: c.state === 3 ? 3 : c.docs }));
let list;
try {
  list = JSON.parse(localStorage.getItem("polis-demo-v4"));
} catch {}
list ||= seed();
let specialist = false,
  p = 0,
  claim,
  doc = 0,
  sheet = 1,
  zoom = 100,
  q = "",
  state = "",
  due = "",
  owner = "",
  check = "",
  tab = 0,
  modal = $("dialog"),
  timer;
const save = () => {
  try {
    localStorage.setItem("polis-demo-v4", JSON.stringify(list));
  } catch {
    notify("Хранилище недоступно. Изменения действуют до перезагрузки.");
  }
};
const notify = (t) => {
  clearTimeout(timer);
  $("#toast").textContent = t;
  timer = setTimeout(() => ($("#toast").textContent = ""), 4000);
};
const late = (c) => c.day === 21 && c.time < "10:30" && c.state !== 3;
const risk = (c) =>
  c.uncertain || c.date !== "15.12.2026" ? 1 : c.docs < 3 ? 2 : 0;
const count = (fn) => list.filter(fn).length;
const badge = (c) =>
  `<span class="badge s${c.state}">${states[c.state]}</span>`;
const date = (c) =>
  (c.day === 21 ? "Сегодня" : c.day === 22 ? "Завтра" : c.day + ".12") +
  ", " +
  c.time;
const avatar = (c) =>
  `<span class="avatar a${Number(c.id.slice(-2)) % 5}">${esc(
    c.name
      .split(/\s+/)
      .slice(0, 2)
      .map((x) => x[0])
      .join(""),
  )}</span>`;
const heading = (t, sub, extra = "") =>
  `<section class="heading"><div><h1 tabindex="-1">${t}</h1><div class="sub">${sub}</div></div>${extra}</section>`;
const add = () => btn("new", icon(Plus) + "Новое дело", "primary");
const reset = () => {
  q = state = due = owner = check = "";
  tab = 0;
};
const openPage = (i) => {
  reset();
  p = i;
  claim = null;
  render();
  window.scrollTo(0, 0);
  $("h1").focus({ preventScroll: true });
};
const openCase = (id, d = 0) => {
  specialist = false;
  claim = list.find((c) => c.id === id);
  doc = d;
  sheet = d === 0 && claim.uncertain ? 2 : 1;
  zoom = 100;
  render();
  window.scrollTo(0, 0);
  $("h1").focus({ preventScroll: true });
};
function render() {
  document.title = "Полис · " + (claim?.id || pages[p]);
  $("#app").innerHTML =
    `<aside><div class="logo"><svg width="35" height="38" viewBox="0 0 36 38" aria-hidden="true"><path fill="#72e0c3" d="M1 6 18 0l17 6v11q0 12-17 21V27q8-5 8-11v-4l-8-3-8 3v18Q1 23 1 16Z"/><path fill="white" d="m13 14 10-3v9l-10 4z"/></svg><strong>Полис</strong></div><nav>${pages.map((t, i) => btn("p" + i, icon(symbols[i], 21) + "<span>" + t + "</span>" + (i === 3 ? "<b>" + count((c) => risk(c) === 1) + "</b>" : ""), p === i ? "active" : "", t)).join("")}</nav><div class="bottom">${btn("help", icon(CircleHelp) + "<span>Помощь</span>", "", "Помощь")}<div class="demo"><i></i>Учебный стенд</div></div></aside><button aria-label="Закрыть меню" class="veil" data-a="menu"></button>
<div class="body"><header>${btn("menu", icon(Menu, 23), "hamb", "Меню")}<form id="search">${icon(Search)}<input type="search" aria-label="Поиск по делам" placeholder="Поиск по номеру дела или ФИО" value="${esc(q)}"><kbd>Ctrl K</kbd></form>
${btn("alerts", icon(Bell, 21), "bell", "Уведомления")}${btn(
      "profile",
      (specialist && claim
        ? '<span class="avatar me">' +
          staff[claim.owner]
            .split(" ")
            .map((x) => x[0])
            .join("") +
          "</span><span>" +
          staff[claim.owner] +
          "<small>Специалист</small></span>"
        : '<span class="avatar me">АС</span><span>Анна Смирнова<small>Оператор</small></span>') +
        icon(ChevronDown, 16),
      "profile",
      "Профиль",
    )}</header>
<main>${claim ? detail() : p === 0 ? dashboard() : p === 4 ? analytics() : registry()}</main></div>`;
}
const metricNames = ["Всего дел", "В работе", "На уточнении", "Просрочено"];
const filters = [() => true, (c) => c.state === 1, (c) => c.state === 2, late];
function spark(i, value) {
  const series = [
    [12, 16, 14, 20, 19, 24, 22, 28, 26],
    [4, 6, 5, 8, 7, 9, 6, 7, 8],
    [2, 4, 3, 5, 4, 3, 5, 4, 6],
    [1, 2, 1, 3, 2, 4, 2, 3, 2],
  ][i].concat(value);
  const xy = series.map((y, j) => [
    j * 10,
    33 -
      (29 * (y - Math.min(...series))) /
        (Math.max(...series) - Math.min(...series) || 1),
  ]);
  let path = "M" + xy[0];
  for (let j = 1; j < xy.length; j++)
    path +=
      " C" +
      (j * 10 - 5) +
      " " +
      xy[j - 1][1] +
      " " +
      (j * 10 - 5) +
      " " +
      xy[j][1] +
      " " +
      xy[j];
  return `<svg class="spark" viewBox="0 0 90 40" aria-hidden="true"><defs><linearGradient id="g${i}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".22"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><path d="${path}V40H0Z" fill="url(#g${i})"/><path d="${path}" stroke="currentColor" stroke-width="2" fill="none"/></svg>`;
}
function metrics() {
  return (
    '<div class="metrics">' +
    filters
      .map((f, i) =>
        btn(
          "metric" + i,
          `<span class="mi">${icon([Layers, Clock3, ClipboardList, TriangleAlert][i], 20)}</span>${metricNames[i]}<strong>${count(f)}</strong>${spark(i, count(f))}`,
          "panel m" + i,
        ),
      )
      .join("") +
    "</div>"
  );
}
function table(rows) {
  return rows.length
    ? `<div class="grid labels"><span>Номер дела</span><span>Заявитель</span><span>Статус</span><span>Срок</span></div>` +
        rows
          .map((c) =>
            btn(
              "open" + c.id,
              `<b>${c.id}</b><span class="person">${avatar(c)}${esc(c.name)}</span>${badge(c)}<span class="${late(c) ? "late" : ""}">${late(c) ? icon(Clock3, 14) : ""}${date(c)}</span>${icon(ChevronRight, 16)}`,
              "grid row",
            ),
          )
          .join("")
    : `<div class="empty">Дела не найдены. ${btn("reset", "Сбросить фильтры", "link")}</div>`;
}
const outcomes = ["Без замечаний", "Нужна сверка", "Неполный комплект"];
function ring() {
  let start = 0;
  const data = outcomes.map((_, i) => count((c) => risk(c) === i));
  return `<section class="panel summary"><h2>${icon(Sparkles, 19)}Проверка ИИ${btn("p3", icon(ArrowUpRight), "", "Открыть проверки")}</h2><div class="ring"><svg viewBox="0 0 120 120" aria-hidden="true">${data
    .map((n, i) => {
      const a = (n / list.length) * 100;
      const s = `<circle class="r${i}" cx="60" cy="60" r="52" pathLength="100" stroke-dasharray="${Math.max(0, a - 1.2)} 100" stroke-dashoffset="${-start}"/>`;
      start += a;
      return s;
    })
    .join(
      "",
    )}</svg><strong>${list.length}</strong><small>дел</small></div>${data.map((n, i) => btn("risk" + i, `<i class="r${i}"></i>${outcomes[i]}<b>${n}</b>`, "legend")).join("")}</section>`;
}
function activity() {
  return list
    .flatMap((c) => c.events.map((e) => ({ ...e, id: c.id })))
    .sort((a, b) => b.ts - a.ts)
    .concat([
      { id: "ДТП-017", t: "Нужна сверка даты", time: "10:24" },
      { id: "ДТП-002", t: "Запрошено уточнение", time: "10:12" },
      { id: "ДТП-004", t: "Дело зарегистрировано", time: "09:56" },
    ])
    .slice(0, 4)
    .map((e, i) =>
      btn(
        "open" + e.id,
        `<span class="mi m${i % 3}">${icon([ScanLine, Files, CircleCheck][i % 3], 17)}</span><span>${esc(e.t)}<small>${e.id} · ${e.time}</small></span>`,
        "event",
      ),
    )
    .join("");
}
function dashboard() {
  const rows = list
    .filter(
      (c) => c.state !== 3 && (!tab || (tab === 1 ? late(c) : c.owner === 0)),
    )
    .sort((a, b) => a.day - b.day || a.time.localeCompare(b.time));
  return (
    heading(
      pages[0],
      icon(CalendarDays, 16) + "Понедельник, 21 декабря 2026",
      add(),
    ) +
    metrics() +
    `<div class="columns"><section class="panel queue"><h2>Очередь дел ${btn("p1", "Весь реестр" + icon(ArrowRight, 16), "link")}</h2><div class="tabs">${["Все", "Просроченные", "Мои дела"].map((t, i) => btn("tab" + i, t, tab === i ? "chosen" : "")).join("")}</div>${table(rows.slice(0, 8))}</section><div class="side">${ring()}<section class="panel"><h2>Последние действия</h2>${activity()}</section></div></div>`
  );
}

const select = (key, values, val, label) =>
  `<select aria-label="${label}" id="${key}"><option value="">${label}</option>${values.map((t, i) => `<option value="${i}" ${String(i) === val ? "selected" : ""}>${t}</option>`).join("")}</select>`;
function registry() {
  const rows = list.filter(
    (c) =>
      (c.name + " " + c.id).toLowerCase().includes(q.toLowerCase()) &&
      (!state || +state === c.state) &&
      (!due || (+due ? c.day === 21 : late(c))) &&
      (!owner || +owner === c.owner) &&
      (!check || +check === risk(c)),
  );
  if (p === 3) rows.sort((a, b) => Number(!risk(a)) - Number(!risk(b)));
  return (
    heading(
      pages[p],
      p === 3
        ? "Учебные результаты · Правила № 1"
        : "Отдел урегулирования ДТП · Москва",
      p === 1 ? add() : "",
    ) +
    `<section class="panel"><div class="tools">${icon(SlidersHorizontal)}${select("state", states, state, "Все статусы")}${select("due", ["Просрочено", "Сегодня"], due, "Все сроки")}${select("owner", staff, owner, "Все сотрудники")}${select("check", outcomes, check, "Все проверки")}${btn("reset", "Сбросить", "link")}</div><h2>Найдено дел · ${rows.length}</h2>${
      p === 1 || !rows.length
        ? table(rows)
        : rows
            .map(
              (c) =>
                `<div class="record"><b>${c.id} · ${esc(c.name)}</b><div class="tools">${
                  p === 2
                    ? titles
                        .slice(0, c.docs)
                        .map((t, i) =>
                          btn(
                            "file" + i + c.id,
                            icon(FileText, 16) + t,
                            "outline",
                          ),
                        )
                        .join("")
                    : btn(
                        "open" + c.id,
                        outcomes[risk(c)] + icon(ChevronRight),
                        "link",
                      )
                }</div></div>`,
            )
            .join("")
    }</section>`
  );
}
function analytics() {
  return (
    heading(
      "Аналитика",
      "Отдел урегулирования ДТП · 21 декабря 2026",
      btn("export", icon(Download) + "Скачать сводку", "outline"),
    ) +
    metrics() +
    `<div class="columns"><section class="panel"><h2>Распределение по статусам</h2>${states
      .map((t, i) => {
        const n = count((c) => c.state === i);
        return btn(
          "state" + i,
          `${t}<b>${n}</b><progress value="${n}" max="${list.length}"></progress>`,
          "bar",
        );
      })
      .join(
        "",
      )}<h2>Нагрузка сотрудников</h2>${staff.map((t, i) => btn("owner" + i, t + "<b>" + count((c) => c.owner === i) + " дел</b>", "legend")).join("")}</section>${ring()}</div>`
  );
}
function viewer(c) {
  const policy = "ДЕМО-" + (108 + Number(c.id.slice(-3)));
  return `<section class="panel"><div class="tools">${titles
    .slice(0, c.docs)
    .map((t, i) => btn("doc" + i, t, i === doc ? "primary" : "outline"))
    .join("")}</div>
<div class="tools controls"><span>Страница ${sheet} из ${doc ? 1 : 2}</span>${doc ? "" : btn("flip", sheet === 1 ? "Далее" : "Назад", "link")}${btn("minus", icon(Minus), "", "Уменьшить")}${zoom}%${btn("plus", icon(Plus), "", "Увеличить")}</div>
<div class="paperbox" tabindex="0" aria-label="Область документа" role="region"><article style="font-size:${zoom}%"><small>УЧЕБНЫЙ ОБРАЗЕЦ · ${c.id}</small><h2>${titles[doc]}</h2><p>Заявитель<br><b>${esc(c.name)}</b></p>
<p>Номер полиса<br><b>${policy}</b></p>${doc === 1 ? "<p>Срок действия<br><mark>01.01.2026 — 31.12.2026</mark></p>" : doc === 2 ? "<p>Видимые повреждения<br>Царапины на заднем бампере.</p>" : sheet === 2 ? "<p>Дата происшествия<br><mark>15.12.2026</mark></p><p>Обстоятельства происшествия<br>При выезде с парковки произошло столкновение с другим автомобилем.</p>" : "<p>Прошу зарегистрировать обращение по факту дорожно-транспортного происшествия. Обстоятельства изложены на второй странице.</p>"}
<p>Регистрационный знак<br>Т${c.id.slice(-3)}СТ 77</p><hr>Страница ${sheet}</article></div></section>`;
}
function detail() {
  const c = claim;
  return (
    btn("back", icon(ArrowLeft, 16) + pages[p], "link") +
    heading(
      c.id + " " + badge(c),
      esc(c.name) + " · " + date(c),
      btn("history", icon(History) + "История", "outline"),
    ) +
    `${btn("jump", icon(ScanLine) + "К результатам проверки", "jump outline")}<div class="columns case">${viewer(c)}<section tabindex="-1" class="panel audit"><h2>${icon(Sparkles)}Проверка ИИ</h2><small>Учебная имитация · Правила № 1</small><p>Специалист · ${staff[c.owner]}</p>
<div class="note ${risk(c) === 1 ? "warn" : ""}"><b>${c.uncertain ? "Сверьте дату ДТП" : risk(c) === 1 ? "Дата отличается от источника" : "Дата подтверждена"}</b><p>${c.date} · ${c.uncertain ? "Уверенность 72 %" : c.reason ? "Исправлено вручную" : "Уверенность 98 %"}</p>${btn("source", "Заявление, стр. 2" + icon(ArrowUpRight, 16), "link")}</div>
<p>${btn("doc1", "Полис, стр. 1" + icon(ArrowUpRight, 16), "link")}<br>01.01.2026 — 31.12.2026</p>
<p>${c.docs === 2 ? "Нет описания повреждений" : "Все три документа получены"}</p>${c.id === "ДТП-017" ? "<small>Копия полиса исключена как повтор.</small>" : ""}
<hr>${btn("role", specialist ? "Вернуться к роли оператора" : "Перейти в режим специалиста", "link")}${specialist ? `${btn("edit", "Сверить и исправить дату", "outline")}${c.docs < 3 ? btn("draft", c.draft ? "Открыть черновик" : "Подготовить запрос", "primary") : ""}<button class="primary" data-a="ready" ${risk(c) || c.state === 3 ? "disabled" : ""}>${c.state === 3 ? "Дело готово" : "Подтвердить готовность"}</button>${risk(c) ? "<small>Сначала устраните замечания.</small>" : ""}` : "<small>Исправления и подготовка запроса доступны специалисту.</small>"}</section></div>`
  );
}
function popup(t, body) {
  modal.innerHTML = `<h2 id="modalTitle">${t}${btn("close", icon(X), "", "Закрыть")}</h2>${body}`;
  modal.setAttribute("aria-labelledby", "modalTitle");
  modal.showModal();
}
function log(c, t, reason = "") {
  c.events.unshift({
    t,
    reason,
    time: new Date().toLocaleTimeString("ru", {
      hour: "2-digit",
      minute: "2-digit",
    }),
    ts: Date.now(),
  });
  save();
}
function form(t, fields, submit, fn) {
  popup(
    t,
    `<form id="action">${fields}<p role="alert"></p><button class="primary">${submit}</button></form>`,
  );
  $("#action").onsubmit = (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target));
    const error = fn(v);
    if (error) {
      $("#action p[role=alert]").textContent = error;
      return;
    }
    modal.close();
    render();
    notify("Изменения сохранены на этом устройстве");
  };
}
document.onchange = (e) => {
  const { id, value } = e.target;
  if (!["state", "due", "owner", "check"].includes(id)) return;
  if (id === "state") state = value;
  if (id === "due") due = value;
  if (id === "owner") owner = value;
  if (id === "check") check = value;
  render();
  $("#" + id).focus();
};
document.onsubmit = (e) => {
  e.preventDefault();
  if (e.target.id === "search") {
    reset();
    q = $("#search input").value.trim();
    p = 1;
    claim = null;
    render();
    $("h1").focus();
  }
};
document.onkeydown = (e) => {
  if (e.key === "Escape" && document.body.classList.contains("show")) {
    document.body.classList.remove("show");
    $(".body").inert = false;
    $(".hamb").focus();
  }
  if ((e.ctrlKey || e.metaKey) && e.code === "KeyK" && !modal.open) {
    e.preventDefault();
    $("#search input").focus();
  }
};
document.onclick = (e) => {
  const a = e.target.closest("button")?.dataset.a;
  if (!a) return;
  if (a === "menu") {
    const visible = document.body.classList.toggle("show");
    $(".body").inert = visible;
    $(visible ? "nav button" : ".hamb").focus();
    return;
  }
  $(".body").inert = false;
  document.body.classList.remove("show");
  if (modal.open) modal.close();
  const c = claim,
    n = Number(a.slice(-1));
  if (/^p\d$/.test(a)) return openPage(n);
  if (a.startsWith("open")) return openCase(a.slice(4));
  if (a.startsWith("file")) return openCase(a.slice(5), +a[4]);
  if (a === "back") {
    claim = null;
    render();
    $("h1").focus();
    return;
  }
  if (a === "reset") return openPage(p);
  if (a.startsWith("tab")) {
    tab = n;
    render();
    $(".chosen").focus();
    return;
  }
  if (/^(metric|risk|owner|state)/.test(a)) {
    reset();
    claim = null;
    p = 1;
    if (a.startsWith("risk")) {
      p = 3;
      check = String(n);
    } else if (a.startsWith("owner")) owner = String(n);
    else if (a.startsWith("state") || n === 1 || n === 2) state = String(n);
    else if (n === 3) due = "0";
    render();
    window.scrollTo(0, 0);
    return;
  }
  if (a === "profile" && specialist && claim)
    return popup(
      staff[claim.owner],
      "<p>Специалист · Учебный режим</p>Доступны сверка даты и подготовка запроса.",
    );
  if (a === "profile")
    popup(
      "Анна Смирнова",
      "<p>Оператор · Москва</p>Отдел урегулирования ДТП. В карточке доступны учебные действия назначенного специалиста.",
    );
  if (a === "help")
    popup(
      "Учебный стенд",
      "<p>Найдите ДТП-017 через поиск. Сверьте дату на второй странице с результатом распознавания. Укажите причину исправления и подготовьте запрос.</p><p>Используются вымышленные данные. Изменения хранятся в браузере. Отправка сообщений отключена.</p>",
    );
  if (a === "alerts") popup("Уведомления", activity());
  if (a === "new")
    form(
      "Новое дело",
      '<small>Только вымышленные данные. К делу будут приложены учебные заявление и полис.</small><label>Заявитель<input required name="name" maxlength="48" placeholder="Имя и фамилия"></label><label>Специалист<select name="owner">' +
        staff
          .map((t, i) => '<option value="' + i + '">' + t + "</option>")
          .join("") +
        '</select></label><label>Срок сегодня, с 10:30<input type="time" required min="10:30" name="time" value="17:00"></label>',
      "Зарегистрировать",
      (v) => {
        if (!/^[а-яё -]{2,48}$/i.test(v.name.trim()))
          return "Введите имя кириллицей.";
        const item = {
          id: "ДТП-" + String(list.length + 1).padStart(3, "0"),
          state: 0,
          name: v.name.trim(),
          owner: +v.owner,
          time: v.time,
          day: 21,
          docs: 2,
          date: "15.12.2026",
          events: [],
        };
        list.unshift(item);
        log(item, "Дело зарегистрировано");
        reset();
        p = 1;
        specialist = false;
        claim = item;
        doc = 0;
        sheet = 1;
        zoom = 100;
      },
    );
  if (a === "history")
    popup(
      "История дела",
      c.events
        .map(
          (e) =>
            `<p>${e.time} · ${staff[c.owner]}<br>${esc(e.t)}<br>${esc(e.reason)}</p>`,
        )
        .join("") + "<p>Регистрация · Оператор Анна Смирнова</p>",
    );
  if (a === "jump") {
    $(".audit").focus();
    $(".audit").scrollIntoView();
    return;
  }
  if (a === "role") {
    specialist = !specialist;
    render();
    $("[data-a=role]").focus();
    return;
  }
  if (!specialist && ["ready", "edit", "draft"].includes(a)) return;
  if (a === "edit")
    form(
      "Сверка даты ДТП",
      '<small>Заявление, стр. 2 · В документе 15.12.2026</small><label>Дата ДТП<input required type="date" name="date" value="' +
        c.date.split(".").reverse().join("-") +
        '"></label><label>Причина исправления<input name="reason" required maxlength="120" placeholder="Ошибка распознавания"></label>',
      "Сохранить правку",
      (v) => {
        if (!v.reason.trim()) return "Укажите причину исправления.";
        const d = v.date.split("-").reverse().join(".");
        if (d !== "15.12.2026")
          return "Дата не совпадает с заявлением. Сверьте вторую страницу.";
        if (d === c.date && !c.uncertain) return "Дата уже подтверждена.";
        const prev = c.date;
        c.date = d;
        c.uncertain = false;
        c.reason = v.reason;
        log(c, prev + " → " + d, v.reason);
      },
    );
  if (a === "draft" && c.docs === 2)
    form(
      "Черновик запроса",
      '<label>Текст для проверки<textarea name="text" required rows="6">' +
        esc(
          c.draft ||
            "Здравствуйте! Для завершения первичной проверки обращения " +
              c.id +
              " просим приложить описание повреждений автомобиля. Заявление и полис уже получены.",
        ) +
        "</textarea></label><small>Сообщение не отправляется.</small>",
      "Сохранить черновик",
      (v) => {
        if (!v.text.trim()) return "Заполните текст запроса.";
        c.draft = v.text;
        c.state = 2;
        log(c, "Черновик сохранён");
      },
    );
  if (a === "ready" && !risk(c)) {
    c.state = 3;
    log(c, "Готовность подтверждена");
    render();
  }
  if (a === "export") {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(
        [
          "\ufeffСтатус;Число дел\n" +
            states
              .map((s, i) => s + ";" + count((c) => c.state === i))
              .join("\n"),
        ],
        { type: "text/csv" },
      ),
    );
    link.download = "Полис-сводка.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  if (a.startsWith("doc") || ["source", "flip", "plus", "minus"].includes(a)) {
    if (a.startsWith("doc")) {
      doc = n;
      sheet = 1;
    }
    if (a === "source") {
      doc = 0;
      sheet = 2;
    }
    if (a === "flip") sheet = 3 - sheet;
    if (a === "plus" || a === "minus")
      zoom = Math.min(180, Math.max(60, zoom + (a === "plus" ? 20 : -20)));
    render();
    if (a === "source") {
      $(".paperbox").focus();
      $("mark").scrollIntoView({ block: "center" });
    } else $('[data-a="' + a + '"]').focus({ preventScroll: true });
  }
};
render();
