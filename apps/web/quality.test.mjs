import { chromium } from "playwright";
import { preview } from "vite";
import assert from "node:assert/strict";
import { AxeBuilder } from "@axe-core/playwright";
const server = await preview({ preview: { host: "127.0.0.1", port: 4195 } });
const browser = await chromium.launch(
  process.env.POLIS_CHROME ? { channel: "chrome" } : {},
);
try {
  for (const width of [1440, 390]) {
    const context = await browser.newContext({
      viewport: { width, height: 950 },
      locale: "ru-RU",
      reducedMotion: "reduce",
    });
    const page = await context.newPage(),
      errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    let failed = false;
    await page.route("**/api/v1/**", (route) => {
      const path = new URL(route.request().url()).pathname.slice(8);
      const days = new URL(route.request().url()).searchParams.get("days");
      let json = [];
      if (path === "auth/me")
        json = {
          role: "admin",
          login: "admin",
          department: "Учебный отдел",
          expires_at: new Date(Date.now() + 900000).toISOString(),
        };
      if (path === "analytics") {
        if (days === "30" && !failed) {
          failed = true;
          return route.fulfill({
            body: "invalid",
            contentType: "application/json",
          });
        }
        json =
          days === "1"
            ? {
                answers: 0,
                rated: 0,
                reviewed: 0,
                done: 0,
                failed: 0,
                exact: 0,
                cited: 0,
                positive: 0,
              }
            : {
                answers: 50,
                cited: 45,
                reviewed: 40,
                exact: 38,
                positive: 18,
                rated: 24,
                done: 97,
                failed: 3,
                ocr_p50: 3.1,
                ocr_p95: 12.4,
                answer_p95: 1.75,
              };
      }
      return route.fulfill({ json });
    });
    await page.goto("http://127.0.0.1:4195");
    await page.getByText("95 %", { exact: true }).waitFor();
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "screens/quality" + width + ".png",
      fullPage: true,
    });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert(
      await page
        .locator(".qcards article")
        .first()
        .evaluate(
          (el) =>
            el.offsetHeight < 240 &&
            el.offsetWidth <= el.parentElement.offsetWidth,
        ),
    );
    const audit = await new AxeBuilder({ page }).include("#quality").analyze();
    assert.deepEqual(
      audit.violations.map((v) => v.id),
      [],
    );
    await page.locator("#quality summary").click();
    await page.locator("#quality select").selectOption("1");
    await page.getByText("Нет данных за период").first().waitFor();
    await page.locator("#quality select").selectOption("30");
    await page.getByText(/Не удалось загрузить показатели/).waitFor();
    await page.getByRole("button", { name: "Обновить показатели" }).click();
    await page.getByText("95 %", { exact: true }).waitFor();
    assert.deepEqual(errors, []);
    await context.close();
    console.log(
      width,
      "Панель, периоды, пустое состояние и повторная загрузка проверены",
    );
  }
} finally {
  await browser.close();
  await server.close();
}
