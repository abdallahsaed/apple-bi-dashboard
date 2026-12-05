"""Analytics layer: every KPI and chart dataset is computed here.

Design:
- Three cached base aggregations hit the 1M-row fact table: sales by day, sales by product and
  sales by store. Every sales chart is a roll-up of one of them, so a figure shown in two places
  always comes from the same query and cannot disagree.
- Warranty volume metrics filter on claim_date; the claim rate is a sales-cohort metric
  (share of sales in the period that have a claim). Both are documented in docs/KPI_DEFINITIONS.md.
- Revenue = quantity x list price (no transaction price exists in the source).
"""
from __future__ import annotations

import sqlite3
from collections import OrderedDict, defaultdict
from datetime import date, timedelta
from threading import Lock

from .dimensions import Dimensions, Filters, REPAIR_STATUSES

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# --------------------------------------------------------------------------- small LRU cache
class _LRU:
    def __init__(self, size: int = 256):
        self.size, self.data, self.lock = size, OrderedDict(), Lock()

    def get_or_set(self, key, fn):
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]
        value = fn()
        with self.lock:
            self.data[key] = value
            if len(self.data) > self.size:
                self.data.popitem(last=False)
        return value


CACHE = _LRU()


def _div(a, b):
    return a / b if b else None


def _pct_change(cur, prev):
    return (cur - prev) / prev if prev else None


# --------------------------------------------------------------------------- base queries
def sales_by_day(con, f: Filters) -> dict[str, tuple[float, int, int]]:
    """date -> (revenue, units, transactions)."""
    def run():
        if f.is_empty:
            return {}
        where, params = f.sales_where()
        rows = con.execute(f"SELECT f.sale_date, SUM(f.revenue), SUM(f.quantity), COUNT(*) "
                           f"FROM fact_sales f WHERE {where} GROUP BY f.sale_date", params)
        return {d: (r, u, t) for d, r, u, t in rows}
    return CACHE.get_or_set(("day",) + f.cache_key(), run)


def _sales_by(con, f: Filters, key: str) -> dict[int, tuple[float, int, int]]:
    def run():
        if f.is_empty:
            return {}
        where, params = f.sales_where()
        rows = con.execute(f"SELECT f.{key}, SUM(f.revenue), SUM(f.quantity), COUNT(*) "
                           f"FROM fact_sales f WHERE {where} GROUP BY f.{key}", params)
        return {k: (r, u, t) for k, r, u, t in rows}
    return CACHE.get_or_set((key,) + f.cache_key(), run)


def sales_by_product(con, f):
    return _sales_by(con, f, "product_key")


def sales_by_store(con, f):
    return _sales_by(con, f, "store_key")


def claims_rows(con, f: Filters) -> list[tuple]:
    """Claims whose claim_date is in range and whose sale matches store/product filters.
    Rows: (claim_date, repair_status, days_to_claim, is_invalid, store_key, product_key)."""
    def run():
        if f.is_empty:
            return []
        where, params = f.sales_where(alias="f")
        where = where.replace("f.sale_date BETWEEN", "w.claim_date BETWEEN")
        if f.statuses:
            where += f" AND w.repair_status IN ({','.join('?' * len(f.statuses))})"
            params = params + list(f.statuses)
        return con.execute(
            "SELECT w.claim_date, w.repair_status, w.days_to_claim, w.is_invalid_claim_date, "
            "f.store_key, f.product_key FROM fact_warranty w JOIN fact_sales f ON f.sale_key = w.sale_key "
            f"WHERE {where}", params).fetchall()
    return CACHE.get_or_set(("claims",) + f.cache_key(), run)


def cohort_claims_by_product(con, f: Filters) -> dict[int, int]:
    """Claims attached to sales made in the period (sale_date filter) -> per product."""
    def run():
        if f.is_empty:
            return {}
        where, params = f.sales_where(alias="f")
        if f.statuses:
            where += f" AND w.repair_status IN ({','.join('?' * len(f.statuses))})"
            params = params + list(f.statuses)
        return dict(con.execute(
            "SELECT f.product_key, COUNT(*) FROM fact_warranty w JOIN fact_sales f ON f.sale_key = w.sale_key "
            f"WHERE {where} GROUP BY f.product_key", params).fetchall())
    return CACHE.get_or_set(("cohort",) + f.cache_key(), run)


