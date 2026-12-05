// Thin fetch wrapper: builds the filter query string, caches responses per URL and cancels
// requests that belong to a page the user has already left.
import { state } from "./state.js";

const cache = new Map();
let controller = new AbortController();

export function abortAll() {
  controller.abort();
  controller = new AbortController();
}

export function query(extra = {}, { withStatus = false } = {}) {
  const p = new URLSearchParams();
  const f = state.filters;
  if (f.start) p.set("start", f.start);
  if (f.end) p.set("end", f.end);
  for (const k of ["region", "country", "store", "category", "product"]) {
    if (f[k].length) p.set(k, f[k].join(","));
  }
  if (withStatus && f.status.length) p.set("status", f.status.join(","));
  for (const [k, v] of Object.entries(extra)) if (v !== undefined && v !== null) p.set(k, v);
  return p.toString();
}

export async function get(path, extra = {}, opts = {}) {
  const url = `/api/${path}?${query(extra, opts)}`;
  if (cache.has(url)) return cache.get(url);
  const res = await fetch(url, { signal: controller.signal });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body?.error?.message || `Request failed (${res.status})`);
  if (cache.size > 300) cache.delete(cache.keys().next().value);
  cache.set(url, body);
  return body;
}
