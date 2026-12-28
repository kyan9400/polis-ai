import "./quality.css";
import {
  createElement,
  RefreshCw,
  ScanText,
  BookOpenCheck,
  ThumbsUp,
  Timer,
} from "lucide";

const icon = (i) =>
  createElement(i, { width: 19, height: 19, "aria-hidden": true }).outerHTML;
const fmt = (n) => n.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
const sec = (n) =>
  n == null ? "—" : n > 0 && n < 0.01 ? "< 0,01 с" : fmt(n) + " с";

function card(symbol, label, n, total, note) {
  const percent = total ? (100 * n) / total : null;
  return `<article><h3>${icon(symbol)}${label}</h3>
<strong>${percent === null ? "—" : fmt(percent) + " %"}</strong>
<div class="qbar"><i style="width:${percent ?? 0}%"></i></div>
<small>${total ? fmt(n) + " из " + fmt(total) + " " + note : "Нет данных за период"}</small></article>`;
}

function report(d) {
  const jobs = d.done + d.failed;
  return `<div class="qcards">
${card(ScanText, "Точность OCR", d.exact, d.reviewed, "сверенных полей")}
${card(BookOpenCheck, "Ответы с цитатами", d.cited, d.answers, "ответов")}
${card(ThumbsUp, "Полезные ответы", d.positive, d.rated, "оценок")}
</div>
<div class="qgrid">
<article><h3>${icon(Timer)}Время обработки</h3>
<dl><div><dt>Документ · медиана</dt><dd>${sec(d.ocr_p50)}</dd></div>
<div><dt>Документ · P95</dt><dd>${sec(d.ocr_p95)}</dd></div>
<div><dt>Ответ помощника · P95</dt><dd>${sec(d.answer_p95)}</dd></div></dl>
<small>P95 — время, в которое укладываются 95 % операций.</small></article>
<article><h3>Обработка документов</h3>
<strong>${fmt(jobs)}</strong>
<div class="qbar ${jobs ? "hasjobs" : ""}"><i style="width:${jobs ? (100 * d.done) / jobs : 0}%"></i></div>
<div class="qlegend"><span>Успешно <b>${fmt(d.done)}</b></span><span>Ошибки <b>${fmt(d.failed)}</b></span></div>
<small>Время успешной обработки включает очередь и повторные попытки.</small></article></div>
<details><summary>Как читать показатели</summary>
<p>Точность OCR — доля точных совпадений с последней сверкой каждого поля за период. Текстовый слой PDF исключён. Непроверенные поля не влияют на результат.</p>
<p>Цитата показывает, что источник приложен. Правильность ответа проверяется отдельно на контрольных вопросах. Полезность рассчитана по оценкам ответов, созданных за период. Прочерк означает отсутствие наблюдений.</p></details>`;
}

export function quality(root, api) {
  root.innerHTML = `<div class="qtop"><h2>Качество ИИ</h2><div>
<select aria-label="Период аналитики"><option value="1">За сутки</option><option value="7" selected>За 7 дней</option><option value="30">За 30 дней</option></select>
<button class="outline" aria-label="Обновить показатели">${icon(RefreshCw)} Обновить</button></div></div>
<div role="status"></div>`;
  const output = root.querySelector("[role=status]"),
    period = root.querySelector("select"),
    update = root.querySelector("button");
  async function refresh() {
    period.disabled = update.disabled = true;
    output.textContent = "Рассчитываем показатели…";
    try {
      output.innerHTML = report(await api("analytics?days=" + period.value));
    } catch {
      output.textContent =
        "Не удалось загрузить показатели. Нажмите «Обновить».";
    } finally {
      period.disabled = update.disabled = false;
    }
  }
  period.onchange = update.onclick = refresh;
  return refresh();
}
