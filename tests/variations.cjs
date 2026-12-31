// Mutating test. Only use the disposable copy of the catalogue on port 19447.
const assert = require("node:assert/strict"),
  fs = require("fs");
const pw = require(
  process.env.HOME +
    "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
);
(async () => {
  const host = process.env.ATLAS_URL;
  assert.equal(host, "http://127.0.0.1:19447");
  const B = process.env.B;
  assert(fs.existsSync(B + "/tmp/variation-qa/data/atlas.db"));
  const b = await pw.chromium.launch({
    executablePath:
      process.env.HOME +
      "/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell",
    args: ["--no-sandbox"],
    downloadsPath: B + "/tmp",
  });
  const p = await b.newPage({ viewport: { width: 1366, height: 910 } });
  p.setDefaultTimeout(30000);
  const errs = [];
  p.on("pageerror", (e) => errs.push(e.message));
  try {
    await p.goto(host + "/#item/309085");
    assert.equal(await p.locator("[data-a=editVariations]").count(), 0);
    await p.click("#logout");
    await p.selectOption("[name=role]", "admin");
    await p.fill(
      "input[name=password]",
      fs.readFileSync(B + "/private/admin.txt", "utf8").trim(),
    );
    await p.click("#login button");
    await p.click("main [data-a=editVariations]");
    await p.waitForSelector("#set-hits [data-a=addOne],#set-hits .set-result");
    const line = (n) => p.locator('#set-members [data-label="' + n + '"]');
    await line(309087).fill("Midnight");
    await p.check('#set-members [value="309087"]');
    await p.fill("#post-name", "Gate of stars");
    await p.click('[data-a=detach][data-v="309084"]');
    await p.fill("#set-query", "#310251");
    await p.click('[data-a=addOne][data-v="310251"]');
    await p.screenshot({ path: B + "/tmp/edit-variation.png" });
    await p.click("#set-save");
    await p.waitForSelector('main .post-preview[data-v="309087"]');
    assert.equal(await p.locator("main .rendition").count(), 4);
    const guest = async (id) =>
      (await p.request.get(host + "/open/read/item?id=" + id)).json();
    const g = await guest(309085);
    assert.equal(g.variations.length, 3);
    assert.equal(g.variations[0].id, 309087);
    assert.equal(g.variations[0].label, "Midnight");
    assert.equal(g.post, "Gate of stars");
    assert(!JSON.stringify(g).includes("310251"));
    assert(!(await guest(309084)).variations);
    console.log(
      "Admin main, rename, split, cross-category addition and guest projection OK",
    );
    await p.goto(host + "/#item/314796");
    await p.waitForSelector('main .post-preview[data-v="314796"]');
    await p.click("main [data-a=editVariations]");
    await p.setViewportSize({ width: 390, height: 840 });
    await p.waitForSelector("#set-members [data-label]");
    await p.screenshot({ path: B + "/tmp/edit-variation-phone.png" });
    assert(
      await p
        .locator("#settings")
        .evaluate((e) => e.scrollWidth <= e.clientWidth + 1),
    );
    await p.click("[data-a=splitSet]");
    await p.click("#set-save");
    await p.waitForSelector('main .tile[data-v="314796"]');
    assert(!(await guest(314796)).variations);
    await p.click("main [data-a=editVariations]");
    await p.fill("#set-query", "#312096");
    await p.click('[data-a=addOne][data-v="312096"]');
    await line(312096).fill("Large");
    await p.check('#set-members [value="312096"]');
    await p.click("#set-save");
    await p.waitForSelector('main .post-preview[data-v="312096"]');
    assert.equal((await guest(314796)).variations.length, 2);
    assert.deepEqual(errs, []);
    console.log("Narrow screen, non-map split and regroup OK");
  } catch (e) {
    console.error(e.message, await p.locator("output").allTextContents());
    process.exitCode = 1;
  } finally {
    await b.close();
  }
})();
