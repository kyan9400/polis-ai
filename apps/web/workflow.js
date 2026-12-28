import "./workflow.css";

const stamp = (value) =>
  new Date(value).toLocaleString("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
function node(tag, text, cls = "") {
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  return el;
}
function action(text, fn) {
  const b = node("button", text, "link");
  b.type = "button";
  b.onclick = fn;
  return b;
}

export function notifications(root, api, open) {
  const filter = node("input", "");
  filter.type = "checkbox";
  const label = node("label", "Только непрочитанные");
  label.prepend(filter);
  const list = node("div", "", "dispatch-list");
  list.setAttribute("aria-live", "polite");
  const top = node("div", "", "dispatch-top");
  const update = action("Обновить", load);
  top.append(label, update);
  root.append(top, list);
  async function load() {
    filter.disabled = update.disabled = true;
    list.textContent = "Загружаем уведомления…";
    try {
      const { items } = await api("notifications?unread=" + filter.checked);
      list.textContent = items.length
        ? ""
        : filter.checked
          ? "Нет непрочитанных уведомлений"
          : "По назначенным делам пока нет уведомлений";
      for (const n of items) {
        const row = node("div", "", "dispatch-row");
        const heading = node("div", "", "dispatch-top");
        heading.append(
          action(n.number, () => open(n.number)),
          node("small", stamp(n.created_at)),
        );
        row.append(heading, node("b", n.title));
        const status = node("div", "", "dispatch-top");
        status.append(node("small", "Версия дела " + n.revision));
        if (n.read_at) status.append(node("small", "Прочитано"));
        else {
          row.classList.add("fresh");
          const mark = action("Отметить прочитанным", async () => {
            mark.disabled = true;
            try {
              await api(
                "notifications/" + encodeURIComponent(n.id) + "/read",
                "PUT",
              );
              if (filter.checked) await load();
              else {
                row.classList.remove("fresh");
                mark.replaceWith(node("small", "Прочитано"));
              }
            } catch (e) {
              list.textContent = e.message;
            }
          });
          status.append(mark);
        }
        row.append(status);
        list.append(row);
      }
    } catch (e) {
      list.textContent = e.message;
    } finally {
      filter.disabled = update.disabled = false;
    }
  }
  filter.onchange = load;
  return load();
}

export function deliveries(root, api) {
  root.innerHTML = `<summary>Доставка вебхуков</summary>
 <div class="dispatch-top"><select aria-label="Статус доставки"><option value="dead">Остановлены</option><option value="pending">Ожидают отправки</option><option value="sent">Доставлены</option></select><button class="link">Обновить</button></div><p role="status"></p><div class="dispatch-list"></div>`;
  const select = root.querySelector("select"),
    update = root.querySelector("button"),
    list = root.querySelector(".dispatch-list"),
    note = root.querySelector("p");
  async function load() {
    select.disabled = update.disabled = true;
    list.replaceChildren();
    note.textContent = "Загружаем журнал…";
    try {
      const { items } = await api(
        "integrations/deliveries?state=" + select.value,
      );
      note.textContent = items.length
        ? "Последние доставки отдела, до 100 записей"
        : "Нет доставок с таким статусом";
      for (const d of items) {
        const row = node("div", "", "dispatch-row");
        const code =
          d.last_code === -1
            ? "Маршрут изменён"
            : d.last_code === 0
              ? "Ошибка сети"
              : d.last_code
                ? "HTTP " + d.last_code
                : "Ожидает отправки";
        row.append(
          node("b", "Событие " + d.event_id),
          node("span", code + " · Попыток — " + d.attempts),
        );
        if (d.scheduled)
          row.append(
            node("small", "Следующая попытка — " + stamp(d.scheduled)),
          );
        if (d.sent_at)
          row.append(node("small", "Доставлено — " + stamp(d.sent_at)));
        if (d.state === "dead") {
          const retry = action("Повторить отправку", async () => {
            if (
              !confirm(
                "Вернуть вебхук в очередь? Получатель может повторно получить событие.",
              )
            )
              return;
            retry.disabled = true;
            try {
              await api(
                "integrations/deliveries/" +
                  encodeURIComponent(d.event_id) +
                  "/retry",
                "POST",
              );
              row.replaceChildren(node("span", "Событие возвращено в очередь"));
            } catch (e) {
              note.textContent = e.message;
              retry.disabled = false;
            }
          });
          row.append(retry);
        }
        list.append(row);
      }
    } catch (e) {
      note.textContent = e.message;
    } finally {
      select.disabled = update.disabled = false;
    }
  }
  select.onchange = update.onclick = load;
  root.ontoggle = () => {
    if (root.open) void load();
  };
}