# --------------------------------------------------------------------------- helpers
def _shift_year(d: str, years: int) -> str:
    x = date.fromisoformat(d)
    try:
        return x.replace(year=x.year + years).isoformat()
    except ValueError:  # 29 Feb
        return x.replace(year=x.year + years, day=28).isoformat()


def _totals(rows) -> tuple[float, int, int]:
    rev = sum(v[0] for v in rows)
    units = sum(v[1] for v in rows)
    tx = sum(v[2] for v in rows)
    return rev, units, tx


def _days_with_data(dims: Dimensions, f: Filters) -> int:
    s, e = max(f.start, dims.min_date), min(f.end, dims.max_date)
    if s > e:
        return 0
    return (date.fromisoformat(e) - date.fromisoformat(s)).days + 1


# --------------------------------------------------------------------------- KPIs
def kpis(con, dims: Dimensions, f: Filters) -> dict:
    by_store = sales_by_store(con, f)
    by_product = sales_by_product(con, f)
    rev, units, tx = _totals(by_store.values())
    days = _days_with_data(dims, f)

    prev = None
    p_start, p_end = _shift_year(f.start, -1), _shift_year(f.end, -1)
    if p_start >= dims.min_date and days:
        pf = Filters(p_start, p_end, f.store_keys, f.product_keys, None)
        prev = _totals(sales_by_store(con, pf).values())

    claims = claims_rows(con, f)
    cohort = sum(cohort_claims_by_product(con, f).values())
    return {
        "revenue": rev, "units": units, "transactions": tx,
        "avg_transaction_value": _div(rev, tx), "avg_units_per_transaction": _div(units, tx),
        "avg_selling_price": _div(rev, units), "avg_daily_revenue": _div(rev, days),
        "days": days,
        "active_stores": len(by_store),
        "countries": len({dims.stores[k]["country"] for k in by_store}),
        "products_sold": len(by_product),
        "comparison": None if prev is None else {
            "period": {"start": p_start, "end": p_end},
            "revenue": prev[0], "units": prev[1], "transactions": prev[2],
            "revenue_growth": _pct_change(rev, prev[0]), "units_growth": _pct_change(units, prev[1]),
            "transactions_growth": _pct_change(tx, prev[2]),
        },
        "claims": len(claims),
        "claim_rate": _div(cohort, tx),
    }


# --------------------------------------------------------------------------- time series
def trend(con, dims: Dimensions, f: Filters, grain: str) -> list[dict]:
    daily = sales_by_day(con, f)
    buckets: dict[str, list] = {}
    for d, (r, u, t) in sorted(daily.items()):
        x = date.fromisoformat(d)
        if grain == "day":
            key, start = d, d
        elif grain == "week":
            ws = x - timedelta(days=x.weekday())
            key, start = ws.isoformat(), ws.isoformat()
        elif grain == "month":
            key, start = d[:7], d[:7] + "-01"
        elif grain == "quarter":
            q = (x.month - 1) // 3 + 1
            key, start = f"{x.year}-Q{q}", date(x.year, 3 * q - 2, 1).isoformat()
        else:
            key, start = str(x.year), f"{x.year}-01-01"
        b = buckets.setdefault(key, [start, 0.0, 0, 0, 0])
        b[1] += r; b[2] += u; b[3] += t; b[4] += 1
    full = {"day": 1, "week": 7, "month": 28, "quarter": 90, "year": 365}[grain]
    return [{"period": k, "start": v[0], "revenue": v[1], "units": v[2], "transactions": v[3],
             "days": v[4], "avg_daily_revenue": v[1] / v[4], "partial": v[4] < full}
            for k, v in buckets.items()]


def ytd_by_year(con, dims: Dimensions, f: Filters) -> dict:
    """Cumulative revenue by month for each year (year-to-date comparison)."""
    monthly = defaultdict(float)
    for d, (r, _u, _t) in sales_by_day(con, f).items():
        monthly[(int(d[:4]), int(d[5:7]))] += r
    years = sorted({y for y, _ in monthly})
    series = []
    for y in years:
        cum, points = 0.0, []
        for m in range(1, 13):
            if (y, m) in monthly:
                cum += monthly[(y, m)]
                points.append({"month": MONTHS[m - 1], "cumulative_revenue": cum,
                               "revenue": monthly[(y, m)]})
        series.append({"year": y, "points": points,
                       "partial": f"{y}-12-31" > dims.max_date})
    return {"months": MONTHS, "series": series}


