// amCharts 5 chart factory. Every chart in the dashboard is built here so styling, tooltips,
// number formatting and disposal behave the same everywhere.
/* global am5, am5xy, am5percent, am5map, am5themes_Animated, am5themes_Dark, am5geodata_worldLow */

const roots = new Map();               // element id -> am5.Root
const C = (hex) => am5.color(hex);

export const PALETTE = {
  accent: 0x7fb4ff, sand: 0xd9b26f, good: 0x5cc99b, bad: 0xf07b6e, warn: 0xf2c94c,
  grid: 0x2a3442, label: 0x8b96a7, text: 0xe6eaf0, panel: 0x19202a, panel2: 0x1f2834,
  categorical: [0x7fb4ff, 0xd9b26f, 0x5cc99b, 0xc792ea, 0xf07b6e, 0x4fc3d9, 0xe8a1c6, 0xa3b86c, 0x9aa5b8, 0xf2c94c],
  status: { "Completed": 0x5cc99b, "In Progress": 0x7fb4ff, "Pending": 0xf2c94c, "Rejected": 0xf07b6e },
  years: [0x5f6b7c, 0x7d8899, 0xa3adbb, 0xd9b26f, 0x7fb4ff],
};

function theme(root) {
  const t = am5.Theme.new(root);
  t.rule("Label").setAll({ fill: C(PALETTE.label), fontSize: 12, fontFamily: "Schibsted Grotesk, Segoe UI, sans-serif" });
  t.rule("Grid").setAll({ stroke: C(PALETTE.grid), strokeOpacity: 1 });
  t.rule("AxisRendererX").setAll({ strokeOpacity: 0 });
  t.rule("PointedRectangle", ["tooltip", "background"]).setAll({ fill: C(PALETTE.panel2), fillOpacity: 0.98, stroke: C(PALETTE.grid), strokeOpacity: 1 });
  t.rule("Label", ["tooltip"]).setAll({ fill: C(PALETTE.text), fontSize: 12.5 });
  t.rule("ColorSet").set("colors", PALETTE.categorical.map(C));
  return t;
}

/** Dispose any chart on the element and create a fresh root. */
export function newRoot(id) {
  dispose(id);
  const el = document.getElementById(id);
  if (!el) return null;
  el.querySelectorAll(".state").forEach(n => n.remove());
  const root = am5.Root.new(id);
  const anim = am5themes_Animated.new(root);
  root.setThemes([anim, am5themes_Dark.new(root), theme(root)]);
  root.numberFormatter.setAll({
    numberFormat: "#,###.##",
    bigNumberPrefixes: [{ number: 1e3, suffix: "K" }, { number: 1e6, suffix: "M" }, { number: 1e9, suffix: "B" }],
  });
  root.interfaceColors.set("grid", C(PALETTE.grid));
  roots.set(id, root);
  return root;
}

export function dispose(id) {
  const r = roots.get(id);
  if (r) { r.dispose(); roots.delete(id); }
}
export function disposeAll() { [...roots.keys()].forEach(dispose); }

/** Loading / empty / error overlay inside a chart container. */
export function setState(id, kind, message) {
  const el = document.getElementById(id);
  if (!el) return;
  if (kind !== "loading") dispose(id);
  el.querySelectorAll(".state").forEach(n => n.remove());
  if (!kind) return;
  const d = document.createElement("div");
  d.className = `state ${kind}`;
  d.textContent = message || (kind === "loading" ? "Loading…" : kind === "empty"
    ? "No data for the current filters. Widen the period or clear a filter." : "Could not load this chart.");
  el.appendChild(d);
}

function xy(root, opts = {}) {
  return root.container.children.push(am5xy.XYChart.new(root, {
    panX: false, panY: false, wheelX: "none", wheelY: "none", paddingLeft: 0, paddingRight: 8,
    layout: root.verticalLayout, ...opts,
  }));
}
function valueAxis(root, chart, opts = {}) {
  return chart.yAxes.push(am5xy.ValueAxis.new(root, {
    min: 0, numberFormat: opts.format || "#.#a", extraMax: 0.05,
    renderer: am5xy.AxisRendererY.new(root, { opposite: !!opts.opposite, minGridDistance: 40 }), ...opts.axis,
  }));
}
function legend(root, chart) {
  const l = chart.children.push(am5.Legend.new(root, { centerX: am5.p50, x: am5.p50, marginTop: 6 }));
  l.labels.template.setAll({ fontSize: 12, fill: C(PALETTE.label) });
  l.markers.template.setAll({ width: 10, height: 10 });
  l.data.setAll(chart.series.values);
  return l;
}
const ts = (iso) => { const [y, m, d] = iso.split("-").map(Number); return Date.UTC(y, m - 1, d); };

