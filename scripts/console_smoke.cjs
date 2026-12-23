// Isolated server, disposable credentials and application cache.
const { chromium } = require("playwright-core");
const { spawn } = require("node:child_process"),
  fs = require("node:fs"),
  crypto = require("node:crypto");
const password = crypto.randomBytes(24).toString("hex");
fs.mkdirSync("reports", { recursive: true });
const home = fs.mkdtempSync("reports/browser-");
const env = {
  ...process.env,
  QL_ADMIN_PASSWORD: password,
  QL_HOME: home,
  QL_SOURCES: "{}",
};
for (const k of [
  "QUERYLENS_DATABASE_URL",
  "QL_VIEWER_PASSWORD",
  "QL_OLLAMA_MODEL",
  "QL_JWT_SECRET",
])
  delete env[k];
const server = spawn(
  "python",
  [
    "-m",
    "uvicorn",
    "querylens.api:create_app",
    "--factory",
    "--port",
    "18741",
    "--no-access-log",
  ],
  { env },
);
server.stderr.pipe(process.stderr);
const origin = "http://127.0.0.1:18741";
async function main() {
  let browser, p;
  try {
    for (let i = 0; i < 120; i++) {
      if (server.exitCode !== null) throw Error("Startup failed");
      if (
        await fetch(origin + "/api/v1/health").then(
          (r) => r.ok,
          () => false,
        )
      )
        break;
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    browser = await chromium.launch({
      channel: process.env.QL_BROWSER || "msedge",
      headless: true,
    });
    p = await browser.newPage({ viewport: { width: 1360, height: 940 } });
    let errors = [];
    p.on("pageerror", (err) => errors.push(err.message));
    await p.goto(origin);
    await p.fill("input[type=password]", password);
    await p.click("#login button");
    const visit = (name) =>
      p.getByRole("button", { name, exact: true }).click();
    await p.waitForSelector("#stats b");
    await visit("Database");
    await p.waitForSelector("#schema table");
    await visit("Query explorer");
    await p.click("#plan");
    await p.waitForSelector(".node");
    await p.screenshot({ path: "docs/console-plan.png", fullPage: true });
    await visit("Benchmark lab");
    await p.fill("#repeats", "3");
    await p.check("#predictive");
    await p.click("#run");
    await p.waitForSelector("#queue button[data-type=Open]", {
      timeout: 135000,
    });
    await p.click("#queue button[data-type=Open]");
    await p.waitForSelector("#pareto");
    await p.getByText(/ML verification/).waitFor();
    await p.screenshot({ path: "docs/console.png", fullPage: true });
    await visit("Experiments");
    const got = p.waitForEvent("download");
    await p.click("#history button[data-type=Export]");
    await got;
    await visit("Benchmark lab");
    await p.getByText("Save a custom workload").click();
    await p.click("#save");
    await p.waitForFunction(()=>document.getElementById("profile").disabled);
    await p.click("#run");
    await p.locator("#queue button[data-type=Open]").nth(1).waitFor({timeout:135000});
    await visit("Model lab");
    await p.getByText(/Active model/).waitFor();
    await p.click("#predict");
    await p.waitForSelector("#prediction h2");
    await p.screenshot({ path: "docs/console-model.png", fullPage: true });
    await visit("Assistant");
    await p.click("#ask");
    await p.waitForSelector("#answer details");
    await p.setViewportSize({ width: 375, height: 800 });
    for (const name of [
      "Overview",
      "Model lab",
      "Benchmark lab",
      "Optimization",
      "Database",
      "Query explorer",
      "Assistant",
      "Experiments",
    ]) {
      await visit(name);
      if (
        await p.evaluate(
          () => document.documentElement.scrollWidth > innerWidth,
        )
      )
        errors.push("Overflow " + name);
    }
    if (errors.length) throw Error(errors.join(", "));
    console.log("Browser console checks passed");
  } catch (e) {
    console.error(
      e,
      await p
        ?.locator("#notice")
        .textContent()
        .catch(() => null),
    );
    process.exitCode = 1;
  } finally {
    await browser?.close();
    server.kill();
  }
}
main();