def weekday_month_heatmap(con, dims: Dimensions, f: Filters) -> list[dict]:
    """Average daily revenue for each weekday x month cell (normalises unequal day counts)."""
    acc = defaultdict(lambda: [0.0, 0])
    for d, (r, _u, _t) in sales_by_day(con, f).items():
        x = date.fromisoformat(d)
        cell = acc[(x.weekday(), x.month)]
        cell[0] += r; cell[1] += 1
    return [{"weekday": WEEKDAYS[w], "month": MONTHS[m - 1], "avg_daily_revenue": v[0] / v[1], "days": v[1]}
            for (w, m), v in sorted(acc.items())]


# --------------------------------------------------------------------------- products
def product_rows(con, dims: Dimensions, f: Filters) -> list[dict]:
    data = sales_by_product(con, f)
    total = sum(v[0] for v in data.values())
    out = []
    for k, (r, u, t) in data.items():
        p = dims.products[k]
        out.append({"id": p["product_id"], "name": p["display_name"], "category": p["category_name"],
                    "category_id": p["category_id"], "price": p["price"], "launch_date": p["launch_date"],
                    "revenue": r, "units": u, "transactions": t, "share": _div(r, total)})
    return out


def categories(con, dims: Dimensions, f: Filters) -> list[dict]:
    acc = {}
    for row in product_rows(con, dims, f):
        c = acc.setdefault(row["category_id"], {"id": row["category_id"], "name": row["category"],
                                                 "revenue": 0.0, "units": 0, "transactions": 0, "products": 0})
        c["revenue"] += row["revenue"]; c["units"] += row["units"]
        c["transactions"] += row["transactions"]; c["products"] += 1
    total = sum(c["revenue"] for c in acc.values())
    for c in acc.values():
        c["share"] = _div(c["revenue"], total)
        c["avg_selling_price"] = _div(c["revenue"], c["units"])
    return sorted(acc.values(), key=lambda c: -c["revenue"])


