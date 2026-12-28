import { api, safe, me } from "./access.js";
import { createElement, Sparkles } from "lucide";
import "./assistant.css";

export function assistantPanel(c) {
  return `<section class="panel assistant" aria-labelledby="helper-title">
  <h2 id="helper-title">${createElement(Sparkles, { width: 20, height: 20, "aria-hidden": true }).outerHTML}Помощник по делу</h2>
  <form id="ask"><label for="question">Вопрос по принятым документам</label>
  <div class="askbar"><input id="question" minlength="3" maxlength="400" required placeholder="Когда произошла авария?" autocomplete="off">
  <button class="primary" value="answer">Ответить</button>
  <button class="outline" value="search">Найти цитаты</button></div>
  <div class="shortcuts"><button class="link" formnovalidate value="analysis">Разобрать дело</button>
  ${me.role === "specialist" && c.docs < 3 ? `<button type="button" class="link" data-a="draft">${c.draft ? "Открыть черновик" : "Подготовить запрос"}</button>` : ""}
  </div></form><div class="answer" aria-live="polite" tabindex="-1"></div></section>`;
}
export function ask(c, mode, question = "") {
  return api("claims/" + encodeURIComponent(c.id) + "/assistant", "POST", {
    revision: c.revision,
    mode,
    question,
  });
}

export async function showAnswer(c, mode, form) {
  const result = form.parentElement.querySelector(".answer");
  const buttons = form.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  result.textContent = "Проверяем материалы дела…";
  try {
    const data = await ask(
      c,
      mode,
      mode === "analysis" ? "" : form.querySelector("input").value.trim(),
    );
    if (!form.isConnected) return;
    result.innerHTML = `<small>${safe(data.method)} · Ревизия ${data.revision}</small>
 <p>${safe(data.text)}</p>
 ${data.sources
   .map(
     (
       s,
       i,
     ) => `<div class="citation"><b>[${i + 1}] ${safe(s.document)} · версия ${s.seq} · стр. ${s.page}</b>
 <blockquote>${safe(s.quote)}</blockquote>
 ${s.corrected ? `<small>Сверено сотрудником · ${safe(s.corrected)}</small>` : ""}
 <button class="link" data-a="download:${safe(s.kind)}:${s.seq}">Скачать оригинал</button></div>`,
   )
   .join("")}`;
    if (data.answer_id) {
      const vote = document.createElement("div");
      vote.className = "vote";
      vote.innerHTML =
        'Ответ полезен? <button class="outline" type="button" value="yes">Да</button><button class="outline" type="button" value="no">Нет</button>';
      result.append(vote);
      for (const b of vote.querySelectorAll("button"))
        b.onclick = async () => {
          vote.textContent = "Сохраняем…";
          try {
            await api(
              "answers/" + encodeURIComponent(data.answer_id) + "/rating",
              "POST",
              { helpful: b.value === "yes" },
            );
            vote.textContent = "Оценка сохранена";
          } catch (e) {
            vote.textContent = e.message;
          }
        };
    }
  } catch (e) {
    result.textContent = e.message;
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
  if (form.isConnected) result.focus({ preventScroll: true });
}
