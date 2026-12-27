const $ = (id) => document.getElementById(id),
  esc = (x) =>
    String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
let S,
  token = "",
  page = 0,
  selected = "";
const pages = [
  "Overview",
  "Playground",
  "Traces",
  "Teams & keys",
  "Prompt studio",
  "Refund agent",
  "Governance",
  "Experiments",
];
const price = (n) => "₹" + Number(n || 0).toFixed(5);
const table = (heads, rows) =>
  "<table><tr>" +
  heads.map((h) => "<th>" + h + "</th>").join("") +
  "</tr>" +
  rows
    .map(
      (row) => "<tr>" + row.map((v) => "<td>" + v + "</td>").join("") + "</tr>",
    )
    .join("") +
  "</table>";
async function api(path, data) {
  const r = await fetch("/console/" + path, {
    method: data ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-Admin": token },
    body: JSON.stringify(data),
  });
  const j = await r.json();
  if (!r.ok)
    throw Error(
      typeof j.detail == "string" ? j.detail : JSON.stringify(j.detail),
    );
  return j;
}
$("signin").onsubmit = async (e) => {
  e.preventDefault();
  token = $("password").value;
  if (token === "TomatoDemo") {
    $("access").close();
    return openDemo();
  }
  try {
    await refresh();
    $("access").close();
    $("welcome").hidden = true;
    $("shell").hidden = false;
    $("password").value = "";
  } catch (e) {
    $("error").textContent = e.message;
  }
};
$("team").onchange = (e) => {
  selected = e.target.value;
  go(page);
};
async function refresh() {
  S = await api("state");
  S.teams.sort((a, b) => Number(Boolean(b.name)) - Number(Boolean(a.name)));
  if (!S.teams.some((t) => t.id === selected)) selected = S.teams[0]?.id || "";
  $("team").innerHTML = S.teams
    .map(
      (t) =>
        '<option value="' + t.id + '">' + esc(t.name || t.id) + "</option>",
    )
    .join("");
  $("team").value = selected;
  renderAlerts(S.teams);
  if (S.demo) {
    $("workspace").textContent = "Demo · 20 RPM · ₹2 · 30k tokens";
    $("tour").hidden = false;
    $("tour").innerHTML =
      '<b>Try a workflow</b><button onclick="go(5)">Resolve a refund</button><button onclick="go(4)">Compare prompts</button><button onclick="go(6)">Inspect PII</button>';
  }
  go(page);
}
async function openDemo() {
  $("demo").disabled = true;
  $("demoStatus").textContent = "Preparing your support workspace…";
  try {
    token = (await api("demo", { password: "TomatoDemo" })).session;
    await refresh();
    $("welcome").hidden = true;
    $("shell").hidden = false;
    window.scrollTo(0, 0);
  } catch (e) {
    $("demoStatus").textContent = e.message;
  } finally {
    $("demo").disabled = false;
  }
}
function attemptChart(t) {
  if (!t.spans?.length) return "";
  return (
    '<div class="spans"><b>Time to response headers</b>' +
    t.spans
      .map(
        (x) =>
          "<div>" +
          esc(x.provider) +
          " · " +
          esc(x.status) +
          " · " +
          Number(x.headers_ms) +
          ' ms</div><div class="spanline"><div style="margin-left:' +
          Math.min(100, (100 * x.start_ms) / Math.max(1, t.ms)) +
          "%;width:" +
          Math.max(1, (100 * x.headers_ms) / Math.max(1, t.ms)) +
          '%"></div></div>',
      )
      .join("") +
    "</div>"
  );
}
function traces(rows) {
  return (
    "<article><h2>Request timeline</h2>" +
    (rows.length
      ? table(
          [
            "Time",
            "Team",
            "Route",
            "Provider",
            "Status",
            "Tokens",
            "Estimated",
            "Latency",
            "Events",
          ],
          rows.map((t) => [
            new Date(t.stamp * 1000).toLocaleTimeString(),
            esc(S.teams.find((a) => a.id === t.team)?.name || t.team),
            esc(t.route),
            esc(t.provider),
            t.status,
            t.tokens,
            price(t.cost),
            t.ms + " ms",
            "<details><summary>" +
              [
                t.hit ? "Cache hit" : "",
                t.redacted ? "Redacted" : "",
                t.fallback ? "Fallback" : "",
                t.repair ? "Repaired" : "",
              ]
                .filter(Boolean)
                .join(" · ")
                .concat(" Details") +
              "</summary>" +
              attemptChart(t) +
              "<pre>" +
              esc(JSON.stringify(t, null, 2)) +
              "</pre></details>",
          ]),
        )
      : "Send a playground request to see its trace.") +
    "</article>"
  );
}
function go(i) {
  page = i;
  $("result").innerHTML = "";
  $("notice").textContent = "";
  $("nav").innerHTML = pages
    .map(
      (p, j) =>
        '<button class="' +
        (j === i ? "active" : "") +
        '" onclick="go(' +
        j +
        ')">' +
        p +
        "</button>",
    )
    .join("");
  let h = "<h1>" + pages[i] + "</h1>",
    t = S.teams.find((t) => t.id === selected) || {},
    r = S.traces;
  if (i === 0) {
    const sorted = r.map((x) => x.ms).sort((a, b) => a - b),
      q = (p) => (sorted[Math.ceil(p * r.length) - 1] ?? "—") + " ms",
      pct = (f) =>
        ((100 * r.filter(f).length) / (r.length || 1)).toFixed(1) + "%";
    h +=
      (S.demo ? "<p>Support lab · latest " : "<p>Across all teams · latest ") +
      r.length +
      " requests · " +
      S.dropped +
      ' dropped traces</p><div class="grid">' +
      [
        ["Requests", r.length],
        ["P50 latency", q(0.5)],
        ["P95 latency", q(0.95)],
        ["Error rate", pct((x) => x.status >= 400)],
        ["Cache hits", pct((x) => x.hit)],
        [
          "Estimated spend",
          price(S.teams.reduce((s, t) => s + (t.spent || 0), 0)),
        ],
      ]
        .map(
          ([k, v]) =>
            "<article><small>" +
            k +
            "</small><strong>" +
            v +
            "</strong></article>",
        )
        .join("") +
      "</div>";
    h +=
      '<div class="grid"><article><h2>Team budgets</h2>' +
      (S.teams.length
        ? S.teams
            .map(
              (t) =>
                '<div class="row">' +
                esc(t.name || t.id) +
                "<b>" +
                price(t.spent) +
                " / ₹" +
                t.budget_inr +
                '</b></div><div class="bar"><div style="width:' +
                Math.min(100, (100 * (t.spent || 0)) / (t.budget_inr || 1)) +
                '%"></div></div>',
            )
            .join("")
        : '<button onclick="go(3)">Create first team →</button>') +
      "</article><article><h2>Provider routing</h2>" +
      S.providers
        .map(
          (n) =>
            '<div class="row"><b>' +
            esc(n) +
            '</b><span class="tag">' +
            (S.health[n]?.failures || 0) +
            " consecutive failures</span></div><p>₹" +
            S.rates[n] +
            " / million tokens · configured estimate</p>",
        )
        .join("") +
      "</article></div>" +
      traces(r.slice(0, 8));
  }
  if (i === 1)
    h +=
      '<p>Test live inference and simulate an outage. Use synthetic data only.</p><article><label>Message<textarea id="message">What is a typical food delivery refund policy?</textarea></label><label>Simulate failure<select id="fail"><option value="">None</option>' +
      S.providers.map((n) => "<option>" + esc(n) + "</option>").join("") +
      '</select></label><div class="row"><button class="primary" onclick="send(false)">Send request →</button><button onclick="send(true)">Use promoted prompt</button></div></article>';
  if (i === 2)
    h +=
      "<p>Selected team · expand events to inspect provider attempts</p>" +
      traces(r.filter((x) => x.team === selected));
  if (i === 3) {
    h +=
      (S.demo
        ? "<p>Edit your demo policy within the workspace caps.</p>"
        : "<p>Create or edit a team. Keys appear only once.</p>") +
      '<article><div class="grid">' +
      Object.entries({
        name: ["Team name", t.name || "Support"],
        rpm: ["Requests / minute", t.rpm ?? 30],
        budget_inr: ["Budget ₹", t.budget_inr ?? 10],
        token_budget: ["Token cap", t.token_budget ?? 100000],
        threshold: ["Cache similarity", t.threshold ?? 0.96],
        ttl: ["Cache TTL seconds", t.ttl ?? 300],
        blocked_topics: [
          "Blocked topics, comma separated",
          (t.blocked_topics || []).join(", "),
        ],
      })
        .map(
          ([k, [l, v]]) =>
            "<label>" +
            l +
            '<input id="' +
            k +
            '" value="' +
            esc(v) +
            '"></label>',
        )
        .join("") +
      '<label>Routing<select id="route">' +
      ["cheapest", "fastest", "quality"]
        .map(
          (n) =>
            "<option " +
            (n === t.route ? "selected" : "") +
            ">" +
            n +
            "</option>",
        )
        .join("") +
      '</select></label></div><div class="row"><button class="primary" onclick="save(false)">Create team + key</button>' +
      (selected
        ? '<button onclick="save(true)">Update selected team</button>'
        : "") +
      "</div></article>";
  }
  if (i === 4) {
    h +=
      '<p>Save two templates with {message}, then compare the latest pair on both models.</p><article><textarea id="template">' +
      esc(S.prompts[0]?.template || S.template) +
      "</textarea><button onclick=\"run('prompt',{template:$('template').value})\">Save version</button>" +
      S.prompts
        .map(
          (p) =>
            "<p>" +
            p.id.slice(0, 6) +
            " · " +
            esc(p.template) +
            " <button onclick=\"promote('" +
            p.id +
            "')\">" +
            (S.active[0]?.version === p.id ? "Live" : "Promote") +
            "</button></p>",
        )
        .join("") +
      '</article><article><h2>Evaluation dataset</h2><textarea id="cases">' +
      esc(JSON.stringify(S.runs[0]?.cases || S.dataset, null, 2)) +
      '</textarea><button class="primary" onclick="evaluateCases()">Run comparison</button></article>';
    for (let job of S.runs.slice(0, 3)) {
      let groups = {};
      for (let x of job.results)
        (groups[x.version + " / " + x.provider] ??= []).push(x);
      h +=
        "<article><h2>" +
        job.status +
        " · " +
        job.results.length +
        " results</h2>" +
        table(
          ["Version / model", "Accuracy", "Mean latency", "Estimate"],
          Object.entries(groups).map(([k, v]) => [
            esc(k),
            Math.round((100 * v.filter((x) => x.correct).length) / v.length) +
              "%",
            Math.round(v.reduce((s, x) => s + x.ms, 0) / v.length) + " ms",
            price(v.reduce((s, x) => s + x.cost, 0)),
          ]),
        ) +
        "<details><summary>Case details</summary><pre>" +
        esc(JSON.stringify(job.results, null, 2)) +
        "</pre></details></article>";
    }
  }
  if (i === 5)
    h +=
      '<p>Missing-item resolution · simulated orders and refunds</p><article><label>Customer claim<select id="order">' +
      Object.entries(S.orders)
        .map(
          ([k, v]) =>
            '<option value="' +
            k +
            '">' +
            k +
            " · Missing " +
            esc(v.item) +
            " · ₹" +
            v.amount +
            "</option>",
        )
        .join("") +
      '</select></label><button class="primary" onclick="refund(false)">Verify order with agent →</button></article>';
  if (i === 0)
    h = h.replace('<div class="grid">', latencyChart(r) + '<div class="grid">');
  if (i === 6) h += governance();
  if (i === 7)
    h += experiments(
      t,
      r.filter((x) => x.team === selected),
    );

  if (i === 3 && selected && !S.demo)
    h +=
      '<article><h2>Key lifecycle</h2><p>Revocation permanently disables inference for this team key.</p><button onclick="revokeKey()">Revoke selected key</button></article>';
  $("view").innerHTML = h;
  if (S.demo && i === 3)
    $("view").querySelector('[onclick="save(false)"]')?.remove();
}
function send(active) {
  run("chat", { message: $("message").value, fail: $("fail").value, active });
}
function save(edit) {
  let data = {};
  for (let k of [
    "name",
    "rpm",
    "budget_inr",
    "token_budget",
    "threshold",
    "ttl",
    "route",
  ])
    data[k] = $(k).value;
  data.blocked_topics = $("blocked_topics")
    .value.split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  run("team" + (edit ? "?team_id=" + selected : ""), data);
}
function promote(id) {
  run("promote", { id });
}
function evaluateCases() {
  try {
    run("eval", { cases: JSON.parse($("cases").value) });
  } catch {
    $("notice").textContent = "Check dataset JSON.";
  }
}
function refund(confirm, order = $("order").value) {
  run("refund", { confirm, order });
}
async function run(path, data) {
  $("result").innerHTML = "<article>Working…</article>";
  try {
    let res = await api(path, { team: selected, ...data });
    await refresh();
    let out =
      res.summary ||
      res.api_key ||
      res.choices?.[0]?.message?.content ||
      JSON.stringify(res, null, 2);
    $("result").innerHTML =
      "<article><h2>" +
      (res.api_key ? "Copy this key now" : "Result") +
      "</h2><pre>" +
      esc(out) +
      "</pre>" +
      (res.status === "Eligible"
        ? '<button class="primary" onclick="refund(true,\'' +
          res.order +
          "')\">Confirm ₹" +
          res.amount +
          " mock refund</button>"
        : "") +
      "</article>";
    if (path === "refund") {
      $("order").value = res.order;
      $("result").insertAdjacentHTML(
        "afterbegin",
        '<article><div class="row"><span class="tag">' +
          esc(res.status) +
          "</span><b>" +
          esc(res.order) +
          " · " +
          esc(res.item) +
          " · ₹" +
          esc(res.amount) +
          "</b></div><p>Mock ledger · " +
          esc(res.tool) +
          " · Server-validated amount</p></article>",
      );
    }
    if (path === "chat" || path === "refund")
      $("result").innerHTML += traces(
        S.traces.filter((x) => x.team === selected).slice(0, 2),
      );
    if (path === "eval")
      $("notice").textContent =
        "Evaluation queued. Refresh to inspect results.";
  } catch (e) {
    $("result").textContent = e.message;
  }
}
