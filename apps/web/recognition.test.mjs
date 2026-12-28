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
  await page.fill("[name=login]", "operator");
  await page.fill(
    "[name=password]",
    JSON.parse(readFileSync("../../.secrets/accounts.json", "utf8")).operator,
  );
  const response = page.waitForResponse((r) => r.url().endsWith("/claims"));
  await page.click("#signin .primary");
  const cases = await (await response).json();
  const item = cases.find(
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
  await page.evaluate(() => document.fonts.ready);
  for (const width of [1440, 390, 768, 1024]) {
    await page.setViewportSize({ width, height: 940 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await page.screenshot({
      path: "screens/ocr" + width + ".png",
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
