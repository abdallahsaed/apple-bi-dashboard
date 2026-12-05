"""
Apple BI Dashboard - ETL pipeline.

Builds data/apple_bi.db from the untouched source archive data/raw/apple_retail_dataset.zip.

Steps
  1. Extract   - read the five CSV files straight from the ZIP (the archive is never modified).
  2. Validate  - check the source: row counts, nulls, key uniqueness, referential integrity.
  3. Transform - rename columns to snake_case, parse dates to ISO, derive revenue and quality flags,
                 add the derived region lookup and the date dimension.
  4. Load      - create the schema (PK, FK, CHECK, UNIQUE), bulk insert, create indexes.
  5. Reconcile - compare database totals against the source; write data/etl_report.json.

Run:  python etl/build_db.py            (about 30-60 s)
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ZIP = ROOT / "data" / "raw" / "apple_retail_dataset.zip"
DB_PATH = ROOT / "data" / "apple_bi.db"
REPORT_PATH = ROOT / "data" / "etl_report.json"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

EXPECTED_FILES = {"sales.csv", "stores.csv", "products.csv", "category.csv", "warranty.csv"}
REPAIR_STATUSES = ("Pending", "In Progress", "Completed", "Rejected")

# Derived enrichment (NOT source data): country -> ISO code and business region.
# Documented in docs/DATA_DICTIONARY.md. Hong Kong and Macau stores are listed under
# "China" in the source, so they inherit CN here.
COUNTRY_LOOKUP = {
    "United States": ("US", "Americas"), "Canada": ("CA", "Americas"),
    "Mexico": ("MX", "Americas"), "Colombia": ("CO", "Americas"),
    "United Kingdom": ("GB", "Europe"), "France": ("FR", "Europe"),
    "Germany": ("DE", "Europe"), "Italy": ("IT", "Europe"), "Austria": ("AT", "Europe"),
    "Spain": ("ES", "Europe"), "Netherlands": ("NL", "Europe"),
    "China": ("CN", "Asia-Pacific"), "Japan": ("JP", "Asia-Pacific"),
    "Australia": ("AU", "Asia-Pacific"), "Thailand": ("TH", "Asia-Pacific"),
    "Singapore": ("SG", "Asia-Pacific"), "South Korea": ("KR", "Asia-Pacific"),
    "Taiwan": ("TW", "Asia-Pacific"), "UAE": ("AE", "Middle East"),
}


def log(msg: str) -> None:
    print(f"[etl] {msg}", flush=True)


# --------------------------------------------------------------------------- 1. Extract
def extract(zip_path: Path) -> dict[str, pd.DataFrame]:
    if not zip_path.exists():
        sys.exit(f"Source archive not found: {zip_path}")
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        missing = EXPECTED_FILES - names
        if missing:
            sys.exit(f"Archive is missing files: {sorted(missing)}")
        frames = {}
        for name in sorted(EXPECTED_FILES):
            with zf.open(name) as fh:
                # dtype=str keeps IDs and dates exactly as written; types are cast explicitly later.
                frames[name.removesuffix(".csv")] = pd.read_csv(fh, dtype=str, encoding="utf-8",
                                                                keep_default_na=False)
    log("extracted " + ", ".join(f"{k}={len(v):,}" for k, v in frames.items()))
    return frames


# --------------------------------------------------------------------------- 2. Validate source
def validate_source(f: dict[str, pd.DataFrame]) -> dict:
    checks = {}
    pks = {"sales": "sale_id", "stores": "Store_ID", "products": "Product_ID",
           "category": "category_id", "warranty": "claim_id"}
    for name, df in f.items():
        checks[name] = {
            "rows": len(df), "columns": list(df.columns),
            "empty_values": int((df == "").sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()),
            "pk_unique": bool(df[pks[name]].is_unique),
        }
    s, st, p, c, w = f["sales"], f["stores"], f["products"], f["category"], f["warranty"]
    checks["orphans"] = {
        "sales.store_id": int((~s.store_id.isin(st.Store_ID)).sum()),
        "sales.product_id": int((~s.product_id.isin(p.Product_ID)).sum()),
        "products.Category_ID": int((~p.Category_ID.isin(c.category_id)).sum()),
        "warranty.sale_id": int((~w.sale_id.isin(s.sale_id)).sum()),
    }
    checks["warranty_sale_id_unique"] = bool(w.sale_id.is_unique)
    problems = [k for k, v in checks.items() if isinstance(v, dict) and
                (v.get("empty_values") or v.get("duplicate_rows") or v.get("pk_unique") is False)]
    problems += [k for k, v in checks["orphans"].items() if v]
    if not checks["warranty_sale_id_unique"]:
        problems.append("warranty.sale_id not unique")
    if problems:
        sys.exit(f"Source validation failed: {problems}")
    log("source validation passed (no empty values, duplicates or orphan keys)")
    return checks


# --------------------------------------------------------------------------- 3. Transform
def transform(f: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    cat = f["category"].rename(columns=str.lower).copy()
    cat.insert(0, "category_key", range(1, len(cat) + 1))

    prod = f["products"].rename(columns=str.lower).copy()
    prod["launch_date"] = pd.to_datetime(prod["launch_date"], format="%Y-%m-%d").dt.strftime("%Y-%m-%d")
    prod["price"] = prod["price"].astype(float)
    prod = prod.merge(cat[["category_id", "category_key"]], on="category_id", how="left")
    dup_names = prod["product_name"].duplicated(keep=False)
    prod["display_name"] = prod["product_name"].where(~dup_names,
                                                      prod["product_name"] + " (" + prod["product_id"] + ")")
    prod.insert(0, "product_key", range(1, len(prod) + 1))

    country = pd.DataFrame([(k, *v) for k, v in COUNTRY_LOOKUP.items()],
                           columns=["country", "iso2", "region"])
    store = f["stores"].rename(columns=str.lower).copy()
    unknown = set(store["country"]) - set(country["country"])
    if unknown:
        sys.exit(f"Countries without region mapping: {unknown}")
    dup_store = store["store_name"].duplicated(keep=False)
    store["display_name"] = store["store_name"].where(~dup_store,
                                                      store["store_name"] + " (" + store["store_id"] + ")")
    store.insert(0, "store_key", range(1, len(store) + 1))

    sales = f["sales"].copy()
    sales["sale_date"] = pd.to_datetime(sales["sale_date"], format="%d-%m-%Y").dt.strftime("%Y-%m-%d")
    sales["quantity"] = sales["quantity"].astype(int)
    sales = (sales.merge(store[["store_id", "store_key"]], on="store_id", how="left")
                  .merge(prod[["product_id", "product_key", "price", "launch_date"]], on="product_id", how="left"))
    sales["unit_price"] = sales["price"]
    sales["revenue"] = sales["quantity"] * sales["unit_price"]
    sales["is_pre_launch_sale"] = (sales["sale_date"] < sales["launch_date"]).astype(int)
    sales.insert(0, "sale_key", range(1, len(sales) + 1))
    sales = sales[["sale_key", "sale_id", "sale_date", "store_key", "product_key",
                   "quantity", "unit_price", "revenue", "is_pre_launch_sale"]]

    war = f["warranty"].copy()
    war["claim_date"] = pd.to_datetime(war["claim_date"], format="%Y-%m-%d").dt.strftime("%Y-%m-%d")
    war = war.merge(sales[["sale_id", "sale_key", "sale_date"]], on="sale_id", how="left")
    war["days_to_claim"] = (pd.to_datetime(war["claim_date"]) - pd.to_datetime(war["sale_date"])).dt.days
    war["is_invalid_claim_date"] = (war["days_to_claim"] < 0).astype(int)
    war["is_within_1yr"] = ((war["days_to_claim"] >= 0) & (war["days_to_claim"] <= 365)).astype(int)
    war.insert(0, "claim_key", range(1, len(war) + 1))
    war = war[["claim_key", "claim_id", "claim_date", "sale_key", "repair_status",
               "days_to_claim", "is_invalid_claim_date", "is_within_1yr"]]

    # Date dimension: calendar years fully covered by the data (generated, not sourced).
    start = date(int(sales["sale_date"].min()[:4]), 1, 1)
    end = date(int(max(sales["sale_date"].max(), war["claim_date"].max())[:4]), 12, 31)
    days = [start + timedelta(d) for d in range((end - start).days + 1)]
    last_data_day = max(sales["sale_date"].max(), war["claim_date"].max())
    dim_date = pd.DataFrame({
        "date": [d.isoformat() for d in days],
        "year": [d.year for d in days],
        "quarter": [(d.month - 1) // 3 + 1 for d in days],
        "month": [d.month for d in days],
        "month_name": [d.strftime("%b") for d in days],
        "day": [d.day for d in days],
        "weekday": [d.isoweekday() for d in days],
        "weekday_name": [d.strftime("%a") for d in days],
        "year_month": [d.strftime("%Y-%m") for d in days],
        "has_data": [int(d.isoformat() <= last_data_day) for d in days],
    })

    log(f"transformed: {int(sales.is_pre_launch_sale.sum()):,} pre-launch sales flagged, "
        f"{int(war.is_invalid_claim_date.sum()):,} pre-sale claims flagged")
    return {"dim_category": cat[["category_key", "category_id", "category_name"]],
            "ref_country": country,
            "dim_store": store[["store_key", "store_id", "store_name", "display_name", "city", "country"]],
            "dim_product": prod[["product_key", "product_id", "product_name", "display_name",
                                 "category_key", "launch_date", "price"]],
            "dim_date": dim_date, "fact_sales": sales, "fact_warranty": war}


# --------------------------------------------------------------------------- 4. Load
LOAD_ORDER = ["dim_date", "dim_category", "ref_country", "dim_store", "dim_product",
              "fact_sales", "fact_warranty"]


def load(tables: dict[str, pd.DataFrame], db_path: Path) -> None:
    tmp = db_path.with_suffix(".db.tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = OFF")
    con.execute("PRAGMA synchronous = OFF")
    con.executescript(SCHEMA_PATH.read_text())
    for name in LOAD_ORDER:
        df = tables[name]
        cols = ",".join(df.columns)
        marks = ",".join("?" * len(df.columns))
        con.executemany(f"INSERT INTO {name} ({cols}) VALUES ({marks})",
                        df.itertuples(index=False, name=None))
        log(f"loaded {name}: {len(df):,} rows")
    con.commit()
    con.executescript(Path(__file__).with_name("indexes.sql").read_text())
    con.execute("ANALYZE")
    con.commit()
    con.close()
    db_path.unlink(missing_ok=True)
    tmp.replace(db_path)


# --------------------------------------------------------------------------- 5. Reconcile
def reconcile(f: dict[str, pd.DataFrame], db_path: Path, source_checks: dict, seconds: float) -> dict:
    con = sqlite3.connect(db_path)
    q = lambda sql: con.execute(sql).fetchone()[0]
    src_units = int(f["sales"]["quantity"].astype(int).sum())
    price = f["products"].set_index("Product_ID")["Price"].astype(float)
    src_revenue = float((f["sales"]["quantity"].astype(int) * f["sales"]["product_id"].map(price)).sum())
    results = {
        "row_counts": {
            "fact_sales": [len(f["sales"]), q("SELECT COUNT(*) FROM fact_sales")],
            "fact_warranty": [len(f["warranty"]), q("SELECT COUNT(*) FROM fact_warranty")],
            "dim_product": [len(f["products"]), q("SELECT COUNT(*) FROM dim_product")],
            "dim_store": [len(f["stores"]), q("SELECT COUNT(*) FROM dim_store")],
            "dim_category": [len(f["category"]), q("SELECT COUNT(*) FROM dim_category")],
        },
        "total_units": [src_units, q("SELECT SUM(quantity) FROM fact_sales")],
        "total_revenue": [src_revenue, q("SELECT SUM(revenue) FROM fact_sales")],
        "foreign_key_violations": len(con.execute("PRAGMA foreign_key_check").fetchall()),
        "integrity_check": q("PRAGMA integrity_check"),
    }
    ok = (all(a == b for a, b in results["row_counts"].values())
          and results["total_units"][0] == results["total_units"][1]
          and abs(results["total_revenue"][0] - results["total_revenue"][1]) < 0.01
          and results["foreign_key_violations"] == 0 and results["integrity_check"] == "ok")
    flags = {
        "pre_launch_sales": q("SELECT SUM(is_pre_launch_sale) FROM fact_sales"),
        "pre_sale_claims": q("SELECT SUM(is_invalid_claim_date) FROM fact_warranty"),
        "claims_over_1yr": q("SELECT COUNT(*) FROM fact_warranty WHERE days_to_claim > 365"),
        "duplicate_store_names": q("SELECT COUNT(*) FROM dim_store WHERE display_name <> store_name"),
        "duplicate_product_names": q("SELECT COUNT(*) FROM dim_product WHERE display_name <> product_name"),
    }
    con.close()
    report = {"status": "passed" if ok else "FAILED", "built_seconds": round(seconds, 1),
              "source_archive": SOURCE_ZIP.name, "source_checks": source_checks,
              "reconciliation": results, "quality_flags": flags,
              "db_size_mb": round(db_path.stat().st_size / 1e6, 1)}
    REPORT_PATH.write_text(json.dumps(report, indent=2))
    log(f"reconciliation {report['status']}: units {results['total_units']}, "
        f"revenue {results['total_revenue'][1]:,.0f}, FK violations {results['foreign_key_violations']}")
    if not ok:
        sys.exit("Reconciliation failed - see data/etl_report.json")
    return report


def main() -> None:
    t0 = time.time()
    frames = extract(SOURCE_ZIP)
    checks = validate_source(frames)
    tables = transform(frames)
    load(tables, DB_PATH)
    report = reconcile(frames, DB_PATH, checks, time.time() - t0)
    log(f"done in {report['built_seconds']} s -> {DB_PATH.relative_to(ROOT)} ({report['db_size_mb']} MB)")


if __name__ == "__main__":
    main()
