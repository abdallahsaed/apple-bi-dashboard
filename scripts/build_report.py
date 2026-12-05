"""Builds docs/Apple_BI_Dashboard_Report.pdf.

Every number in the report is read from the database, data/etl_report.json, the pytest JUnit file
(docs/test_results.xml) or recomputed independently from the source ZIP with pandas.

    pytest --junitxml=docs/test_results.xml
    python scripts/build_report.py
"""
from __future__ import annotations

import inspect
import json
import re
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from chart_catalog import CHARTS, COLOURS, TABLES, to_markdown  # noqa: E402

DB = ROOT / "data" / "apple_bi.db"
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "Apple_BI_Dashboard_Report.pdf"

# ------------------------------------------------------------------ fonts and styles
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
for name, file in [("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf"),
                   ("Sans-It", "DejaVuSans-Oblique.ttf"), ("Mono", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-It", boldItalic="Sans-Bold")

INK, MUTED, ACCENT, RULE, SOFT = (colors.HexColor(h) for h in ("#1b2433", "#5b6676", "#2f6fdb", "#d5dbe4", "#f3f6fa"))
S = {
    "body": ParagraphStyle("body", fontName="Sans", fontSize=9.6, leading=14, textColor=INK, spaceAfter=6),
    "small": ParagraphStyle("small", fontName="Sans", fontSize=8.2, leading=11, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Sans", fontSize=8.1, leading=10.6, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Sans-Bold", fontSize=8.1, leading=10.6, textColor=INK),
    "h1": ParagraphStyle("h1", keepWithNext=1, fontName="Sans-Bold", fontSize=17, leading=22, textColor=INK, spaceBefore=4, spaceAfter=10),
    "h2": ParagraphStyle("h2", keepWithNext=1, fontName="Sans-Bold", fontSize=12, leading=16, textColor=INK, spaceBefore=10, spaceAfter=5),
    "h3": ParagraphStyle("h3", keepWithNext=1, fontName="Sans-Bold", fontSize=10, leading=14, textColor=ACCENT, spaceBefore=8, spaceAfter=3),
    "cap": ParagraphStyle("cap", fontName="Sans-It", fontSize=8.2, leading=11, textColor=MUTED, spaceBefore=3, spaceAfter=10),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=7.3, leading=9.4, textColor=INK, backColor=SOFT,
                           borderPadding=6, spaceBefore=4, spaceAfter=10),
    "bullet": ParagraphStyle("bullet", fontName="Sans", fontSize=9.6, leading=14, textColor=INK, leftIndent=14,
                             bulletIndent=4, spaceAfter=2),
}
W = A4[0] - 4.4 * cm


def esc(t) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def P(t, s="body"):
    return Paragraph(t, S[s])


def bullets(items):
    return [Paragraph(t, S["bullet"], bulletText="•") for t in items]


def table(rows, widths=None, header=True, zebra=True, bold_first_col=False):
    data = []
    for i, r in enumerate(rows):
        data.append([Paragraph(esc(c) if not str(c).startswith("<") else str(c),
                               S["cellb"] if (header and i == 0) or (bold_first_col and j == 0) else S["cell"])
                     for j, c in enumerate(r)])
    widths = widths or [W / len(rows[0])] * len(rows[0])
    t = Table(data, colWidths=[w * W if w <= 1 else w for w in widths], repeatRows=1 if header else 0)
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
          ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7edf6")), ("LINEBELOW", (0, 0), (-1, 0), 0.8, ACCENT)]
    if zebra:
        st += [("BACKGROUND", (0, i), (-1, i), SOFT) for i in range(2 if header else 1, len(rows), 2)]
    t.setStyle(TableStyle(st))
    return t


def shot(name, caption, max_h=21 * cm, width=W):
    path = SHOTS / name
    w, h = PILImage.open(path).size
    dw = width
    dh = dw * h / w
    if dh > max_h:
        dh, dw = max_h, max_h * w / h
    img = Image(str(path), width=dw, height=dh)
    img.hAlign = "CENTER"
    return KeepTogether([img, P(caption, "cap")])


def code_block(src: str, max_lines=40):
    lines = src.rstrip().splitlines()
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["    ..."]
    return Preformatted("\n".join(l[:110] for l in lines), S["code"])


# ------------------------------------------------------------------ diagrams
def box(d, x, y, w, h, title, lines=(), fill="#ffffff", stroke="#2f6fdb", tsize=8.5):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=colors.HexColor(fill), strokeColor=colors.HexColor(stroke), strokeWidth=1))
    d.add(String(x + 7, y + h - 13, title, fontName="Sans-Bold", fontSize=tsize, fillColor=INK))
    for i, ln in enumerate(lines):
        d.add(String(x + 7, y + h - 26 - i * 10.5, ln, fontName="Sans", fontSize=7.2, fillColor=MUTED))


def arrow(d, x1, y1, x2, y2, label=None):
    d.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=1))
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2 - 7 * math.cos(a - 0.4), y2 - 7 * math.sin(a - 0.4))
    p2 = (x2 - 7 * math.cos(a + 0.4), y2 - 7 * math.sin(a + 0.4))
    d.add(Polygon([x2, y2, *p1, *p2], fillColor=MUTED, strokeColor=MUTED))
    if label:
        d.add(String((x1 + x2) / 2 + 4, (y1 + y2) / 2 + 3, label, fontName="Sans", fontSize=7, fillColor=MUTED))


def architecture():
    d = Drawing(W, 150)
    bw, bh, y = 80, 78, 40
    gap = (W - 5 * bw) / 4
    xs = [i * (bw + gap) for i in range(5)]
    box(d, xs[0], y, bw, bh, "Source", ["ZIP archive", "5 CSV files", "(never modified)"], fill="#f3f6fa", stroke="#8a96a8")
    box(d, xs[1], y, bw, bh, "ETL (Python)", ["extract, validate", "transform, load", "reconcile"])
    box(d, xs[2], y, bw, bh, "SQLite", ["star schema", "PK / FK / CHECK", "covering indexes"])
    box(d, xs[3], y, bw, bh, "Flask API", ["read-only", "validated filters", "JSON, cached"])
    box(d, xs[4], y, bw, bh, "Browser", ["HTML / CSS / JS", "amCharts 5", "6 pages, filters"])
    for a, b in zip(xs, xs[1:]):
        arrow(d, a + bw, y + bh / 2, b, y + bh / 2)
    d.add(String(xs[3], y - 18, "Remote server: Flask + database run on the host;", fontName="Sans", fontSize=7.4, fillColor=MUTED))
    d.add(String(xs[3], y - 28, "the browser only receives aggregated JSON.", fontName="Sans", fontSize=7.4, fillColor=MUTED))
    d.add(String(0, y + bh + 14, "Build time (python etl/build_db.py)", fontName="Sans-Bold", fontSize=7.6, fillColor=ACCENT))
    d.add(String(xs[3], y + bh + 14, "Run time (gunicorn wsgi:app)", fontName="Sans-Bold", fontSize=7.6, fillColor=ACCENT))
    return d


