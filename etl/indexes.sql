-- Covering indexes: every dashboard aggregation filters on date, store and/or product and
-- sums quantity/revenue, so these let SQLite answer from the index without touching the table.
CREATE INDEX ix_sales_date_cover    ON fact_sales (sale_date, store_key, product_key, quantity, revenue);
CREATE INDEX ix_sales_store_cover   ON fact_sales (store_key, sale_date, product_key, quantity, revenue);
CREATE INDEX ix_sales_product_cover ON fact_sales (product_key, sale_date, store_key, quantity, revenue);
CREATE INDEX ix_warranty_claim_date ON fact_warranty (claim_date, repair_status);
CREATE INDEX ix_product_category    ON dim_product (category_key);
CREATE INDEX ix_store_country       ON dim_store (country);
