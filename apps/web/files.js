import {
  createElement,
  FileText,
  Download,
  Upload,
  UserRoundCheck,
  ClipboardCheck,
} from "lucide";
import { api, me } from "./access.js";
import "./files.css";
import { recognition } from "./recognition.js";
const icon = (i) =>
  createElement(i, { width: 18, height: 18, "aria-hidden": "true" }).outerHTML;
const names = {
  application: "Заявление о ДТП",
  policy: "Страховой полис",
  damage: "Описание повреждений",
};
export const label = (k) => names[k] || "Приложение " + Number(k.slice(5));
export const specialistOptions = async () =>
  (await api("specialists"))
    .map((x) => '<option value="' + x.id + '">' + x.login + "</option>")
    .join("");
export const filePath = (c) =>
  "claims/" + encodeURIComponent(c.id) + "/documents";
export const missingText = (c) =>
  (c.missing || ["damage"]).map(label).join(", ");
export function collection(c, files, owner) {
  const kinds = [
    ...new Set([
      ...Object.keys(names),
      ...files.versions.map((v) => v.kind),
      ...files.pending.map((v) => v.kind),
    ]),
  ];
  const extra = Array.from({ length: 17 }, (_, i) => "extra" + (i + 1)).find(
    (k) => !kinds.includes(k),
  );
  const writable = me.role === "operator";
  const action = (a, t, i, cls = "outline") =>
    `<button class="${cls}" data-a="${a}">${icon(i)}${t}</button>`;
  const rows = kinds
    .map((k) => {
      const versions = files.versions.filter((v) => v.kind === k);
      const pending = files.pending.some((v) => v.kind === k);
      const info = versions.length
        ? "Версия " + versions[0].seq
        : files.examples.includes(k)
          ? "Учебный образец"
          : "Нет файла";
      const status = files.missing.includes(k)
        ? "missing"
        : versions.length
          ? "accepted"
          : "";
      return `<div class="file"><div class="filehead">${icon(FileText)}<b>${label(k)}</b><span class="flag ${status}">${info}</span>${writable ? action("upload:" + k, versions.length || files.examples.includes(k) ? "Заменить" : "Загрузить", Upload) : ""}</div>
 ${pending ? '<p class="quarantine">Файл в карантине. После восстановления проверки загрузите его повторно.</p>' : ""}
 ${versions.length ? `<details ${versions.length === 1 ? "open" : ""}><summary>История версий · ${versions.length}</summary>${versions.map((v, i) => `<div class="version"><div><b>Версия ${v.seq} · ${i ? "Архивная" : "Текущая"}</b><small>${new Date(v.created_at).toLocaleString("ru-RU")} · ${v.mime.split("/")[1].toUpperCase()} · ${Math.ceil(v.bytes / 1000)} КБ · Страниц ${v.pages}</small></div>${action("download:" + k + ":" + v.seq, "Скачать", Download, "link")}</div>${recognition(v, i === 0)}`).join("")}</details>` : ""}</div>`;
    })
    .join("");
  return `<div class="columns case attachments"><section class="panel"><h2>${icon(ClipboardCheck)} Документы дела</h2>${rows}${writable && extra ? '<div class="more">' + action("upload:" + extra, "Добавить приложение", Upload, "link") + "</div>" : ""}</section>
 <div class="side"><section class="panel audit"><h2>Комплектность</h2><small>Учебные правила № 1 · Обязательные документы</small><strong class="ratio">${3 - files.missing.length} из 3</strong><progress value="${3 - files.missing.length}" max="3"></progress>
 ${files.missing.length ? "<p>Не хватает</p><ul>" + files.missing.map((k) => "<li>" + label(k) + "</li>").join("") + "</ul>" : "<p>Все обязательные позиции заполнены.</p>"}
 <small>Проверяется наличие документов. Содержание и условия страхования не оценивались.</small>
 ${me.role === "specialist" && files.missing.length ? action("draft", c.draft ? "Открыть черновик" : "Подготовить запрос", FileText, "primary") : ""}</section>
 <section class="panel audit"><h2>Ответственный</h2><p>${owner}</p>${["operator", "lead"].includes(me.role) ? action("assign", "Переназначить", UserRoundCheck) : ""}</section></div></div>`;
}
export async function uploadFile(c, kind, file) {
  if (!file.size || file.size > 20000000)
    throw Error("Выберите непустой файл размером до 20 МБ");
  const types = {
    pdf: "application/pdf",
    png: "image/png",
    jpg: "image/jpeg",
    jpeg: "image/jpeg",
  };
  const mime = types[file.name.split(".").pop().toLowerCase()];
  if (!mime || mime !== file.type)
    throw Error(
      "Расширение и тип файла должны совпадать. Используйте PDF, JPEG или PNG.",
    );
  return api(
    filePath(c) + "/" + kind + "?revision=" + c.revision,
    "PUT",
    file,
    { "Content-Type": mime },
  );
}
export async function downloadFile(c, kind, seq) {
  const r = await api(
    filePath(c) + "/" + kind + "/" + seq,
    "GET",
    undefined,
    {},
    true,
  );
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await r.blob());
  link.download =
    label(kind) +
    " — версия " +
    seq +
    "." +
    r.headers.get("content-type").split("/")[1];
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
