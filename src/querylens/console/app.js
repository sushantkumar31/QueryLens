"use strict";
const $ = (id) => document.getElementById(id),
  value = (id) => $(id).value,
  sections = [...document.querySelectorAll("section")],
  nav = [...document.querySelectorAll("nav button")];
let token,
  timer,
  active,
  jobs = [],
  generation = 0;
const esc = (s) =>
  String(s ?? "—").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const json = (x) => "<pre>" + esc(JSON.stringify(x, null, 2)) + "</pre>";
const ms = (x) => (x / 1e6).toFixed(3),
  num = (x) => (Number.isFinite(x) ? x.toFixed(2) : "—");
const card = (name, body) =>
  "<article><h2>" + esc(name) + "</h2>" + body + "</article>";
function table(headers, rows) {
  if (!rows.length) return "No measurements yet.";
  return (
    '<div class="scroll"><table><thead><tr>' +
    headers.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" +
          row
            .map(
              (cell) =>
                "<td>" +
                (typeof cell === "object" && cell?.markup
                  ? cell.markup
                  : esc(cell)) +
                "</td>",
            )
            .join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
const action = (key, type) =>
  '<button data-id="' +
  esc(key) +
  '" data-type="' +
  type +
  '">' +
  type +
  "</button>";
function options(id, pairs) {
  let old = value(id);
  $(id).replaceChildren(...pairs.map(([key, label]) => new Option(label, key)));
  if (pairs.some(([key]) => key === old)) $(id).value = old;
}
async function api(path, body) {
  const r = await fetch("/api/v1/" + path, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    method: body === undefined ? "GET" : "POST",
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) {
    if (r.status === 401 && token) location.reload();
    throw Error(data.detail || "Service unavailable");
  }
  return data;
}
function handle(fn) {
  return async (e) => {
    e?.preventDefault();
    let b = e?.target.closest("button");
    if (b) b.disabled = true;
    $("notice").textContent = "Loading…";
    try {
      await fn(e);
      $("notice").textContent = "";
    } catch (err) {
      $("notice").textContent = err.message;
    } finally {
      if (b) b.disabled = false;
    }
  };
}
function show(i) {
  sections.forEach((s, j) => {
    s.hidden = i !== j;
    nav[j].setAttribute("aria-current", String(i === j));
  });
  $("title").textContent = nav[i].textContent;
  nav[i].scrollIntoView({ block: "nearest", inline: "nearest" });
  window.scrollTo(0, 0);
}
nav.forEach((b, i) => (b.onclick = () => show(i)));
$("logout").onclick = () => location.reload();
$("login").onsubmit = handle(async (e) => {
  let auth = await api(
    "auth/token",
    Object.fromEntries(new FormData(e.target)),
  );
  token = auth.access_token;
  e.target.reset();
  $("identity").textContent = auth.role + " · local session";
  $("login").hidden = true;
  $("workspace").hidden = $("logout").hidden = false;
  for (let i of [2, 3, 7]) nav[i].hidden = auth.role !== "admin";
  show(0);
  options(
    "source",
    (await api("connections")).map((k) => [k, k]),
  );
  await Promise.all([connect(), workloads(), models()]);
  timer = setInterval(() => {
    if (jobs.some((j) => ["running", "queued"].includes(j.status)))
      refresh().catch((e) => ($("notice").textContent = e.message));
  }, 2500);
});
let database;
async function connect() {
  $("rolling").replaceChildren();
  const key = value("source");
  generation++;
  active = null;
  database = null;
  jobs = [];
  $("run").disabled = true;
  $("eligibility").textContent = "Waiting for schema";
  for (const id of ["evidence", "prior", "base", "current"])
    $(id).replaceChildren();
  for (const id of [
    "schema",
    "analysis",
    "answer",
    "stats",
    "trend",
    "recent",
    "delta",
    "history",
    "queue",
  ])
    $(id).replaceChildren();
  $("opt").textContent = "Open a completed experiment to see recommendations.";
  const data = await api("connections/" + encodeURIComponent(key) + "/schema");
  if (value("source") !== key) return;
  database = data;
  $("schema").innerHTML =
    data.tables
      .map((t) =>
        card(
          t.name +
            " · " +
            (t.rows < 0 ? "unknown" : t.rows) +
            (data.dialect === "postgres" ? " estimated rows" : " rows"),
          table(
            ["Column", "Type", "Nullable"],
            t.columns.map((c) => [c.name, c.type, c.nullable ? "Yes" : "No"]),
          ) +
            "<details><summary>Keys, relationships and indexes</summary>" +
            json({
              primary: t.primary_key,
              foreign: t.foreign_keys,
              constraints: t.constraints,
              indexes: t.indexes,
            }) +
            "</details>",
        ),
      )
      .join("") || "No tables";
  configure();
  await refresh();
}
$("source").onchange = handle(connect);
const statement = () => ({
  source: value("source"),
  sql: value("sql"),
  params: JSON.parse(value("params")),
});
$("plan").onclick = handle(async () => {
  let r = await api("plans", statement());
  $("analysis").innerHTML =
    card(
      "Execution plan",
      r.plan.nodes
        .map(
          (n) =>
            '<div class="node"><code>' +
            esc((n.parent ? n.parent + " → " : "") + n.id + " · " + n.detail) +
            "</code></div>",
        )
        .join("") || "No plan nodes",
    ) +
    card(
      "Query fingerprint",
      "<code>" +
        esc(r.fingerprint) +
        "</code>" +
        json({
          normalized: r.normalized,
          complexity: r.features,
          predicates: r.predicates,
          joins: r.joins,
          diagnostics: r.diagnostics,
        }),
    ) +
    card("Rewrite check", json(r.rewrite || "SQLite only"));
});
function configure() {
  const custom = Boolean(value("work"));
  $("profile").disabled = custom;
  if (custom) $("profile").value = "mixed";
  const reason =
    database?.dialect !== "sqlite"
      ? "Benchmark jobs require a local SQLite file."
      : value("source") !== "demo" && !custom
        ? "Choose or save a workload for this file."
        : "";
  $("eligibility").textContent = reason;
  $("run").disabled = Boolean(reason);
}
$("work").onchange = configure;
async function workloads() {
  options("work", [
    ["", "Generated orders"],
    ...(await api("workloads?limit=100")).map((w) => [
      w.id,
      w.name + " · " + w.operations.length + " ops",
    ]),
  ]);
}
$("save").onclick = handle(async () => {
  let w = await api("workloads", {
    name: value("workname"),
    operations: JSON.parse(value("operations")),
  });
  await workloads();
  $("work").value = w.id;
  configure();
});
$("run").onclick = handle(async () => {
  await api("jobs", {
    source: value("source"),
    profile: value("profile"),
    workload: value("work") || null,
    repeats: +value("repeats"),
    warmup: +value("warmup"),
    predictive: $("predictive").checked,
    budget: +value("budget"),
    max_write: +value("write"),
  });
  await refresh();
});
const label = (j) =>
  j.id.slice(0, 7) + " · " + new Date(j.created_at).toLocaleString();
async function refresh() {
  const version = ++generation;
  let list = await api("jobs?limit=100");
  if (version !== generation || !database) return;
  jobs = list.filter((j) => j.settings.source === value("source"));
  let done = jobs.filter((j) => j.status === "completed"),
    choices = done.map((j) => [j.id, label(j)]);
  for (let k of ["base", "current"]) options(k, choices);
  options("evidence", [["", "Schema only"], ...choices]);
  options("prior", [["", "No baseline"], ...choices]);
  if (done.length > 1 && value("base") === value("current"))
    $("base").selectedIndex = 1;
  $("stats").innerHTML = [
    ["ENGINE", database.dialect],
    ["TABLES", database.tables.length],
    [
      "WORKLOADS",
      new Set(jobs.map((j) => j.settings.workload || j.settings.profile)).size,
    ],
    [
      "ACTIVE JOBS",
      jobs.filter((j) => ["running", "queued"].includes(j.status)).length,
    ],
  ]
    .map(
      ([k, v]) =>
        '<div class="metric"><small>' +
        k +
        "</small><b>" +
        esc(v) +
        "</b></div>",
    )
    .join("");
  $("queue").innerHTML = table(
    ["Run", "State", "Attempt", "Actions"],
    jobs.map((j) => [
      label(j),
      j.status,
      j.attempts,
      {
        markup:
          j.status === "completed"
            ? action(j.id, "Open")
            : ["running", "queued"].includes(j.status)
              ? action(j.id, "Cancel")
              : j.attempts < 3
                ? action(j.id, "Retry")
                : "—",
      },
    ]),
  );
  $("history").innerHTML = table(
    ["Study", "Profile", "Budget (B)", "Results"],
    done.map((j) => [
      label(j),
      j.settings.workload ? "custom" : j.settings.profile,
      j.settings.budget,
      { markup: action(j.id, "Open") + action(j.id, "Export") },
    ]),
  );
  if (!done.length || active !== done[0].id)
    $("recent").textContent = "Run two matching studies to compare latency.";
  if (!done.length) {
    $("trend").textContent =
      "Start a study in Benchmark lab to record the first measurements.";
    return;
  }
  if (active === done[0].id) return;
  let rows = [];
  for (let j of done.slice(0, 5)) {
    let d = await api("experiments/" + j.id);
    let v = Object.values(d.verification)[0];
    rows.push([
      label(j),
      Object.keys(d.results)[0],
      ms(Object.values(d.results)[0].none.weighted_ns),
      v.status,
      num(v.median_gain_pct),
    ]);
  }
  if (version !== generation) return;
  active = done[0].id;
  if (done.length >= 4) {
    const changes = await api(
      "trends?source_key=" + encodeURIComponent(value("source")),
    );
    if (version !== generation) return;
    $("rolling").innerHTML = changes.length
      ? table(
          ["Run", "Prior 3 mean ms", "Baseline ms", "Change %"],
          changes.map((r) => [
            r.id.slice(0, 7),
            ms(r.prior_mean_ns),
            ms(r.baseline_ns),
            num(r.regression_pct),
          ]),
        )
      : "No matching three-run baseline yet.";
  }
  $("trend").innerHTML = table(
    ["Study", "Profile", "Baseline ms", "Decision", "Trial gain %"],
    rows,
  );
  if (done.length > 1)
    try {
      const changes = await delta(done[1].id, done[0].id);
      $("recent").textContent =
        changes.filter((r) => r.flagged).length +
        " of " +
        changes.length +
        " query comparisons exceeded 10%.";
    } catch {
      $("recent").textContent = "Latest studies are not comparable.";
    }
}
const delta = (a, b) => api("regressions?base=" + a + "&current=" + b);
$("compare").onclick = handle(async () => {
  if (!value("base")) throw Error("Choose two completed experiments");
  $("delta").innerHTML = table(
    ["Query", "Indexes", "Change %", "Plan changed"],
    (await delta(value("base"), value("current"))).map((r) => [
      r.query,
      r.indexes.join(", ") || "Baseline",
      num(r.regression_pct),
      r.plan_changed ? "Yes" : "No",
    ]),
  );
});
function plot(id, points, xlabel, ylabel) {
  let c = $(id),
    ctx = c.getContext("2d");
  ctx.font = "17px system-ui";
  ctx.fillStyle = "#345568";
  let max = (k) => Math.max(1, ...points.map((p) => p[k])) * 1.08,
    x = max(0),
    y = max(1);
  ctx.fillText(ylabel + " · " + num(y), 12, 24);
  ctx.fillText("0", 12, 244);
  ctx.fillText(xlabel + " · " + num(x), 470, 279);
  ctx.strokeStyle = "#cedee3";
  for (let i = 0; i < 5; i++) {
    ctx.beginPath();
    ctx.moveTo(40, 40 + 50 * i);
    ctx.lineTo(738, 40 + 50 * i);
    ctx.stroke();
  }
  for (let [a, b, f] of points) {
    ctx.fillStyle = f ? "#007966" : "#a1b8c3";
    ctx.beginPath();
    ctx.arc(45 + (685 * a) / x, 240 - (196 * b) / y, f ? 6 : 4, 0, Math.PI * 2);
    ctx.fill();
  }
}
const canvas = (id) =>
  '<canvas width="760" height="290" id="' + id + '"></canvas>';
async function openStudy(id, exporting) {
  let d = await api("experiments/" + id);
  if (exporting) {
    let a = document.createElement("a");
    a.download = "querylens-" + id + ".json";
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(d)], { type: "application/json" }),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    return;
  }
  let p = Object.keys(d.results)[0],
    v = d.verification[p];
  $("opt").innerHTML =
    card(
      "Verification · " + v.status,
      "<p>" +
        esc(v.indexes.join(", ") || "No accepted indexes") +
        "</p><p>Trial gain " +
        num(v.median_gain_pct) +
        "% · 95% interval " +
        num(v.ci95_low_pct) +
        " to " +
        num(v.ci95_high_pct) +
        "%</p>",
    ) +
    (d.predictive
      ? card(
          "ML verification · " + d.predictive[p].verification.status,
          "<p>Accepted indexes · " +
            esc(d.predictive[p].verification.indexes.join(", ") || "none") +
            "</p><p>Out of range · " +
            esc(d.predictive[p].drift.join(", ") || "none") +
            "</p>" +
            table(
              ["Trial", "Predicted ms", "Measured ms", "Write Δ %"],
              d.predictive[p].trials.map((r) => [
                r.indexes.join(", ") || "Baseline",
                ms(r.predicted_ns),
                ms(r.weighted_ns),
                num(r.write_pct),
              ]),
            ),
        )
      : "") +
    card(
      "Search results · " + p,
      table(
        ["Strategy", "Weighted ms", "Storage B", "Write Δ %", "Indexes"],
        Object.entries(d.results[p]).map(([k, r]) => [
          k,
          ms(r.weighted_ns),
          r.bytes,
          num(r.write_pct),
          r.indexes.join(", "),
        ]),
      ),
    ) +
    card(
      "Pareto frontier",
      "Green points are nondominated across weighted latency, storage and write time." +
        canvas("pareto"),
    ) +
    "<details><summary>Configuration and workload</summary>" +
    json([d.meta, d.workloads]) +
    "</details>";
  plot(
    "pareto",
    d.trials.map((t, i) => [
      t.bytes / 1024,
      d.workloads[p].reduce(
        (n, o) => n + t.queries[o.id].median * o.frequency,
        0,
      ) / 1e6,
      d.frontier[p].includes(i),
    ]),
    "Storage KiB",
    "Weighted ms",
  );
  show(4);
}
for (let id of ["queue", "history"])
  $(id).onclick = handle(async (e) => {
    let { type, id } = e.target.dataset;
    if (!id) return;
    if (["Open", "Export"].includes(type))
      return openStudy(id, type === "Export");
    await api("jobs/" + id + "/" + type.toLowerCase(), {});
    await refresh();
  });
