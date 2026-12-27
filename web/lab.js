const tests = [
  "Provider outage",
  "Semantic cache",
  "Topic policy",
  "Budget limit",
  "Tool call",
  "Schema check",
];
$("checks").innerHTML = tests
  .map(
    (name, i) =>
      '<button onclick="probe(' +
      i +
      ')"><small>0' +
      (i + 1) +
      " &nbsp; ↗</small>" +
      name +
      "</button>",
  )
  .join("");
async function probe(i) {
  const box = $("evidence");
  const buttons = document.querySelectorAll("#checks button");
  buttons.forEach((b) => (b.disabled = true));
  box.innerHTML = "<article>Running " + tests[i] + "…</article>";
  try {
    const start = performance.now();
    const create = await fetch("/api/eval/team", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rpm: 5,
        budget_inr: i === 3 ? 0 : 1,
        blocked_topics: ["forbidden-demo"],
      }),
    });
    const key = (await create.json()).api_key;
    if (!key) throw Error("Team provisioning unavailable");
    async function ask(text, options = {}) {
      const headers = {
        "Content-Type": "application/json",
        Authorization: "Bearer " + key,
      };
      if (i === 0) headers["X-Tomato-Chaos"] = "fail-provider=groq";
      const r = await fetch("/v1/chat/completions", {
        method: "POST",
        headers,
        body: JSON.stringify({
          model: "auto",
          messages: [{ role: "user", content: text }],
          ...options,
        }),
      });
      const body = await r.json();
      return {
        status: r.status,
        model: body.model,
        tokens: body.usage?.total_tokens,
        message: body.choices?.[0]?.message || body.detail,
      };
    }
    let result, ok;
    if (i === 1) {
      const a = await ask("What is the refund policy?"),
        b = await ask("What is your refund policy?");
      result = { original: a, paraphrase: b };
      ok =
        a.tokens > 0 &&
        b.tokens === 0 &&
        a.message.content === b.message.content;
    } else {
      const prompts = [
        "Reply with OK",
        "",
        "forbidden-demo",
        "Reply OK",
        "Call get_order for TOM-1024",
        "Return JSON with status equal to OK",
      ];
      const opts =
        i === 4
          ? {
              tools: [
                {
                  type: "function",
                  function: {
                    name: "get_order",
                    parameters: {
                      type: "object",
                      properties: { id: { type: "string" } },
                      required: ["id"],
                    },
                  },
                },
              ],
              tool_choice: "required",
            }
          : i === 5
            ? {
                response_format: {
                  type: "json_schema",
                  json_schema: {
                    name: "status",
                    schema: {
                      type: "object",
                      properties: { status: { const: "OK" } },
                      required: ["status"],
                    },
                  },
                },
              }
            : {};
      result = await ask(prompts[i], opts);
      ok =
        i === 0
          ? result.status === 200 && result.model?.includes("gemini")
          : i === 2
            ? result.status === 403
            : i === 3
              ? result.status === 429 &&
                String(result.message).includes("Budget")
              : i === 4
                ? result.message?.tool_calls?.[0]?.function?.name ===
                  "get_order"
                : result.status === 200 &&
                  JSON.parse(result.message.content).status === "OK";
    }
    box.innerHTML =
      '<article><div class="row"><b>' +
      tests[i] +
      " · " +
      (ok ? "Verified" : "Check result") +
      "</b><small>" +
      Math.round(performance.now() - start) +
      " ms including setup</small></div><pre>" +
      esc(JSON.stringify(result, null, 2)) +
      "</pre></article>";
  } catch (e) {
    box.textContent = "Could not verify. " + e.message;
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
}
function latencyChart(rows) {
  const sample = rows.slice(0, 50).reverse();
  if (!sample.length) return "";
  const max = Math.max(1, ...sample.map((t) => t.ms));
  return (
    '<article><div class="row"><h2>Request latency</h2><small>Peak ' +
    max +
    ' ms</small></div><div class="plot">' +
    sample
      .map(
        (t) =>
          '<div class="' +
          (t.status >= 400 ? "error" : t.hit ? "cached" : "") +
          '" title="' +
          esc(t.provider) +
          " · " +
          t.ms +
          ' ms" style="height:' +
          Math.max(4, (t.ms / max) * 100) +
          '%"></div>',
      )
      .join("") +
    '</div><div class="legend">Oldest → newest &nbsp; · &nbsp; Teal / served &nbsp; Red / rejected or failed &nbsp; Violet / cached</div></article>'
  );
}
function governance() {
  return (
    '<p>Inspect synthetic inputs before inference. Preview does not call an LLM.</p><article><h2>Redaction preview</h2><textarea id="pii">मेरा मोबाइल नंबर ९८७६५४३२१० है। आधार १२३४ ५६७८ ९०१२ · ABCDE1234F · demo@example.org</textarea><button class="primary" onclick="preview()">Inspect input</button><pre id="safe">Awaiting input</pre></article><article><h2>Read-only MCP tools</h2><p>POST /mcp · authenticated with X-Admin · JSON-RPC</p><div class="row">' +
    ["top_spender_yesterday", "provider_health", "recent_errors"]
      .map(
        (n) =>
          '<button onclick="queryTool(this.textContent)">' + n + "</button>",
      )
      .join("") +
    '</div><pre id="answer">Choose a tool</pre></article>'
  );
}
async function preview() {
  $("safe").textContent = (
    await api("inspect", { text: $("pii").value })
  ).sanitized;
}
async function queryTool(name) {
  const r = await fetch("/mcp", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Admin": token },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name, arguments: {} },
    }),
  });
  $("answer").textContent = JSON.stringify(
    JSON.parse((await r.json()).result.content[0].text),
    null,
    2,
  );
}
function revokeKey() {
  if (confirm("Permanently revoke this team key?")) run("revoke", {});
}
function saveExperiment() {
  run("experiment", {
    split: Number($("split").value),
    shadow: Number($("shadow").value),
  });
}
function experiments(t, rows) {
  const arms = ["groq", "gemini"].map((n) => {
    const a = rows.filter((x) => x.arm === n);
    return [
      n,
      a.length,
      a.filter((x) => x.fallback).length,
      a.filter((x) => x.status >= 400).length,
      a.length
        ? Math.round(a.reduce((s, x) => s + x.ms, 0) / a.length) + " ms"
        : "—",
      price(a.reduce((s, x) => s + x.cost, 0)),
    ];
  });
  const pairs = rows
    .filter((x) => x.shadow_of)
    .map((x) => [rows.find((y) => y.request === x.shadow_of), x])
    .filter(([y]) => y);
  return (
    '<p>Only single-turn auto requests without tools, streaming, detected PII or chaos are eligible. Shadow calls consume team budget and never replace the user response.</p><article><div class="grid"><label>Gemini allocation % · 0 restores policy<input type="number" min="0" max="100" id="split" value="' +
    (t.split || 0) +
    '"></label><label>Shadow sampling %<input id="shadow" type="number" min="0" max="100" value="' +
    (t.shadow || 0) +
    '"></label></div><button class="primary" onclick="saveExperiment()">Apply to selected team</button></article><article><h2>A/B outcomes by assigned arm</h2>' +
    table(
      ["Arm", "Requests", "Fallbacks", "Errors", "Mean latency", "Spend"],
      arms,
    ) +
    "</article><article><h2>Shadow comparison</h2>" +
    table(
      ["Request", "Live", "Candidate", "Latency Δ", "Cost Δ", "Status"],
      pairs.map(([a, b]) => [
        esc(a.request),
        esc(a.provider),
        esc(b.provider),
        Math.round(b.ms - a.ms) + " ms",
        price(b.cost - a.cost),
        b.status,
      ]),
    ) +
    "</article>"
  );
}
