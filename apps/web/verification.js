import { safe, me } from "./access.js";
import "./verification.css";

const categories = {
  possible: "Возможное расхождение",
  confirmed: "Подтверждённое расхождение",
  conflict: "Расхождение",
  missing: "Нет документа",
  absent: "Нет поля",
  failed: "Ошибка обработки",
  type: "Тип документа",
  invalid: "Неверный формат",
  review: "Сверка",
  uncertain: "Низкая или неизвестная уверенность",
};
const kinds = {
  policy: "Полис",
  application: "Заявление",
  damage: "Описание повреждений",
};
export const currentFiles = (files) =>
  files.versions.filter(
    (v, i, all) => all.findIndex((x) => x.kind === v.kind) === i,
  );
export function lookup(files, id) {
  for (const v of currentFiles(files)) {
    const field = v.fields?.find((f) => f.id === id);
    if (field) return { field, v };
  }
}
function source(files, id) {
  const found = lookup(files, id);
  if (!found) return "";
  const { field: f, v } = found;
  const title = kinds[v.kind] || "Приложение";
  return `<div class="proof"><div><strong>${safe(f.reviews?.[0]?.value ?? f.value)}</strong>
  <small>${title} · версия ${v.seq} · стр. ${Number(f.page)}</small>
  <small>${safe(f.fragment)}</small></div>
  ${me.role === "specialist" ? `<button class="outline" data-a="verify:${safe(id)}">Сверить</button>` : ""}</div>`;
}
export function riskLevel(files) {
  const r = files.verification;
  return !r || !r.complete
    ? 1
    : r.issues.some((f) => f.category === "missing")
      ? 2
      : r.issues.length
        ? 1
        : 0;
}
export function report(files) {
  const result = files.verification;
  const reset =
    '<button class="link" data-a="refreshFiles">Обновить проверку</button>';
  if (!result)
    return `<section class="panel verification"><h2>Проверка ИИ</h2><p role="status">Ожидаем результаты обработки документов.</p>${reset}</section>`;
  const priority = [
    "confirmed",
    "conflict",
    "possible",
    "type",
    "invalid",
    "failed",
    "missing",
    "absent",
  ];
  const issues = result.issues;
  const main = issues
    .filter((f) => priority.includes(f.category))
    .sort(
      (a, b) => priority.indexOf(a.category) - priority.indexOf(b.category),
    );
  const reviews = issues.filter((f) =>
    ["uncertain", "review"].includes(f.category),
  );
  function line(f) {
    return `<div class="issue"><small>${categories[f.category]}</small><b>${safe(f.message)}</b>
    ${f.ids.map((id) => source(files, id)).join("")}</div>`;
  }
  return `<section class="panel verification"><div class="vhead"><h2>Проверка ИИ</h2>${reset}</div>
    <small>Правила «${safe(result.label)}» · Ревизия ${files.revision}</small>
    <div class="issue-grid">${main.map(line).join("")}</div>
    ${reviews.length ? `<details class="reviews"><summary>Сверить с оригиналами · ${reviews.length}</summary>${reviews.map(line).join("")}</details>` : ""}
    ${!issues.length && result.complete ? '<p class="clear">По проверенным реквизитам замечаний нет.</p>' : ""}
    <small>Проверены принятые версии. Решение о страховой выплате принимает сотрудник.</small></section>`;
}
