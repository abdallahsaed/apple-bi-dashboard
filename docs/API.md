# API reference

Base path `/api`. All responses are JSON.

Success: `{"data": <payload>, "meta": {"filters": {...applied filters}, "empty": false, "ms": 12.3}}`
Error: HTTP 400 `{"error": {"code": "invalid_parameter", "message": "..."}}`; 404/500 use the same shape.

## Common filter parameters

| Parameter | Format | Applies to | Notes |
| --- | --- | --- | --- |
| `start`, `end` | `YYYY-MM-DD` | all | Default = full data range (2020-01-01 to 2024-11-12). Sales endpoints filter `sale_date`; warranty volume endpoints filter `claim_date`. |
| `region` | comma list | all | Americas, Asia-Pacific, Europe, Middle East (derived) |
| `country` | comma list | all | Country names as in stores.csv |
| `store` | comma list | all | Store IDs (`ST-1`) |
| `category` | comma list | all | Category IDs (`CAT-1`) |
| `product` | comma list | all | Product IDs (`P-1`) |
| `status` | comma list | warranty endpoints | Pending, In Progress, Completed, Rejected |

Values within one parameter are OR-ed; different parameters are AND-ed. Unknown values return 400.
All values reach SQL only as bound parameters (`?`), resolved first to integer keys.

## Endpoints

| Endpoint | Extra parameters | Returns |
| --- | --- | --- |
| `GET /health` | – | status, sales row count |
| `GET /meta` | – | filter options: date range, regions, countries, stores, categories, products, statuses |
| `GET /kpis` | – | revenue, units, transactions, averages, active stores, countries, products sold, claims, claim rate, comparison with the same period one year earlier (when available) |
| `GET /insights` | – | plain-language findings computed from the filtered data |
| `GET /sales/trend` | `grain` = day, week, month (default), quarter, year | per period: revenue, units, transactions, days, avg daily revenue, partial flag |
| `GET /sales/ytd` | – | cumulative revenue by month for each year |
| `GET /sales/heatmap` | – | average daily revenue per weekday × month |
| `GET /products/categories` | – | per category: revenue, units, transactions, products, share, ASP |
| `GET /products/ranking` | `metric` revenue/units/transactions, `order` desc/asc, `limit` 1–89 | ranked products |
| `GET /products/matrix` | – | all products with price, units, revenue (scatter) |
| `GET /products/table` | `sort`, `order`, `page`, `per_page` (1–100) | paginated product table |
| `GET /geo/countries` | – | per country: revenue, units, stores, revenue per store, share, ISO code, region |
| `GET /geo/regions` | – | per region totals |
| `GET /geo/stores` | `sort`, `order`, `page`, `per_page` | paginated store table |
| `GET /warranty/summary` | `status` | claims, status mix, resolution/rejection rates, backlog, claim rate, median days to claim |
| `GET /warranty/trend` | `status` | claims per month by status |
| `GET /warranty/by-category` | `status` | claims and claim rate per category |
| `GET /warranty/by-country` | `status` | claims per country by status |
| `GET /warranty/days-to-claim` | `status`, `bin_days` 30–365 | histogram of days from sale to claim (invalid dates excluded and counted) |
| `GET /quality` | – | row counts, quality flags, duplicate names, ETL reconciliation |

Example: `/api/kpis?start=2024-01-01&end=2024-11-12&country=Japan&category=CAT-4`
