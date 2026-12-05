// Sales analytics: trend by grain, year-to-date comparison, normalised yearly view, seasonality.
import { get } from "../api.js";
import * as charts from "../charts.js";
import { PALETTE } from "../charts.js";
import { panel, load, seg, bindSeg } from "../ui.js";
import { money } from "../format.js";

let grain = "month";

export default {
  title: "Sales",
  subtitle: "How revenue and volume move over time. 2024 runs to Nov 12, so compare it on a year-to-date or per-day basis.",
  layout: () => `
    ${panel({ span: 12, title: "Revenue and transactions over time", question: "Is revenue growing, flat or declining?",
      chartId: "sl-trend", controls: seg("grain", [["week", "Week"], ["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]], grain),
      note: "Dashed line: transactions (right axis). The last period is partial when it ends on Nov 12, 2024." })}
    ${panel({ span: 7, title: "Cumulative revenue by year", question: "Is each year ahead of or behind the previous one at the same point?",
      chartId: "sl-ytd", height: "tall" })}
    ${panel({ span: 5, title: "Average daily revenue by year", question: "Which year performed best once partial years are normalised?",
      chartId: "sl-year", height: "tall", note: "Revenue divided by days with data, so 2024 (317 days, marked *) is comparable." })}
    ${panel({ span: 12, title: "Seasonality: average daily revenue by weekday and month", question: "Are there peak months or weekdays?",
      chartId: "sl-heat", note: "Each cell averages all days that fall on that weekday in that month. <span id='sl-heat-range'></span>" })}`,

  mount(host) { bindSeg(host, "grain", (g) => { grain = g; drawTrend(); }); },

  update() {
    drawTrend();
    load("sl-ytd", () => get("sales/ytd").then(r => r.data), d => {
      const rows = d.months.map(m => {
        const row = { month: m };
        d.series.forEach(s => { const p = s.points.find(x => x.month === m); if (p) row[`y${s.year}`] = p.cumulative_revenue; });
        return row;
      });
      const n = d.series.length;
      const root = charts.newRoot("sl-ytd");
      const chart = root.container.children.push(am5xy.XYChart.new(root, { panX: false, panY: false, wheelY: "none", layout: root.verticalLayout, paddingLeft: 0 }));
      const x = chart.xAxes.push(am5xy.CategoryAxis.new(root, { categoryField: "month", renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 20 }) }));
      x.get("renderer").grid.template.set("forceHidden", true);
      x.data.setAll(rows);
      const y = chart.yAxes.push(am5xy.ValueAxis.new(root, { min: 0, numberFormat: "$#.#a", renderer: am5xy.AxisRendererY.new(root, {}) }));
      d.series.forEach((s, i) => {
        const col = am5.color(PALETTE.years[Math.max(0, PALETTE.years.length - n + i)]);
        const ser = chart.series.push(am5xy.LineSeries.new(root, { name: s.partial ? `${s.year} (to Nov 12)` : String(s.year),
          xAxis: x, yAxis: y, valueYField: `y${s.year}`, categoryXField: "month", stroke: col, fill: col,
          tooltip: am5.Tooltip.new(root, { labelText: `${s.year}: {valueY.formatNumber('$#,###')}` }) }));
        ser.strokes.template.setAll({ strokeWidth: i === n - 1 ? 2.5 : 1.5 });
        ser.data.setAll(rows);
      });
      chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none", xAxis: x }));
      chart.get("cursor").lineY.set("visible", false);
      const l = chart.children.push(am5.Legend.new(root, { centerX: am5.p50, x: am5.p50 }));
      l.labels.template.setAll({ fontSize: 12 }); l.markers.template.setAll({ width: 10, height: 10 });
      l.data.setAll(chart.series.values);
    }, d => !d || !d.series.length);
    load("sl-year", () => get("sales/trend", { grain: "year" }).then(r => r.data),
      rows => charts.columns("sl-year", rows.map(r => ({ ...r, label: r.partial ? `${r.period}*` : r.period })), {
        category: "label", labelFormat: "$#.##a",
        colorBy: r => r.partial ? PALETTE.sand : PALETTE.accent,
        series: [{ name: "Avg daily revenue", field: "avg_daily_revenue",
          tooltip: "{label}: {valueY.formatNumber('$#,###')} per day\nDays with data: {days}" }] }));
    load("sl-heat", () => get("sales/heatmap").then(r => r.data),
      rows => { const v = rows.map(r => r.avg_daily_revenue), lo = Math.min(...v), hi = Math.max(...v);
        document.getElementById("sl-heat-range").textContent = `Cells range from ${money(lo)} to ${money(hi)} per day (${((hi / lo - 1) * 100).toFixed(1)}% apart), so colour differences are small in absolute terms.`;
        charts.heatmap("sl-heat", rows, { xField: "month", yField: "weekday", value: "avg_daily_revenue",
        xCats: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        yCats: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] }); });
  },
};

function drawTrend() {
  load("sl-trend", () => get("sales/trend", { grain }).then(r => r.data),
    rows => charts.timeSeries("sl-trend", rows, { grain,
      series: [{ name: "Revenue", field: "revenue", color: PALETTE.accent, area: true }],
      dual: { name: "Transactions", field: "transactions", color: PALETTE.sand, format: "#.#a",
        tooltip: "Transactions: {valueY.formatNumber('#,###')}" } }));
}