// ------------------------------------------------------------------ time series (line/area)
export function timeSeries(id, rows, { series, grain = "month", dual = null, format = "$#.#a" }) {
  const root = newRoot(id); if (!root) return;
  const chart = xy(root);
  const unit = { day: "day", week: "week", month: "month", quarter: "month", year: "year" }[grain];
  const x = chart.xAxes.push(am5xy.DateAxis.new(root, {
    baseInterval: { timeUnit: unit, count: grain === "quarter" ? 3 : 1 },
    renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 60 }),
    tooltip: am5.Tooltip.new(root, {}),
  }));
  const y = valueAxis(root, chart, { format });
  const y2 = dual ? valueAxis(root, chart, { format: dual.format || "#.#a", opposite: true }) : null;
  if (y2) y2.get("renderer").grid.template.set("forceHidden", true);
  const data = rows.map(r => ({ ...r, date: ts(r.start) }));
  const all = [...series, ...(dual ? [dual] : [])];
  all.forEach((s, i) => {
    const onY2 = dual && s === dual;
    const ser = chart.series.push(am5xy.LineSeries.new(root, {
      name: s.name, xAxis: x, yAxis: onY2 ? y2 : y, valueXField: "date", valueYField: s.field,
      stroke: C(s.color), fill: C(s.color),
      tooltip: am5.Tooltip.new(root, { labelText: s.tooltip || `${s.name}: {valueY.formatNumber('${onY2 ? (dual.format || "#,###") : "$#,###"}')}` }),
    }));
    ser.strokes.template.setAll({ strokeWidth: onY2 ? 1.5 : 2, strokeDasharray: onY2 ? [4, 3] : [] });
    if (s.area) ser.fills.template.setAll({ visible: true, fillOpacity: 0.12 });
    if (!onY2 && i === 0) {
      // Mark incomplete periods (e.g. Nov 2024 = 12 days) so a short period is not read as a collapse.
      ser.bullets.push((_root, _s, di) => di.dataContext.partial ? am5.Bullet.new(root, { sprite: am5.Circle.new(root, {
        radius: 5, fill: C(PALETTE.sand), stroke: C(PALETTE.panel), strokeWidth: 2,
        tooltipText: "Partial period: {days} days of data", tooltipY: 0 }) }) : undefined);
    }
    ser.data.setAll(data);
    ser.appear(600);
  });
  chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none", xAxis: x }));
  chart.get("cursor").lineY.set("visible", false);
  if (all.length > 1) legend(root, chart);
  chart.appear(600, 50);
  return chart;
}

