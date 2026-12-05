"""Automated tests for the Apple BI Dashboard.

Every analytical figure is re-computed independently with pandas from the ORIGINAL CSV files in
the source ZIP and compared with what the API returns. Run:  pytest -q
"""
from __future__ import annotations

import sqlite3
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from app import create_app

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "apple_bi.db"
ZIP = ROOT / "data" / "raw" / "apple_retail_dataset.zip"


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="session")
def src():
    """Independent reference data built straight from the source CSVs (not from the database)."""
    with zipfile.ZipFile(ZIP) as z:
        r = {n[:-4]: pd.read_csv(z.open(n), dtype=str) for n in z.namelist()}
    s = r["sales"].copy()
    s["quantity"] = s["quantity"].astype(int)
    s["date"] = pd.to_datetime(s["sale_date"], format="%d-%m-%Y")
    p = r["products"].copy()
    p["Price"] = p["Price"].astype(float)
    s = s.merge(p, left_on="product_id", right_on="Product_ID").merge(
        r["stores"], left_on="store_id", right_on="Store_ID").merge(
        r["category"], left_on="Category_ID", right_on="category_id")
    s["revenue"] = s["quantity"] * s["Price"]
    w = r["warranty"].copy()
    w["claim_date"] = pd.to_datetime(w["claim_date"])
    w = w.merge(s[["sale_id", "date", "Country", "Store_ID", "Product_ID", "category_id"]], on="sale_id")
    return {"raw": r, "sales": s, "warranty": w}


@pytest.fixture(scope="session")
def client():
    app = create_app(DB)
    app.testing = True
    return app.test_client()


def api(client, path, **params):
    r = client.get(f"/api/{path}", query_string=params)
    assert r.status_code == 200, r.get_json()
    return r.get_json()["data"]


# ------------------------------------------------------------------ dataset / ETL
def test_row_counts_match_source(src):
    con = sqlite3.connect(DB)
    for table, name in [("fact_sales", "sales"), ("fact_warranty", "warranty"), ("dim_product", "products"),
                        ("dim_store", "stores"), ("dim_category", "category")]:
        assert con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == len(src["raw"][name])


def test_no_foreign_key_violations_and_integrity():
    con = sqlite3.connect(DB)
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_dates_converted_to_iso():
    con = sqlite3.connect(DB)
    bad = con.execute("SELECT COUNT(*) FROM fact_sales WHERE sale_date NOT GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'").fetchone()[0]
    assert bad == 0
    assert con.execute("SELECT MIN(sale_date), MAX(sale_date) FROM fact_sales").fetchone() == ("2020-01-01", "2024-11-12")


def test_source_values_preserved(src):
    """A sample of sales rows must match the source exactly after the date-format change."""
    con = sqlite3.connect(DB)
    sample = src["raw"]["sales"].sample(500, random_state=7)
    db = pd.read_sql("SELECT f.sale_id, f.sale_date, s.store_id, p.product_id, f.quantity FROM fact_sales f "
                     "JOIN dim_store s USING(store_key) JOIN dim_product p USING(product_key)", con).set_index("sale_id")
    for _, row in sample.iterrows():
        d = db.loc[row.sale_id]
        dd, mm, yy = row.sale_date.split("-")
        assert (d.sale_date, d.store_id, d.product_id, d.quantity) == (f"{yy}-{mm}-{dd}", row.store_id, row.product_id, int(row.quantity))


def test_quality_flags_match_audit(src):
    con = sqlite3.connect(DB)
    s = src["sales"]
    assert con.execute("SELECT SUM(is_pre_launch_sale) FROM fact_sales").fetchone()[0] == \
        int((s["date"] < pd.to_datetime(s["Launch_Date"])).sum()) == 493_143
    assert con.execute("SELECT SUM(is_invalid_claim_date) FROM fact_warranty").fetchone()[0] == 2_687


def test_warranty_is_one_claim_per_sale():
    con = sqlite3.connect(DB)
    assert con.execute("SELECT COUNT(*) - COUNT(DISTINCT sale_key) FROM fact_warranty").fetchone()[0] == 0


def test_queries_use_indexes():
    con = sqlite3.connect(DB)
    plan = " ".join(r[3] for r in con.execute(
        "EXPLAIN QUERY PLAN SELECT sale_date, SUM(revenue) FROM fact_sales WHERE store_key IN (1,2) GROUP BY sale_date"))
    assert "COVERING INDEX" in plan


# ------------------------------------------------------------------ analytical validation
def test_total_kpis(client, src):
    k = api(client, "kpis")
    s = src["sales"]
    assert k["revenue"] == pytest.approx(s["revenue"].sum())
    assert k["units"] == s["quantity"].sum() == 5_721_344
    assert k["transactions"] == len(s) == 1_040_200
    assert k["claims"] == 30_000
    assert k["claim_rate"] == pytest.approx(30_000 / 1_040_200)


def test_revenue_by_year(client, src):
    rows = {r["period"]: r["revenue"] for r in api(client, "sales/trend", grain="year")}
    ref = src["sales"].groupby(src["sales"]["date"].dt.year)["revenue"].sum()
    for y, v in ref.items():
        assert rows[str(y)] == pytest.approx(v)


def test_revenue_by_country(client, src):
    rows = {r["country"]: r["revenue"] for r in api(client, "geo/countries")}
    for c, v in src["sales"].groupby("Country")["revenue"].sum().items():
        assert rows[c] == pytest.approx(v)