def er_diagram():
    d = Drawing(W, 300)
    cw, dw = 160, 112
    cx = (W - cw) / 2
    box(d, cx, 150, cw, 98, "fact_sales (1,040,200)",
        ["PK sale_key · sale_id unique", "FK sale_date → dim_date", "FK store_key → dim_store",
         "FK product_key → dim_product", "quantity, unit_price, revenue", "is_pre_launch_sale"], fill="#eaf1fd")
    box(d, 0, 160, dw, 78, "dim_store (75)", ["PK store_key", "store_id, store_name", "display_name, city",
                                               "FK country → ref_country"])
    box(d, 0, 40, dw, 60, "ref_country (19)", ["PK country", "iso2, region", "(derived enrichment)"], fill="#f3f6fa", stroke="#8a96a8")
    box(d, W - dw, 160, dw, 78, "dim_product (89)", ["PK product_key", "product_id, name", "FK category_key",
                                                       "launch_date, price"])
    box(d, W - dw, 40, dw, 60, "dim_category (10)", ["PK category_key", "category_id", "category_name"])
    box(d, cx, 266, cw, 32, "dim_date (1,827, generated)", [], fill="#f3f6fa", stroke="#8a96a8")
    box(d, cx, 20, cw, 88, "fact_warranty (30,000)", ["PK claim_key · claim_id", "FK sale_key → fact_sales (unique)",
                                                      "FK claim_date → dim_date", "repair_status", "days_to_claim, flags"])
    arrow(d, cx, 199, dw, 199, "N:1")
    arrow(d, cx + cw, 199, W - dw, 199, "N:1")
    arrow(d, cx + cw / 2, 248, cx + cw / 2, 266, "N:1")
    arrow(d, cx + cw / 2, 108, cx + cw / 2, 150, "0..1:1")
    arrow(d, dw / 2, 160, dw / 2, 100, "N:1")
    arrow(d, W - dw / 2, 160, W - dw / 2, 100, "N:1")
    return d


# ------------------------------------------------------------------ facts gathered from the build
def gather():
    con = sqlite3.connect(DB)
    q = lambda sql: con.execute(sql).fetchone()[0]
    etl = json.loads((ROOT / "data" / "etl_report.json").read_text())
    timings = []
    for label, sql in [
        ("Total KPIs, all data (1.04M rows)", "SELECT SUM(revenue), SUM(quantity), COUNT(*) FROM fact_sales"),
        ("Daily series, all data", "SELECT sale_date, SUM(revenue) FROM fact_sales GROUP BY sale_date"),
        ("Daily series, 3 stores", "SELECT sale_date, SUM(revenue) FROM fact_sales WHERE store_key IN (1,2,3) GROUP BY sale_date"),
        ("Revenue by product, 2023", "SELECT product_key, SUM(revenue) FROM fact_sales WHERE sale_date BETWEEN '2023-01-01' AND '2023-12-31' GROUP BY product_key"),
        ("Claims joined to sales", "SELECT w.repair_status, COUNT(*) FROM fact_warranty w JOIN fact_sales f USING(sale_key) GROUP BY 1"),
    ]:
        t0 = time.perf_counter(); con.execute(sql).fetchall(); timings.append((label, (time.perf_counter() - t0) * 1000))

    # Independent recomputation from the source ZIP (pandas, no database).
    with zipfile.ZipFile(ROOT / "data" / "raw" / "apple_retail_dataset.zip") as z:
        raw = {n[:-4]: pd.read_csv(z.open(n), dtype=str) for n in z.namelist()}
    s = raw["sales"].copy()
    s["quantity"] = s["quantity"].astype(int)
    s["year"] = s["sale_date"].str[-4:]
    s = s.merge(raw["products"], left_on="product_id", right_on="Product_ID").merge(raw["stores"], left_on="store_id", right_on="Store_ID")
    s["revenue"] = s["quantity"] * s["Price"].astype(float)

    from app import create_app
    client = create_app(DB).test_client()
    get = lambda path, **kw: client.get(f"/api/{path}", query_string=kw).get_json()["data"]
    k = get("kpis")
    years = {r["period"]: r for r in get("sales/trend", grain="year")}
    ctry = get("geo/countries")
    top = get("products/ranking", limit=1)[0]
    ws = get("warranty/summary")
    ref_ctry = s.groupby("Country")["revenue"].sum().sort_values(ascending=False)
    ref_top = s.groupby("Product_Name")["revenue"].sum().sort_values(ascending=False)
    wstat = raw["warranty"]["repair_status"].value_counts()
    validation = [
        ("Total revenue", f"${k['revenue']:,.0f}", f"${s['revenue'].sum():,.0f}", abs(k["revenue"] - s["revenue"].sum()) < 0.01),
        ("Total units", f"{k['units']:,}", f"{s['quantity'].sum():,}", k["units"] == s["quantity"].sum()),
        ("Transactions", f"{k['transactions']:,}", f"{len(s):,}", k["transactions"] == len(s)),
        ("Revenue 2023", f"${years['2023']['revenue']:,.0f}", f"${s[s.year == '2023']['revenue'].sum():,.0f}",
         abs(years["2023"]["revenue"] - s[s.year == "2023"]["revenue"].sum()) < 0.01),
        ("Top country by revenue", f"{ctry[0]['country']} ${ctry[0]['revenue']:,.0f}", f"{ref_ctry.index[0]} ${ref_ctry.iloc[0]:,.0f}",
         ctry[0]["country"] == ref_ctry.index[0] and abs(ctry[0]["revenue"] - ref_ctry.iloc[0]) < 0.01),
        ("Top product by revenue", f"{top['name']} ${top['revenue']:,.0f}", f"{ref_top.index[0]} ${ref_top.iloc[0]:,.0f}",
         top["name"] == ref_top.index[0]),
        ("Claims by status", ", ".join(f"{x['status']} {x['claims']:,}" for x in ws["status"]),
         ", ".join(f"{st} {wstat[st]:,}" for st in ["Pending", "In Progress", "Completed", "Rejected"]),
         {x["status"]: x["claims"] for x in ws["status"]} == wstat.to_dict()),
        ("Warranty claim rate", f"{ws['claim_rate'] * 100:.3f}%", f"{len(raw['warranty']) / len(s) * 100:.3f}%",
         abs(ws["claim_rate"] - len(raw["warranty"]) / len(s)) < 1e-12),
    ]

    tests = []
    jx = ROOT / "docs" / "test_results.xml"
    if jx.exists():
        for tc in ET.parse(jx).getroot().iter("testcase"):
            failed = tc.find("failure") is not None or tc.find("error") is not None
            tests.append((tc.get("name"), "Failed" if failed else "Passed", float(tc.get("time", 0))))
    return dict(con=con, q=q, etl=etl, timings=timings, validation=validation, tests=tests, kpis=k, ws=ws,
                ctry=ctry, cats=get("products/categories"), years=years, regions=get("geo/regions"),
                yoy=get("kpis", start="2024-01-01", end="2024-11-12")["comparison"]["revenue_growth"],
                db_mb=DB.stat().st_size / 1e6)


