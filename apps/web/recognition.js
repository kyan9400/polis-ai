import { safe, me } from "./access.js";
const types = {
  application: "Заявление",
  policy: "Страховой полис",
  damage: "Описание повреждений",
  unknown: "Тип не определён",
};
const names = {
  event_date: "Дата ДТП",
  valid_from: "Начало действия",
  valid_to: "Окончание действия",
  plate: "Госномер",
  policy_number: "Номер полиса",
};
function fieldRow(field, current) {
  const history = field.reviews || [];
  const score = field.confidence;
  const verify = score == null || score < 0.9;
  const rating =
    score == null
      ? "Без оценки"
      : Intl.NumberFormat("ru-RU", {
          style: "percent",
          maximumFractionDigits: 1,
        }).format(score);
  return `<div class="reading"><div><small>${names[field.name] || "Поле"}</small>
  <b>${safe(history[0]?.value ?? field.value)}</b></div>${history.length ? '<span class="flag accepted">Сверено</span>' : `<span class="flag ${verify ? "missing" : ""}">${rating}${verify ? " · Сверить" : ""}</span>`}
  ${history.length && current && me.role === "specialist" ? `<button class="link" data-a="verify:${safe(field.id)}">Сверить ещё раз</button>` : ""}
  ${history.length ? `<details><summary>История сверки · ${history.length}</summary><small>Исходное чтение · ${safe(field.value)}</small>${history.map((x) => `<p>${safe(x.value)} · ${safe(x.reason)}<small>${safe(x.author)} · ${new Date(x.time).toLocaleString("ru-RU")}</small></p>`).join("")}</details>` : ""}
  <small>Стр. ${Number(field.page)} · ${safe(field.fragment)}</small></div>`;
}
export function recognition(v, current) {
  if (!v.status) return "";
  if (v.status === "obsolete")
    return "<small>Обработка отменена после замены файла.</small>";
  if (v.status === "failed")
    return '<p class="quarantine">Распознавание не удалось. Проверьте оригинал вручную.</p>';
  if (v.status !== "done")
    return `<div class="recognition" role="status">${v.status === "running" ? "Распознаём документ" : "В очереди"} · Попыток ${Number(v.attempts)} из 3
  <button class="link" data-a="refreshFiles">Обновить статус</button></div>`;
  const methods = [
    ...new Set(v.methods.map((x) => (x === "ocr" ? "OCR" : "Текст PDF"))),
  ].join(" и ");
  const warning =
    v.detected === "unknown"
      ? "Оператору нужно определить тип документа."
      : types[v.kind] && v.kind !== v.detected
        ? "Тип не совпадает с выбранным. Проверьте документ."
        : "";
  return `<section class="recognition"><b>${types[v.detected] || types.unknown}</b> · ${methods}
  ${v.prediction?.kind && v.prediction.kind !== "unknown" ? `<small>Модель · ${types[v.prediction.kind]} · стр. ${v.prediction.page} · сходство ${Math.round(v.prediction.score * 100)} %</small>` : ""}
  ${warning ? '<p class="quarantine">' + warning + "</p>" : ""}
  ${v.fields.length ? v.fields.map((field) => fieldRow(field, current)).join("") + "<small>Сверьте значения с оригиналом перед принятием решения.</small>" : "<p>Поля не найдены. Проверьте оригинал вручную.</p>"}</section>`;
}
