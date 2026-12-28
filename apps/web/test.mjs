import { chromium } from "playwright";
import { preview } from "vite";
import { AxeBuilder } from "@axe-core/playwright";
import assert from "node:assert/strict";
const server = await preview({ preview: { host: "127.0.0.1", port: 4188 } });
const browser = await chromium.launch(
  process.env.POLIS_CHROME ? { channel: "chrome" } : {},
);
const errors = [];
try {
  for (const width of [1440, 390, 768, 1024]) {
    const context = await browser.newContext({
      viewport: { width, height: 900 },
      locale: "ru-RU",
      reducedMotion: "reduce",
    });
    const page = await context.newPage();
    page.setDefaultTimeout(4500);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text() + m.location().url);
    });
    const a = (k) => page.locator('[data-a="' + k + '"]').first();
    const click = (k) => a(k).click();
    const nav = async (i) => {
      if (width <= 760) await page.click(".hamb");
      await click("p" + i);
    };
    const snap = async (t) => {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: "screens/" + t + width + ".png" });
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        t + width,
      );
      if (width === 1440 || width === 390) {
        const { violations } = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
          .analyze();
        for (const x of violations)
          errors.push([
            width,
            t,
            x.id,
            x.nodes[0].target,
            x.nodes[0].failureSummary,
          ]);
      }
    };
    await page.goto(server.resolvedUrls.local[0]);
    await page.waitForSelector("h1");
    await snap("desk");
    await click("tab1");
    assert.equal(await page.locator(".row").count(), 3);
    await click("openДТП-017");
    assert.equal(await a("edit").count(), 0);
    if (width <= 760) await click("jump");
    await click("role");
    await page.evaluate(() => scrollTo(0, 0));
    await snap("case");
    await click("plus");
    await click("minus");
    await click("doc1");
    await click("source");
    assert.equal(await page.locator("mark").innerText(), "15.12.2026");
    await click("edit");
    await page.fill("[name=date]", "2026-12-15");
    await page.fill("[name=reason]", "Ошибка распознавания");
    await page.click("#action button");
    await click("draft");
    assert.match(await page.inputValue("textarea"), /описание повреждений/);
    await page.click("#action button");
    await page.reload();
    await page.keyboard.press("Control+k");
    await page.keyboard.type("017");
    await page.keyboard.press("Enter");
    assert.equal(await page.locator(".row").count(), 1);
    await click("openДТП-017");
    await click("role");
    assert(await a("ready").isDisabled());
    await click("history");
    assert.match(
      await page.locator("dialog").innerText(),
      /Ошибка распознавания/,
    );
    await page.keyboard.press("Escape");
    await nav(1);
    await page.selectOption("#due", "0");
    await snap("registry");
    await page.fill("#search input", "0000");
    await page.press("#search input", "Enter");
    await click("reset");
    await nav(2);
    await snap("docs");
    await click("file1ДТП-017");
    await click("back");
    await nav(3);
    await snap("ai");
    await nav(4);
    await snap("analytics");
    await click("state1");
    await click("new");
    await page.fill("[name=name]", "Иван Иванов");
    await page.click("#action button");
    assert.match(await page.innerText("h1"), /ДТП-033/);
    await context.close();
    console.log("Проверено", width);
  }
  console.log(JSON.stringify(errors.slice(0, 6)));
  assert.equal(errors.length, 0);
} finally {
  await browser.close();
  await server.close();
}
