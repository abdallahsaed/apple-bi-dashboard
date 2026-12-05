# Data dictionary

## Source → database mapping

| Source file | Rows | Table | Key | Transformations |
| --- | --- | --- | --- | --- |
| sales.csv | 1,040,200 | fact_sales | sale_key (surrogate), sale_id (unique) | sale_date DD-MM-YYYY → ISO; store_id/product_id → integer keys; unit_price copied from product; revenue = quantity × unit_price; is_pre_launch_sale flag |
| warranty.csv | 30,000 | fact_warranty | claim_key, claim_id (unique) | sale_id → sale_key (UNIQUE: max 1 claim per sale); days_to_claim; is_invalid_claim_date; is_within_1yr |
| products.csv | 89 | dim_product | product_key, product_id | columns → snake_case; display_name adds the ID where the name repeats (HomePod mini) |
| stores.csv | 75 | dim_store | store_key, store_id | display_name adds the ID where the name repeats (6 pairs) |
| category.csv | 10 | dim_category | category_key, category_id | snake_case |
| – (derived) | 19 | ref_country | country | ISO-2 code and region per country (enrichment, not source data) |
| – (generated) | 1,827 | dim_date | date | calendar 2020-01-01 … 2024-12-31 with year, quarter, month, weekday, has_data |

## Data quality handling

No source row is deleted or edited. Issues are flagged:

| Issue | Rows | Handling |
| --- | --- | --- |
| Sales before product launch date | 493,143 (47.4%) | `is_pre_launch_sale = 1`; kept in sales totals |
| Claims dated before the sale | 2,687 (9.0%) | `is_invalid_claim_date = 1`; excluded from days-to-claim |
| Claims > 365 days after sale | 21,245 (70.8%) | kept; visible in the days-to-claim chart |
| Duplicate store names (6 pairs) | 12 stores | kept by ID; shown as "Name (ST-n)" |
| Duplicate product name (HomePod mini, P-21/P-75) | 2 products | kept by ID; shown as "Name (P-n)" |
| Partial final periods | Nov 2024 (12 days), 2024 (317 days) | partial flags in API; avg-daily and YTD comparisons |

## Reconciliation (every build)

Row counts per table, total units (5,721,344) and total revenue ($6,166,293,030) are compared with the
source; `PRAGMA foreign_key_check` and `PRAGMA integrity_check` must pass. Results: `data/etl_report.json`.