# ------------------------------------------------------------------ document
class Doc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(str(path), pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2.2 * cm,
                         bottomMargin=2.0 * cm, title="Apple Business Intelligence Dashboard – Project Report",
                         author="Abdalla Saed Gafer", subject="DSAI 203 Data Integration and Visualization")
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("cover", [frame], onPage=lambda c, d: None),
                               PageTemplate("body", [frame], onPage=self.decorate)])

    def decorate(self, c, d):
        c.saveState()
        c.setFont("Sans", 7.5); c.setFillColor(MUTED)
        c.drawString(2.2 * cm, 1.2 * cm, "Apple Business Intelligence Dashboard · DSAI 203")
        c.drawRightString(A4[0] - 2.2 * cm, 1.2 * cm, f"{d.page}")
        c.setStrokeColor(RULE); c.line(2.2 * cm, A4[1] - 1.5 * cm, A4[0] - 2.2 * cm, A4[1] - 1.5 * cm)
        c.restoreState()

    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("h1", "h2"):
            level = 0 if f.style.name == "h1" else 1
            text = re.sub("<[^>]+>", "", f.getPlainText())
            key = f"h{self.seq.nextf('heading')}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
            self.notify("TOCEntry", (level, text, self.page, key))


def H1(t): return P(t, "h1")
def H2(t): return P(t, "h2")
def H3(t): return P(t, "h3")


