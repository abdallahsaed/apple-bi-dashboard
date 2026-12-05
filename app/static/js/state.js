// Global filter state shared by every page. Pages subscribe and re-query on change.
export const state = {
  meta: null,
  filters: { start: "", end: "", region: [], country: [], store: [], category: [], product: [], status: [] },
};
const listeners = new Set();
export function onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }
export function setFilters(patch) {
  Object.assign(state.filters, patch);
  // Keep dependent filters consistent: drop selections no longer reachable.
  const m = state.meta;
  if (m) {
    const f = state.filters;
    const countries = new Set(m.countries.filter(c => !f.region.length || f.region.includes(c.region)).map(c => c.name));
    f.country = f.country.filter(c => countries.has(c));
    f.store = f.store.filter(id => {
      const s = m.stores.find(x => x.id === id);
      return s && countries.has(s.country) && (!f.country.length || f.country.includes(s.country));
    });
    f.product = f.product.filter(id => {
      const p = m.products.find(x => x.id === id);
      return p && (!f.category.length || f.category.includes(p.category));
    });
  }
  listeners.forEach(fn => fn(state.filters));
}
export function resetFilters() {
  setFilters({ start: state.meta.date_range.min, end: state.meta.date_range.max,
               region: [], country: [], store: [], category: [], product: [], status: [] });
}
