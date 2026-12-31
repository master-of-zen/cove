const pw = require(
    process.env.HOME +
      "/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
  ),
  assert = require("node:assert/strict");
(async () => {
  const host = process.env.ATLAS_URL;
  const b = await pw.chromium.launch({
    executablePath:
      process.env.HOME +
      "/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell",
    args: ["--no-sandbox"],
    downloadsPath: process.env.B + "/tmp",
  });
  const p = await b.newPage({
    viewport: { width: 1366, height: 860 },
    acceptDownloads: true,
  });
  p.setDefaultTimeout(40000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  try {
    await p.goto(host + "/#maps");
    const first = p.locator(".page-nav").first(),
      last = p.locator(".page-nav").last();
    const items = p.locator("main .grid:not(.recent) .tile");
    const size = async (n) => {
      await p.waitForFunction(
        (n) =>
          document.querySelectorAll("main .grid:not(.recent) .tile").length ===
          n,
        n,
      );
      assert.equal(await p.locator(".page-nav").count(), 2);
      for (const nav of [first, last])
        assert.equal(await nav.locator("select").inputValue(), String(n));
    };
    await size(50);
    await last.locator("select").selectOption("20");
    await size(20);
    const id = await items.first().getAttribute("data-v");
    await last.getByText("Next ›").click();
    await p.waitForFunction(() =>
      document
        .querySelector(".page-nav small")
        ?.textContent.startsWith("21–40"),
    );
    assert.notEqual(await items.first().getAttribute("data-v"), id);
    await last.getByText("‹ Previous").click();
    await p.waitForFunction(() =>
      document.querySelector(".page-nav small")?.textContent.startsWith("1–20"),
    );
    assert.equal(await items.first().getAttribute("data-v"), id);
    await first.locator("select").selectOption("100");
    await size(100);
    await p.reload();
    await size(100);
    await p.click("nav [data-v=Tokens]");
    await p.waitForSelector("main .grid.contain .tile");
    await last.locator("select").selectOption("200");
    await size(200);
    await p.setViewportSize({ width: 390, height: 860 });
    await last.scrollIntoViewIfNeeded();
    assert(await p.evaluate(() => document.body.scrollWidth <= 390));
    await p.screenshot({ path: process.env.B + "/tmp/page-mobile.png" });
    const download = p.waitForEvent("download", { timeout: 110000 });
    await p.click("main [data-a=bundle]");
    const file = await download;
    require("node:child_process").execFileSync("python3", [
      "-B",
      "-c",
      "import zipfile,sys;z=zipfile.ZipFile(sys.argv[1]);assert len(z.namelist())==201 and 'CREDITS.txt' in z.namelist() and z.testzip() is None",
      await file.path(),
    ]);
    await file.delete();
    await last.getByText("Next ›").click();
    await p.waitForFunction(() =>
      document
        .querySelector(".page-nav small")
        ?.textContent.startsWith("201–400"),
    );
    assert.deepEqual(errors, []);
    console.log(
      "20, 50, 100, 200, persistence, mobile, bottom previous/next and 200-file ZIP with credits OK",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
