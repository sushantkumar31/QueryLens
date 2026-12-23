// Run after scripts/site.py. Do not use an existing web server.
const { chromium } = require("playwright-core");
const { spawn } = require("node:child_process");
const assert = require("node:assert/strict");
const server = spawn("python", [
  "-m",
  "http.server",
  "18742",
  "--bind",
  "127.0.0.1",
  "--directory",
  "dist/site",
]);
const base = "http://127.0.0.1:18742/";
async function run() {
  let browser;
  try {
    for (let i = 0; i < 60; i++) {
      if (server.exitCode !== null) throw Error("Static server unavailable");
      if (
        await fetch(base).then(
          (r) => r.ok,
          () => false,
        )
      )
        break;
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    browser = await chromium.launch({
      channel: process.env.QL_BROWSER || "msedge",
    });
    const page = await browser.newPage({
      viewport: { width: 1440, height: 960 },
    });
    let errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.url());
    });
    await page.goto(base);
    await page.waitForSelector("[data-query]");
    assert.equal(await page.locator("#run option").count(), 10);
    assert.equal(await page.inputValue("#run"), "preview-3");
    await page.screenshot({ path: "docs/recruiter-demo.png", fullPage: true });
    for (const profile of ["read", "write", "mixed"])
      await page.click('[data-profile="' + profile + '"]');
    await page.click('a[href="#Plans"]');
    await page.waitForSelector("#content h2");
    await page.click('a[href="#Lab"]');
    await page.waitForSelector("[data-trial]");
    await page.locator("[data-trial]").first().click();
    await page.selectOption("#run", "verified-repeat");
    await page.click('a[href="#History"]');
    await page.waitForSelector("#reference");
    await page.click("#export");
    await page.waitForSelector("dialog[open]");
    await page.keyboard.press("Escape");
    await page.click('a[href="#Overview"]');
    await page.setViewportSize({ width: 390, height: 840 });
    await page.waitForSelector("[data-query]");
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.deepEqual(errors, []);
    console.log(
      "10 studies, profiles, plans, lab, history, export, mobile width passed",
    );
  } finally {
    await browser?.close();
    server.kill();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
