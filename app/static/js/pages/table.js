// Server-side paginated, sortable table used on the Products and Geography pages.
import { get } from "../api.js";
import { esc } from "../format.js";

export function tableHtml(id) {
  return `<div class="table-wrap" id="${id}"><p class="q">Loading…</p></div><div class="pager" id="${id}-pager"></div>`;
}

export function pagedTable({ id, endpoint, columns, defaultSort = "revenue", perPage = 15 }) {
  const st = { sort: defaultSort, order: "desc", page: 1 };
  const wrap = document.getElementById(id), pager = document.getElementById(`${id}-pager`);
  async function render() {
    try {
      const { data } = await get(endpoint, { sort: st.sort, order: st.order, page: st.page, per_page: perPage });
      if (!data.total) { wrap.innerHTML = `<p class="q">No rows match the current filters.</p>`; pager.innerHTML = ""; return; }
      const max = Object.fromEntries(columns.filter(c => c.bar).map(c => [c.key, Math.max(...data.rows.map(r => r[c.key]))]));
      wrap.innerHTML = `<table><thead><tr>${columns.map(c => `<th scope="col" class="${c.num ? "num" : ""} ${c.sortable === false ? "" : "sortable"}
        ${st.sort === c.key ? "sorted " + st.order : ""}" data-key="${c.key}" ${st.sort === c.key ? `aria-sort="${st.order === "asc" ? "ascending" : "descending"}"` : ""}>${esc(c.label)}</th>`).join("")}</tr></thead>
        <tbody>${data.rows.map(r => `<tr>${columns.map(c => {
          const v = c.fmt ? c.fmt(r[c.key], r) : esc(r[c.key]);
          return `<td class="${c.num ? "num" : ""}">${c.bar ? `<span class="bar-cell"><i style="width:${Math.max(4, 60 * r[c.key] / max[c.key])}px"></i>${v}</span>` : v}</td>`;
        }).join("")}</tr>`).join("")}</tbody></table>`;
      const from = (data.page - 1) * data.per_page + 1, to = Math.min(data.total, data.page * data.per_page);
      pager.innerHTML = `<span>${from}–${to} of ${data.total}</span><span>
        <button type="button" data-p="${data.page - 1}" ${data.page <= 1 ? "disabled" : ""}>Previous</button>
        <button type="button" data-p="${data.page + 1}" ${data.page >= data.pages ? "disabled" : ""}>Next</button></span>`;
    } catch (e) {
      if (e.name !== "AbortError") wrap.innerHTML = `<p class="q" style="color:var(--bad)">${esc(e.message)}</p>`;
    }
  }
  wrap.addEventListener("click", (e) => {
    const th = e.target.closest("th.sortable"); if (!th) return;
    const k = th.dataset.key;
    st.order = st.sort === k && st.order === "desc" ? "asc" : "desc"; st.sort = k; st.page = 1; render();
  });
  pager.addEventListener("click", (e) => { const b = e.target.closest("button[data-p]"); if (b) { st.page = +b.dataset.p; render(); } });
  return { render, reset() { st.page = 1; return render(); } };
}
