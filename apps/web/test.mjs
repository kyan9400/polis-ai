import { readFileSync } from "node:fs";
const passwords = JSON.parse(
  readFileSync("../../.secrets/accounts.json", "utf8"),
);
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
    page.setDefaultTimeout(Number(process.env.POLIS_BROWSER_TIMEOUT || 45000));
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error" && !m.text().includes("401"))
        errors.push(m.text() + m.location().url);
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

    const enter = async (login) => {
      await page.fill("[name=login]", login);
      await page.fill("[name=password]", passwords[login]);
      const [response] = await Promise.all([
        page.waitForResponse((r) => r.url().endsWith("/auth/login")),
        page.click("#signin .primary"),
      ]);
      assert.equal(response.status(), 200, login + " · " + response.status());
      await page.waitForSelector("#signin", { state: "detached" });
    };
    await snap("login");
    await enter("operator");
    await page.waitForSelector(".queue");
    assert.equal(await page.evaluate(() => localStorage.length), 0);
    await snap("desk");
    await click("tab1");
    await click("openДТП-017");
    await page.waitForSelector(".audit");
    assert.equal(await a("edit").count(), 0);
    await click("plus");
    await click("minus");
    await click("doc1");
    await click("source");
    await click("switchFiles");
    await snap("documents");
    assert.equal(await page.innerText(".ratio"), "2 из 3");
    await click("upload:damage");
    await page.waitForSelector("input[type=file]");
    await page.keyboard.press("Escape");
    await click("assign");
    await page.waitForSelector("select[name=specialist]");
    await page.keyboard.press("Escape");
    await nav(1);
    await page.selectOption("#due", "0");
    await snap("registry");
    await page.fill("#search input", "0000");
    await page.press("#search input", "Enter");
    await click("reset");
    await nav(2);
    await click("file1ДТП-017");
    await click("back");
    await nav(3);
    await nav(4);
    await snap("analytics");
    await click("profile");
    await click("logout");
    await page.waitForSelector("#signin");
    await enter("specialist");
    await page.waitForSelector(".queue");
    assert.equal(await a("new").count(), 0);
    await page.keyboard.press("Control+k");
    await page.keyboard.type("017");
    await page.keyboard.press("Enter");
    await click("openДТП-017");
    await page.waitForSelector(".audit");
    await snap("case");
    if (width <= 760) await click("jump");
    assert(await a("ready").isDisabled());
    if (
      process.env.POLIS_WRITE_TEST === "1" &&
      width === 1440 &&
      (await a("edit").count())
    ) {
      await click("edit");
      await page.fill("[name=date]", "2026-12-15");
      await page.fill("[name=reason]", "Ошибка распознавания");
      await page.click("#action button");
      await page.waitForSelector("dialog", { state: "hidden" });
      await click("draft");
      assert.match(await page.inputValue("textarea"), /описание повреждений/);
      await page.click("#action button");
      await page.waitForSelector("dialog", { state: "hidden" });
      await page.reload();
      await click("openДТП-017");
      await page.waitForSelector(".audit");
      await click("history");
      assert.match(
        await page.locator("dialog").innerText(),
        /Ошибка распознавания/,
      );
      await page.keyboard.press("Escape");
    }
    await click("profile");
    await click("logout");
    await page.waitForSelector("#signin");
    if (width === 1440 || width === 390) {
      await enter("admin");
      await page.waitForSelector("#members form");
      await snap("admin");
      assert.equal(await page.locator(".queue").count(), 0);
      await page.click("#leave");
      await page.waitForSelector("#signin");
    }
    await context.close();
    console.log("Проверено", width);
  }
  console.log(JSON.stringify(errors.slice(0, 6)));
  assert.equal(errors.length, 0);
} finally {
  await browser.close();
  await server.close();
}
