// Geographic analytics: map, regions, countries (total and per store), store table.
import { get } from "../api.js";
import * as charts from "../charts.js";
import { PALETTE } from "../charts.js";
import { panel, load } from "../ui.js";
import { money, count, pct, esc } from "../format.js";
import { tableHtml, pagedTable } from "./table.js";

const REGION_COLOR = { "Americas": PALETTE.accent, "Asia-Pacific": PALETTE.good, "Europe": PALETTE.sand, "Middle East": 0xc792ea };
let table = null;

export default {
  title: "Geography",
  subtitle: "Country and store performance. Countries differ in store count, so compare revenue per store as well as totals.",
  layout: () => `
    ${panel({ span: 8, title: "Revenue by country", question: "Where is revenue concentrated? Bubble size is revenue.", chartId: "geo-map", height: "tall" })}
    ${panel({ span: 4, title: "Revenue by region", question: "How do the four regions compare?", chartId: "geo-region", height: "tall",
      note: "Regions are a derived grouping of countries added during integration; they are not in the source data." })}
    ${panel({ span: 6, title: "Total revenue by country", question: "Which markets bring the most revenue?", chartId: "geo-country", height: "tall",
      body: legend() })}
    ${panel({ span: 6, title: "Revenue per store by country", question: "Which markets have the most productive stores?", chartId: "geo-perstore", height: "tall",
      body: legend() })}
    ${panel({ span: 12, title: "Store performance", question: "Sort to find leading and lagging stores. Six store names repeat in the source, so those show their ID.",
      body: tableHtml("geo-table") })}`,

  mount() {
    table = pagedTable({ id: "geo-table", endpoint: "geo/stores", perPage: 10, columns: [
      { key: "name", label: "Store" }, { key: "city", label: "City" }, { key: "country", label: "Country" },
      { key: "region", label: "Region", fmt: v => `<span class="tag">${esc(v)}</span>` },
      { key: "transactions", label: "Transactions", num: true, fmt: v => count(v) },
      { key: "units", label: "Units", num: true, fmt: v => count(v) },
      { key: "revenue", label: "Revenue", num: true, bar: true, fmt: v => money(v) },
      { key: "share", label: "Share", num: true, fmt: v => pct(v, 2) },
    ] });
  },

  update() {
    const countries = get("geo/countries").then(r => r.data);
    load("geo-map", () => countries, rows => charts.worldBubbles("geo-map", rows));
    load("geo-region", () => get("geo/regions").then(r => r.data),
      rows => charts.donut("geo-region", rows, { category: "region", value: "revenue", colors: r => REGION_COLOR[r.region] }));
    load("geo-country", () => countries, rows => charts.columns("geo-country", rows, { category: "country", horizontal: true,
      labelFormat: "$#.#a", colorBy: r => REGION_COLOR[r.region],
      series: [{ name: "Revenue", field: "revenue", tooltip: "{country}\nRevenue: {valueX.formatNumber('$#,###')}\nStores: {stores}" }] }));
    load("geo-perstore", () => countries, rows => charts.columns("geo-perstore",
      [...rows].sort((a, b) => b.revenue_per_store - a.revenue_per_store), { category: "country", horizontal: true,
      labelFormat: "$#.#a", colorBy: r => REGION_COLOR[r.region],
      series: [{ name: "Revenue per store", field: "revenue_per_store",
        tooltip: "{country}\nPer store: {valueX.formatNumber('$#,###')}\nStores: {stores}" }] }));
    table.reset();
  },
};

function legend() {
  return `<div class="legend-inline">${Object.entries(REGION_COLOR).map(([r, c]) =>
    `<span style="--c:#${c.toString(16).padStart(6, "0")}">${r}</span>`).join("")}</div>`;
}
