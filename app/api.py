"""REST API. Every endpoint returns {"data": ..., "meta": {...}} or {"error": {...}}."""
from __future__ import annotations

import json
import time
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request

from . import analytics as A
from . import get_db
from .dimensions import FilterError

api = Blueprint("api", __name__)


class ParamError(ValueError):
    pass


def _dims():
    return current_app.extensions["dims"]


def _int(name: str, default: int, lo: int, hi: int) -> int:
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        v = int(raw)
    except ValueError:
        raise ParamError(f"'{name}' must be an integer") from None
    if not lo <= v <= hi:
        raise ParamError(f"'{name}' must be between {lo} and {hi}")
    return v


def _choice(name: str, default: str, allowed: tuple[str, ...]) -> str:
    v = request.args.get(name, default)
    if v not in allowed:
        raise ParamError(f"'{name}' must be one of: {', '.join(allowed)}")
    return v


def endpoint(allow_status: bool = False):
    """Parse filters, time the call, wrap the payload, turn validation errors into HTTP 400."""
    def deco(fn):
        @wraps(fn)
        def wrapper():
            t0 = time.perf_counter()
            try:
                f = _dims().parse(request.args, allow_status=allow_status)
                data = fn(get_db(), _dims(), f)
            except (FilterError, ParamError) as e:
                return jsonify(error={"code": "invalid_parameter", "message": str(e)}), 400
            return jsonify(data=data, meta={"filters": f.applied, "empty": f.is_empty,
                                            "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return wrapper
    return deco


@api.get("/health")
def health():
    con = get_db()
    return jsonify(data={"status": "ok", "sales_rows": con.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]})


@api.get("/meta")
def meta():
    return jsonify(data=_dims().meta())


@api.get("/kpis")
@endpoint()
def kpis(con, dims, f):
    return A.kpis(con, dims, f)


@api.get("/insights")
@endpoint()
def insights(con, dims, f):
    return A.insights(con, dims, f)


# ---------------------------------------------------------------- sales
@api.get("/sales/trend")
@endpoint()
def sales_trend(con, dims, f):
    return A.trend(con, dims, f, _choice("grain", "month", ("day", "week", "month", "quarter", "year")))


@api.get("/sales/ytd")
@endpoint()
def sales_ytd(con, dims, f):
    return A.ytd_by_year(con, dims, f)


@api.get("/sales/heatmap")
@endpoint()
def sales_heatmap(con, dims, f):
    return A.weekday_month_heatmap(con, dims, f)


# ---------------------------------------------------------------- products
@api.get("/products/categories")
@endpoint()
def product_categories(con, dims, f):
    return A.categories(con, dims, f)


@api.get("/products/ranking")
@endpoint()
def product_ranking(con, dims, f):
    metric = _choice("metric", "revenue", ("revenue", "units", "transactions"))
    order = _choice("order", "desc", ("desc", "asc"))
    limit = _int("limit", 10, 1, 89)
    rows = sorted(A.product_rows(con, dims, f), key=lambda r: r[metric], reverse=(order == "desc"))
    return rows[:limit]


@api.get("/products/matrix")
@endpoint()
def product_matrix(con, dims, f):
    return A.product_rows(con, dims, f)


@api.get("/products/table")
@endpoint()
def product_table(con, dims, f):
    return A.paginate(A.product_rows(con, dims, f), request.args.get("sort", "revenue"),
                      _choice("order", "desc", ("desc", "asc")), _int("page", 1, 1, 10_000),
                      _int("per_page", 15, 1, 100),
                      {"name", "category", "price", "launch_date", "revenue", "units", "transactions", "share"})


# ---------------------------------------------------------------- geography
@api.get("/geo/countries")
@endpoint()
def geo_countries(con, dims, f):
    return A.countries(con, dims, f)


@api.get("/geo/regions")
@endpoint()
def geo_regions(con, dims, f):
    return A.regions(con, dims, f)


@api.get("/geo/stores")
@endpoint()
def geo_stores(con, dims, f):
    return A.paginate(A.store_rows(con, dims, f), request.args.get("sort", "revenue"),
                      _choice("order", "desc", ("desc", "asc")), _int("page", 1, 1, 10_000),
                      _int("per_page", 10, 1, 100),
                      {"name", "city", "country", "region", "revenue", "units", "transactions", "share"})


# ---------------------------------------------------------------- warranty
@api.get("/warranty/summary")
@endpoint(allow_status=True)
def warranty_summary(con, dims, f):
    return A.warranty_summary(con, dims, f)


@api.get("/warranty/trend")
@endpoint(allow_status=True)
def warranty_trend(con, dims, f):
    return A.warranty_trend(con, dims, f)


@api.get("/warranty/by-category")
@endpoint(allow_status=True)
def warranty_by_category(con, dims, f):
    return A.warranty_by_category(con, dims, f)


@api.get("/warranty/by-country")
@endpoint(allow_status=True)
def warranty_by_country(con, dims, f):
    return A.warranty_by_country(con, dims, f)


@api.get("/warranty/days-to-claim")
@endpoint(allow_status=True)
def warranty_days(con, dims, f):
    return A.days_to_claim_histogram(con, dims, f, _int("bin_days", 90, 30, 365))


# ---------------------------------------------------------------- data quality
@api.get("/quality")
def quality():
    data = A.quality(get_db())
    report = Path(current_app.config["DATABASE"]).with_name("etl_report.json")
    if report.exists():
        r = json.loads(report.read_text())
        data["etl"] = {"status": r["status"], "reconciliation": r["reconciliation"],
                       "built_seconds": r["built_seconds"]}
    return jsonify(data=data)
