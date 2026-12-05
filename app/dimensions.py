"""Small dimension tables cached in memory, plus request filter parsing.

Filters on dimension attributes (region, country, store, category, product) are resolved here to
sets of surrogate keys, so every fact query only filters fact columns and can use the covering
indexes. This keeps all endpoints consistent: one function decides what "the current filter" means.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REPAIR_STATUSES = ("Pending", "In Progress", "Completed", "Rejected")


class FilterError(ValueError):
    """Raised for invalid query parameters; turned into HTTP 400 by the API layer."""


@dataclass(frozen=True)
class Filters:
    start: str
    end: str
    store_keys: frozenset[int] | None      # None = no store-side filter
    product_keys: frozenset[int] | None    # None = no product-side filter
    statuses: tuple[str, ...] | None       # warranty only
    applied: dict = field(compare=False, hash=False, default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return (self.store_keys is not None and not self.store_keys) or \
               (self.product_keys is not None and not self.product_keys)

    def cache_key(self) -> tuple:
        return (self.start, self.end,
                tuple(sorted(self.store_keys)) if self.store_keys is not None else None,
                tuple(sorted(self.product_keys)) if self.product_keys is not None else None,
                self.statuses)

    def sales_where(self, alias: str = "f", date_col: str = "sale_date") -> tuple[str, list]:
        clauses, params = [f"{alias}.{date_col} BETWEEN ? AND ?"], [self.start, self.end]
        if self.store_keys is not None:
            clauses.append(f"{alias}.store_key IN ({','.join('?' * len(self.store_keys))})")
            params += sorted(self.store_keys)
        if self.product_keys is not None:
            clauses.append(f"{alias}.product_key IN ({','.join('?' * len(self.product_keys))})")
            params += sorted(self.product_keys)
        return " AND ".join(clauses), params


@dataclass
class Dimensions:
    stores: dict[int, dict]
    products: dict[int, dict]
    categories: dict[int, dict]
    min_date: str
    max_date: str
    claim_min: str
    claim_max: str

    @classmethod
    def load(cls, con: sqlite3.Connection) -> "Dimensions":
        con.row_factory = sqlite3.Row
        stores = {r["store_key"]: dict(r) for r in con.execute(
            "SELECT s.*, c.iso2, c.region FROM dim_store s JOIN ref_country c USING(country)")}
        categories = {r["category_key"]: dict(r) for r in con.execute("SELECT * FROM dim_category")}
        products = {}
        for r in con.execute("SELECT * FROM dim_product"):
            p = dict(r)
            p["category_name"] = categories[p["category_key"]]["category_name"]
            p["category_id"] = categories[p["category_key"]]["category_id"]
            products[p["product_key"]] = p
        mn, mx = con.execute("SELECT MIN(sale_date), MAX(sale_date) FROM fact_sales").fetchone()
        cmn, cmx = con.execute("SELECT MIN(claim_date), MAX(claim_date) FROM fact_warranty").fetchone()
        con.row_factory = None
        return cls(stores, products, categories, mn, mx, cmn, cmx)

    # ------------------------------------------------------------------ metadata for the UI
    def meta(self) -> dict:
        regions = sorted({s["region"] for s in self.stores.values()})
        countries = sorted({(s["country"], s["region"], s["iso2"]) for s in self.stores.values()})
        id_num = lambda x: int(x.split("-")[1])
        return {
            "date_range": {"min": self.min_date, "max": self.max_date,
                           "claims_min": self.claim_min, "claims_max": self.claim_max},
            "regions": regions,
            "countries": [{"name": c, "region": r, "iso2": i} for c, r, i in countries],
            "stores": sorted(({"id": s["store_id"], "name": s["display_name"], "city": s["city"],
                               "country": s["country"], "region": s["region"]}
                              for s in self.stores.values()), key=lambda s: (s["country"], s["name"])),
            "categories": sorted(({"id": c["category_id"], "name": c["category_name"]}
                                  for c in self.categories.values()), key=lambda c: id_num(c["id"])),
            "products": sorted(({"id": p["product_id"], "name": p["display_name"],
                                 "category": p["category_id"], "price": p["price"]}
                                for p in self.products.values()), key=lambda p: id_num(p["id"])),
            "repair_statuses": list(REPAIR_STATUSES),
        }

    # ------------------------------------------------------------------ request parsing
    def parse(self, args, allow_status: bool = False) -> Filters:
        def multi(name: str) -> list[str]:
            vals = []
            for raw in args.getlist(name):
                vals += [v.strip() for v in raw.split(",") if v.strip()]
            return vals

        start = (args.get("start") or self.min_date).strip()
        end = (args.get("end") or self.max_date).strip()
        for label, v in (("start", start), ("end", end)):
            if not ISO_DATE.match(v):
                raise FilterError(f"'{label}' must be a date in YYYY-MM-DD format")
            try:
                date.fromisoformat(v)
            except ValueError:
                raise FilterError(f"'{label}' is not a valid calendar date: {v}") from None
        if start > end:
            raise FilterError("'start' must be on or before 'end'")

        regions, countries, store_ids = multi("region"), multi("country"), multi("store")
        categories, product_ids = multi("category"), multi("product")
        statuses = multi("status") if allow_status else []

        self._check(regions, {s["region"] for s in self.stores.values()}, "region")
        self._check(countries, {s["country"] for s in self.stores.values()}, "country")
        self._check(store_ids, {s["store_id"] for s in self.stores.values()}, "store")
        self._check(categories, {c["category_id"] for c in self.categories.values()}, "category")
        self._check(product_ids, {p["product_id"] for p in self.products.values()}, "product")
        self._check(statuses, set(REPAIR_STATUSES), "status")

        store_keys = None
        if regions or countries or store_ids:
            store_keys = frozenset(k for k, s in self.stores.items()
                                   if (not regions or s["region"] in regions)
                                   and (not countries or s["country"] in countries)
                                   and (not store_ids or s["store_id"] in store_ids))
        product_keys = None
        if categories or product_ids:
            product_keys = frozenset(k for k, p in self.products.items()
                                     if (not categories or p["category_id"] in categories)
                                     and (not product_ids or p["product_id"] in product_ids))
        applied = {k: v for k, v in {
            "start": start, "end": end, "region": regions, "country": countries, "store": store_ids,
            "category": categories, "product": product_ids, "status": statuses}.items() if v}
        return Filters(start, end, store_keys, product_keys,
                       tuple(sorted(statuses)) if statuses else None, applied)

    @staticmethod
    def _check(values: list[str], allowed: set[str], name: str) -> None:
        bad = [v for v in values if v not in allowed]
        if bad:
            raise FilterError(f"Unknown {name} value(s): {', '.join(bad[:5])}")
