// Searchable multi-select dropdown used by every dimension filter.
import { esc } from "./format.js";

let openPanel = null;
document.addEventListener("click", (e) => {
  if (openPanel && !openPanel.root.contains(e.target)) openPanel.close();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && openPanel) openPanel.close(true); });

export class MultiSelect {
  constructor(host, { label, placeholder = "All", onChange }) {
    this.label = label; this.placeholder = placeholder; this.onChange = onChange;
    this.options = []; this.selected = new Set();
    const id = `ms-${host.dataset.ms}`;
    host.innerHTML = `<span class="ms-label" id="${id}-l">${esc(label)}</span>
      <div class="ms"><button type="button" class="ms-button" aria-haspopup="listbox" aria-expanded="false"
        aria-labelledby="${id}-l ${id}-v"><span id="${id}-v"></span></button>
      <div class="ms-panel" hidden><input class="ms-search" type="search" placeholder="Search ${esc(label.toLowerCase())}"
        aria-label="Search ${esc(label)}"><div class="ms-list" role="listbox" aria-multiselectable="true"></div>
      <div class="ms-actions"><button type="button" data-a="clear">Clear</button><button type="button" data-a="done">Done</button></div></div></div>`;
    this.root = host.querySelector(".ms");
    this.btn = host.querySelector(".ms-button");
    this.valueEl = host.querySelector(`#${id}-v`);
    this.panel = host.querySelector(".ms-panel");
    this.list = host.querySelector(".ms-list");
    this.search = host.querySelector(".ms-search");
    this.btn.addEventListener("click", () => (this.panel.hidden ? this.open() : this.close()));
    this.search.addEventListener("input", () => this.renderList());
    this.list.addEventListener("change", (e) => {
      const v = e.target.value;
      e.target.checked ? this.selected.add(v) : this.selected.delete(v);
      this.renderButton(); this.dirty = true;
    });
    host.querySelector('[data-a="clear"]').addEventListener("click", () => {
      this.selected.clear(); this.dirty = true; this.renderList(); this.renderButton();
    });
    host.querySelector('[data-a="done"]').addEventListener("click", () => this.close(true));
    this.renderButton();
  }
  setOptions(options, selected) {
    this.options = options; this.selected = new Set(selected);
    this.renderButton(); if (!this.panel.hidden) this.renderList();
  }
  open() {
    if (openPanel && openPanel !== this) openPanel.close();
    openPanel = this; this.dirty = false;
    this.panel.hidden = false; this.btn.setAttribute("aria-expanded", "true");
    this.search.value = ""; this.renderList(); this.search.focus();
  }
  close(focus = false) {
    if (this.panel.hidden) return;
    this.panel.hidden = true; this.btn.setAttribute("aria-expanded", "false");
    if (openPanel === this) openPanel = null;
    if (focus) this.btn.focus();
    if (this.dirty) { this.dirty = false; this.onChange([...this.selected]); }
  }
  renderButton() {
    const n = this.selected.size;
    const first = this.options.find(o => this.selected.has(o.value));
    this.valueEl.textContent = n === 0 ? this.placeholder : n === 1 && first ? first.label : `${n} selected`;
    this.btn.classList.toggle("has-value", n > 0);
  }
  renderList() {
    const q = this.search.value.trim().toLowerCase();
    const opts = this.options.filter(o => !q || o.label.toLowerCase().includes(q) || (o.hint || "").toLowerCase().includes(q));
    this.list.innerHTML = opts.length ? opts.map(o => `<label class="ms-option">
        <input type="checkbox" value="${esc(o.value)}" ${this.selected.has(o.value) ? "checked" : ""}>
        <span>${esc(o.label)}</span>${o.hint ? `<small>${esc(o.hint)}</small>` : ""}</label>`).join("")
      : `<div class="ms-empty">No matches</div>`;
  }
}
