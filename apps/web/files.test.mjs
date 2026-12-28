// Автономный сценарий интерфейса. Запросы к серверу полностью перехватываются в тестовом браузере.
import { chromium } from "playwright";
import { preview } from "vite";
import assert from "node:assert/strict";

const server = await preview({ preview: { host: "127.0.0.1", port: 4192 } });
const browser = await chromium.launch(
  process.env.POLIS_CHROME ? { channel: "chrome" } : {},
);
try {
  for (const width of [1440, 390, 768, 1024]) {
    const page = await browser.newPage({
      viewport: { width, height: 900 },
      locale: "ru-RU",
      reducedMotion: "reduce",
    });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const item = {
      id: "ДТП-999",
      name: "Учебная Проверка",
      managed: true,
      assigned: "specialist",
      state: 0,
      time: "15:00",
      day: 21,
      revision: 1,
      docs: 0,
      events: [],
      missing: ["application", "policy", "damage"],
    };
    const files = {
      revision: 1,
      missing: item.missing,
      examples: [],
      versions: [],
      pending: [],
    };
    const specialists = [
      { id: "1", login: "specialist" },
      { id: "2", login: "second" },
    ];
    await page.route("**/api/v1/**", async (route) => {
      const req = route.request();
      const path = decodeURIComponent(new URL(req.url()).pathname.slice(8));
      let result;
      if (path === "auth/me")
        result = {
          role: "operator",
          login: "operator",
          department: "Учебный отдел",
          expires_at: new Date(Date.now() + 900000).toISOString(),
        };
      else if (path === "claims") result = [item];
      else if (path === "claims/" + item.id) result = item;
      else if (path === "specialists") result = specialists;
      else if (path.endsWith("/assignment")) {
        assert.equal(req.postDataJSON().specialist, "2");
        item.assigned = "second";
        files.revision = ++item.revision;
        result = item;
      } else if (path.endsWith("/documents")) result = files;
      else if (
        path.endsWith("/documents/application") &&
        req.method() === "PUT"
      ) {
        assert.equal(req.headers()["content-type"], "image/png");
        assert.equal(req.headers()["x-polis"], "1");
        const seq = files.versions.length + 1;
        files.versions.unshift({
          kind: "application",
          mime: "image/png",
          status: "done",
          detected: "application",
          methods: ["ocr"],
          fields: [
            {
              name: "event_date",
              value: "15.12.2026",
              page: 1,
              fragment: "Дата ДТП: 15.12.2026",
              confidence: 0.87,
            },
          ],
          bytes: 80,
          seq,
          pages: 1,
          created_at: "2026-12-21T07:20:00Z",
        });
        files.revision = ++item.revision;
        item.docs = 1;
        files.missing = item.missing = ["policy", "damage"];
        result = { seq };
      } else if (path.endsWith("/application/1"))
        return route.fulfill({
          contentType: "image/png",
          body: Buffer.from("Образец"),
        });
      else throw Error(path);
      await route.fulfill({ json: result });
    });
    const click = (key) =>
      page
        .locator('[data-a="' + key + '"]')
        .first()
        .click();
    await page.goto(server.resolvedUrls.local[0]);
    await click("openДТП-999");
    await page.waitForSelector(".attachments");
    assert.equal(await page.innerText(".ratio"), "0 из 3");
    for (const n of [1, 2]) {
      await click("upload:application");
      await page.setInputFiles("input[type=file]", {
        name: "образец.png",
        mimeType: "image/png",
        buffer: Buffer.from("Макет " + n),
      });
      await page.click("#action button");
      await page.waitForSelector("dialog", { state: "hidden" });
      assert.equal(await page.innerText(".ratio"), "1 из 3");
    }
    await page.click("summary");
    assert.match(await page.innerText(".attachments"), /87.*Сверить/);
    await page.waitForSelector("#toast:empty", { state: "attached" });
    await page.screenshot({
      path: "screens/recognition" + width + ".png",
      fullPage: true,
    });
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      click("download:application:1"),
    ]);
    assert.match(download.suggestedFilename(), /версия 1.png/);
    await click("assign");
    await page.selectOption("[name=specialist]", "2");
    await page.click("#action button");
    await page.waitForSelector("dialog", { state: "hidden" });
    assert.match(await page.innerText(".attachments"), /Илья Белов/);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "screens/fixture" + width + ".png",
      fullPage: true,
    });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.deepEqual(errors, []);
    await page.close();
    console.log("Макет API проверен", width);
  }
} finally {
  await browser.close();
  await server.close();
}
