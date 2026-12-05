# Apple Business Intelligence Dashboard

DSAI 203 – Data Integration and Visualization · Final project

An executive BI dashboard for Apple retail sales and warranty operations. Five raw CSV files are
integrated into a validated SQLite star schema, served by a Flask API, and visualised with amCharts 5.

> The dataset is a sample retail dataset, not official Apple data. Revenue is quantity × list price
> (the source has no transaction price, cost or discount), so profit cannot be calculated.

## Project structure

```
apple-bi-dashboard/
├── app/                      Flask application
│   ├── __init__.py           app factory, read-only DB connection, error handlers
│   ├── dimensions.py         dimension cache + filter parsing/validation
│   ├── analytics.py          every KPI and chart dataset (single source of truth)
│   ├── api.py                REST endpoints (/api/...)
│   ├── templates/index.html  dashboard shell
│   └── static/               css, js (pages, charts, filters), fonts, vendored amCharts bundle
├── etl/
│   ├── build_db.py           extract → validate → transform → load → reconcile
│   ├── schema.sql            tables, PK/FK/CHECK/UNIQUE constraints
│   └── indexes.sql           covering indexes for dashboard queries
├── data/
│   ├── raw/apple_retail_dataset.zip   original source archive (never modified)
│   ├── apple_bi.db           generated database (not committed)
│   └── etl_report.json       generated reconciliation report
├── tests/test_dashboard.py   27 automated tests (pytest)
├── docs/                     API, KPI, chart, data dictionary docs, screenshots, report
├── scripts/                  screenshot and report generation
├── wsgi.py                   entry point (local + gunicorn)
├── requirements.txt · render.yaml · Procfile · Dockerfile
└── tools/amcharts-bundle/    how the amCharts bundle was built
```

## Run locally

Requires Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python etl/build_db.py               # builds data/apple_bi.db (~20 s), prints reconciliation
python wsgi.py                       # http://localhost:5000
```

Run the tests (the database must be built first):

```bash
pytest
```

## Deploy online (Render, free plan)

1. Push the project to a GitHub repository (the generated database is git-ignored; the source ZIP is 13.5 MB and is committed).
2. In Render choose **New → Blueprint**, select the repository. `render.yaml` defines the service.
3. Render runs `pip install -r requirements.txt && python etl/build_db.py` at build time and starts
   `gunicorn wsgi:app`. Health check: `/api/health`.

Why build on deploy: free hosts often have ephemeral disks and the database is 153 MB, above GitHub's
100 MB file limit. Rebuilding from the committed ZIP makes every deploy reproducible and validated.
The app only reads the database, so nothing is lost when the instance restarts.

Alternative: `docker build -t apple-bi . && docker run -p 8000:8000 apple-bi` (works on any container host).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Database not found` on start | Run `python etl/build_db.py` |
| ETL stops with "Source validation failed" | The ZIP was changed; restore `data/raw/apple_retail_dataset.zip` |
| Charts blank, console shows `am5 is not defined` | `app/static/vendor/amcharts5.bundle.js` is missing; restore it or rebuild (tools/amcharts-bundle) |
| First request slow on Render free plan | The free instance sleeps when idle; the first request wakes it (~30–60 s) |
| Port in use locally | `PORT=5050 python wsgi.py` |

## Documentation

- `docs/API.md` – endpoints, parameters, responses, errors
- `docs/KPI_DEFINITIONS.md` – every KPI with formula and limitations
- `docs/CHARTS.md` – every chart: question, data, aggregation, axes, colours, filters, rationale
- `docs/DATA_DICTIONARY.md` – tables, columns, transformations, data-quality handling
- `docs/Apple_BI_Dashboard_Report.pdf` – academic report
