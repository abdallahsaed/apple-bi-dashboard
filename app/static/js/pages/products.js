// Product analytics: category performance, ranking, price vs volume, full product table.
import { get } from "../api.js";
import * as charts from "../charts.js";
import { PALETTE } from "../charts.js";
import { panel, load, seg, bindSeg } from "../ui.js";
import { money, count, pct, esc } from "../format.js";
import { tableHtml, pagedTable } from "./table.js";

let metric = "revenue", order = "desc", table = null;
const catColor = (id) => PALETTE.categorical[(Number(id.split("-")[1]) - 1) % 10];

export default {
  title: "Products",
  subtitle: "Category and product performance. Prices are list prices from the product master.",
  layout: () => `
    ${panel({ span: 7, title: "Category revenue and units", question: "Which categories lead on value and on volume?",
      chartId: "pr-cat", height: "tall", note: "Columns: revenue (left axis). Line: units sold (right axis)." })}
    ${panel({ span: 5, title: "Product ranking", question: "Which products lead or lag?", chartId: "pr-rank", height: "tall", note: "Bar colour shows the category, using the same colours as the price chart below.",
      controls: `${seg("metric", [["revenue", "Revenue"], ["units", "Units"]], metric)} ${seg("order", [["desc", "Top 10"], ["asc", "Bottom 10"]], order)}` })}
    ${panel({ span: 12, title: "Price versus units sold", question: "Do cheaper products sell more units? Bubble size is revenue; colour is category.",
      chartId: "pr-bubble", height: "tall", note: "The vertical axis does not start at zero, to make the spread between products visible.", body: `<div class="legend-inline" id="pr-legend"></div>` })}
    ${panel({ span: 12, title: "All products", question: "Sort any column; the table follows the filters.", body: tableHtml("pr-table") })}`,

  mount(host) {
    bindSeg(host, "metric", (m) => { metric = m; drawRank(); });
    bindSeg(host, "order", (o) => { order = o; drawRank(); });
    table = pagedTable({ id: "pr-table", endpoint: "products/table", columns: [
      { key: "name", label: "Product" }, { key: "category", label: "Category" },
      { key: "launch_date", label: "Launch date" },
      { key: "price", label: "List price", num: true, fmt: v => money(v, false) },
      { key: "units", label: "Units", num: true, fmt: v => count(v) },
      { key: "transactions", label: "Transactions", num: true, fmt: v => count(v) },
      { key: "revenue", label: "Revenue", num: true, bar: true, fmt: v => money(v) },
      { key: "share", label: "Share", num: true, fmt: v => pct(v, 2) },
    ] });
  },

  update() {
    load("pr-cat", () => get("products/categories").then(r => r.data),
      rows => charts.columns("pr-cat", rows, { category: "name", sortDesc: true, rotateLabels: true, colorBy: r => catColor(r.id),
        series: [{ name: "Revenue", field: "revenue", color: PALETTE.accent,
          tooltip: "{name}\nRevenue: {valueY.formatNumber('$#,###')}\nShare: {share.formatNumber('#.0%')}\nProducts: {products}" }],
        dual: { name: "Units", field: "units", color: PALETTE.sand, format: "#.#a", tipFormat: "#,###" } }));
    drawRank();
    load("pr-bubble", () => get("products/matrix").then(r => r.data), rows => {
      charts.bubbles("pr-bubble", rows, { x: "price", y: "units", size: "revenue", label: "name",
        colorBy: r => catColor(r.category_id), xTitle: "List price", yTitle: "Units sold" });
      const cats = [...new Map(rows.map(r => [r.category_id, r.category])).entries()]
        .sort((a, b) => Number(a[0].split("-")[1]) - Number(b[0].split("-")[1]));
      document.getElementById("pr-legend").innerHTML = cats.map(([id, n]) =>
        `<span style="--c:#${catColor(id).toString(16).padStart(6, "0")}">${esc(n)}</span>`).join("");
    });
    table.reset();
  },
};

function drawRank() {
  const isRev = metric === "revenue";
  load("pr-rank", () => get("products/ranking", { metric, order, limit: 10 }).then(r => r.data),
    rows => charts.columns("pr-rank", rows, { category: "name", horizontal: true,
      format: isRev ? "$#.#a" : "#.#a", labelFormat: isRev ? "$#.#a" : "#.#a",
      colorBy: r => catColor(r.category_id),
      series: [{ name: isRev ? "Revenue" : "Units", field: metric,
        tooltip: `{name} ({category})\n${isRev ? "Revenue" : "Units"}: {valueX.formatNumber('${isRev ? "$#,###" : "#,###"}')}` }] }));
}
