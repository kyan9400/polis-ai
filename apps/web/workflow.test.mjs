import { chromium } from "playwright";
import { preview } from "vite";
import { AxeBuilder } from "@axe-core/playwright";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const server = await preview({
  preview: { host: "127.0.0.1", port: 4197, strictPort: true },
});
const browser = await chromium.launch(
  process.env.POLIS_CHROME ? { channel: "chrome" } : {},
);
const accounts = JSON.parse(
  readFileSync("../../.secrets/accounts.json", "utf8"),
);
try {
  for (const width of [1440, 390]) {
    const context = await browser.newContext({
      viewport: { width, height: 920 },
      locale: "ru-RU",
      reducedMotion: "reduce",
    });
    const page = await context.newPage(),
      errors = [];
    page.setDefaultTimeout(120000);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error" && !m.text().includes("401"))
        errors.push(m.text());
    });
    const login = async (name) => {
      await page.goto(server.resolvedUrls.local[0]);
      await page.fill("[name=login]", name);
      await page.fill("[name=password]", accounts[name]);
      await page.click("#signin .primary");
    };
    const check = async (id, prefix) => {
      await page.evaluate(() => document.fonts.ready);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      assert(
        await page
          .locator(id)
          .evaluate((el) => el.scrollWidth <= el.clientWidth),
      );
      await page.screenshot({ path: "screens/" + prefix + width + ".png" });
      const audit = await new AxeBuilder({ page }).include(id).analyze();
      assert.deepEqual(
        audit.violations.map((v) => v.id),
        [],
      );
    };
    await login("second");
    await page.click('[data-a="alerts"]');
    const row = page.locator("#notifications .dispatch-row").first();
    await row.waitFor();
    await check("#notifications", "inbox");
    const mark = page.getByText("Отметить прочитанным", { exact: true });
    if (await mark.count()) {
      await mark.first().click();
      await page
        .locator("#notifications .dispatch-row:not(.fresh)")
        .first()
        .waitFor();
    }
    await page.getByText("Только непрочитанные").click();
    await page.locator("#notifications input:enabled").waitFor();
    await page.keyboard.press("Escape");
    await page.click('[data-a="profile"]');
    await page.click('[data-a="logout"]');
    await page.waitForSelector("#signin");
    await login("admin");
    let retried = false;
    await page.route("**/integrations/deliveries**", (route) => {
      const req = route.request();
      if (req.method() === "POST") {
        assert(req.url().endsWith("/retry"));
        retried = true;
        return route.fulfill({ json: { state: "pending" } });
      }
      return route.fulfill({
        json: {
          items: [
            {
              event_id: "8a02b980-b1bf-49f4-a47e-23995478b252",
              state: "dead",
              attempts: 5,
              last_code: 503,
            },
          ],
        },
      });
    });
    await page.click("#deliveries summary");
    const retry = page.getByText("Повторить отправку");
    await retry.waitFor();
    await retry.scrollIntoViewIfNeeded();
    await check("#deliveries", "deliveries");
    page.once("dialog", (d) => d.accept());
    await retry.click();
    await page.getByText("Событие возвращено в очередь").waitFor();
    assert(retried);
    assert.deepEqual(errors, []);
    await page.click("#leave");
    await page.waitForSelector("#signin");
    await context.close();
    console.log(width, "Уведомления и интерфейс повтора проверены");
  }
} finally {
  await browser.close();
  await server.close();
}
