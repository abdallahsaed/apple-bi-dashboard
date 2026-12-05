// Entry point: loads filter metadata, wires navigation and re-renders the active page on change.
import { state, onChange } from "./state.js";
import { initFilters, showStatusFilter } from "./filters.js";
import { abortAll } from "./api.js";
import { disposeAll } from "./charts.js";
import { toast } from "./ui.js";
import overview from "./pages/overview.js";
import sales from "./pages/sales.js";
import products from "./pages/products.js";
import geography from "./pages/geography.js";
import warranty from "./pages/warranty.js";
import data from "./pages/data.js";

const pages = { overview, sales, products, geography, warranty, data };
let current = null;
let pending = null;

function route() {
  const name = (location.hash || "#overview").slice(1);
  const page = pages[name] || overview;
  abortAll(); disposeAll();
  current = page;
  document.querySelectorAll(".nav a").forEach(a => {
    const on = a.dataset.page === (pages[name] ? name : "overview");
    a.classList.toggle("active", on); on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  document.getElementById("page-title").textContent = page.title;
  document.getElementById("page-sub").textContent = page.subtitle;
  document.title = `${page.title} · Apple Business Intelligence Dashboard`;
  showStatusFilter(!!page.usesStatus);
  document.querySelector(".filters").hidden = !!page.noFilters;
  document.getElementById("active-chips").hidden = !!page.noFilters;
  const host = document.getElementById("page");
  host.innerHTML = page.layout();
  page.mount?.(host);
  page.update(host);
  document.getElementById("sidebar").classList.remove("open");
}

async function start() {
  try {
    const res = await fetch("/api/meta");
    if (!res.ok) throw new Error("Could not load filter options");
    state.meta = (await res.json()).data;
  } catch (e) {
    document.getElementById("page").innerHTML = `<div class="panel span-12"><h2>The dashboard could not start</h2>
      <p class="q">${e.message}. Check that the server is running and the database has been built (python etl/build_db.py).</p></div>`;
    return;
  }
  state.filters.start = state.meta.date_range.min;
  state.filters.end = state.meta.date_range.max;
  initFilters();
  onChange(() => {
    // Debounce bursts of filter changes into one refresh.
    clearTimeout(pending);
    pending = setTimeout(() => { abortAll(); current.update(document.getElementById("page")); }, 120);
  });
  window.addEventListener("hashchange", route);
  window.addEventListener("unhandledrejection", (e) => { if (e.reason?.name !== "AbortError") toast(e.reason?.message || "Something went wrong"); });
  const btn = document.getElementById("menu-btn");
  btn.addEventListener("click", () => {
    const sb = document.getElementById("sidebar"); sb.classList.toggle("open");
    btn.setAttribute("aria-expanded", sb.classList.contains("open"));
  });
  route();
}
start();
