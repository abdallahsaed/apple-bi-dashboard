# Apple Business Intelligence Dashboard

**Live dashboard → [aballahsaed.pythonanywhere.com](https://aballahsaed.pythonanywhere.com)**

An executive dashboard that turns 1 million+ raw Apple retail sales records and 30,000 warranty claims into
answers: how revenue is moving, which products and markets lead, and where the after-sales workload sits.

DSAI 203 – Data Integration and Visualization · Final project · Zewail City of Science and Technology

![Overview page](docs/screenshots/overview.png)

> **About the data.** This is a sample retail dataset, not official Apple results. Revenue is calculated as
> quantity × list price, because the source has no transaction price, cost or discount. Profit is therefore not reported.

---

## What you can do with it

Open the live link and use the filter bar at the top. Every number and chart on the page updates together.

| Page | Answers |
| --- | --- |
| **Overview** | How big is the business, is it growing, and what stands out right now? Headline revenue with year-on-year change, six KPIs, automatically computed key findings, top products, category mix, a world map and the warranty status mix. |
| **Sales** | How does performance change over time? Trend by week, month, quarter or year; cumulative revenue per year; average daily revenue (fair for the partial year 2024); weekday × month seasonality heatmap. |
| **Products** | Which products and categories lead or lag? Category revenue vs units, top/bottom 10 ranking, price vs units sold, and a sortable table of all 89 products. |
| **Geography** | Which countries and stores perform best? World bubble map, revenue by region, total revenue vs revenue per store by country, and a sortable table of all 75 stores. |
| **Warranty** | How large is the claim workload and how much is still open? Claims per month by status, status mix, claim rate by category, time from sale to claim, claims by country. |
| **Data and quality** | Can the numbers be trusted? Source row counts, reconciliation checks, and every known data issue with how it was handled. |

**Filters:** period (presets or custom dates), region, country, store, category, product, and repair status on the
Warranty page. Lists are linked: choosing a country limits the store list to that country. Active filters show as
removable chips, and *Reset filters* clears everything.

<table>
<tr>
<td><img src="docs/screenshots/overview_filtered.png" alt="Filtered overview"></td>
<td><img src="docs/screenshots/filter_dropdown.png" alt="Store filter limited to Japan"></td>
</tr>
<tr>
<td align="center">Japan + Smartphone + 2024: every figure updates together</td>
<td align="center">Linked filters: only Japan's six stores are offered</td>
</tr>
</table>

---

## The data

Five CSV files from one archive (`data/raw/apple_retail_dataset.zip`, never modified):

| File | Rows | Contents |
| --- | ---: | --- |
| `sales.csv` | 1,040,200 | One sale line: date, store, product, quantity (Jan 1, 2020 – Nov 12, 2024) |
| `warranty.csv` | 30,000 | One claim per sale at most: claim date, repair status (Jan 1 – Nov 12, 2024) |
| `products.csv` | 89 | Product name, category, launch date, list price |
| `stores.csv` | 75 | Store name, city, country (19 countries) |
| `category.csv` | 10 | Category names |

Known issues are **flagged, never deleted or edited**, and shown on the *Data and quality* page:

- 47.4% of sales are dated before the product's launch date.
- 9.0% of warranty claims are dated before their sale (excluded from time-to-claim).
- Six store names and one product name (HomePod mini) repeat under different IDs; they are shown with their ID.
- 2024 ends on Nov 12, so the dashboard compares it year-to-date and per day, and marks partial periods.

---

## How it works

```mermaid
flowchart LR
    A[Source ZIP<br/>5 CSV files] --> B[ETL in Python<br/>validate · transform · reconcile]
    B --> C[(SQLite<br/>star schema)]
    C --> D[Flask API<br/>read-only · validated filters]
    D --> E[Browser<br/>HTML · CSS · JS · amCharts 5]
```

1. **ETL** (`etl/build_db.py`) reads the CSVs straight from the ZIP, checks for missing values, duplicates and broken
   keys, converts dates and names to one standard, derives revenue and quality flags, loads everything into SQLite,
   and then checks that row counts, total units (5,721,344) and total revenue ($6,166,293,030) match the source exactly.
2. **Database:** a star schema with two fact tables (sales, warranty) and dimensions for date, store, product and
   category, with primary keys, foreign keys, constraints and covering indexes for fast filtering of 1M rows.
3. **API:** Flask serves 19 JSON endpoints. Every filter value is validated and passed to SQL as a bound parameter;
   invalid input returns a clear HTTP 400 message.
4. **Dashboard:** plain HTML, CSS and JavaScript with amCharts 5. The browser only receives aggregated results,
   never raw transactions.

| Data model | |
| --- | --- |
| `fact_sales` | 1,040,200 rows · revenue = quantity × unit price |
| `fact_warranty` | 30,000 rows · linked to one sale each · days to claim, quality flags |
| `dim_store`, `dim_product`, `dim_category` | from the source files |
| `dim_date`, `ref_country` | generated calendar and derived country → region lookup |

---

## Run it on your computer

Requires **Python 3.11 or newer** (3.12 recommended).

```bash
git clone https://github.com/abdallahsaed/apple-bi-dashboard.git
cd apple-bi-dashboard
python -m venv .venv
.venv\Scripts\activate              # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python etl/build_db.py              # builds data/apple_bi.db (about 20 s), ends with "reconciliation passed"
python wsgi.py                      # open http://localhost:5000
```

The database (153 MB) is not stored in the repository; `etl/build_db.py` rebuilds it from the source ZIP.

**Tests:** `pytest` runs 27 automated tests. Key figures are recalculated independently from the original CSV
files with pandas and compared with what the API returns. The tests also cover invalid input, SQL-injection attempts,
empty results and pagination.

---

## Deployment

The live version runs on **PythonAnywhere** (free plan):

1. Clone the repository in a Bash console, create a virtual environment, `pip install -r requirements.txt`,
   then `python etl/build_db.py`.
2. Web tab → *Add a new web app* → *Manual configuration* → Python 3.12.
3. Set *Source code* and *Working directory* to the project folder, *Virtualenv* to `<project>/.venv`,
   and replace the WSGI file with:
   ```python
   import sys
   path = '/home/<username>/apple-bi-dashboard'
   if path not in sys.path:
       sys.path.insert(0, path)
   from wsgi import app as application
   ```
4. Static files: URL `/static/` → `<project>/app/static`. Click *Reload*.

`render.yaml`, `Procfile` and `Dockerfile` are included for Render or any container host.

---

## Project structure

```
apple-bi-dashboard/
├── app/                  Flask app: API, analytics, filters, HTML page, CSS, JavaScript, amCharts
├── etl/                  database build: build_db.py, schema.sql, indexes.sql
├── data/raw/             original dataset (ZIP)
├── tests/                27 automated tests
├── docs/                 report (PDF), API, KPI and chart docs, data dictionary, screenshots
├── scripts/              report and screenshot generation
└── wsgi.py               entry point
```

| Documentation | |
| --- | --- |
| [`docs/Apple_BI_Dashboard_Report.pdf`](docs/Apple_BI_Dashboard_Report.pdf) | Full academic report |
| [`docs/KPI_DEFINITIONS.md`](docs/KPI_DEFINITIONS.md) | Every KPI with its formula and limitations |
| [`docs/CHARTS.md`](docs/CHARTS.md) | Every chart: question, data, aggregation, axes, colours, rationale |
| [`docs/API.md`](docs/API.md) | API endpoints and parameters |
| [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) | Tables, columns and data cleaning |

---

**Built with** Python · pandas · SQLite · Flask · HTML/CSS/JavaScript · amCharts 5

**Author:** Abdallah Saed · [github.com/abdallahsaed](https://github.com/abdallahsaed)
