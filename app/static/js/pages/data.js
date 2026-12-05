// Data and quality: what the dashboard is built on, how it was integrated, and known issues.
import { get } from "../api.js";
import { count, money, pct, esc, longDate } from "../format.js";

export default {
  title: "Data and quality",
  subtitle: "Sources, integration checks and known data issues behind every figure on this dashboard.",
  noFilters: true,
  layout: () => `<section class="panel span-12" id="dq"><p class="q">Loading…</p></section>`,
  async update() {
    const host = document.getElementById("dq");
    if (!host) return; // static page: rendered once, does not depend on filters
    try {
      const { data: d } = await get("quality");
      const rec = d.etl?.reconciliation;
      host.outerHTML = `
      <section class="panel span-6"><div class="panel-head"><div><h2>Sources</h2>
        <p class="q">Five CSV files from one archive, integrated into a SQLite star schema.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Table</th><th>Source file</th><th class="num">Rows</th></tr></thead><tbody>
        <tr><td>fact_sales</td><td>sales.csv</td><td class="num">${count(d.rows.sales)}</td></tr>
        <tr><td>fact_warranty</td><td>warranty.csv</td><td class="num">${count(d.rows.warranty)}</td></tr>
        <tr><td>dim_product</td><td>products.csv</td><td class="num">${count(d.rows.products)}</td></tr>
        <tr><td>dim_store</td><td>stores.csv</td><td class="num">${count(d.rows.stores)}</td></tr>
        <tr><td>dim_category</td><td>category.csv</td><td class="num">${count(d.rows.categories)}</td></tr>
        <tr><td>dim_date, ref_country</td><td>Generated during integration</td><td class="num">–</td></tr></tbody></table></div>
        <p class="note">Sales: ${longDate(d.coverage.sales[0])} to ${longDate(d.coverage.sales[1])}. Claims: ${longDate(d.coverage.claims[0])} to ${longDate(d.coverage.claims[1])}.</p></section>
      <section class="panel span-6"><div class="panel-head"><div><h2>Integration checks</h2>
        <p class="q">Run automatically each time the database is built. Status: <strong>${esc(d.etl?.status ?? "not available")}</strong>.</p></div></div>
        ${rec ? `<div class="table-wrap"><table><thead><tr><th>Check</th><th class="num">Source</th><th class="num">Database</th></tr></thead><tbody>
        ${Object.entries(rec.row_counts).map(([t, [a, b]]) => `<tr><td>Rows in ${esc(t)}</td><td class="num">${count(a)}</td><td class="num">${count(b)}</td></tr>`).join("")}
        <tr><td>Total units</td><td class="num">${count(rec.total_units[0])}</td><td class="num">${count(rec.total_units[1])}</td></tr>
        <tr><td>Total revenue</td><td class="num">${money(rec.total_revenue[0], false)}</td><td class="num">${money(rec.total_revenue[1], false)}</td></tr>
        <tr><td>Foreign key violations</td><td class="num">–</td><td class="num">${rec.foreign_key_violations}</td></tr>
        <tr><td>SQLite integrity check</td><td class="num">–</td><td class="num">${esc(rec.integrity_check)}</td></tr></tbody></table></div>` : ""}</section>
      <section class="panel span-12"><div class="panel-head"><div><h2>Known data issues and how they are handled</h2>
        <p class="q">No source row was deleted or edited. Issues are flagged so analyses can exclude them where they would mislead.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Issue</th><th>Table</th><th class="num">Rows</th><th class="num">Share</th><th>Handling</th></tr></thead><tbody>
        ${d.flags.map(f => `<tr><td>${esc(f.issue)}</td><td>${esc(f.table)}</td><td class="num">${count(f.rows)}</td><td class="num">${pct(f.rows / f.of)}</td><td>${esc(f.handling)}</td></tr>`).join("")}
        </tbody></table></div></section>
      <section class="panel span-6"><div class="panel-head"><div><h2>Stores sharing a name</h2></div></div>
        <div class="table-wrap"><table><thead><tr><th>Store ID</th><th>Name</th><th>City</th></tr></thead><tbody>
        ${d.duplicate_stores.map(s => `<tr><td>${esc(s.id)}</td><td>${esc(s.name)}</td><td>${esc(s.city)}</td></tr>`).join("")}</tbody></table></div></section>
      <section class="panel span-6"><div class="panel-head"><div><h2>Products sharing a name</h2></div></div>
        <div class="table-wrap"><table><thead><tr><th>Product ID</th><th>Name</th><th>Category</th><th class="num">List price</th></tr></thead><tbody>
        ${d.duplicate_products.map(p => `<tr><td>${esc(p.id)}</td><td>${esc(p.name)}</td><td>${esc(p.category)}</td><td class="num">${money(p.price, false)}</td></tr>`).join("")}</tbody></table></div>
        <div class="prose" style="margin-top:14px"><p><strong>Reading the figures.</strong> Revenue is units × list price, because the source has no transaction price,
        discount or cost; profit cannot be calculated. The dataset is a sample: its values are close to uniformly distributed, so differences between
        stores, products and categories are small and should not be read as real Apple performance.</p></div></section>`;
    } catch (e) {
      if (e.name !== "AbortError") host.innerHTML = `<p class="q" style="color:var(--bad)">${esc(e.message)}</p>`;
    }
  },
};
