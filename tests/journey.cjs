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
    const host = process.env.ATLAS_URL || "http://127.0.0.1:1337";
    for (const role of ["viewer", "admin"]) {
      const p = await b.newPage({
        viewport: { width: 1440, height: 900 },
        acceptDownloads: true,
      });
      const errors = [];
      p.on("pageerror", (e) => {
        console.log(e.message);
        errors.push(e.message);
      });
      p.setDefaultTimeout(40000);
      p.on("response", (r) => {
        if (r.url().includes("/download/"))
          console.log("HTTP", r.status(), r.headers()["content-length"]);
      });
      await p.goto(host);
      await p.click("#logout");
      await p.selectOption("[name=role]", role);
      await p.fill(
        "input[name=password]",
        fs
          .readFileSync(process.env.B + "/private/" + role + ".txt", "utf8")
          .trim(),
      );
      const start = Date.now();
      await p.click("#login button");
      await p.waitForSelector("main .tile img:not([hidden])");
      console.log(role, "home", Date.now() - start);
      if (role === "admin") {
        await p.click("nav [data-v=Admin]");
        await p.waitForSelector("[data-a=scan]");
        console.log("Admin controls OK");
        await p.click("nav [data-v=Discover]");
        await p.fill("#q", "Investigator sheets");
        await p.waitForSelector('.tile:has-text("Investigator sheets")');
        await p
          .locator('.tile:has-text("Investigator sheets")')
          .first()
          .click();
        await p.waitForSelector("#choice");
        console.log("Discover", await p.innerText("dialog [data-a=owned]"));
        await p.click("dialog [data-a=owned]");
        await p.waitForSelector("main .tile");
        await p.locator("main .tile").first().click();
        await p.waitForSelector("#paper img[src]");
        console.log("Document opened");
        await p.click("dialog [data-a=close]");
      } else {
        assert.equal(await p.locator("nav [data-v=Admin]").count(), 0);
        await p.locator("main .tile").first().click();
        await p.waitForSelector("#art img[src]");
        await p.click("#lines");
        await p.click("[data-a=expand]");
        await p.waitForSelector("#pop.full #art img[src]");
        await p.waitForTimeout(1000);
        await p.screenshot({ path: process.env.B + "/tmp/map.png" });
        const ready = p.waitForEvent("download");
        await p.click("[data-a=download]");
        const download = await ready;
        assert.equal(await download.failure(), null);
        await download.delete();
        console.log("Map panel, full screen and download OK");
        await p.click("[data-a=close]");
      }
      await p.click("#logout");
      await p.waitForSelector("#app:not([hidden])");
      assert.deepEqual(errors, []);
      await p.close();
    }
  } finally {
    await b.close();
  }
})();