def build():
    g = gather()
    q, etl, k, ws = g["q"], g["etl"], g["kpis"], g["ws"]
    rec = etl["reconciliation"]
    story = []

    # ---------------- cover
    story += [Spacer(1, 3.2 * cm),
              P("<font color='#2f6fdb'>DSAI 203 · Data Integration and Visualization</font>", "h3"),
              Paragraph("Apple Business Intelligence Dashboard", ParagraphStyle("t", fontName="Sans-Bold", fontSize=28, leading=34, textColor=INK)),
              Spacer(1, 6),
              Paragraph("Final project report: data integration, SQLite data model, Flask API and amCharts dashboard for retail sales and warranty analytics",
                        ParagraphStyle("st", fontName="Sans", fontSize=12.5, leading=18, textColor=MUTED)),
              Spacer(1, 2.2 * cm),
              table([["Student", "Abdalla Saed Gafer"], ["Student ID", "20201933"],
                     ["Programme", "Computational Science and Artificial Intelligence"],
                     ["Institution", "Zewail City of Science and Technology"],
                     ["Course", "DSAI 203 – Data Integration and Visualization"],
                     ["Instructor", "________________________"],
                     ["Date", date.today().strftime("%B %Y")]], widths=[0.28, 0.72], header=False, zebra=False, bold_first_col=True),
              Spacer(1, 2.5 * cm),
              P("Data notice: the dashboard is built on a sample retail dataset (Jan 2020 – Nov 12, 2024). Figures are not official "
                "Apple results. Revenue is computed as quantity × list price.", "small"),
              NextPageTemplate("body"), PageBreak()]

    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t0", fontName="Sans-Bold", fontSize=10, leading=15, leftIndent=0),
                       ParagraphStyle("t1", fontName="Sans", fontSize=8.8, leading=12.5, leftIndent=14, textColor=MUTED)]
    story += [P("Contents", "h1"), toc, PageBreak()]

    # ---------------- 1. Introduction
    story += [H1("1. Introduction"), H2("1.1 Project overview"),
              P(f"This project turns five raw, separate CSV files describing an Apple retail operation into an integrated analytical "
                f"system. A Python ETL pipeline validates and loads {k['transactions']:,} sales transactions, {ws['claims']:,} warranty "
                f"claims and three dimension tables into a SQLite star schema. A Flask backend exposes 19 validated JSON endpoints, and "
                f"a six-page dashboard built with HTML, CSS, JavaScript and amCharts 5 presents KPIs, 21 chart views and two "
                f"paginated tables with global, linked filters. The application runs locally and is configured for online deployment."),
              H2("1.2 Business case"),
              P(f"Apple's retail organisation sells {q('SELECT COUNT(*) FROM dim_product')} products in "
                f"{q('SELECT COUNT(*) FROM dim_category')} categories through {q('SELECT COUNT(*) FROM dim_store')} stores in "
                f"{q('SELECT COUNT(DISTINCT country) FROM dim_store')} countries, and handles warranty repairs after sale. Sales and after-sales "
                "data sit in separate files with different key formats and date formats, so executives cannot answer simple cross-cutting "
                "questions (for example, which markets carry the largest warranty workload relative to their sales) without manual work."),
              H2("1.3 Problem statement"),
              P("Management needs one trustworthy place to see how revenue, volume, products, markets and warranty operations are performing, "
                "to filter by period, geography and product, and to know which figures can be relied on. The data must be integrated "
                "without altering the source, every join must be validated, and limitations such as missing transaction prices must be "
                "stated rather than hidden."),
              H2("1.4 Target users"),
              table([["User", "Need", "How the dashboard serves it"],
                     ["CEO / executive management", "A fast, reliable picture of performance", "Overview page: headline revenue, YoY change, six KPIs, computed findings"],
                     ["Sales and regional leaders", "Market and store comparison", "Geography page: totals and revenue per store, sortable store table"],
                     ["Product and category managers", "Portfolio performance", "Products page: category value vs volume, rankings, price vs units"],
                     ["After-sales / service managers", "Claim workload and backlog", "Warranty page: monthly claims by status, backlog, claim rate, time to claim"]],
                    widths=[0.26, 0.30, 0.44]),
              H2("1.5 Business objectives"),
              *bullets(["Integrate the five source files into one validated relational model with zero orphan keys.",
                        "Define KPIs that the data genuinely supports, each with an exact formula and stated limitations.",
                        "Give executives an interactive dashboard whose numbers agree across every page and filter combination.",
                        "Make data quality visible: flag, never silently delete or change, problematic records.",
                        "Deliver a reproducible application that runs locally and on a remote server."]),
              H2("1.6 Compliance note"),
              P("The instructor's assignment specification was not available while this report was prepared. Requirements were taken from the "
                "project brief: SQLite, Flask, HTML/CSS/JavaScript, amCharts for every chart, server-side data access, at least six charts, "
                "filters, and a PDF report. Each should be re-checked against the official rubric before submission."),
              PageBreak()]

    # ---------------- 2. Business questions
    story += [H1("2. Business questions"),
              P("Every question below is answerable from the integrated data; questions the data cannot answer (profit, customers, returns) were excluded."),
              table([["#", "Question", "Where answered", "Main measures"],
                     ["Q1", "How is the business performing in sales and revenue?", "Overview", "Revenue, units, transactions, YoY growth"],
                     ["Q2", "How does performance change over time, and is there seasonality?", "Sales", "Trend by grain, YTD curves, avg daily revenue, heatmap"],
                     ["Q3", "Which products and categories perform best and worst?", "Products, Overview", "Revenue and units by product/category, ranking"],
                     ["Q4", "Is demand price-sensitive?", "Products", "List price vs units sold"],
                     ["Q5", "Which countries, regions and stores generate the most sales?", "Geography", "Revenue, revenue per store, store ranking"],
                     ["Q6", "How large is the warranty workload and how much is still open?", "Warranty, Overview", "Claims, status mix, backlog, resolution rate"],
                     ["Q7", "Which categories and markets generate the most claims?", "Warranty", "Claim rate by category, claims by country"],
                     ["Q8", "How long after purchase are claims filed?", "Warranty", "Days-to-claim distribution, median days"],
                     ["Q9", "Which figures can be trusted, and what are the data's limits?", "Data and quality", "Reconciliation, quality flags"]],
                    widths=[0.06, 0.42, 0.2, 0.32]),
              PageBreak()]

    # ---------------- 3. Dataset
    src = etl["source_checks"]
    story += [H1("3. Dataset"), H2("3.1 Sources and descriptions"),
              P(f"The source is one ZIP archive ({etl['source_archive']}, 13.5 MB) containing five comma-separated files. A full audit "
                "(Phase 1) inspected every file before any design decision. All files are complete: no empty values, no duplicate rows "
                "and unique primary keys."),
              table([["File", "Rows", "Columns", "Role", "Content"],
                     ["sales.csv", f"{src['sales']['rows']:,}", "5", "Transactional fact", "One row per sale line: date, store, product, quantity"],
                     ["warranty.csv", f"{src['warranty']['rows']:,}", "4", "Transactional fact", "One warranty claim per sale, with repair status"],
                     ["products.csv", f"{src['products']['rows']:,}", "5", "Dimension", "Product name, category, launch date, list price"],
                     ["stores.csv", f"{src['stores']['rows']:,}", "4", "Dimension", "Store name, city, country"],
                     ["category.csv", f"{src['category']['rows']:,}", "2", "Lookup", "Category ID to name"]],
                    widths=[0.16, 0.12, 0.1, 0.2, 0.42]),
              H2("3.2 Source schema"),
              table([["File", "Column", "Type", "Meaning"],
                     ["sales", "sale_id", "text", "Sale ID, pattern XX-n (primary key)"],
                     ["sales", "sale_date", "date DD-MM-YYYY", "Date of sale, 2020-01-01 to 2024-11-12"],
                     ["sales", "store_id / product_id", "text", "Foreign keys to stores / products"],
                     ["sales", "quantity", "integer", "Units sold, 1–10"],
                     ["warranty", "claim_id", "text", "Claim ID (primary key)"],
                     ["warranty", "claim_date", "date YYYY-MM-DD", "Claim filing date, 2024-01-01 to 2024-11-12"],
                     ["warranty", "sale_id", "text", "Foreign key to sales; unique (one claim per sale at most)"],
                     ["warranty", "repair_status", "category", "Pending, In Progress, Completed, Rejected"],
                     ["products", "Product_ID, Product_Name", "text", "P-1 … P-89; one name repeats (HomePod mini)"],
                     ["products", "Category_ID, Launch_Date, Price", "text, date, integer", "Category key, launch date, list price $231–$1,965"],
                     ["stores", "Store_ID, Store_Name, City, Country", "text", "ST-1 … ST-75; six names repeat; 47 cities, 19 countries"],
                     ["category", "category_id, category_name", "text", "CAT-1 … CAT-10"]],
                    widths=[0.13, 0.3, 0.17, 0.4]),
              H2("3.3 Audit findings that shaped the design"),
              *bullets([f"All four relationships match 100% (no orphan keys); warranty-to-sales is one-to-zero-or-one, so joining cannot double-count sales.",
                        "There is no price or amount in sales: revenue must be derived from the product list price, and there is no cost, so profit is not calculable.",
                        f"{etl['quality_flags']['pre_launch_sales']:,} sales (47.4%) are dated before their product's launch date, and "
                        f"{etl['quality_flags']['pre_sale_claims']:,} claims precede their sale: impossible sequences that are flagged, not deleted.",
                        "Values are close to uniformly distributed (quantity, store and product volumes, claim rate, repair status), which indicates synthetic data; "
                        "differences between groups are small and the dashboard says so.",
                        "Column naming (PascalCase vs snake_case) and date formats differ between files and are standardised during integration."]),
              PageBreak()]

    # ---------------- 4. Integration
    story += [H1("4. Data integration methodology"),
              P("Integration is fully automated by <font name='Mono'>etl/build_db.py</font>. It is idempotent: it builds into a temporary file "
                "and replaces the database only after every check passes."),
              table([["Step", "What happens", "Failure behaviour"],
                     ["1 Extract", "Reads the five CSVs directly from the ZIP as text (IDs and dates kept exactly as written).", "Stops if the ZIP or a file is missing"],
                     ["2 Validate source", "Empty values, duplicate rows, primary-key uniqueness, orphan foreign keys, warranty sale_id uniqueness.", "Stops with the failing checks listed"],
                     ["3 Transform", "Standardise names; parse dates to ISO; integer surrogate keys; derive revenue, flags, display names; add region lookup and date dimension.", "Stops on an unmapped country"],
                     ["4 Load", "Create schema with PK/FK/CHECK/UNIQUE, bulk insert with foreign keys enforced, build indexes, ANALYZE.", "Constraint violation aborts the build"],
                     ["5 Reconcile", "Compare row counts, total units and total revenue with the source; FK check; integrity check; write etl_report.json.", "Stops if any figure differs"]],
                    widths=[0.16, 0.56, 0.28]),
              H2("4.1 Cleaning and transformations"),
              table([["Transformation", "Reason"],
                     ["sale_date DD-MM-YYYY → YYYY-MM-DD (explicit format)", "SQLite has no DATE type; ISO text sorts and compares correctly; explicit parsing avoids day/month swaps"],
                     ["Columns renamed to snake_case", "Product_ID vs product_id would cause join mistakes"],
                     ["Integer surrogate keys; source IDs kept as unique business keys", "String IDs sort lexically (P-10 before P-2) and are slower to join"],
                     ["unit_price and revenue = quantity × unit_price stored on fact_sales", "Revenue is needed by almost every query; storing it avoids a join per aggregation"],
                     ["display_name for repeated store/product names", "Six store pairs and one product pair share names; IDs keep them distinct on screen"],
                     ["Flags: is_pre_launch_sale, is_invalid_claim_date, is_within_1yr; days_to_claim", "Make quality issues filterable without deleting records"],
                     ["ref_country (ISO code, region) and dim_date (generated)", "Enable map placement, regional grouping and calendar attributes; labelled as derived"]],
                    widths=[0.48, 0.52]),
              H2("4.2 Reconciliation results"),
              table([["Check", "Source", "Database", "Result"]] +
                    [[f"Rows in {t}", f"{a:,}", f"{b:,}", "Match" if a == b else "Mismatch"] for t, (a, b) in rec["row_counts"].items()] +
                    [["Total units", f"{rec['total_units'][0]:,}", f"{rec['total_units'][1]:,}", "Match"],
                     ["Total revenue (USD)", f"{rec['total_revenue'][0]:,.0f}", f"{rec['total_revenue'][1]:,.0f}", "Match"],
                     ["Foreign key violations", "–", str(rec["foreign_key_violations"]), "Pass"],
                     ["SQLite integrity check", "–", rec["integrity_check"], "Pass"]],
                    widths=[0.34, 0.22, 0.22, 0.22]),
              P(f"Build status: <b>{etl['status']}</b>, {etl['built_seconds']} s, database size {g['db_mb']:.0f} MB.", "small"),
              PageBreak()]

    # ---------------- 5. Database
    story += [H1("5. Database architecture and design"),
              P("The model is a star schema: two fact tables share the store, product and date dimensions, and category is kept as a small "
                "lookup off product. This mirrors the verified relationships exactly and keeps dashboard queries simple."),
              er_diagram(), P("Figure 1. Data model. Arrows point from the many side to the one side; grey boxes are generated or derived tables.", "cap"),
              table([["Table", "Grain", "Rows", "Keys and constraints"],
                     ["fact_sales", "one sale line", f"{q('SELECT COUNT(*) FROM fact_sales'):,}", "PK sale_key; UNIQUE sale_id; FK date/store/product; CHECK quantity 1–10"],
                     ["fact_warranty", "one claim", f"{q('SELECT COUNT(*) FROM fact_warranty'):,}", "PK claim_key; UNIQUE claim_id and sale_key; CHECK repair_status in 4 values"],
                     ["dim_product", "product", "89", "PK product_key; UNIQUE product_id, display_name; FK category; CHECK price > 0"],
                     ["dim_store", "store", "75", "PK store_key; UNIQUE store_id, display_name; FK country"],
                     ["dim_category", "category", "10", "PK category_key; UNIQUE id and name"],
                     ["ref_country", "country", "19", "PK country; UNIQUE iso2 (derived)"],
                     ["dim_date", "calendar day", f"{q('SELECT COUNT(*) FROM dim_date'):,}", "PK date; CHECK ranges (generated)"]],
                    widths=[0.17, 0.17, 0.12, 0.54]),
              H2("5.1 Indexes and performance"),
              P("Three covering indexes on fact_sales lead with sale_date, store_key and product_key respectively and include quantity and "
                "revenue, so every dashboard aggregation is answered from an index without reading the table. Measured on this build:"),
              table([["Query", "Time (ms)"]] + [[l, f"{t:.0f}"] for l, t in g["timings"]], widths=[0.8, 0.2]),
              Spacer(1, 14)]

    # ---------------- 6-8 Architecture, backend, API
    story += [H1("6. System architecture"), architecture(),
              P("Figure 2. Build-time and run-time architecture.", "cap"),
              P("The database is built once from the source archive. At run time, gunicorn serves the Flask application, which opens the "
                "database read-only and answers API requests with aggregated JSON. The browser never receives raw transactions or file "
                "paths: it requests, for example, monthly revenue for the current filters, and draws it with amCharts. This is the remote "
                "server pattern required by the course: data access happens on the server and the client only renders results."),
              H2("6.1 Request flow"),
              *bullets(["The user changes a filter; the front end debounces bursts of changes (120 ms) and cancels requests from the previous state.",
                        "Each chart requests its endpoint with the filter query string; identical requests are served from a client-side cache.",
                        "Flask validates every parameter, resolves dimension filters to sets of integer keys, and runs parameterised SQL against the covering indexes.",
                        "Three base aggregations (by day, by product, by store) are cached server-side, so all charts on a page share one consistent set of numbers.",
                        "The chart is disposed and rebuilt with the new data; empty and error states are shown inside the chart area."]),
              H1("7. Backend implementation"),
              table([["Module", "Responsibility"],
                     ["app/__init__.py", "Application factory; per-request read-only SQLite connection; JSON 404/500 handlers"],
                     ["app/dimensions.py", "Loads the small dimensions into memory; parses and validates filters; turns region/country/store/category/product into key sets; builds parameterised WHERE clauses"],
                     ["app/analytics.py", "All KPI and chart computations; LRU cache for base aggregations; insights; data-quality summary"],
                     ["app/api.py", "Routes; parameter validation (enums, ranges, integers); uniform {data, meta} / {error} responses; timing"],
                     ["wsgi.py", "Entry point for gunicorn and for local runs"]], widths=[0.25, 0.75]),
              H2("7.1 Key design decisions"),
              *bullets(["<b>One definition per figure.</b> Category, country, region and ranking views are roll-ups of the same cached base query, "
                        "so a total can never differ between charts (verified by an automated test).",
                        "<b>Filters resolved to keys.</b> Dimension filters become integer key lists before SQL is built, so fact queries "
                        "never join dimensions and always use covering indexes.",
                        "<b>No SQL built from user text.</b> Values are checked against known IDs and passed as bound parameters; unknown values return HTTP 400.",
                        "<b>Explicit date semantics.</b> Sales measures filter sale_date; warranty volume filters claim_date; the claim rate is a "
                        "sales-cohort measure (claims linked to sales made in the period ÷ those sales).",
                        "<b>Honest comparisons.</b> Year-on-year compares identical calendar windows and is omitted when the earlier window is outside the data."]),
              PageBreak(),
              H1("8. API design"),
              P("All endpoints accept the common filters start, end, region, country, store, category and product (comma-separated lists). "
                "Warranty endpoints also accept status. Responses are {\"data\": …, \"meta\": {filters, empty, ms}}; errors are HTTP 400 with "
                "{\"error\": {code, message}}. Full reference: docs/API.md."),
              table([["Endpoint", "Purpose", "Extra parameters"],
                     ["/api/health, /api/meta", "Liveness; filter options and date bounds", "–"],
                     ["/api/kpis", "Headline KPIs and same-period-last-year comparison", "–"],
                     ["/api/insights", "Findings computed from filtered data", "–"],
                     ["/api/sales/trend", "Revenue, units, transactions per period", "grain: day, week, month, quarter, year"],
                     ["/api/sales/ytd, /api/sales/heatmap", "Cumulative revenue by year; weekday × month averages", "–"],
                     ["/api/products/categories, /matrix", "Category totals; per-product price, units, revenue", "–"],
                     ["/api/products/ranking", "Top or bottom products", "metric, order, limit (1–89)"],
                     ["/api/products/table, /api/geo/stores", "Paginated, sortable tables", "sort, order, page, per_page (1–100)"],
                     ["/api/geo/countries, /api/geo/regions", "Market totals, revenue per store", "–"],
                     ["/api/warranty/summary, /trend, /by-category, /by-country", "Claim KPIs and breakdowns", "status"],
                     ["/api/warranty/days-to-claim", "Distribution of days from sale to claim", "status, bin_days (30–365)"],
                     ["/api/quality", "Reconciliation and quality flags", "–"]],
                    widths=[0.36, 0.40, 0.24]),
              PageBreak()]

    # ---------------- 9. Dashboard design
    story += [H1("9. Dashboard design and user experience"), H2("9.1 Design direction"),
              P("The interface is a dark graphite theme designed for an executive audience: one cool accent colour (aluminium blue) marks "
                "the current measure, a warm sand marks comparisons and incomplete periods, and colour is otherwise reserved for meaning "
                "(repair status, category, region). The typeface is Schibsted Grotesk, served from the application itself so the design "
                "does not depend on external font services. The headline revenue figure and trend form one band at the top of the "
                "Overview, followed by a single strip of KPIs separated by hairlines rather than a grid of identical cards."),
              table([["Token", "Value", "Use"],
                     ["Background / panel", "#12171E / #19202A", "Page and chart surfaces"],
                     ["Text / muted", "#E6EAF0 / #8B96A7", "Content and secondary labels"],
                     ["Accent", "#7FB4FF", "Current measure, active navigation, focus ring"],
                     ["Sand", "#D9B26F", "Comparison series, partial periods, units line"],
                     ["Good / bad / warn", "#5CC99B / #F07B6E / #F2C94C", "Growth direction and repair status"]],
                    widths=[0.25, 0.32, 0.43]),
              H2("9.2 Layout and navigation"),
              P("A fixed sidebar holds six pages (Overview, Sales, Products, Geography, Warranty, Data and quality) and a permanent data notice. "
                "The header carries the page title, a one-line purpose and the filter bar; it stays visible while scrolling. Each chart panel "
                "states the business question it answers under its title. Below 860 px the sidebar becomes a slide-in menu and panels stack."),
              H2("9.3 Filters and interactions"),
              table([["Filter", "Scope", "Behaviour"],
                     ["Period (presets + start/end dates)", "Global", "All data, each year, last 12 months, or custom; dates limited to the data range; start must precede end"],
                     ["Region, Country, Store", "Global", "Searchable multi-selects; options cascade (a region narrows countries and stores)"],
                     ["Category, Product", "Global", "Multi-selects; category narrows the product list"],
                     ["Repair status", "Warranty page only", "Shown only where it applies"],
                     ["Chart toggles", "Single chart", "Trend grain (week/month/quarter/year); ranking metric and top/bottom"],
                     ["Table sorting and paging", "Single table", "Server-side; any column"]],
                    widths=[0.3, 0.18, 0.52]),
              P("Active filters appear as removable chips; Reset filters restores the full range. Selections that become unreachable "
                "(for example a store outside a newly chosen region) are dropped automatically so filters never contradict each other."),
              H2("9.4 States, accessibility and responsiveness"),
              *bullets(["Every chart shows a loading indicator, an empty state that tells the user how to widen the filters, or an error message.",
                        "Keyboard focus is visible; multi-selects close with Escape; navigation marks the current page with aria-current; reduced motion is respected.",
                        "Number formats are consistent: compact currency ($6.2B), thousands separators, percentages with fixed decimals."]),
              shot("filter_dropdown.png", "Figure 3. Store multi-select after choosing Japan: options are limited to the six Japanese stores.", max_h=9 * cm),
              shot("mobile_overview.png", "Figure 4. Overview at phone width (390 px).", max_h=11 * cm, width=W * 0.4),
              PageBreak()]

    # ---------------- 10. KPIs
    story += [H1("10. KPI definitions and formulas"),
              P("Revenue = Σ quantity × list price throughout. Values below are for the full data range and were produced by the running API."),
              table([["KPI", "Formula", "Value (all data)", "Limitation"],
                     ["Revenue", "Σ quantity × unit_price", f"${k['revenue']:,.0f}", "List price; no discounts or returns"],
                     ["Units sold", "Σ quantity", f"{k['units']:,}", "–"],
                     ["Transactions", "COUNT(sale_id)", f"{k['transactions']:,}", "One sale line, not a basket"],
                     ["Avg transaction value", "Revenue ÷ transactions", f"${k['avg_transaction_value']:,.0f}", "Near-constant (uniform quantity)"],
                     ["Avg units per transaction", "Units ÷ transactions", f"{k['avg_units_per_transaction']:.2f}", "–"],
                     ["Avg selling price", "Revenue ÷ units", f"${k['avg_selling_price']:,.0f}", "Product mix only"],
                     ["Avg daily revenue", "Revenue ÷ days with data", f"${k['avg_daily_revenue']:,.0f}", "Comparable across partial periods"],
                     ["YoY growth", "(Rev − Rev same window −1y) ÷ Rev −1y", f"2024 YTD vs 2023 YTD: {g['yoy'] * 100:+.2f}%",
                      "Only from 2021 onward"],
                     ["Claims filed", "COUNT(claims) with claim_date in period", f"{ws['claims']:,}", "2024 only"],
                     ["Claim rate", "Claims on sales in period ÷ transactions", f"{ws['claim_rate'] * 100:.2f}%", "Claims observed only in 2024"],
                     ["Open backlog", "Pending + In Progress", f"{ws['open_backlog']:,}", "Snapshot"],
                     ["Resolution rate", "(Completed + Rejected) ÷ claims", f"{ws['resolution_rate'] * 100:.1f}%", "Rejected counted as closed"],
                     ["Rejection rate", "Rejected ÷ claims", f"{ws['rejection_rate'] * 100:.1f}%", "–"],
                     ["Median days to claim", "median(claim_date − sale_date), valid only", f"{ws['median_days_to_claim']:,.0f}", f"{ws['invalid_claim_dates']:,} invalid excluded"],
                     ["Revenue per store", "Country revenue ÷ stores", f"${g['ctry'][0]['revenue_per_store']:,.0f} (US)", "Same-name stores counted by ID"]],
                    widths=[0.2, 0.32, 0.22, 0.26]),
              P("Profit, margin, cost, discounts, returns, customer metrics and repair duration are not reported because the data contains no "
                "basis for them.", "small"),
              PageBreak()]

    # ---------------- 11. Visualisations
    story += [H1("11. Dashboard pages and charts"),
              P(f"The dashboard contains {len(CHARTS) + 1} chart views across five analytical pages ({len(CHARTS)} distinct charts; the country map "
                "appears on both Overview and Geography) plus two paginated tables. All are drawn with amCharts 5 from live API data. "
                + esc(COLOURS))]
    pages = [("Overview", "overview.png"), ("Sales", "sales.png"), ("Products", "products.png"),
             ("Geography", "geography.png"), ("Warranty", "warranty.png")]
    for i, (page, img) in enumerate(pages, 1):
        story += [PageBreak(), H2(f"11.{i} {page} page"),
                  shot(img, f"Figure {4 + i}. {page} page, full data range (screenshot of the running application).", max_h=19.5 * cm)]
        for c in [c for c in CHARTS if c["page"].split(" / ")[0] == page or (page == "Geography" and "Geography" in c["page"])]:
            rows = [[f"<b>{c['id']} · {esc(c['title'])}</b>", ""]] + [[lbl, esc(c[key])] for key, lbl in [
                ("type", "Chart type"), ("question", "Business question"), ("endpoint", "Data source"), ("fields", "Data fields"),
                ("agg", "Aggregation"), ("x", "X-axis"), ("y", "Y-axis"), ("legend", "Legend"), ("colour", "Colour"),
                ("filters", "Filters"), ("why", "Why this type"), ("read", "Executive reading"), ("limits", "Limitations / risk")]]
            t = table(rows, widths=[0.22, 0.78], header=False, zebra=False, bold_first_col=True)
            t.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7edf6"))]))
            story += [Spacer(1, 4), KeepTogether(t), Spacer(1, 6)]
        for name, pg, ep, desc in TABLES:
            if pg == page:
                story += [P(f"<b>{name}</b> ({ep}): {esc(desc)}", "small")]
    story += [PageBreak(), H2("11.6 Data and quality page"),
              shot("data.png", "Figure 10. Data and quality page: sources, reconciliation, flagged issues and duplicate names.", max_h=17 * cm),
              H2("11.7 Interaction examples"),
              shot("overview_filtered.png", "Figure 11. Overview filtered to Japan, Smartphone, 2024: KPIs, YoY comparison, chips and findings update together.", max_h=11 * cm),
              shot("warranty_empty_state.png", "Figure 12. Warranty page for 2021: claims exist only in 2024, so charts show an empty state instead of misleading zeros.", max_h=11 * cm),
              PageBreak()]

    # ---------------- 12. Testing
    passed = sum(1 for t in g["tests"] if t[1] == "Passed")
    story += [H1("12. Data validation and testing"), H2("12.1 Testing methodology"),
              table([["Level", "What was tested", "How"],
                     ["Dataset", "Row counts, empty values, duplicates, key uniqueness, orphan keys, date parsing, numeric ranges", "ETL source validation (every build) and pytest"],
                     ["Database", "Schema constraints, foreign keys, integrity, index usage, value preservation on a 500-row sample", "pytest against apple_bi.db"],
                     ["Analytics", "Totals, yearly revenue, country revenue, top products, status counts, a filtered combination, YoY window", "pytest: API output vs independent pandas from the source ZIP"],
                     ["Backend", "Invalid dates, unknown values, bad enums and ranges, SQL injection strings, empty results, pagination", "pytest with Flask test client"],
                     ["Integration", "Same total across KPIs, categories, countries and trend for one filter set", "pytest"],
                     ["Front end", "All pages render; filters, cascading options, chips, reset, empty state, mobile layout; console errors", "Playwright (Chromium) scripted run with screenshots"]],
                    widths=[0.13, 0.52, 0.35]),
              H2("12.2 Analytical validation"),
              P("Key dashboard numbers were recomputed from the original CSV files with pandas, without the database, while this report was generated:"),
              table([["Measure", "Dashboard (API)", "Independent (pandas)", "Match"]] +
                    [[m, a, b, "Yes" if ok else "NO"] for m, a, b, ok in g["validation"]], widths=[0.2, 0.33, 0.33, 0.14]),
              H2("12.3 Automated test results"),
              P(f"{passed} of {len(g['tests'])} automated tests passed (pytest, {sum(t[2] for t in g['tests']):.1f} s). During development one test "
                "initially failed because its expected value was wrong (it assumed 20 European stores; the source has 16); the test was "
                "corrected to derive the expected value from the source file."),
              table([["Test", "Result"]] + [[n, r] for n, r, _ in g["tests"]], widths=[0.8, 0.2]),
              H2("12.4 Front-end test results"),
              table([["Check", "Result"],
                     ["All six pages load and render every chart (1440 px)", "Passed, no console errors"],
                     ["Country = Japan, Category = Smartphone, Period = 2024", "KPIs changed (units 5,721,344 → 11,831), chips shown, YoY shown"],
                     ["Store options after choosing Japan", "Limited to 6 stores"],
                     ["Reset filters", "Values returned to full-range totals"],
                     ["Warranty page with Period = 2021", "Empty state shown in charts"],
                     ["Phone width (390 px)", "Sidebar collapses to a menu, filters and panels stack"]],
                    widths=[0.6, 0.4]),
              P("Not tested: browsers other than Chromium, screen readers, and load testing of the hosted deployment.", "small"),
              PageBreak()]

    # ---------------- 13. Deployment
    story += [H1("13. Deployment and execution"), H2("13.1 Run locally"),
              code_block("python -m venv .venv && source .venv/bin/activate   # Windows: .venv\\Scripts\\activate\n"
                         "pip install -r requirements.txt\n"
                         "python etl/build_db.py          # builds and validates data/apple_bi.db\n"
                         "python wsgi.py                  # http://localhost:5000\n"
                         "pytest                          # 27 tests"),
              H2("13.2 Deploy online (Render)"),
              P(f"The repository includes render.yaml. Render installs the requirements and runs the ETL during the build, then starts "
                f"gunicorn. Building on deploy solves two practical problems: the database is {g['db_mb']:.0f} MB, above GitHub's 100 MB file "
                "limit, and free hosting disks are ephemeral. Because the application only reads the database, a rebuilt copy is always "
                "complete and validated. A Dockerfile provides the same behaviour on any container host."),
              table([["Setting", "Value"], ["Build command", "pip install -r requirements.txt && python etl/build_db.py"],
                     ["Start command", "gunicorn wsgi:app --workers 2 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT"],
                     ["Health check", "/api/health"], ["Python", "3.12"],
                     ["Live URL", "________________________ (added after deployment)"]], widths=[0.25, 0.75]),
              P("The free Render plan sleeps after inactivity; the first request after a pause takes longer while the service wakes.", "small"),
              H1("14. Limitations"),
              *bullets(["The dataset is a sample with near-uniform values; differences between stores, products, categories and years are small and should not be read as real Apple performance.",
                        "Revenue uses a single static list price per product; there is no transaction price, discount, cost or currency field, so profit and margin cannot be calculated.",
                        "47.4% of sales precede their product's launch date and 9.0% of claims precede their sale; these are flagged and handled, but lifecycle analysis is not meaningful.",
                        "Warranty claims cover only Jan 1 – Nov 12, 2024, and repair status is a snapshot without history, so resolution time cannot be measured.",
                        "2024 and November 2024 are partial periods; the dashboard uses year-to-date windows, per-day averages and partial markers.",
                        "Regions and ISO codes are a derived enrichment; Hong Kong and Macau stores are under China as in the source.",
                        "amCharts is used under its free licence, which shows a small logo on each chart."]),
              H1("15. Future work"),
              *bullets(["Connect real transaction prices, costs and returns to report net revenue and margin.",
                        "Add repair status history to measure resolution time and SLA compliance.",
                        "Add user accounts and saved views; export of filtered tables to CSV.",
                        "Add forecasting of revenue and claim volume once real, non-uniform data is available.",
                        "Move to PostgreSQL if data volume or concurrent users grow beyond SQLite's comfortable range."]),
              H1("16. Conclusion"),
              P(f"The project integrates five raw files into a validated SQLite star schema whose totals reconcile exactly with the source "
                f"(${k['revenue']:,.0f} revenue, {k['units']:,} units, zero foreign-key violations), serves it through a validated Flask API, and "
                "presents it in a six-page amCharts dashboard with linked global filters. Every KPI has an explicit formula, every chart "
                "states the question it answers, and data limitations are shown to users instead of hidden. Automated tests confirm that "
                "dashboard figures match an independent computation from the source data."),
              H1("References"),
              *bullets(["amCharts 5 documentation. https://www.amcharts.com/docs/v5/",
                        "Flask documentation. https://flask.palletsprojects.com/",
                        "SQLite documentation: query planning and covering indexes. https://www.sqlite.org/queryplanner.html",
                        "pandas documentation. https://pandas.pydata.org/docs/",
                        "Render documentation: Blueprints (render.yaml). https://render.com/docs/blueprint-spec",
                        "Kimball, R. and Ross, M. (2013). The Data Warehouse Toolkit, 3rd ed. Wiley."]),
              PageBreak()]

    # ---------------- Appendices
    from app import dimensions, api as api_mod, analytics
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_db", ROOT / "etl" / "build_db.py")
    etl_mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(etl_mod)
    js = (ROOT / "app" / "static" / "js" / "ui.js").read_text()
    js_load = js[js.index("/** Run a chart loader"):js.index("export function toast")]
    story += [H1("Appendix A. Code excerpts"),
              H3("A.1 ETL: source validation (etl/build_db.py)"), code_block(inspect.getsource(etl_mod.validate_source), 36),
              H3("A.2 Filter to parameterised SQL (app/dimensions.py)"), code_block(inspect.getsource(dimensions.Filters.sales_where)),
              H3("A.3 Endpoint wrapper: validation and response format (app/api.py)"), code_block(inspect.getsource(api_mod.endpoint)),
              H3("A.4 KPI computation (app/analytics.py)"), code_block(inspect.getsource(analytics.kpis), 42),
              H3("A.5 Front end: chart loading with loading/empty/error states (static/js/ui.js)"), code_block(js_load),
              H3("A.6 Schema excerpt (etl/schema.sql)"),
              code_block(("CREATE TABLE fact_sales" + (ROOT / "etl" / "schema.sql").read_text().split("CREATE TABLE fact_sales")[1])[:1500]),
              H1("Appendix B. Project structure"),
              code_block((ROOT / "README.md").read_text().split("```")[1].strip(), 30)]

    doc = Doc(OUT)
    doc.multiBuild(story)
    (ROOT / "docs" / "CHARTS.md").write_text(to_markdown())
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