// ------------------------------------------------------------------ category columns / bars
export function columns(id, rows, { category, series, horizontal = false, format = "$#.#a",
  stacked = false, colorBy = null, labelFormat = null, sortDesc = false, dual = null, rotateLabels = false } = {}) {
  const root = newRoot(id); if (!root) return;
  const chart = xy(root);
  const catAxis = am5xy.CategoryAxis.new(root, {
    categoryField: category,
    renderer: horizontal
      ? am5xy.AxisRendererY.new(root, { inversed: true, minGridDistance: 8, cellStartLocation: 0.12, cellEndLocation: 0.88 })
      : am5xy.AxisRendererX.new(root, { minGridDistance: 16, cellStartLocation: 0.12, cellEndLocation: 0.88 }),
  });
  const cat = horizontal ? chart.yAxes.push(catAxis) : chart.xAxes.push(catAxis);
  cat.get("renderer").grid.template.set("forceHidden", true);
  if (!horizontal && rotateLabels) cat.get("renderer").labels.template.setAll({ rotation: -35, centerY: am5.p50, centerX: am5.p100, paddingRight: 4, maxWidth: 140, oversizedBehavior: "truncate" });
  else if (!horizontal) cat.get("renderer").labels.template.setAll({ oversizedBehavior: "truncate", maxWidth: 90, textAlign: "center" });
  else cat.get("renderer").labels.template.setAll({ oversizedBehavior: "truncate", maxWidth: 170 });
  const val = horizontal
    ? chart.xAxes.push(am5xy.ValueAxis.new(root, { min: 0, numberFormat: format, extraMax: labelFormat ? 0.22 : 0.08,
        renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 70 }) }))
    : valueAxis(root, chart, { format });
  const data = sortDesc ? [...rows].sort((a, b) => b[series[0].field] - a[series[0].field]) : rows;
  cat.data.setAll(data);
  series.forEach(s => {
    const ser = chart.series.push(am5xy.ColumnSeries.new(root, {
      name: s.name, stacked, xAxis: horizontal ? val : cat, yAxis: horizontal ? cat : val,
      [horizontal ? "valueXField" : "valueYField"]: s.field, [horizontal ? "categoryYField" : "categoryXField"]: category,
      fill: C(s.color ?? PALETTE.accent), stroke: C(s.color ?? PALETTE.accent),
      tooltip: am5.Tooltip.new(root, { labelText: s.tooltip || `{${category}}\n${s.name}: {${horizontal ? "valueX" : "valueY"}.formatNumber('${s.tipFormat || "$#,###"}')}` }),
    }));
    const r = 4;
    ser.columns.template.setAll(horizontal
      ? { cornerRadiusTR: r, cornerRadiusBR: r, strokeOpacity: 0, fillOpacity: 0.9 }
      : { cornerRadiusTL: stacked ? 0 : r, cornerRadiusTR: stacked ? 0 : r, strokeOpacity: 0, fillOpacity: 0.9 });
    if (colorBy) ser.columns.template.adapters.add("fill", (fill, target) => {
      const d = target.dataItem?.dataContext; return d ? C(colorBy(d)) : fill;
    });
    if (labelFormat) ser.bullets.push(() => am5.Bullet.new(root, {
      locationX: horizontal ? 1 : 0.5, locationY: horizontal ? 0.5 : 1,
      sprite: am5.Label.new(root, { text: `{${horizontal ? "valueX" : "valueY"}.formatNumber('${labelFormat}')}`,
        fill: C(PALETTE.text), fontSize: 11.5, centerY: horizontal ? am5.p50 : am5.p100,
        centerX: horizontal ? am5.p0 : am5.p50, dx: horizontal ? 6 : 0, dy: horizontal ? 0 : -4, populateText: true }),
    }));
    ser.data.setAll(data);
    ser.appear(600);
  });
  if (dual) {
    const y2 = valueAxis(root, chart, { format: dual.format, opposite: true });
    y2.get("renderer").grid.template.set("forceHidden", true);
    const ls = chart.series.push(am5xy.LineSeries.new(root, {
      name: dual.name, xAxis: cat, yAxis: y2, valueYField: dual.field, categoryXField: category,
      stroke: C(dual.color), fill: C(dual.color),
      tooltip: am5.Tooltip.new(root, { labelText: `${dual.name}: {valueY.formatNumber('${dual.tipFormat || dual.format}')}` }),
    }));
    ls.strokes.template.setAll({ strokeWidth: 2 });
    ls.bullets.push(() => am5.Bullet.new(root, { sprite: am5.Circle.new(root, { radius: 4, fill: C(dual.color), stroke: C(PALETTE.panel), strokeWidth: 2 }) }));
    ls.data.setAll(data);
  }
  if (series.length > 1 || dual) legend(root, chart);
  chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none" }));
  chart.get("cursor").lineX.set("visible", false);
  chart.get("cursor").lineY.set("visible", false);
  chart.appear(600, 50);
  return chart;
}

