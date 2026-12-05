// Small DOM helpers shared by pages.
import { esc } from "./format.js";
import * as charts from "./charts.js";

export function panel({ span = 6, title, question, chartId, height = "", controls = "", note = "", body = "" }) {
  return `<section class="panel span-${span}">
    <div class="panel-head"><div><h2>${esc(title)}</h2>${question ? `<p class="q">${esc(question)}</p>` : ""}</div>${controls}</div>
    ${chartId ? `<div class="chart ${height}" id="${chartId}" role="img" aria-label="${esc(title)}"></div>` : ""}
    ${body}${note ? `<p class="note">${note}</p>` : ""}</section>`;
}

export function seg(name, options, active) {
  return `<div class="seg" role="group" data-seg="${name}">${options.map(([v, l]) =>
    `<button type="button" data-v="${v}" class="${v === active ? "on" : ""}" aria-pressed="${v === active}">${esc(l)}</button>`).join("")}</div>`;
}

export function bindSeg(root, name, onPick) {
  const g = root.querySelector(`[data-seg="${name}"]`);
  g?.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    g.querySelectorAll("button").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
    onPick(b.dataset.v);
  });
}

/** Run a chart loader with loading / empty / error states handled uniformly. */
export async function load(chartId, fetcher, draw, isEmpty = (d) => !d || (Array.isArray(d) && !d.length)) {
  charts.setState(chartId, "loading");
  try {
    const data = await fetcher();
    if (isEmpty(data)) return charts.setState(chartId, "empty");
    charts.setState(chartId, null);
    draw(data);
  } catch (err) {
    if (err.name === "AbortError") return;
    charts.setState(chartId, "error", err.message);
  }
}

export function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 5000);
}
