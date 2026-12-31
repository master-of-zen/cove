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
    args: ["--no-sandbox", "--enable-unsafe-swiftshader"],
  });
  try {
    const page = await b.newPage(),
      errors = [];
    page.on("pageerror", (e) => {
      errors.push(e.message);
      console.log(e.message);
    });
    const signal = process.env.B + "/tmp/fixture-ready";
    for (let j = 0; j < 80 && !fs.existsSync(signal); j++)
      await new Promise((r) => setTimeout(r, 250));
    const dir = fs
      .readFileSync(signal, "utf8")
      .replace("/home/me/NAS/Cove/.atlas", process.env.B);
    page.setDefaultTimeout(9000);
    await page.goto("http://127.0.0.1:19447");
    if (await page.locator("#app").isVisible()) await page.click("#logout");
    await page.fill(
      "input[name=password]",
      fs.readFileSync(dir + "/private/viewer.txt", "utf8").trim(),
    );
    await page.click("#login button");
    await page.click("nav [data-v=Library]");
    for (const [title, selector] of Object.entries({
      mesh: "canvas",
      silence: "#wave i",
      module: "pre",
      notes: "pre",
      broken: ".note",
      collection: ".tile",
      still: "video[src]",
    })) {
      await page
        .locator("main .tile")
        .filter({ hasText: title })
        .first()
        .click();
      try {
        await page.waitForSelector("#stage " + selector, { state: "attached" });
        console.log(title, "OK");
      } catch {
        errors.push(title);
        console.log(title, (await page.innerText("#stage")).slice(0, 100));
      }
      await page.click("[data-a=close]");
    }
    fs.unlinkSync(signal);
    assert.deepEqual(errors, []);
  } finally {
    await b.close();
  }
})();
