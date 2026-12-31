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
    await p.goto(host + "/#collection/376573");
    await cards.filter({ hasText: "Breached Cross Station" }).first().waitFor();
    assert.equal(await cards.count(), 14);
    await p.goto(host + "/#item/376573");
    await p.waitForSelector("main .post-preview img[src]");
    assert.equal(await p.locator("main .rendition").count(), 13);
    await p.click('main [aria-label="Plan · Sheet · PDF"]');
    await p.waitForSelector('main [aria-label="Plan · Sheet · PDF"][aria-pressed=true]');
    await p.click("main [data-a=expand]");
    await p.waitForSelector("#paper img[src]");
    await p.click("#pop [data-a=close]");
    await p.goto(host + "/#collection/376775");
    await cards.filter({ hasText: "Seventh Sin" }).first().waitFor();
    assert.equal(await cards.count(), 10);
    await p.goto(host + "/#item/376507");
    await p.waitForSelector("main .grant");
    assert.equal(
      await p.locator("main .publisher-download").first().getAttribute("href"),
      "https://1pagedungeons.itch.io/2025-anthology",
    );
    await p.click("main [data-a=expand]");
    await p.waitForSelector("#paper img[src]");
    await p.click("#pop [data-a=close]");
    await p.goto(host + "/#item/377218");
    await p.waitForSelector('main [aria-label="D&D 5e"][aria-pressed=true]');
    assert.equal(await p.locator("main .rendition").count(), 4);
    await p.click('main [aria-label="Pathfinder 2e · Print"]');
    await p.waitForSelector('main [data-v="377234"][aria-pressed=true]');
    await p.click("main [data-a=expand]");
    await p.waitForSelector("#paper img[src]");
    await p.click("#pop [data-a=close]");
    await p.goto(host + "/#item/377128");
    await p.waitForSelector("main .post-preview img[src]");
    assert.equal(await p.locator("main .rendition").count(), 60);
    await p.click('main [aria-label="Night · Grid"]');
    await p.waitForSelector('main [aria-label="Night · Grid"][aria-pressed=true]');
    await p.goto(host + "/#item/376855");
    await p.waitForSelector('main .publisher-download[href*="dungeon-pool"]');
    assert.match(await p.locator("main .grant").innerText(), /Ross McConnell/);
    assert.equal(await p.locator("main .rendition").count(), 2);
    assert.doesNotMatch(await p.locator("main").innerText(), /Web 800×555/);
    await p.locator('main .rendition[aria-label*="PDF"]').click();
    await p.waitForSelector('main .rendition[aria-label*="PDF"][aria-pressed=true]');
    assert.deepEqual(errors, []);
    console.log(
      "Public maps, deck variations, PDF sheets, adventures, publisher URLs and credited icon ZIP OK",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