async function models() {
  try {
    let m = await api("ml");
    $("models").innerHTML =
      card(
        "Held-out prediction error",
        table(
          ["Model", "MAE ms", "RMSE ms", "R²", "Inference µs"],
          m.models.map((r) => [
            r.name,
            ms(r.mae_ns),
            ms(r.rmse_ns),
            num(r.r2),
            num(r.inference_us),
          ]),
        ),
      ) +
      card("Actual and predicted latency", canvas("scatter")) +
      card(
        "Absolute standardized Ridge coefficients",
        table(
          ["Feature", "Magnitude (ns)"],
          Object.entries(m.feature_importance)
            .sort((a, b) => b[1] - a[1])
            .map(([k, v]) => [k, num(v)]),
        ),
      ) +
      "<details><summary>Search comparison and clusters</summary>" +
      json([m.optimization, m.clusters]) +
      "</details>";
    plot(
      "scatter",
      m.examples.map((r) => [r.actual_ns / 1e6, r.predicted_ns / 1e6, true]),
      "Actual ms",
      "Predicted ms",
    );
    $("features").value = JSON.stringify(m.examples[0].features, null, 2);
    let audit = await api(
      "ml/monitor",
      m.examples
        .slice(0, 100)
        .map(({ features, actual_ns }) => ({ features, actual_ns })),
    );
    $("models").insertAdjacentHTML(
      "beforeend",
      card(
        "Active model · held-out monitoring",
        esc(
          audit.n +
            " examples · MAE " +
            ms(audit.mae_ns) +
            " ms · " +
            num(100 * audit.out_of_range_fraction) +
            "% outside training range · " +
            (audit.error_alert ? "Error alert" : "Within validation threshold"),
        ),
      ),
    );
  } catch (e) {
    $("models").textContent = e.message;
  }
}
$("predict").onclick = handle(async () => {
  let r = await api("ml/predict", JSON.parse(value("features")));
  $("prediction").innerHTML = card(
    ms(r.predicted_ns) + " ms predicted",
    "Out of training range · " +
      esc(r.drift.join(", ") || "none") +
      json(r.contributions),
  );
});
$("ask").onclick = handle(async () => {
  let r = await api("assistant", {
    question: value("question"),
    query: $("include").checked ? statement() : null,
    job: value("evidence") || null,
    baseline: value("prior") || null,
    source: value("source"),
  });
  $("answer").innerHTML =
    card(r.mode, esc(r.answer)) +
    r.citations
      .map(
        (c) =>
          "<details><summary>" +
          esc(c.source) +
          "</summary>" +
          esc(c.excerpt) +
          "</details>",
      )
      .join("");
});
