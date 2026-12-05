// Filter bar controller: date presets, dependent multi-selects, active-filter chips.
import { state, setFilters, resetFilters, onChange } from "./state.js";
import { MultiSelect } from "./multiselect.js";
import { esc, longDate } from "./format.js";

const ms = {};
const $ = (id) => document.getElementById(id);

export function initFilters() {
  const m = state.meta;
  const preset = $("f-preset"), start = $("f-start"), end = $("f-end");
  [start, end].forEach(i => { i.min = m.date_range.min; i.max = m.date_range.max; });

  preset.addEventListener("change", () => {
    const v = preset.value, max = m.date_range.max;
    if (v === "custom") return start.focus();
    if (v === "all") return setFilters({ start: m.date_range.min, end: max });
    if (v === "last12") {
      const d = new Date(max + "T00:00:00Z"); d.setUTCFullYear(d.getUTCFullYear() - 1); d.setUTCDate(d.getUTCDate() + 1);
      return setFilters({ start: d.toISOString().slice(0, 10), end: max });
    }
    setFilters({ start: `${v}-01-01`, end: v === max.slice(0, 4) ? max : `${v}-12-31` });
  });
  const onDate = () => {
    if (!start.value || !end.value) return;
    if (start.value > end.value) { end.setCustomValidity("End date must be after the start date"); end.reportValidity(); return; }
    end.setCustomValidity("");
    setFilters({ start: start.value, end: end.value });
  };
  start.addEventListener("change", onDate); end.addEventListener("change", onDate);
  $("f-reset").addEventListener("click", resetFilters);

  const mk = (key, label) => (ms[key] = new MultiSelect(document.querySelector(`[data-ms="${key}"]`),
    { label, onChange: (vals) => setFilters({ [key]: vals }) }));
  mk("region", "Region"); mk("country", "Country"); mk("store", "Store");
  mk("category", "Category"); mk("product", "Product"); mk("status", "Repair status");

  $("active-chips").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-k]"); if (!b) return;
    const k = b.dataset.k;
    if (k === "period") return setFilters({ start: m.date_range.min, end: m.date_range.max });
    setFilters({ [k]: state.filters[k].filter(v => v !== b.dataset.v) });
  });
  onChange(sync);
  sync();
}

function sync() {
  const m = state.meta, f = state.filters;
  $("f-start").value = f.start; $("f-end").value = f.end;
  const p = $("f-preset");
  const yr = f.start.slice(0, 4);
  p.value = f.start === m.date_range.min && f.end === m.date_range.max ? "all"
    : f.start === `${yr}-01-01` && (f.end === `${yr}-12-31` || f.end === m.date_range.max) && f.end.startsWith(yr) ? yr : "custom";

  const countries = m.countries.filter(c => !f.region.length || f.region.includes(c.region));
  const stores = m.stores.filter(s => (!f.region.length || f.region.includes(s.region)) && (!f.country.length || f.country.includes(s.country)));
  const products = m.products.filter(x => !f.category.length || f.category.includes(x.category));
  ms.region.setOptions(m.regions.map(r => ({ value: r, label: r })), f.region);
  ms.country.setOptions(countries.map(c => ({ value: c.name, label: c.name, hint: c.region })), f.country);
  ms.store.setOptions(stores.map(s => ({ value: s.id, label: s.name, hint: s.city })), f.store);
  ms.category.setOptions(m.categories.map(c => ({ value: c.id, label: c.name })), f.category);
  ms.product.setOptions(products.map(x => ({ value: x.id, label: x.name, hint: m.categories.find(c => c.id === x.category)?.name })), f.product);
  ms.status.setOptions(m.repair_statuses.map(s => ({ value: s, label: s })), f.status);
  renderChips();
}

function renderChips() {
  const m = state.meta, f = state.filters, chips = [];
  if (f.start !== m.date_range.min || f.end !== m.date_range.max)
    chips.push(["period", "", "Period", `${longDate(f.start)} – ${longDate(f.end)}`]);
  const name = {
    region: v => v, country: v => v, status: v => v,
    store: v => m.stores.find(s => s.id === v)?.name ?? v,
    category: v => m.categories.find(c => c.id === v)?.name ?? v,
    product: v => m.products.find(p => p.id === v)?.name ?? v,
  };
  const labels = { region: "Region", country: "Country", store: "Store", category: "Category", product: "Product", status: "Status" };
  for (const k of Object.keys(labels)) {
    if (k === "status" && document.querySelector('[data-ms="status"]').hidden) continue;
    f[k].forEach(v => chips.push([k, v, labels[k], name[k](v)]));
  }
  $("active-chips").innerHTML = chips.map(([k, v, l, t]) =>
    `<span class="chip"><b>${esc(l)}</b>${esc(t)}<button type="button" data-k="${k}" data-v="${esc(v)}" aria-label="Remove ${esc(l)} filter ${esc(t)}">×</button></span>`).join("");
}

export function showStatusFilter(show) {
  document.querySelector('[data-ms="status"]').hidden = !show;
  renderChips();
}
