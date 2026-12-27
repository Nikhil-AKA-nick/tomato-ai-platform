const samples = [];
async function sampleHealth() {
  if ($("ping").disabled || document.hidden || $("welcome").hidden) return;
  $("ping").disabled = true;
  const start = performance.now();
  let ok = false;
  try {
    const r = await fetch("/health", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    const data = await r.json();
    if (!r.ok) throw Error();
    ok = true;
    $("healthStatus").textContent = "Gateway online";
    $("version").textContent = "v" + data.version;
    $("rtt").textContent = Math.round(performance.now() - start) + " ms";
  } catch {
    $("healthStatus").textContent = "Check failed";
    $("version").textContent = "";
    $("rtt").textContent = "—";
  }
  $("monitor").classList.toggle("offline", !ok);
  samples.push(ok);
  if (samples.length > 32) samples.shift();
  $("samples").innerHTML = Array.from({ length: 32 }, (_, i) => {
    const v = samples[i];
    return (
      '<span class="' +
      (v === undefined ? "" : v ? "passed" : "failed") +
      '" title="' +
      (v === undefined ? "No sample" : v ? "Success" : "Failed") +
      '"></span>'
    );
  }).join("");
  $("checked").textContent = "Checked " + new Date().toLocaleTimeString();
  try {
    const r = await fetch("/api/eval/providers", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    const data = await r.json();
    $("providers").innerHTML =
      "<small>Configured providers</small>" +
      data.providers.map((n) => "<span>" + esc(n) + "</span>").join("");
  } catch {
    $("providers").textContent = "Provider list unavailable";
  }
  $("ping").disabled = false;
}
sampleHealth();
setInterval(sampleHealth, 30000);

function renderAlerts(teams) {
  const warnings = [];
  for (const t of teams) {
    if (!t.name || t.revoked) continue;
    for (const [kind, used, cap] of [
      ["INR", t.spent || 0, t.budget_inr],
      ["tokens", t.tokens || 0, t.token_budget],
    ]) {
      if (t.budget_denial === kind && used < cap) {
        warnings.push({
          id: t.id,
          exhausted: true,
          label:
            t.name +
            " · Last request blocked · " +
            kind +
            " reservation exceeded available balance",
        });
        continue;
      }
      if (cap == null || used < cap * 0.8) continue;
      const exhausted = used >= cap;
      const remaining =
        kind === "INR"
          ? price(Math.max(0, cap - used))
          : Math.max(0, cap - used).toLocaleString() + " tokens";
      warnings.push({
        id: t.id,
        exhausted,
        label:
          t.name +
          " · " +
          kind +
          " " +
          (exhausted
            ? "limit reached"
            : Math.floor((used / cap) * 100) + "% used") +
          " · " +
          remaining +
          " left",
      });
    }
  }
  warnings.sort((a, b) => Number(b.exhausted) - Number(a.exhausted));
  const panel = $("alerts");
  const html = warnings
    .map(
      (w) =>
        `<div class="warning ${w.exhausted ? "critical" : ""}"><b>${esc(w.label)}</b><button data-id="${esc(w.id)}">Review limits →</button></div>`,
    )
    .join("");
  if (panel.dataset.last === html) return;
  panel.dataset.last = html;
  panel.innerHTML = html;
}
$("alerts").onclick = async (e) => {
  const id = e.target.dataset.id;
  if (!id) return;
  selected = id;
  await refresh();
  go(3);
};
setInterval(async () => {
  if (document.hidden || $("shell").hidden) return;
  try {
    renderAlerts(await api("budgets"));
  } catch {
    $("alerts").textContent =
      "Budget monitoring interrupted. Refresh to reconnect.";
    delete $("alerts").dataset.last;
  }
}, 30000);