// ------------------------------------------------------------------ donut
export function donut(id, rows, { category, value, colors = null, centerLabel = "", format = "$#,###" }) {
  const root = newRoot(id); if (!root) return;
  const chart = root.container.children.push(am5percent.PieChart.new(root, {
    innerRadius: am5.percent(62), layout: root.horizontalLayout, paddingTop: 6, paddingBottom: 6,
  }));
  const s = chart.series.push(am5percent.PieSeries.new(root, {
    valueField: value, categoryField: category, alignLabels: false,
    tooltip: am5.Tooltip.new(root, { labelText: `{category}: {value.formatNumber('${format}')} ({valuePercentTotal.formatNumber('#.0')}%)` }),
  }));
  if (colors) s.get("colors").set("colors", rows.map(r => C(colors(r))));
  s.labels.template.set("forceHidden", true);
  s.ticks.template.set("forceHidden", true);
  s.slices.template.setAll({ stroke: C(PALETTE.panel), strokeWidth: 2, cornerRadius: 3 });
  s.data.setAll(rows);
  if (centerLabel) chart.seriesContainer.children.push(am5.Label.new(root, {
    text: centerLabel, centerX: am5.p50, centerY: am5.p50, textAlign: "center", fontSize: 13, fill: C(PALETTE.text),
  }));
  const l = chart.children.push(am5.Legend.new(root, { centerY: am5.p50, y: am5.p50, layout: root.verticalLayout, marginLeft: 8 }));
  l.labels.template.setAll({ fontSize: 12, fill: C(PALETTE.text), maxWidth: 130, oversizedBehavior: "truncate" });
  l.valueLabels.template.setAll({ fontSize: 12, fill: C(PALETTE.label), width: 52, textAlign: "right" });
  l.valueLabels.template.set("text", "{valuePercentTotal.formatNumber('#.0')}%");
  l.markers.template.setAll({ width: 10, height: 10 });
  l.data.setAll(s.dataItems);
  s.appear(600, 50);
  return chart;
}

// ------------------------------------------------------------------ heatmap (two category axes)
export function heatmap(id, rows, { xField, yField, value, xCats, yCats, format = "$#.##a" }) {
  const root = newRoot(id); if (!root) return;
  const chart = xy(root, { layout: root.verticalLayout });
  const yA = chart.yAxes.push(am5xy.CategoryAxis.new(root, { categoryField: "c",
    renderer: am5xy.AxisRendererY.new(root, { minGridDistance: 10, inversed: true }) }));
  const xA = chart.xAxes.push(am5xy.CategoryAxis.new(root, { categoryField: "c",
    renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 10, opposite: true }) }));
  [xA, yA].forEach(a => a.get("renderer").grid.template.set("forceHidden", true));
  xA.data.setAll(xCats.map(c => ({ c }))); yA.data.setAll(yCats.map(c => ({ c })));
  const s = chart.series.push(am5xy.ColumnSeries.new(root, {
    calculateAggregates: true, xAxis: xA, yAxis: yA, categoryXField: xField, categoryYField: yField, valueField: value,
    tooltip: am5.Tooltip.new(root, { labelText: `{${yField}} in {${xField}}: {value.formatNumber('${format}')} avg per day` }),
  }));
  s.columns.template.setAll({ width: am5.percent(100), height: am5.percent(100), strokeOpacity: 1, stroke: C(PALETTE.panel), strokeWidth: 2, cornerRadiusTL: 3, cornerRadiusTR: 3, cornerRadiusBL: 3, cornerRadiusBR: 3 });
  s.set("heatRules", [{ target: s.columns.template, min: C(0x223147), max: C(PALETTE.accent), dataField: "value", key: "fill" }]);
  s.data.setAll(rows);
  const hl = chart.children.push(am5.HeatLegend.new(root, { orientation: "horizontal", startColor: C(0x223147), endColor: C(PALETTE.accent),
    startText: "Lower", endText: "Higher", stepCount: 1, marginTop: 8 }));
  hl.startLabel.setAll({ fontSize: 11.5, fill: C(PALETTE.label) });
  hl.endLabel.setAll({ fontSize: 11.5, fill: C(PALETTE.label) });
  s.events.on("datavalidated", () => { hl.set("startValue", s.getPrivate("valueLow")); hl.set("endValue", s.getPrivate("valueHigh")); });
  s.columns.template.events.on("pointerover", (ev) => { const di = ev.target.dataItem; if (di) hl.showValue(di.get("value")); });
  chart.appear(600, 50);
  return chart;
}