def paginate(rows: list[dict], sort: str, order: str, page: int, per_page: int, allowed: set[str]) -> dict:
    if sort not in allowed:
        sort = "revenue"
    rows = sorted(rows, key=lambda r: (r[sort] is None, r[sort]), reverse=(order == "desc"))
    total = len(rows)
    pages = max(1, -(-total // per_page))
    page = min(page, pages)
    return {"rows": rows[(page - 1) * per_page: page * per_page], "page": page, "per_page": per_page,
            "total": total, "pages": pages, "sort": sort, "order": order}


# --------------------------------------------------------------------------- geography
def store_rows(con, dims: Dimensions, f: Filters) -> list[dict]:
    data = sales_by_store(con, f)
    total = sum(v[0] for v in data.values())
    out = []
    for k, (r, u, t) in data.items():
        s = dims.stores[k]
        out.append({"id": s["store_id"], "name": s["display_name"], "city": s["city"],
                    "country": s["country"], "region": s["region"], "revenue": r, "units": u,
                    "transactions": t, "share": _div(r, total)})
    return out


def countries(con, dims: Dimensions, f: Filters) -> list[dict]:
    acc = {}
    for s in store_rows(con, dims, f):
        c = acc.setdefault(s["country"], {"country": s["country"], "region": s["region"],
                                          "iso2": next(x["iso2"] for x in dims.stores.values()
                                                       if x["country"] == s["country"]),
                                          "revenue": 0.0, "units": 0, "transactions": 0, "stores": 0})
        c["revenue"] += s["revenue"]; c["units"] += s["units"]
        c["transactions"] += s["transactions"]; c["stores"] += 1
    total = sum(c["revenue"] for c in acc.values())
    for c in acc.values():
        c["revenue_per_store"] = c["revenue"] / c["stores"]
        c["share"] = _div(c["revenue"], total)
    return sorted(acc.values(), key=lambda c: -c["revenue"])


def regions(con, dims: Dimensions, f: Filters) -> list[dict]:
    acc = {}
    for c in countries(con, dims, f):
        r = acc.setdefault(c["region"], {"region": c["region"], "revenue": 0.0, "units": 0,
                                         "stores": 0, "countries": 0})
        r["revenue"] += c["revenue"]; r["units"] += c["units"]
        r["stores"] += c["stores"]; r["countries"] += 1
    total = sum(r["revenue"] for r in acc.values())
    for r in acc.values():
        r["share"] = _div(r["revenue"], total)
        r["revenue_per_store"] = r["revenue"] / r["stores"]
    return sorted(acc.values(), key=lambda r: -r["revenue"])


# --------------------------------------------------------------------------- warranty
def warranty_summary(con, dims: Dimensions, f: Filters) -> dict:
    rows = claims_rows(con, f)
    n = len(rows)
    status = {s: 0 for s in REPAIR_STATUSES}
    for r in rows:
        status[r[1]] += 1
    valid_days = sorted(r[2] for r in rows if not r[3])
    median = None
    if valid_days:
        mid = len(valid_days) // 2
        median = valid_days[mid] if len(valid_days) % 2 else (valid_days[mid - 1] + valid_days[mid]) / 2
    _rev, _u, tx = _totals(sales_by_store(con, f).values())
    cohort = sum(cohort_claims_by_product(con, f).values())
    return {
        "claims": n,
        "status": [{"status": s, "claims": c, "share": _div(c, n)} for s, c in status.items()],
        "resolution_rate": _div(status["Completed"] + status["Rejected"], n),
        "rejection_rate": _div(status["Rejected"], n),
        "open_backlog": status["Pending"] + status["In Progress"],
        "claim_rate": _div(cohort, tx), "cohort_claims": cohort, "cohort_transactions": tx,
        "median_days_to_claim": median,
        "within_1yr_share": _div(sum(1 for d in valid_days if d <= 365), len(valid_days)),
        "invalid_claim_dates": sum(1 for r in rows if r[3]),
        "claim_window": {"min": dims.claim_min, "max": dims.claim_max},
    }


def warranty_trend(con, dims: Dimensions, f: Filters) -> list[dict]:
    acc = defaultdict(lambda: {s: 0 for s in REPAIR_STATUSES})
    for r in claims_rows(con, f):
        acc[r[0][:7]][r[1]] += 1
    return [{"month": m, "start": m + "-01", **v, "total": sum(v.values()),
             "partial": f"{m}-28" > dims.claim_max} for m, v in sorted(acc.items())]


def warranty_by_category(con, dims: Dimensions, f: Filters) -> list[dict]:
    claims = defaultdict(int)
    for r in claims_rows(con, f):
        claims[dims.products[r[5]]["category_name"]] += 1
    cohort = defaultdict(int)
    for k, c in cohort_claims_by_product(con, f).items():
        cohort[dims.products[k]["category_name"]] += c
    tx = {c["name"]: c["transactions"] for c in categories(con, dims, f)}
    names = set(tx) | set(claims)
    out = [{"category": n, "claims": claims.get(n, 0), "transactions": tx.get(n, 0),
            "claim_rate": _div(cohort.get(n, 0), tx.get(n, 0))} for n in names]
    return sorted(out, key=lambda r: -(r["claim_rate"] or 0))


def warranty_by_country(con, dims: Dimensions, f: Filters) -> list[dict]:
    acc = defaultdict(lambda: {s: 0 for s in REPAIR_STATUSES})
    for r in claims_rows(con, f):
        acc[dims.stores[r[4]]["country"]][r[1]] += 1
    out = [{"country": c, **v, "total": sum(v.values())} for c, v in acc.items()]
    return sorted(out, key=lambda r: -r["total"])


def days_to_claim_histogram(con, dims: Dimensions, f: Filters, bin_days: int = 90) -> dict:
    rows = claims_rows(con, f)
    valid = [r[2] for r in rows if not r[3]]
    bins = defaultdict(int)
    for d in valid:
        bins[d // bin_days] += 1
    top = max(bins) if bins else -1
    return {"bin_days": bin_days, "excluded_invalid": len(rows) - len(valid),
            "bins": [{"from": i * bin_days, "to": (i + 1) * bin_days - 1,
                      "label": f"{i * bin_days}-{(i + 1) * bin_days - 1}", "claims": bins.get(i, 0),
                      "within_1yr": (i + 1) * bin_days - 1 <= 365}
                     for i in range(top + 1)]}


# --------------------------------------------------------------------------- insights
def insights(con, dims: Dimensions, f: Filters) -> list[dict]:
    """Plain-language findings computed from the filtered data (no hand-written numbers)."""
    out = []
    k = kpis(con, dims, f)
    if not k["transactions"]:
        return out
    comp = k["comparison"]
    if comp and comp["revenue_growth"] is not None:
        g = comp["revenue_growth"]
        out.append({"kind": "trend", "tone": "positive" if g >= 0 else "negative",
                    "title": f"Revenue {'up' if g >= 0 else 'down'} {abs(g) * 100:.1f}% on the same period last year",
                    "detail": f"{comp['period']['start']} to {comp['period']['end']} is the comparison window."})
    cats = categories(con, dims, f)
    if len(cats) > 1:
        top = cats[0]
        out.append({"kind": "category", "tone": "neutral",
                    "title": f"{top['name']} leads categories with {top['share'] * 100:.1f}% of revenue",
                    "detail": f"{top['products']} products; average selling price ${top['avg_selling_price']:,.0f}."})
    ctry = countries(con, dims, f)
    if len(ctry) > 1:
        best = max(ctry, key=lambda c: c["revenue_per_store"])
        out.append({"kind": "geography", "tone": "neutral",
                    "title": f"{ctry[0]['country']} has the most revenue; {best['country']} the most per store",
                    "detail": f"{ctry[0]['country']}: {ctry[0]['stores']} stores, "
                              f"{ctry[0]['share'] * 100:.1f}% of revenue."})
    ws = warranty_summary(con, dims, f)
    if ws["claims"]:
        out.append({"kind": "warranty", "tone": "negative" if ws["open_backlog"] / ws["claims"] > 0.4 else "neutral",
                    "title": f"{ws['open_backlog']:,} warranty claims still open "
                             f"({ws['open_backlog'] / ws['claims'] * 100:.0f}% of claims)",
                    "detail": f"Claim rate {ws['claim_rate'] * 100:.2f}% of sales; "
                              f"rejection rate {ws['rejection_rate'] * 100:.1f}%."})
    return out


# --------------------------------------------------------------------------- data quality
def quality(con) -> dict:
    q = lambda sql: con.execute(sql).fetchone()[0]
    return {
        "rows": {"sales": q("SELECT COUNT(*) FROM fact_sales"), "warranty": q("SELECT COUNT(*) FROM fact_warranty"),
                 "products": q("SELECT COUNT(*) FROM dim_product"), "stores": q("SELECT COUNT(*) FROM dim_store"),
                 "categories": q("SELECT COUNT(*) FROM dim_category")},
        "flags": [
            {"issue": "Sales dated before the product's launch date", "table": "fact_sales",
             "rows": q("SELECT SUM(is_pre_launch_sale) FROM fact_sales"), "of": q("SELECT COUNT(*) FROM fact_sales"),
             "handling": "Kept and flagged (is_pre_launch_sale)"},
            {"issue": "Warranty claims dated before the sale", "table": "fact_warranty",
             "rows": q("SELECT SUM(is_invalid_claim_date) FROM fact_warranty"),
             "of": q("SELECT COUNT(*) FROM fact_warranty"),
             "handling": "Kept and flagged; excluded from days-to-claim"},
            {"issue": "Claims filed more than 365 days after the sale", "table": "fact_warranty",
             "rows": q("SELECT COUNT(*) FROM fact_warranty WHERE days_to_claim > 365"),
             "of": q("SELECT COUNT(*) FROM fact_warranty"), "handling": "Kept; shown in the days-to-claim chart"},
            {"issue": "Stores sharing a name with another store ID", "table": "dim_store",
             "rows": q("SELECT COUNT(*) FROM dim_store WHERE display_name <> store_name"),
             "of": q("SELECT COUNT(*) FROM dim_store"), "handling": "Kept; displayed as 'Name (ST-n)'"},
            {"issue": "Products sharing a name with another product ID", "table": "dim_product",
             "rows": q("SELECT COUNT(*) FROM dim_product WHERE display_name <> product_name"),
             "of": q("SELECT COUNT(*) FROM dim_product"), "handling": "Kept; displayed as 'Name (P-n)'"},
        ],
        "duplicate_stores": [dict(zip(("id", "name", "city", "country"), r)) for r in con.execute(
            "SELECT store_id, store_name, city, country FROM dim_store WHERE display_name <> store_name "
            "ORDER BY store_name, store_key")],
        "duplicate_products": [dict(zip(("id", "name", "category", "price"), r)) for r in con.execute(
            "SELECT p.product_id, p.product_name, c.category_name, p.price FROM dim_product p "
            "JOIN dim_category c USING(category_key) WHERE p.display_name <> p.product_name")],
        "coverage": {"sales": [q("SELECT MIN(sale_date) FROM fact_sales"), q("SELECT MAX(sale_date) FROM fact_sales")],
                     "claims": [q("SELECT MIN(claim_date) FROM fact_warranty"),
                                q("SELECT MAX(claim_date) FROM fact_warranty")]},
    }
