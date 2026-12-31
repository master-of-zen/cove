const pw = require(
    process.env.HOME +
      "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
  ),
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
    await p.goto(host + "/#maps");
    await p.waitForSelector(".map-bar");
    await p.fill("#q", "Planar Portals");
    await p.waitForSelector("main .tile .set-badge");
    const card = p
      .locator("main .tile")
      .filter({ hasText: "Planar Portals" })
      .first();
    await card.waitFor();
    assert.match(await card.innerText(), /Variations\s*4/);
    await card.click();
    await p.waitForSelector("#art img[src]");
    const rail = p.locator("#pop .rendition");
    assert.equal(await rail.count(), 4);
    const selected = p.locator('#pop .rendition[aria-pressed="true"]');
    const ids = await rail.evaluateAll((nodes) =>
      nodes.map((x) => x.dataset.v),
    );
    assert.equal(await selected.getAttribute("data-v"), ids[0]);
    const src = await p.getAttribute("#art img", "src");
    await p.waitForSelector("#pop .rendition:last-child img[src]");
    await p.waitForFunction(
      () => document.querySelector("#dims")?.innerText.length > 0,
    );
    await p.screenshot({ path: process.env.B + "/tmp/variation-desktop.png" });
    await rail.last().click();
    await p.waitForSelector(
      '#pop [data-a=download][data-v="' + ids.at(-1) + '"]',
    );
    await p.waitForSelector("#art img[src]");
    assert.notEqual(await p.getAttribute("#art img", "src"), src);
    const save = async (action) => {
      const ready = p.waitForEvent("download");
      await p.click("#pop [data-a=" + action + "]");
      const file = await ready;
      assert.equal(await file.failure(), null);
      return file;
    };
    const one = await save("download");
    const zip = await save("allVariations");
    require("child_process").execFileSync("python3", [
      "-B",
      "-c",
      `
import sys,zipfile
from pathlib import Path
with zipfile.ZipFile(sys.argv[1]) as ar:
    ids=sys.argv[3:]
    paths=ar.namelist()
    assert 'CREDITS.txt' in paths and len(paths)==len(ids)+1
    for key in ids:
        name,=[s for s in paths if s.startswith(key+'-')]
        assert name in ar.read("CREDITS.txt").decode()
    assert ar.read(name)==Path(sys.argv[2]).read_bytes()
`,
      await zip.path(),
      await one.path(),
      ...ids,
    ]);
    await one.delete();
    await zip.delete();
    await p.setViewportSize({ width: 390, height: 844 });
    await rail.first().click();
    await p.waitForSelector('#pop [data-a=download][data-v="' + ids[0] + '"]');
    await p.waitForSelector("#art img[src]");
    await p.waitForSelector("#pop .rendition img[src]");
    await p.waitForFunction(
      () => document.querySelector("#dims")?.innerText.length > 0,
    );
    await p.screenshot({ path: process.env.B + "/tmp/variation-mobile.png" });
    assert(
      await p
        .locator("#pop")
        .evaluate((s) => s.scrollWidth <= s.clientWidth + 1),
    );
    await p.click("#pop [data-a=expand]");
    await p.waitForSelector("#pop.full #art img[src]");
    await p.click('#pop [aria-label="Next variation"]');
    await p.waitForSelector(
      '#pop.full [data-a=download][data-v="' + ids[1] + '"]',
    );
    await p.click("#pop [data-a=close]");
    await p.setViewportSize({ width: 1280, height: 900 });
    await p.selectOption("[data-filter=mode]", "files");
    await p.waitForFunction(
      () =>
        document.querySelectorAll("main .grid:not(.recent) .tile").length === 4,
    );
    assert.equal(
      await p.locator("main .grid:not(.recent) .set-badge").count(),
      0,
    );
    await p.click("main .map-bar [data-a=mapScope]");
    await p.waitForSelector("main .grid:not(.recent) .set-badge");
    assert.equal(await p.locator("main .grid:not(.recent) .tile").count(), 1);
    await p.locator("main .grid:not(.recent) .tile").first().click();
    await p.waitForSelector("#pop .rendition");
    assert.equal(await rail.count(), 4);
    await p.click("#pop [data-a=detail]");
    await p.waitForSelector("main .post-preview img[src]");
    await p.locator("main .rendition").last().click();
    await p.waitForSelector(
      'main .post-preview[data-v="' + ids.at(-1) + '"] img[src]',
    );
    await p.click("main .post-preview");
    await p.waitForSelector("#pop.full #art img[src]");
    await p.click('#pop [aria-label="Previous variation"]');
    await p.waitForSelector(
      '#pop.full [data-a=download][data-v="' + ids.at(-2) + '"]',
    );
    await p.click("#pop [data-a=close]");
    await p.click('main [aria-label="Next variation"]');
    await p.waitForSelector(
      'main .post-preview[data-v="' + ids[0] + '"] img[src]',
    );
    assert.deepEqual(errs, []);
    console.log(
      "Gallery, individual files, mobile, fullscreen, selected download, all four ZIP members and credits OK",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
