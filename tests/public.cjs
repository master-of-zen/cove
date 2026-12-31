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
    const host = process.env.ATLAS_URL || "http://127.0.0.1:19448";
    const p = await b.newPage({
      viewport: { width: 1440, height: 960 },
      acceptDownloads: true,
    });
    const errs = [];
    p.on("pageerror", (e) => {
      errs.push(e.message);
      console.log(e.message);
    });
    p.setDefaultTimeout(25000);
    await p.goto(host);
    await p.waitForSelector("main .tile img[src]");
    const version = fs.readFileSync("Cargo.toml", "utf8").match(/^version\s*=\s*"([^"]+)"/m)[1];
    assert.equal(await p.innerText(".brand .version"), "v" + version);
    assert.equal(await p.innerText("#access"), "Public library");
    assert.equal(await p.locator("nav [data-v=Admin]").count(), 0);
    await p.waitForTimeout(1200);
    for (let width of [1440, 390, 320]) {
      await p.setViewportSize({ width, height: 900 });
      assert(await p.isVisible(".brand .version"));
      await p.screenshot({
        path: process.env.B + "/tmp/public" + width + ".png",
      });
      assert.equal(await p.evaluate(() => document.body.scrollWidth), width);
    }
    await p.setViewportSize({ width: 1440, height: 900 });
    await p.locator("main .tile").first().click();
    await p.waitForSelector("#art img[src]");
    assert((await p.innerText(".grant")).includes("CC BY-NC"));
    const external = p.locator("#body .publisher-download");
    assert.match(
      await external.getAttribute("href"),
      /^https:\/\/[\w-]+\.itch\.io\//,
    );
    assert.equal(await external.getAttribute("target"), "_blank");
    assert.match(
      await p.innerText("#body .publisher small"),
      /Included in .+\.zip/,
    );
    const ready = p.waitForEvent("download");
    await p.click("[data-a=download]");
    const download = await ready;
    assert.equal(await download.failure(), null);
    await download.delete();
    await p.click("[data-a=close]");
    await p.click("nav [data-v=Maps]");
    await p.click("[data-a=mapType][data-v=city]");
    await p.waitForSelector("[data-v=city][aria-pressed=true]");
    await p.waitForSelector("main .tile");
    await p.setViewportSize({ width: 390, height: 860 });
    assert.equal(await p.evaluate(() => document.body.scrollWidth), 390);
    await p.screenshot({ path: process.env.B + "/tmp/map-mobile.png" });
    await p.click(".map-bar [data-a=mapScope]");
    await p.waitForSelector("[data-v=city][aria-pressed=true]");
    await p.waitForSelector("main [data-a=offer]");
    await p.click("[data-a=mapType][data-v=battle]");
    await p.selectOption("[data-filter=terrain]", "ice");
    await p.waitForSelector("main [data-a=offer]");
    await p.click(".map-bar [data-a=mapScope]");
    await p.waitForSelector("main [data-a=item]");
    await p.click("[data-a=mapReset]");
    await p.setViewportSize({ width: 1440, height: 900 });
    await p.waitForSelector('[data-v=""][data-a=mapType][aria-pressed=true]');
    await p.screenshot({ path: process.env.B + "/tmp/map-desktop.png" });
    await p.selectOption("[data-filter=licence]", "CC BY-NC 4.0");
    await p.waitForSelector("main .tile");
    const mapCount = await (
      await p.request.get(
        host + "/open/read/find?licence=CC+BY-NC+4.0&kind=Maps&mode=mapsets",
      )
    ).json();
    const files = await (
      await p.request.get(
        host + "/open/read/find?licence=CC+BY-NC+4.0&kind=Maps",
      )
    ).json();
    assert(
      files.total >= 32 && mapCount.total > 0 && mapCount.total < files.total,
    );
    await p.waitForFunction(
      (n) =>
        document
          .querySelector("main")
          .innerText.includes("of " + n.toLocaleString("en-US")),
      mapCount.total,
    );
    await p.click("nav [data-v=Discover]");
    await p.waitForSelector("main .tile");
    await p.locator("main .tile").first().click();
    await p.waitForSelector("#settings .grant");
    assert.match(
      await p.getAttribute("#settings .publisher-download", "href"),
      /^https:\/\//,
    );
    await p.click("#settings [data-a=dismiss]");
    await p.goto(host + "/#item/230");
    await p.waitForSelector("main .grant details");
    const pdf =
      "https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf";
    assert.equal(await p.getAttribute("main .publisher-download", "href"), pdf);
    await p.click("main [data-a=expand]");
    await p.waitForSelector("#paper img[src]");
    assert.equal(await external.getAttribute("href"), pdf);
    await p.click("[data-a=close]");
    await p.click("#logout");
    await p.waitForSelector("#login input");
    assert.equal(await p.innerText("#login .version"), "v" + version);
    await p.click("#guest");
    assert.deepEqual(errs, []);
    console.log(
      "Public home, widths, download, licence filter, Discover, reader and sign-in OK",
    );
  } finally {
    await b.close();
  }
})();
