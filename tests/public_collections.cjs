const assert = require("node:assert/strict"),
  pw = require(
    process.env.HOME +
      "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
  );
(async () => {
  const host = process.env.ATLAS_URL,
    B = process.env.B;
  const b = await pw.chromium.launch({
    executablePath:
      process.env.HOME +
      "/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell",
    args: ["--no-sandbox"],
    downloadsPath: B + "/tmp",
  });
  const p = await b.newPage({
    viewport: { width: 1280, height: 940 },
    acceptDownloads: true,
  });
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  try {
    await p.goto(host + "/#collection/359721");
    const cards = p.locator("main .grid:not(.recent) .tile");
    await cards.first().waitFor();
    assert.equal(await cards.count(), 16);
    await p.waitForSelector("main .tile img[src]");
    await cards.first().click();
    await p.waitForSelector("#art img[src]");
    assert.match(
      await p.locator("#pop .publisher-download").first().getAttribute("href"),
      /^https:\/\/endlessquesting\.wordpress\.com\/wp-content\/uploads\/.*\.(jpg|png)$/,
    );
    await p.click("#pop [data-a=close]");
    await p.goto(host + "/#collection/368676");
    await p.waitForSelector("main .tile .set-badge");
    await p.waitForSelector("main .tile img[src]");
    await p.goto(host + "/#item/368676");
    await p.waitForSelector("main .post-preview img[src]");
    assert.equal(await p.locator("main .rendition").count(), 4);
    await p.click('main [aria-label="Black on Transparent"]');
    await p.waitForSelector("main .post-preview.light-preview img[src]");
    const href = await p
      .locator("main .publisher-download")
      .first()
      .getAttribute("href");
    assert.equal(
      href,
      "https://game-icons.net/archives/000000/transparent/game-icons.net.png.zip",
    );
    const download = p.waitForEvent("download");
    await p.click("main [data-a=allVariations]");
    const file = await download;
    require("node:child_process").execFileSync("python3", [
      "-B",
      "-c",
      "import zipfile,sys;z=zipfile.ZipFile(sys.argv[1]);assert len(z.namelist())==5 and z.read('CREDITS.txt').count(b'Icons made by')==4 and z.testzip() is None",
      await file.path(),
    ]);
    await file.delete();
    assert.deepEqual(errors, []);
    console.log(
      "Both public collections, live map and icon previews, publisher URLs and credited four-icon ZIP OK",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