// ------------------------------------------------------------------ bubble scatter
export function bubbles(id, rows, { x, y, size, label, colorBy, xTitle, yTitle, xFormat = "$#,###", yFormat = "#.#a" }) {
  const root = newRoot(id); if (!root) return;
  const chart = xy(root);
  const xA = chart.xAxes.push(am5xy.ValueAxis.new(root, { numberFormat: xFormat, extraMin: 0.04, extraMax: 0.04,
    renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 60 }) }));
  const yA = chart.yAxes.push(am5xy.ValueAxis.new(root, { numberFormat: yFormat, extraMin: 0.08, extraMax: 0.08,
    renderer: am5xy.AxisRendererY.new(root, { minGridDistance: 40 }) }));
  xA.children.push(am5.Label.new(root, { text: xTitle, x: am5.p50, centerX: am5.p50, fontSize: 12 }));
  yA.children.unshift(am5.Label.new(root, { text: yTitle, rotation: -90, y: am5.p50, centerX: am5.p50, fontSize: 12 }));
  const s = chart.series.push(am5xy.LineSeries.new(root, {
    calculateAggregates: true, xAxis: xA, yAxis: yA, valueXField: x, valueYField: y, valueField: size,
    tooltip: am5.Tooltip.new(root, { labelText: `{${label}}\n${xTitle}: {valueX.formatNumber('${xFormat}')}\n${yTitle}: {valueY.formatNumber('#,###')}\nRevenue: {value.formatNumber('$#.#a')}` }),
  }));
  s.strokes.template.set("visible", false);
  const tpl = am5.Template.new({});
  s.bullets.push(() => {
    const c = am5.Circle.new(root, { radius: 5, fillOpacity: 0.7, stroke: C(PALETTE.panel), strokeWidth: 1, tooltipText: s.get("tooltip").get("labelText") }, tpl);
    c.adapters.add("fill", (f, t) => { const d = t.dataItem?.dataContext; return d ? C(colorBy(d)) : f; });
    return am5.Bullet.new(root, { sprite: c });
  });
  s.set("heatRules", [{ target: tpl, min: 4, max: 22, dataField: "value", key: "radius" }]);
  s.data.setAll(rows);
  chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none", snapToSeries: [s] }));
  chart.get("cursor").lineX.set("visible", false); chart.get("cursor").lineY.set("visible", false);
  chart.appear(600, 50);
  return chart;
}

// ------------------------------------------------------------------ world bubble map
export function worldBubbles(id, rows, { value = "revenue", format = "$#.#a" } = {}) {
  const root = newRoot(id); if (!root) return;
  const chart = root.container.children.push(am5map.MapChart.new(root, {
    panX: "none", panY: "none", wheelY: "none", projection: am5map.geoNaturalEarth1(), paddingTop: 8, paddingBottom: 8,
  }));
  const present = new Set(rows.map(r => r.iso2));
  const poly = chart.series.push(am5map.MapPolygonSeries.new(root, { geoJSON: am5geodata_worldLow, exclude: ["AQ"] }));
  poly.mapPolygons.template.setAll({ fill: C(0x26303d), stroke: C(PALETTE.panel), strokeWidth: 0.5, tooltipText: "{name}" });
  poly.mapPolygons.template.adapters.add("fill", (f, t) => present.has(t.dataItem?.get("id")) ? C(0x34445a) : f);
  const pts = chart.series.push(am5map.MapPointSeries.new(root, { valueField: value, calculateAggregates: true, polygonIdField: "iso2" }));
  const tpl = am5.Template.new({});
  pts.bullets.push(() => am5.Bullet.new(root, { sprite: am5.Circle.new(root, {
    radius: 6, fill: C(PALETTE.accent), fillOpacity: 0.55, stroke: C(PALETTE.accent), strokeWidth: 1.5,
    tooltipText: `{country}\nRevenue: {${value}.formatNumber('${format}')}\nStores: {stores}\nPer store: {revenue_per_store.formatNumber('$#.#a')}`,
  }, tpl) }));
  pts.set("heatRules", [{ target: tpl, min: 5, max: 26, dataField: "value", key: "radius" }]);
  pts.data.setAll(rows);
  chart.appear(600, 50);
  return chart;
}
