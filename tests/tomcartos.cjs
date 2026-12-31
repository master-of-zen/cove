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
    await p.goto(host + "/#tomcartos");
    const card = p.locator("main .tile").filter({has: p.locator(".set-badge")}).first();
    await card.waitFor();
    assert.match(await card.innerText(), /Tom Cartos/);
    const picture = card.locator(".pic img");
    assert.equal(await picture.evaluate(img => getComputedStyle(img).objectFit), "contain");
    assert.equal(await p.locator('main a[href="https://www.tomcartos.com/"]').count(), 1);
    await card.click();
    const grant = p.locator("dialog[open] .grant");
    await grant.waitFor();
    assert.match(await grant.innerText(), /Tom’s Open Map License/);
    assert.equal(await grant.locator('a[href="https://www.tomcartos.com/"]').count(), 1);
    const buttons = p.locator("dialog[open] .rendition");
    assert.ok(await buttons.count() >= 2);
    const next = buttons.nth(1);
    const id = await next.getAttribute("data-v");
    await next.click();
    await p.locator('dialog[open] button[data-a="variation"][aria-pressed="true"][data-v="' + id + '"]').waitFor();
    assert.equal(await p.locator("dialog[open] .set-download").count(), 1);
    await p.setViewportSize({ width: 380, height: 760 });
    await p.goto(host + "/#item/" + id);
    await p.reload();
    await p.locator("main .grant").waitFor();
    assert.equal(await p.evaluate(() => document.body.scrollWidth <= innerWidth), true);
    assert.deepEqual(failures, []);
    console.log("Tom Cartos gallery, credits, variant switching and mobile checks passed");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
