// Number and date formatting used by KPIs, tables and chart tooltips.
const nf0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

export function money(v, compact = true) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  if (!compact) return "$" + nf0.format(v);
  const a = Math.abs(v);
  if (a >= 1e9) return "$" + nf1.format(v / 1e9) + "B";
  if (a >= 1e6) return "$" + nf1.format(v / 1e6) + "M";
  if (a >= 1e3) return "$" + nf1.format(v / 1e3) + "K";
  return "$" + nf0.format(v);
}
export function count(v, compact = false) {
  if (v === null || v === undefined) return "–";
  if (compact && Math.abs(v) >= 1e6) return nf1.format(v / 1e6) + "M";
  if (compact && Math.abs(v) >= 1e4) return nf1.format(v / 1e3) + "K";
  return nf0.format(v);
}
export function pct(v, digits = 1) {
  if (v === null || v === undefined) return "–";
  return (v * 100).toFixed(digits) + "%";
}
export function signedPct(v, digits = 1) {
  if (v === null || v === undefined) return "–";
  return (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(digits) + "%";
}
export function dec(v, digits = 2) {
  return v === null || v === undefined ? "–" : v.toFixed(digits);
}
export function longDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}
export function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
