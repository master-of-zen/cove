const assert = require("node:assert/strict");
const pw = require(
  process.env.HOME +
    "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
);
(async () => {
  const host = process.env.ATLAS_URL;
  const browser = await pw.chromium.launch({
    executablePath:
      process.env.HOME +
      "/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell",
    downloadsPath: process.env.B + "/tmp",
    args: ["--no-sandbox"],
  });
  try {
    const p = await browser.newPage();
    const failures = [];
    p.on("pageerror", (e) => failures.push(e.message));
    await p.goto(host + "/#discover-maps");
    await p.locator('main a[href="#czepeku"]').click();
    const links = p.locator(".source-links a");
    await links.first().waitFor();
    assert.equal(await links.count(), 19);
    for (const href of await links.evaluateAll((nodes) => nodes.map((n) => n.href))) {
      assert.match(href, /^https:\/\/(?:www\.czepeku\.com\/|discover\.czepeku\.com\/|www\.patreon\.com\/czepeku\/posts\/)[\w\/-]*$/);
    }
    assert.equal(await p.locator("main .tile").count(), 0);
    assert.equal(await p.locator(".source-guide img").count(), 0);
    await p.setViewportSize({ width: 380, height: 760 });
    await p.reload();
    await links.first().waitFor();
    assert.equal(await p.locator("#q").inputValue(), "Czepeku");
    assert.equal(await p.evaluate(() => document.body.scrollWidth <= innerWidth), true);
    await p.locator("#q").fill("Bismuth Labyrinth");
    await p.locator("#q").press("Enter");
    await p.waitForFunction(() => document.querySelectorAll(".source-links a").length === 1);
    assert.match(await links.first().innerText(), /Free RPG Day/);
    assert.deepEqual(failures, []);
    console.log("Publisher links, direct navigation, mobile width and map search passed");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
