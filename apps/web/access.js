import { deliveries } from "./workflow.js";
import { quality } from "./quality.js";
import {
  createElement,
  ShieldCheck,
  ArrowRight,
  LogOut,
  UsersRound,
  History,
  Eye,
  EyeOff,
} from "lucide";
import "./access.css";
const roles = {
  operator: "Оператор",
  specialist: "Специалист",
  expert: "Эксперт",
  lead: "Руководитель",
  admin: "Администратор",
  auditor: "Аудитор",
  engineer: "Инженер ИИ",
};
const app = document.querySelector("#app");
const icon = (i) =>
  createElement(i, { width: 21, height: 21, "aria-hidden": "true" }).outerHTML;
export const safe = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
export let me;
let timeout;
const expire = () => location.reload();
export async function api(
  path,
  method = "GET",
  body,
  headers = {},
  binary = false,
) {
  const r = await fetch("/api/v1/" + path, {
    method,
    headers: { "X-Polis": "1", "Content-Type": "application/json", ...headers },
    cache: "no-store",
    body: body instanceof Blob ? body : JSON.stringify(body),
  });
  if (!r.ok) {
    if (r.status === 401 && me) expire();
    const data = await r.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Сервис временно недоступен. Повторите позже.",
    );
  }
  return binary ? r : r.json();
}
export async function signout() {
  await api("auth/logout", "POST");
  location.reload();
}
export function profile() {
  return (
    safe(me.login) +
    "<small>" +
    roles[me.role] +
    " · " +
    safe(me.department) +
    "</small>"
  );
}
function login(message = "") {
  app.innerHTML = `<div class="gate"><section class="signin"><div class="brand">${icon(ShieldCheck)} Полис</div><h1>Вход в систему</h1><p>Рабочее место сотрудника страховой компании</p>
<form id="signin"><label>Логин<input required name="login" maxlength="48" autocomplete="username" placeholder="Введите логин" autocapitalize="none" spellcheck="false"></label>
<label for="password">Пароль</label><div class="password"><input id="password" name="password" type="password" required maxlength="256" placeholder="Введите пароль" autocomplete="current-password"><button type="button" aria-label="Показать пароль">${icon(Eye)}</button></div>
<div role="alert">${safe(message)}</div><button class="primary">Войти ${icon(ArrowRight)}</button></form>
<footer><i></i> Учебный стенд · Только вымышленные данные</footer></section></div>`;
  const form = document.querySelector("#signin");
  const show = form.querySelector("button");
  show.onclick = () => {
    const input = form.elements.password;
    const visible = input.type === "password";
    input.type = visible ? "text" : "password";
    show.innerHTML = icon(visible ? EyeOff : Eye);
    show.setAttribute(
      "aria-label",
      visible ? "Скрыть пароль" : "Показать пароль",
    );
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const submit = form.querySelector(".primary");
    submit.disabled = true;
    try {
      await api("auth/login", "POST", Object.fromEntries(new FormData(form)));
      location.reload();
    } catch (err) {
      submit.disabled = false;
      form.querySelector("[role=alert]").textContent = err.message;
      form.elements.password.value = "";
      form.elements.password.focus();
    }
  };
}
export async function start(work) {
  try {
    me = await api("auth/me");
  } catch (e) {
    login(e.message === "Требуется повторный вход" ? "" : e.message);
    return;
  }
  clearTimeout(timeout);
  timeout = setTimeout(
    expire,
    Math.max(1000, Date.parse(me.expires_at) - Date.now() + 1000),
  );
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) expire();
  });
  document.addEventListener("visibilitychange", async () => {
    if (!document.hidden) {
      try {
        const current = await api("auth/me");
        if (current.login !== me.login || current.role !== me.role) expire();
      } catch {
        expire();
      }
    }
  });
  try {
    if (["admin", "auditor", "engineer"].includes(me.role)) await manage();
    else await work();
  } catch {
    app.innerHTML =
      '<div class="gate"><section class="signin"><h1>Не удалось открыть рабочее место</h1><a href="/">Повторить</a></section></div>';
  }
}
async function manage() {
  document.title = "Полис · Управление доступом";
  const admin = me.role === "admin",
    engineer = me.role === "engineer";
  app.innerHTML = `<div class="manage"><header><b class="brand">${icon(ShieldCheck)} Полис</b><div>${profile()}</div><button id="leave" aria-label="Выйти">${icon(LogOut)} Выйти</button></header><main><h1>${engineer ? "Инженер ИИ" : admin ? "Панель администратора" : "Журнал безопасности"}</h1><p class="sub">${safe(me.department)} · Содержимое дел закрыто</p><p role="alert"></p>${admin ? '<div id="quality"></div><details id="deliveries"></details>' : ""}<div id="members"></div><div id="events"></div></main></div>`;
  const error = (t) => (app.querySelector("[role=alert]").textContent = t);
  app.querySelector("#leave").onclick = () =>
    signout().catch((e) => error(e.message));
  if (engineer) {
    app.querySelector("#events").innerHTML =
      '<section class="panel"><h2>Учебная выборка</h2><p class="record">Метрики моделей ещё не опубликованы.</p></section>';
    return;
  }
  if (admin) {
    void quality(app.querySelector("#quality"), api);
    deliveries(app.querySelector("#deliveries"), api);
  }
  const members = admin ? await api("members") : [];
  if (admin) {
    app.querySelector("#members").innerHTML =
      `<section class="panel"><h2>${icon(UsersRound)} Сотрудники отдела</h2>${members
        .map(
          (u) =>
            `<form class="record" id="u${u.id}"><b>${safe(u.login)}</b><select name="role" aria-label="Роль ${safe(u.login)}" ${u.login === me.login ? "disabled" : ""}>${Object.entries(
              roles,
            )
              .map(
                ([v, t]) =>
                  `<option value="${v}" ${u.role === v ? "selected" : ""}>${t}</option>`,
              )
              .join(
                "",
              )}</select><label><input type="checkbox" name="active" ${u.active ? "checked" : ""} ${u.login === me.login ? "disabled" : ""}> Доступ</label><button class="outline" ${u.login === me.login ? "disabled" : ""}>Сохранить</button></form>`,
        )
        .join("")}</section>`;
    for (const u of members) {
      const form = document.querySelector("#u" + u.id);
      form.onsubmit = async (e) => {
        e.preventDefault();
        if (
          !confirm(
            "Сохранить права для " +
              u.login +
              " и завершить все сеансы сотрудника?",
          )
        )
          return;
        try {
          await api("members/" + u.id, "PATCH", {
            role: form.elements.role.value,
            active: form.elements.active.checked,
          });
          await manage();
          document.querySelector("#toast").textContent = "Права обновлены";
          setTimeout(
            () => (document.querySelector("#toast").textContent = ""),
            2500,
          );
        } catch (err) {
          error(err.message);
        }
      };
    }
  }
  const events = await api("security");
  app.querySelector("#events").innerHTML =
    `<section class="panel"><h2>${icon(History)} Последние события</h2>${events.map((e) => `<div class="record"><span>${new Date(e.created_at).toLocaleString("ru-RU")}</span><b>${safe(e.login || "Система")}</b><span>${safe(e.action.replace(/\b[a-z]+\b/g, (k) => roles[k] || k))}</span><small>${safe(members.find((m) => m.id === e.target)?.login || e.target || "")}</small></div>`).join("")}</section>`;
}
