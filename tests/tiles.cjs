const pw = require(
    process.env.HOME +
      "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
  ),
  fs = require("fs"),
  assert = require("assert");
(async () => {
  let b = await pw.chromium.launch({
    executablePath:
      "/home/pc/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell",
    downloadsPath: process.env.B + "/tmp",
    args: ["--no-sandbox"],
  });
  try {
    const page = await b.newPage({ viewport: { width: 1200, height: 850 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.setDefaultTimeout(50000);
    await page.goto("http://127.0.0.1:1337/#item/107");
    await page.click("#logout");
    await page.fill(
      "input[name=password]",
      fs.readFileSync(process.env.B + "/private/viewer.txt", "utf8").trim(),
    );
    await page.click("#login button");
    await page.click("main [data-a=expand]");
    await page.waitForSelector("#art img[src]");
    await page.locator("#z").evaluate((z) => {
      z.value = 580;
      z.dispatchEvent(new Event("input"));
    });
    await page.waitForSelector("#tiles img[src]");
    await page.waitForTimeout(1800);
    console.log(
      "Tiled",
      await page.innerText("#dims"),
      await page.locator("#tiles img[src]").count(),
    );
    await page.screenshot({ path: process.env.B + "/tmp/tiles.png" });
    await page.click("[data-a=close]");
    await page.click("#logout");
    assert.deepEqual(errors, []);
  } finally {
    await b.close();
  }
})();
