const $ = id => document.getElementById(id), NAVY = "#14213d", BLUE = "#5b8def", CFG = {responsive: true, displayModeBar: false};
const L = (o = {}) => Object.assign({margin: {t: 10, r: 10, l: 50, b: 40}, font: {family: "Inter"}, legend: {orientation: "h", y: -0.2}}, o);
const money = v => "$" + Number(v).toLocaleString(undefined, {maximumFractionDigits: 0});
const getJSON = async u => { const r = await fetch(u); const d = await r.json(); if (!r.ok) throw new Error(d.error || "Request failed"); return d; };
$("menu")?.addEventListener("click", () => $("side").classList.toggle("open"));

function avp(f, id) {  // actual history, backtest predictions on held-out days, then the future forecast
  Plotly.newPlot(id, [
    {x: f.actual.dates, y: f.actual.values, name: "Actual", mode: "lines", line: {color: NAVY}},
    {x: f.backtest.dates, y: f.backtest.values, name: "Predicted (test period)", mode: "lines", line: {color: BLUE, dash: "dot"}},
    {x: f.future.dates, y: f.future.values, name: "Forecast", mode: "lines", line: {color: "#e76f51"}}], L(), CFG);
}
const bar = (id, s, type = "bar") => new Chart($(id), {type, data: {labels: s.labels, datasets: [{data: s.values,
  backgroundColor: type === "bar" ? NAVY : ["#14213d", "#5b8def", "#e76f51", "#2a9d8f", "#e9c46a"]}]},
  options: {plugins: {legend: {display: type !== "bar"}}}});

async function dash() {
  try {
    const [d, f] = await Promise.all([getJSON("/api/dashboard"), getJSON("/api/forecast?days=30")]);
    const k = d.kpis; $("k-revenue").textContent = money(k.revenue); $("k-orders").textContent = k.orders.toLocaleString();
    $("k-aov").textContent = "$" + k.aov.toFixed(2); $("k-best").textContent = k.best_product;
    $("k-growth").textContent = (k.growth >= 0 ? "+" : "") + k.growth + "%";
    Plotly.newPlot("c-trend", [{x: d.monthly.labels, y: d.monthly.values, mode: "lines+markers", line: {color: NAVY}}], L(), CFG);
    avp(f, "c-avp"); $("avp-model").textContent = "Best model: " + f.model; bar("c-prod", d.product);
  } catch (e) { $("c-avp").textContent = e.message; }
}

async function pred() {
  const days = $("days").value; $("status").textContent = "Training models…"; $("dl").href = "/download/predictions.csv?days=" + days;
  try {
    const f = await getJSON("/api/forecast?days=" + days); avp(f, "c-avp"); $("best").textContent = "(selected: " + f.model + ")";
    $("mt").innerHTML = "<tr><th>Model</th><th>MAE</th><th>RMSE</th><th>MAPE %</th><th>R²</th></tr>" +
      Object.entries(f.metrics).map(([n, m]) => `<tr class="${n === f.model ? "table-primary" : ""}"><td>${n}</td><td>${m.MAE}</td><td>${m.RMSE}</td><td>${m.MAPE ?? "n/a"}</td><td>${m.R2}</td></tr>`).join("");
    $("status").textContent = "";
  } catch (e) { $("status").textContent = e.message; }
}

async function ins() {
  const d = await getJSON("/api/insights");
  $("sum").innerHTML = d.summary.map(s => `<li>${s}</li>`).join("");
  Plotly.newPlot("i-month", [{x: d.monthly.labels, y: d.monthly.values, type: "bar", marker: {color: NAVY}}], L(), CFG);
  Plotly.newPlot("i-growth", [{x: d.growth.labels, y: d.growth.values, type: "bar", marker: {color: BLUE}}], L(), CFG);
  Plotly.newPlot("i-prod", [{y: d.product.labels, x: d.product.values, type: "bar", orientation: "h", marker: {color: NAVY}}], L({margin: {t: 10, l: 110, r: 10, b: 40}, yaxis: {autorange: "reversed"}}), CFG);
  Plotly.newPlot("i-dist", [{x: d.dist, type: "histogram", nbinsx: 30, marker: {color: BLUE}}], L({xaxis: {title: "Order revenue"}}), CFG);
  bar("i-year", d.yearly); bar("i-cat", d.category, "doughnut");
  $("top").innerHTML = d.product.labels.slice(0, 5).map((l, i) => `<li>${l} — ${money(d.product.values[i])}</li>`).join("");
}

({dashboard: dash, predict: () => { $("run").onclick = pred; pred(); }, insights: ins})[document.body.dataset.page]?.();
