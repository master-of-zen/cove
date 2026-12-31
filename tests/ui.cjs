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
    args: ["--no-sandbox"],
  });
  try {
    const p = await b.newPage(),
      errors = [];
    p.on("pageerror", (e) => {
      errors.push(e.message);
      console.log(e.message);
    });
    p.setDefaultTimeout(13000);
    await p.goto("http://127.0.0.1:1337");
    await p.click("#logout");
    await p.fill(
      "input[name=password]",
      fs.readFileSync(process.env.B + "/private/viewer.txt", "utf8").trim(),
    );
    await p.click("#login button");
    await p.waitForSelector("main .tile img:not([hidden])");
    await p.waitForTimeout(1600);
    for (let width of [1440, 768, 390, 320]) {
      await p.setViewportSize({ width, height: 900 });
      await p.screenshot({
        path: process.env.B + "/tmp/view" + width + ".png",
      });
      console.log(width, await p.evaluate(() => document.body.scrollWidth));
    }
    await p.setViewportSize({ width: 1440, height: 900 });
    await p.click("nav [data-v=Maps]");
    await p.fill("#q", "dragon");
    await p.waitForSelector("[data-a=widen]");
    console.log((await p.innerText("main")).slice(0, 240));
    assert.equal(errors.length, 0);
  } finally {
    await b.close();
  }
})();