def test_top_products(client, src):
    rows = api(client, "products/ranking", metric="revenue", limit=5)
    ref = src["sales"].groupby("Product_ID")["revenue"].sum().sort_values(ascending=False).head(5)
    assert [r["id"] for r in rows] == list(ref.index)


def test_warranty_status_counts(client, src):
    d = api(client, "warranty/summary")
    ref = src["warranty"]["repair_status"].value_counts()
    assert {x["status"]: x["claims"] for x in d["status"]} == ref.to_dict()


def test_filtered_combination(client, src):
    """Country + category + date filter, compared with pandas."""
    k = api(client, "kpis", start="2024-01-01", end="2024-11-12", country="Japan", category="CAT-4")
    s = src["sales"]
    m = s[(s["date"] >= "2024-01-01") & (s["date"] <= "2024-11-12") & (s["Country"] == "Japan") & (s["category_id"] == "CAT-4")]
    assert (k["units"], k["transactions"]) == (m["quantity"].sum(), len(m))
    assert k["revenue"] == pytest.approx(m["revenue"].sum())
    w = src["warranty"]
    wm = w[(w["claim_date"] >= "2024-01-01") & (w["claim_date"] <= "2024-11-12") & (w["Country"] == "Japan") & (w["category_id"] == "CAT-4")]
    assert k["claims"] == len(wm)


def test_year_on_year_comparison(client, src):
    k = api(client, "kpis", start="2024-01-01", end="2024-11-12")
    s = src["sales"]
    prev = s[(s["date"] >= "2023-01-01") & (s["date"] <= "2023-11-12")]["revenue"].sum()
    assert k["comparison"]["revenue"] == pytest.approx(prev)


def test_endpoints_agree(client, src):
    """The same total must appear identically in every breakdown (no double counting from joins)."""
    params = {"region": "Europe", "start": "2022-03-01", "end": "2023-08-31"}
    total = api(client, "kpis", **params)["revenue"]
    assert sum(r["revenue"] for r in api(client, "products/categories", **params)) == pytest.approx(total)
    assert sum(r["revenue"] for r in api(client, "geo/countries", **params)) == pytest.approx(total)
    assert sum(r["revenue"] for r in api(client, "sales/trend", grain="month", **params)) == pytest.approx(total)
    europe = {"United Kingdom", "France", "Germany", "Italy", "Austria", "Spain", "Netherlands"}
    expected = int(src["raw"]["stores"]["Country"].isin(europe).sum())
    assert api(client, "geo/stores", per_page=100, **params)["total"] == expected == 16


def test_days_to_claim_excludes_invalid(client):
    d = api(client, "warranty/days-to-claim")
    assert d["excluded_invalid"] == 2_687
    assert sum(b["claims"] for b in d["bins"]) == 30_000 - 2_687


# ------------------------------------------------------------------ API behaviour
@pytest.mark.parametrize("qs,msg", [
    ("start=2024-13-01", "valid calendar date"),
    ("start=yesterday", "YYYY-MM-DD"),
    ("start=2024-05-01&end=2024-01-01", "on or before"),
    ("country=Atlantis", "Unknown country"),
    ("category=CAT-99", "Unknown category"),
])
def test_invalid_parameters_return_400(client, qs, msg):
    r = client.get(f"/api/kpis?{qs}")
    assert r.status_code == 400 and msg in r.get_json()["error"]["message"]


def test_invalid_enum_and_range(client):
    assert client.get("/api/sales/trend?grain=decade").status_code == 400
    assert client.get("/api/products/ranking?limit=0").status_code == 400
    assert client.get("/api/products/table?per_page=abc").status_code == 400


def test_sql_injection_is_rejected(client):
    for payload in ["Japan' OR '1'='1", "Japan'); DROP TABLE fact_sales;--"]:
        assert client.get("/api/kpis", query_string={"country": payload}).status_code == 400
    r = client.get("/api/products/table", query_string={"sort": "revenue; DROP TABLE x"})
    assert r.status_code == 200  # unknown sort keys fall back to revenue; never reach SQL
    assert api(client, "health")["sales_rows"] == 1_040_200


def test_empty_result_is_graceful(client):
    """Warranty claims exist only in 2024, so 2021 returns an empty, well-formed payload."""
    d = api(client, "warranty/summary", start="2021-01-01", end="2021-12-31")
    assert d["claims"] == 0 and d["resolution_rate"] is None
    assert api(client, "warranty/trend", start="2021-01-01", end="2021-12-31") == []


def test_store_outside_region_gives_empty(client):
    k = api(client, "kpis", region="Europe", store="ST-1")  # ST-1 is in New York
    assert k["transactions"] == 0 and k["revenue"] == 0


def test_pagination(client):
    p1 = api(client, "products/table", per_page=10, page=1)
    p9 = api(client, "products/table", per_page=10, page=9)
    assert p1["pages"] == 9 and len(p9["rows"]) == 9
    assert {r["id"] for r in p1["rows"]}.isdisjoint({r["id"] for r in p9["rows"]})


def test_meta_and_page(client):
    m = api(client, "meta")
    assert len(m["stores"]) == 75 and len(m["products"]) == 89 and len(m["countries"]) == 19
    r = client.get("/")
    assert r.status_code == 200 and b"amcharts5.bundle.js" in r.data
