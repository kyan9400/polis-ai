// Запуск после checks.recognition с настоящими ответами локального сервера.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { preview } from "vite";
const server = await preview({
  preview: { host: "127.0.0.1", port: 4194, strictPort: true },
});
const browser = await chromium.launch(
  process.env.POLIS_CHROME ? { channel: "chrome" } : {},
);
try {
  const page = await browser.newPage({
    locale: "ru-RU",
    reducedMotion: "reduce",
    viewport: { width: 1440, height: 940 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(120000);
  await page.goto(server.resolvedUrls.local[0]);
  const review = process.env.POLIS_VERIFY === "1";
  const assistant = process.env.POLIS_ASSISTANT === "1";
  const login = review || assistant ? "second" : "operator";
  await page.fill("[name=login]", login);
  await page.fill(
    "[name=password]",
    JSON.parse(readFileSync("../../.secrets/accounts.json", "utf8"))[login],
  );
  const response = page.waitForResponse((r) => r.url().endsWith("/claims"));
  await page.click("#signin .primary");
  const cases = await (await response).json();
  const item = cases
    .reverse()
    .find(
      (c) =>
        c.name === "Учебная Сверка" && c.docs === 1 && c.assigned === "second",
    );
  assert(item);
  await page.waitForSelector("#search input");
  await page.fill("#search input", item.id);
  await page.press("#search input", "Enter");
  await page
    .locator('[data-a="open' + item.id + '"]')
    .first()
    .click();
  await page
    .locator(".reading")
    .filter({ hasText: "15.12.2026" })
    .first()
    .waitFor();
  if (assistant) {
    await page.fill("#question", "Когда произошла авария?");
    await page.press("#question", "Enter");
    await page.locator(".citation").first().waitFor();
    assert.match(await page.innerText(".answer"), /15.12.2026/);
    await page.locator(".vote button[value=yes]").click();
    await page.getByText("Оценка сохранена").waitFor();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.locator(".citation button").first().click(),
    ]);
    assert.match(download.suggestedFilename(), /версия 1/);
    await page.locator(".assistant [data-a=draft]").click();
    const draft = await page.inputValue("#action textarea");
    assert.match(draft, /Страховой полис/);
    assert(!draft.toLowerCase().includes("заявление"));
    await page.press("#action textarea", "Escape");
  }
  if (review) {
    await page
      .locator(".verification")
      .getByText("Полис · документ отсутствует")
      .waitFor();
    if (await page.locator(".reviews summary").count()) {
      await page.locator(".reviews summary").click();
      await page.locator(".proof button").first().click();
    } else await page.locator(".reading button").first().click();
    await page.fill(
      '#action [name="reason"]',
      "Проверено по оригиналу заявления",
    );
    await page.click("#action button");
    await page.waitForSelector("#action", { state: "hidden" });
    for (
      let i = 0;
      i < 15 && (await page.locator(".verification [role=status]").count());
      i++
    ) {
      const loaded = page.waitForResponse((r) =>
        r.url().endsWith("/documents"),
      );
      await page.click('[data-a="refreshFiles"]');
      await loaded;
      await page.waitForTimeout(600);
    }
    await page
      .locator(".verification")
      .getByText("Полис · документ отсутствует")
      .waitFor();
    await page.waitForSelector("#toast:empty", { state: "attached" });
    assert((await page.locator(".reading .accepted").count()) >= 1);
  }
  await page.evaluate(() => document.fonts.ready);
  for (const width of [1440, 390, 768, 1024]) {
    await page.setViewportSize({ width, height: 940 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (review)
      assert(
        await page
          .locator(".issue")
          .first()
          .evaluate((x) => x.offsetHeight < 170),
      );
    await page.screenshot({
      path:
        (assistant
          ? "screens/assistant"
          : review
            ? "screens/verification"
            : "screens/ocr") +
        width +
        ".png",
      fullPage: true,
    });
    console.log("Карточка с распознанной датой", width);
  }
  assert.deepEqual(errors, []);
  await page.request.post(server.resolvedUrls.local[0] + "api/v1/auth/logout", {
    headers: { "X-Polis": "1" },
  });
} finally {
  await browser.close();
  await server.close();
}
