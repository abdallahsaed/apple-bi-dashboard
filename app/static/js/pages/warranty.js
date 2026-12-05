// Warranty analytics: claim volume, status pipeline, claim rate by category, timing, markets.
import { get } from "../api.js";
import * as charts from "../charts.js";
import { PALETTE } from "../charts.js";
import { panel, load } from "../ui.js";
import { count, pct } from "../format.js";

const STATUSES = ["Completed", "In Progress", "Pending", "Rejected"];
const KPIS = [
  ["claims", "Claims filed", v => count(v), "in the selected period"],
  ["open_backlog", "Open backlog", v => count(v), "pending or in progress"],
  ["resolution_rate", "Resolution rate", v => pct(v), "completed or rejected"],
  ["rejection_rate", "Rejection rate", v => pct(v), "of claims filed"],
  ["claim_rate", "Claim rate", v => pct(v, 2), "of sales in period have a claim"],
  ["median_days_to_claim", "Median days to claim", v => v === null ? "–" : count(v), "valid claim dates only"],
];

export default {
  title: "Warranty",
  subtitle: "After-sales workload. Claims exist only from Jan 1 to Nov 12, 2024; the repair status filter applies to this page.",
  usesStatus: true,
  layout: () => `
    <section class="kpi-row">${KPIS.map(([k, l, , f]) =>
      `<div class="kpi"><div class="kpi-label">${l}</div><div class="kpi-value" data-k="${k}">–</div><div class="kpi-foot">${f}</div></div>`).join("")}</section>
    ${panel({ span: 8, title: "Claims per month by repair status", question: "Is the claim workload rising, and how much is still open?",
      chartId: "wr-trend", height: "tall", note: "November 2024 covers 12 days only." })}
    ${panel({ span: 4, title: "Repair status mix", question: "What share of claims is completed, open or rejected?", chartId: "wr-status", height: "tall" })}
    ${panel({ span: 6, title: "Claim rate by category", question: "Which categories generate claims most often?", chartId: "wr-cat", height: "tall",
      note: "Claims attached to sales in the period ÷ sales in the period. Differences between categories are small." })}
    ${panel({ span: 6, title: "Time from sale to claim", question: "How long after purchase are claims filed?", chartId: "wr-days", height: "tall",
      note: "<span id='wr-days-note'></span> Blue: within 1 year of the sale. Sand: later than 1 year." })}
    ${panel({ span: 12, title: "Claims by country and status", question: "Which markets carry the largest claim workload?", chartId: "wr-country", height: "tall" })}`,

  update() {
    const opt = { withStatus: true };
    get("warranty/summary", {}, opt).then(({ data }) => {
      KPIS.forEach(([k, , fmt]) => (document.querySelector(`[data-k="${k}"]`).textContent = fmt(data[k])));
    }).catch(() => {});
    load("wr-trend", () => get("warranty/trend", {}, opt).then(r => r.data), rows => charts.columns("wr-trend",
      rows.map(r => ({ ...r, label: r.partial ? `${r.month}*` : r.month })), { category: "label", stacked: true, format: "#,###",
      series: STATUSES.map(s => ({ name: s, field: s, color: PALETTE.status[s], tipFormat: "#,###" })) }));
    load("wr-status", () => get("warranty/summary", {}, opt).then(r => r.data),
      d => charts.donut("wr-status", d.status.filter(s => s.claims), { category: "status", value: "claims", format: "#,###",
        colors: r => PALETTE.status[r.status], centerLabel: `${count(d.claims)}\nclaims` }), d => !d || !d.claims);
    load("wr-cat", () => get("warranty/by-category", {}, opt).then(r => r.data), rows => charts.columns("wr-cat", rows,
      { category: "category", horizontal: true, format: "#.0%", labelFormat: "#.00%",
        series: [{ name: "Claim rate", field: "claim_rate", color: PALETTE.bad,
          tooltip: "{category}\nClaim rate: {valueX.formatNumber('#.00%')}\nClaims filed: {claims.formatNumber('#,###')}" }] }));
    load("wr-days", () => get("warranty/days-to-claim", {}, opt).then(r => r.data), d => {
      document.getElementById("wr-days-note").textContent = `${count(d.excluded_invalid)} claims dated before their sale are excluded.`;
      charts.columns("wr-days", d.bins, { category: "label", format: "#,###", rotateLabels: true,
        colorBy: r => r.within_1yr ? PALETTE.accent : PALETTE.sand,
        series: [{ name: "Claims", field: "claims", tooltip: "{label} days after sale: {valueY.formatNumber('#,###')} claims" }] });
    }, d => !d || !d.bins.length);
    load("wr-country", () => get("warranty/by-country", {}, opt).then(r => r.data), rows => charts.columns("wr-country", rows,
      { category: "country", stacked: true, format: "#,###", rotateLabels: true,
        series: STATUSES.map(s => ({ name: s, field: s, color: PALETTE.status[s], tipFormat: "#,###" })) }));
  },
};
