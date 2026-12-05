-- Apple BI Dashboard: SQLite star schema.
-- Facts: fact_sales, fact_warranty. Dimensions: dim_date (generated), dim_store, dim_product,
-- dim_category. ref_country is a derived lookup (ISO code + region), not source data.

CREATE TABLE dim_date (
    date          TEXT PRIMARY KEY,             -- ISO YYYY-MM-DD
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month         INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name    TEXT    NOT NULL,
    day           INTEGER NOT NULL,
    weekday       INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),  -- 1 = Monday
    weekday_name  TEXT    NOT NULL,
    year_month    TEXT    NOT NULL,
    has_data      INTEGER NOT NULL CHECK (has_data IN (0, 1))       -- 0 after 2024-11-12
);

CREATE TABLE dim_category (
    category_key  INTEGER PRIMARY KEY,
    category_id   TEXT NOT NULL UNIQUE,         -- source key, e.g. CAT-1
    category_name TEXT NOT NULL UNIQUE
);

CREATE TABLE ref_country (
    country  TEXT PRIMARY KEY,                  -- as written in stores.csv
    iso2     TEXT NOT NULL UNIQUE,
    region   TEXT NOT NULL
);

CREATE TABLE dim_store (
    store_key    INTEGER PRIMARY KEY,
    store_id     TEXT NOT NULL UNIQUE,          -- source key, e.g. ST-1
    store_name   TEXT NOT NULL,                 -- not unique in source (6 repeated names)
    display_name TEXT NOT NULL UNIQUE,          -- name, plus ID where the name repeats
    city         TEXT NOT NULL,
    country      TEXT NOT NULL REFERENCES ref_country(country)
);

CREATE TABLE dim_product (
    product_key  INTEGER PRIMARY KEY,
    product_id   TEXT NOT NULL UNIQUE,          -- source key, e.g. P-1
    product_name TEXT NOT NULL,                 -- not unique in source ("HomePod mini")
    display_name TEXT NOT NULL UNIQUE,
    category_key INTEGER NOT NULL REFERENCES dim_category(category_key),
    launch_date  TEXT NOT NULL,
    price        REAL NOT NULL CHECK (price > 0)  -- list price; currency assumed USD
);

CREATE TABLE fact_sales (
    sale_key           INTEGER PRIMARY KEY,
    sale_id            TEXT    NOT NULL UNIQUE,
    sale_date          TEXT    NOT NULL REFERENCES dim_date(date),
    store_key          INTEGER NOT NULL REFERENCES dim_store(store_key),
    product_key        INTEGER NOT NULL REFERENCES dim_product(product_key),
    quantity           INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 10),
    unit_price         REAL    NOT NULL,        -- copied from dim_product.price (static)
    revenue            REAL    NOT NULL,        -- quantity * unit_price (derived)
    is_pre_launch_sale INTEGER NOT NULL CHECK (is_pre_launch_sale IN (0, 1))
);

CREATE TABLE fact_warranty (
    claim_key             INTEGER PRIMARY KEY,
    claim_id              TEXT    NOT NULL UNIQUE,
    claim_date            TEXT    NOT NULL REFERENCES dim_date(date),
    sale_key              INTEGER NOT NULL UNIQUE REFERENCES fact_sales(sale_key),  -- 1 claim per sale max
    repair_status         TEXT    NOT NULL CHECK (repair_status IN ('Pending','In Progress','Completed','Rejected')),
    days_to_claim         INTEGER NOT NULL,     -- claim_date - sale_date (derived)
    is_invalid_claim_date INTEGER NOT NULL CHECK (is_invalid_claim_date IN (0, 1)),  -- claim before sale
    is_within_1yr         INTEGER NOT NULL CHECK (is_within_1yr IN (0, 1))
);
