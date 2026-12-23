"use strict";
const $ = (id) => document.getElementById(id),
  names = {
    none: "No indexes",
    naive: "All filters",
    single_query: "Single query",
    greedy: "Greedy",
    exhaustive: "Exhaustive",
    uncapped_storage: "Uncapped",
  };
const fmt = (x) => Number(x).toFixed(2),
  ms = (x) => fmt(x / 1e6),
  pct = (x) => `${x > 0 ? "+" : ""}${fmt(x)}%`,
  kb = (x) => +(x / 1024).toFixed(2),
  esc = (s) =>
    String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
const label = (m) =>
  `${m.counts.orders.toLocaleString("en-US")} orders · ${m.distribution} · ${m.time.slice(0, 16).replace("T", " ")} UTC`;
const option = (k, s) => `<option value="${esc(k)}">${esc(s)}</option>`;
const table = (headers, rows) =>
  `<div class="scroll"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const card = (title, value, detail, color = "") =>
  `<article><span>${title}</span><strong class="${color}">${value}</strong><small>${detail}</small></article>`;
const key = (t) => JSON.stringify(t.indexes);
let catalog,
  data,
  run,
  profile = "mixed",
  page,
  trial = 0,
  query = "recent";
const cache = new Map();
const get = async (url, opts) => {
  const response = await fetch(url, opts);
  if (!response.ok)
    throw Error(
      `Request failed (${response.status}). Check settings and reload.`,
    );
  return response.json();
};
const read = async (id) => {
  if (!cache.has(id)) cache.set(id, await get(`${id}/results.json`));
  return cache.get(id);
};
function error(e) {
  $("status").textContent = e.message;
}
function modal(html) {
  $("body").innerHTML = html;
  $("modal").setAttribute(
    "aria-label",
    $("body").querySelector("h2").textContent,
  );
  $("modal").showModal();
}
document.querySelector(".close").onclick = () => $("modal").close();
$("theme").onclick = () => {
  localStorage.theme = document.documentElement.classList.toggle("dark")
    ? "dark"
    : "light";
};
document.documentElement.classList.toggle(
  "dark",
  localStorage.theme === "dark",
);
$("export").onclick = () =>
  modal(
    `<h2>Export study</h2><p>${esc(label(data.meta))}</p>${["index.html", "results.json", "strategies.csv", "latencies.csv"].map((f, i) => `<a class="download" href="${run}/${f}" download>${["Complete HTML report", "Raw measurements · JSON", "Strategy comparison · CSV", "Query latencies · CSV"][i]} ↓</a>`).join("")}`,
  );
function defaults() {
  const r = data.results[profile].greedy;
  trial = data.trials.findIndex((t) => key(t) === key(r));
}
function show() {
  const views = {
    Overview: "Workload overview",
    Plans: "Query plans",
    Lab: "Index lab",
    History: "Run history",
  };
  page = Object.hasOwn(views, location.hash.slice(1))
    ? location.hash.slice(1)
    : "Overview";
  $("heading").textContent = views[page];
  document.querySelectorAll("nav a").forEach((a) => {
    const current = a.hash === "#" + page;
    a.classList.toggle("active", current);
    a.setAttribute("aria-current", current ? "page" : "false");
  });
  if (!data) return;
  $("profiles").innerHTML = Object.keys(data.results)
    .map(
      (p) =>
        `<button aria-pressed="${p === profile}" class="${p === profile ? "active" : ""}" data-profile="${p}">${{ mixed: "Mixed", read: "Read-heavy", write: "Write-heavy" }[p]}</button>`,
    )
    .join("");
  $("profiles")
    .querySelectorAll("button")
    .forEach(
      (b) =>
        (b.onclick = () => {
          profile = b.dataset.profile;
          defaults();
          show();
        }),
    );
  if (page === "Overview") overview();
  if (page === "Plans") plans();
  if (page === "Lab") lab();
  if (page === "History") historyView().catch(error);
}
window.onhashchange = show;
function overview() {
  const r = data.results[profile],
    g = r.greedy,
    m = data.meta,
    v = data.verification?.[profile],
    base = data.trials[0],
    max = Math.max(...Object.values(r).map((x) => x.weighted_ns));
  const config = data.trials.find((t) => key(t) === key(g));
  const heading =
    v?.status === "accepted"
      ? "Passed paired checks"
      : v?.status === "inconclusive"
        ? "Inconclusive result"
        : g.indexes.length
          ? "Greedy proposal"
          : "Keep the baseline";
  const ddl = data.ddl.filter((x) => g.indexes.includes(x.split(" ")[2]));
  const description = v?.pairs.length
    ? `${v.pairs.filter((p) => p.passed).length} of ${v.pairs.length} follow-up pairs passed. ${v.status === "accepted" ? "Storage, write and speed checks passed." : "No index recommended."}`
    : v
      ? "No qualifying change improved the workload."
      : "Historical study without follow-up verification.";
  $("content").innerHTML = `<div class="cards">
 ${card("Greedy time saved", fmt(g.improvement_pct) + "%", `${ms(r.none.weighted_ns)} → ${ms(g.weighted_ns)} ms`, "green")}
 ${card("Workload speedup", fmt(g.speedup) + "×", "Greedy vs. baseline")}
 ${card("Index storage", `${kb(g.bytes)} KiB`, `Budget ${kb(m.budget)} KiB`)}
 ${card("Write overhead", pct(g.write_pct), `Limit +${m.max_write}%`, g.write_pct > 0 ? "bad" : "green")}</div>
 <div class="split"><section><h2>Strategy comparison</h2><p>Estimated milliseconds per cycle · Lower is faster</p>
 <div class="chart">${Object.entries(r)
   .map(
     ([n, t]) =>
       `<span class="${n === "greedy" ? "green" : ""}">${names[n]}${t.bytes > m.budget || t.write_pct > m.max_write ? " *" : ""}</span><div class="track"><div class="${n === "greedy" ? "highlight" : ""}" style="width:${(100 * t.weighted_ns) / max}%"></div></div><b>${ms(t.weighted_ns)}</b>`,
   )
   .join("")}</div>
 <small>* Outside the study limits. Estimates use frequency-weighted medians.</small></section>
 <section class="rec"><div class="eyebrow">INDEX RECOMMENDATION</div><h2>${heading}</h2><code>${esc(ddl.join(";\n") || "No additional index")}</code><p>${description}</p><small>${data.trials.length} configurations tested · ${m.repeats} samples per query</small><button id="explore">Explore index limits →</button></section></div>
 <section><h2>Query performance</h2><p>Choose a query to compare execution plans. All times are in microseconds.</p>${table(
   [
     "Query",
     "Frequency",
     "Baseline µs",
     "Greedy µs",
     "Greedy p95 µs",
     "Time saved",
   ],
   data.workloads[profile].map((op) => {
     const a = base.queries[op.id],
       b = config.queries[op.id],
       gain = 100 * (1 - b.median / a.median);
     return [
       `<button data-query="${esc(op.id)}">${esc(op.id)} ↗</button>`,
       op.frequency,
       fmt(a.median / 1000),
       fmt(b.median / 1000),
       fmt(b.p95 / 1000),
       `<span class="${gain < 0 ? "bad" : "green"}">${pct(gain)}</span>`,
     ];
   }),
 )}</section>`;
  $("explore").onclick = () => (location.hash = "Lab");
  document.querySelectorAll("[data-query]").forEach(
    (b) =>
      (b.onclick = () => {
        query = b.dataset.query;
        defaults();
        location.hash = "Plans";
      }),
  );
}
function plans() {
  const op = data.workloads[profile].find((o) => o.id === query);
  const panel = (name, t) => {
    const q = t.queries[query];
    return `<section><h2>${name}</h2><p>Median ${fmt(q.median / 1000)} µs · p95 ${fmt(q.p95 / 1000)} µs</p>${q.plan.map((n) => `<pre>${esc(n.detail)}</pre>`).join("") || "<p>SQLite returned no plan rows.</p>"}</section>`;
  };
  $("content").innerHTML =
    `<section><div class="grid"><label>Operation<select id="op">${data.workloads[profile].map((o) => option(o.id, o.id)).join("")}</select></label><label>Compare against baseline<select id="trial">${data.trials.map((t, i) => option(i, `${i} · ${t.indexes.join(", ") || "No indexes"}`)).join("")}</select></label></div><pre>${esc(op.sql)}\n\nParameters ${esc(JSON.stringify(op.params))}</pre><small>${esc(data.trials[trial].indexes.join(" · ") || "Baseline selected")}</small></section><br><div class="grid">${panel("Baseline", data.trials[0])}${panel("Configuration " + trial, data.trials[trial])}</div>`;
  $("op").value = query;
  $("trial").value = trial;
  $("op").onchange = (e) => {
    query = e.target.value;
    plans();
  };
  $("trial").onchange = (e) => {
    trial = +e.target.value;
    plans();
  };
}
function tradeoffs(rows) {
  const front = rows.filter(
    (a) =>
      !rows.some(
        (b) =>
          b.time <= a.time &&
          b.t.bytes <= a.t.bytes &&
          b.write <= a.write &&
          (b.time < a.time || b.t.bytes < a.t.bytes || b.write < a.write),
      ),
  );
  const max = Math.max(...rows.map((x) => x.time));
  return `<section><h2>Measured Pareto frontier</h2><p>No other measured trial improves one cost without worsening another. Bars show cycle time. This includes trials outside your limits.</p>
    <div class="chart">${front.map((r) => `<b>Trial ${r.i}</b><div><div class="track"><div class="highlight" style="width:${(100 * r.time) / max}%"></div></div><small>${kb(r.t.bytes)} KiB · writes ${pct(r.write)}</small></div><b>${ms(r.time)} ms</b>`).join("")}</div></section>`;
}
function lab() {
  const m = data.meta,
    ops = data.workloads[profile],
    cost = (t, write) =>
      ops.reduce(
        (sum, o) =>
          sum + (!write || o.write ? o.frequency * t.queries[o.id].median : 0),
        0,
      );
  const rows = data.trials
    .map((t, i) => ({
      i,
      t,
      time: cost(t),
      write: 100 * (cost(t, true) / cost(data.trials[0], true) - 1),
    }))
    .sort((a, b) => a.time - b.time);
  $("content").innerHTML =
    `<section><h2>Explore storage and write limits</h2><p>Rank ${rows.length} measured configurations under new limits. This recalculation does not run SQL or verify a new recommendation.</p><div class="grid"><label>Storage budget (bytes)<input type="number" min="0" id="budget" value="${m.budget}"></label><label>Maximum write overhead (%)<input id="limit" type="number" min="0" value="${m.max_write}"></label></div><div role="status" id="best"></div></section>${tradeoffs(rows)}<section><h2>Measured configurations</h2><p>Fastest first. Choose a configuration to view its plans.</p><input id="search" type="search" placeholder="Filter index names" aria-label="Filter index names"><div id="ranking"></div></section>`;
  function update() {
    const budget = $("budget").valueAsNumber,
      limit = $("limit").valueAsNumber;
    const fits = (r) => r.t.bytes <= budget && r.write <= limit;
    const best = budget >= 0 && limit >= 0 && rows.find(fits);
    $("best").textContent = best
      ? `Fastest within limits · ${ms(best.time)} ms · ${best.t.indexes.join(", ") || "Baseline"}`
      : "Enter valid nonnegative limits.";
    const match = $("search").value.toLowerCase();
    $("ranking").innerHTML = table(
      ["Configuration", "Cycle ms", "KiB", "Write Δ", "Fits"],
      rows
        .filter((r) => (r.t.indexes.join(" ") || "baseline").includes(match))
        .map((r) => [
          `<button data-trial="${r.i}">${r.i} · ${esc(r.t.indexes.join(", ") || "Baseline")}</button>`,
          ms(r.time),
          kb(r.t.bytes),
          pct(r.write),
          fits(r) ? "Yes" : "No",
        ]),
    );
    document.querySelectorAll("[data-trial]").forEach(
      (b) =>
        (b.onclick = () => {
          trial = +b.dataset.trial;
          location.hash = "Plans";
        }),
    );
  }
  for (const id of ["budget", "limit", "search"]) $(id).oninput = update;
  update();
}
async function historyView() {
  $("content").textContent = "Checking compatible runs…";
  const active = run,
    saved = data,
    compatible = [];
  for (const id of catalog.runs) {
    if (id === active) continue;
    const d = await read(id);
    if (active !== run || page !== "History") return;
    const keys = [
      "snapshot_sha256",
      "seed",
      "distribution",
      "counts",
      "warmup",
      "repeats",
      "storage",
    ];
    if (
      "verification_rounds" in saved.meta === "verification_rounds" in d.meta &&
      saved.meta.snapshot_sha256 &&
      keys.every(
        (k) => JSON.stringify(d.meta[k]) === JSON.stringify(saved.meta[k]),
      ) &&
      JSON.stringify(saved.workloads) === JSON.stringify(d.workloads)
    )
      compatible.push(id);
  }
  $("content").innerHTML =
    `<section><h2>Regression comparison</h2><p>${catalog.runs.length} saved runs · ${compatible.length} compatible with the selected study. Only matching snapshots, workloads and measurement settings are compared.</p>${compatible.length ? `<div class="grid"><label>Reference run<select id="reference">${compatible.map((id) => option(id, label(cache.get(id).meta))).join("")}</select></label><label>Flag slowdowns above (%)<input type="number" min="0" value="10" id="threshold"></label></div><div id="changes"></div>` : "<p>Choose a different study or repeat a local benchmark with the same settings.</p>"}</section>`;
  if (!compatible.length) return;
  function compare() {
    const d = cache.get($("reference").value),
      limit = $("threshold").valueAsNumber;
    if (!(limit >= 0)) {
      $("changes").textContent = "Enter a nonnegative threshold.";
      return;
    }
    const other = d.trials.find((t) => key(t) === key(saved.trials[trial]));
    const config = other ? saved.trials[trial] : saved.trials[0],
      base = other || d.trials[0];
    $("changes").innerHTML =
      `<p>Configuration · ${esc(config.indexes.join(", ") || "No indexes")}. A positive change is slower. Check repeatability before attributing a regression.</p>` +
      table(
        [
          "Query",
          "Reference µs",
          "Selected µs",
          "Change",
          "Plan changed",
          "Flag",
        ],
        Object.entries(config.queries).map(([name, q]) => {
          const prev = base.queries[name],
            delta = 100 * (q.median / prev.median - 1);
          return [
            name,
            fmt(prev.median / 1000),
            fmt(q.median / 1000),
            pct(delta),
            JSON.stringify(q.plan) === JSON.stringify(prev.plan) ? "No" : "Yes",
            delta > limit ? '<span class="bad">Slower</span>' : "—",
          ];
        }),
      );
  }
  $("reference").onchange = compare;
  $("threshold").oninput = compare;
  compare();
}
async function selectRun(id) {
  const next = await read(id);
  if ($("run").value !== id) return;
  data = next;
  run = id;
  defaults();
  $("meta").textContent =
    `${data.meta.counts.orders.toLocaleString("en-US")} orders · ${data.meta.distribution} · Seed ${data.meta.seed}`;
  $("filters").hidden = false;
  $("export").disabled = false;
  show();
}
function newRun() {
  if (!catalog.token) {
    modal(
      `<h2>Run a new benchmark</h2><p>This public site uses recorded studies. Use the index lab to try different limits instantly, or run the full engine locally with Python 3.11+.</p><pre>python -m pip install git+https://github.com/sushantkumar31/QueryLens.git@v2.2.0\nquerylens serve</pre><p>Open http://127.0.0.1:8765 and choose New benchmark.</p><button class="primary" id="try">Open index lab →</button>`,
    );
    $("try").onclick = () => {
      $("modal").close();
      location.hash = "Lab";
    };
    return;
  }
  const field = (name, title, val, min, max) =>
    `<label>${title}<input name="${name}" type="number" required value="${val}" min="${min}" max="${max}"></label>`;
  modal(
    `<h2>New benchmark</h2><p>Generate a fresh synthetic SQLite dataset. Each run measures all three profiles on this computer.</p><form id="form"><div class="grid">${field("orders", "Orders", 10000, 100, 100000)}${field("seed", "Random seed", 42, 0, 2147483647)}${field("budget", "Storage budget (bytes)", 200000, 0, 104857600)}${field("max_write", "Write overhead limit (%)", 100, 0, 1000)}${field("repeats", "Repetitions", 21, 3, 50)}<label>Distribution<select name="distribution"><option>Uniform</option><option>Skewed</option></select></label></div><label><input name="exhaustive" type="checkbox"> Test all 64 configurations (slower)</label><p>Keep the server running until the study is complete.</p><button class="primary">Start benchmark</button></form>`,
  );
  $("form").onsubmit = async (e) => {
    e.preventDefault();
    const values = new FormData(e.target),
      options = {
        skew: values.get("distribution") === "Skewed",
        exhaustive: values.has("exhaustive"),
      };
    for (const k of ["orders", "seed", "budget", "max_write", "repeats"])
      options[k] = Number(values.get(k));
    $("modal").close();
    $("new").disabled = true;
    try {
      await get("run", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-QueryLens": catalog.token,
        },
        body: JSON.stringify(options),
      });
      await poll();
    } catch (err) {
      error(err);
      $("new").disabled = false;
    }
  };
}
async function poll() {
  $("new").disabled = true;
  const s = await get("status");
  if (s.status === "running") {
    $("status").textContent = s.phase + "…";
    setTimeout(() => poll().catch(error), 1100);
    return;
  }
  $("new").disabled = false;
  if (s.status === "error") {
    $("status").textContent = s.message;
    return;
  }
  $("status").textContent = "Study complete. Results saved locally.";
  location.hash = "Overview";
  await init();
}
async function init() {
  $("export").disabled = true;
  catalog = await get("catalog.json");
  $("mode").textContent = catalog.token ? "LOCAL WORKSPACE" : "RECORDED DEMO";
  $("new").textContent = catalog.token ? "+ New benchmark" : "Run locally ↗";
  $("new").disabled = false;
  $("new").onclick = newRun;
  $("run").innerHTML = catalog.runs
    .map((id, i) =>
      option(id, catalog.labels?.[i] || `Study ${catalog.runs.length - i}`),
    )
    .join("");
  $("run").onchange = (e) => selectRun(e.target.value).catch(error);
  if (catalog.runs.length) await selectRun(catalog.runs[0]);
  else
    $("content").innerHTML =
      "<section><h2>Start your first study</h2><p>Choose New benchmark to generate orders and compare indexes. Your results will appear here.</p></section>";
  if (catalog.state?.status === "running") await poll();
}
init().catch((e) => {
  $("content").textContent = "Could not load studies.";
  error(e);
});
