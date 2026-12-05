// Overview: the executive summary page.
import { get } from "../api.js";
import * as charts from "../charts.js";
import { PALETTE } from "../charts.js";
import { panel, load } from "../ui.js";
import { money, count, pct, signedPct, esc, longDate } from "../format.js";

const KPIS = [
  ["units", "Units sold", v => count(v)],
  ["transactions", "Transactions", v => count(v)],
  ["avg_transaction_value", "Avg transaction value", v => money(v, false)],
  ["avg_daily_revenue", "Avg daily revenue", v => money(v)],
  ["claims", "Warranty claims", v => count(v)],
  ["claim_rate", "Claim rate", v => pct(v, 2)],
];

export default {
  title: "Overview",
  subtitle: "Revenue, volume, products, markets and warranty at a glance for the selected period.",
  layout: () => `
    <section class="headline" aria-label="Revenue">
      <div class="headline-figure"><span class="label">Revenue</span><span class="big" id="ov-rev">–</span>
        <span class="delta" id="ov-rev-delta"></span><span class="delta" id="ov-period"></span>
        <span class="delta faint-note">A sand marker on the chart flags a month with incomplete data.</span></div>
      <div class="headline-chart"><div class="chart" id="ov-trend" role="img" aria-label="Monthly revenue trend"></div></div>
    </section>
    <section class="kpi-row" id="ov-kpis">${KPIS.map(([k, l]) =>
      `<div class="kpi"><div class="kpi-label">${l}</div><div class="kpi-value" data-k="${k}">–</div><div class="kpi-foot" data-f="${k}"></div></div>`).join("")}</section>
    <section class="panel span-12"><div class="panel-head"><div><h2>Key findings</h2>
      <p class="q">Computed from the filtered data each time the filters change.</p></div></div>
      <div class="insights row" id="ov-insights"></div></section>
    ${panel({ span: 7, title: "Top 10 products by revenue", question: "Which products bring in the most revenue?", chartId: "ov-top", height: "tall" })}
    ${panel({ span: 5, title: "Revenue by category", question: "How is revenue split across the portfolio?", chartId: "ov-cat", height: "tall" })}
    ${panel({ span: 8, title: "Revenue by country", question: "Where are sales generated? Bubble size is revenue.", chartId: "ov-map", height: "tall" })}
    ${panel({ span: 4, title: "Warranty claims by repair status", question: "How much of the claim workload is resolved?", chartId: "ov-status", height: "tall",
      note: "Claims are filed between Jan 1 and Nov 12, 2024 only." })}`,

  update() {
    get("kpis").then(({ data: k }) => {
      document.getElementById("ov-rev").textContent = money(k.revenue);
      const c = k.comparison, d = document.getElementById("ov-rev-delta");
      d.className = "delta" + (c && c.revenue_growth !== null ? (c.revenue_growth >= 0 ? " up" : " down") : "");
      d.textContent = c ? `${signedPct(c.revenue_growth)} vs same period a year earlier` : "No earlier period to compare with";
      document.getElementById("ov-period").textContent = `${count(k.days)} days · ${k.active_stores} store${k.active_stores === 1 ? "" : "s"} · ${k.countries} countr${k.countries === 1 ? "y" : "ies"}`;
      KPIS.forEach(([key, , fmt]) => {
        document.querySelector(`[data-k="${key}"]`).textContent = fmt(k[key]);
        const foot = document.querySelector(`[data-f="${key}"]`);
        const g = c && c[`${key}_growth`];
        foot.className = "kpi-foot" + (g !== undefined && g !== null ? (g >= 0 ? " up" : " down") : "");
        foot.textContent = g !== undefined && g !== null ? `${signedPct(g)} year on year`
          : key === "claim_rate" ? "of sales in period have a claim" : key === "claims" ? "filed in period"
          : key === "avg_daily_revenue" ? "normalises partial periods" : "";
      });
    }).catch(() => {});

    get("insights").then(({ data }) => {
      document.getElementById("ov-insights").innerHTML = data.length ? data.map(i =>
        `<div class="insight ${i.tone}"><p class="t">${esc(i.title)}</p><p class="d">${esc(i.detail)}</p></div>`).join("")
        : `<p class="q">No sales match the current filters.</p>`;
    }).catch(() => {});

    load("ov-trend", () => get("sales/trend", { grain: "month" }).then(r => r.data),
      rows => charts.timeSeries("ov-trend", rows, { grain: "month",
        series: [{ name: "Revenue", field: "revenue", color: PALETTE.accent, area: true,
          tooltip: "{period}: {valueY.formatNumber('$#,###')}" }] }));
    load("ov-top", () => get("products/ranking", { metric: "revenue", limit: 10 }).then(r => r.data),
      rows => charts.columns("ov-top", rows, { category: "name", horizontal: true, labelFormat: "$#.#a",
        series: [{ name: "Revenue", field: "revenue", color: PALETTE.accent,
          tooltip: "{name} ({category})\nRevenue: {valueX.formatNumber('$#,###')}\nUnits: {units.formatNumber('#,###')}" }] }));
    load("ov-cat", () => get("products/categories").then(r => r.data),
      rows => charts.donut("ov-cat", rows, { category: "name", value: "revenue" }));
    load("ov-map", () => get("geo/countries").then(r => r.data), rows => charts.worldBubbles("ov-map", rows));
    load("ov-status", () => get("warranty/summary").then(r => r.data),
      d => charts.donut("ov-status", d.status, { category: "status", value: "claims", format: "#,###",
        colors: r => PALETTE.status[r.status], centerLabel: `${count(d.claims)}\nclaims` }),
      d => !d || !d.claims);
  },
};
