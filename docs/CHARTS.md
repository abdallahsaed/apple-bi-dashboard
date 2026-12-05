# Chart documentation

Colour system: Revenue/current values: aluminium blue #7FB4FF. Comparison or partial periods: sand #D9B26F. Repair status: Completed green #5CC99B, In Progress blue #7FB4FF, Pending amber #F2C94C, Rejected red #F07B6E. Categories: a fixed 10-colour palette so a category keeps its colour on every page.

All charts use amCharts 5 and are drawn from live API data; every chart is disposed and rebuilt when filters change.

## OV-1 · Monthly revenue trend (Overview)

| Item | Detail |
| --- | --- |
| Chart type | Area line chart (date axis) |
| Business question | Is revenue stable, growing or declining over time? |
| Data source | /api/sales/trend?grain=month |
| Data fields | fact_sales.sale_date, revenue |
| Aggregation | SUM(revenue) per calendar month |
| X-axis | Month (date axis) |
| Y-axis | Revenue (USD) |
| Legend | None (single series) |
| Colour | Blue area; a sand marker flags a month with incomplete data |
| Filters | All global filters |
| Why this chart type | A line on a date axis is the standard form for a continuous measure over time; the area fill emphasises the level. |
| How to read it | Look for sustained slopes or dips; ignore the final point when it carries the partial-period marker. |
| Limitations | Nov 2024 holds 12 days, so its total looks like a collapse; the marker and tooltip state this. |

## OV-2 · Top 10 products by revenue (Overview)

| Item | Detail |
| --- | --- |
| Chart type | Horizontal bar chart |
| Business question | Which products bring in the most revenue? |
| Data source | /api/products/ranking?metric=revenue&limit=10 |
| Data fields | fact_sales.quantity, revenue; dim_product.display_name |
| Aggregation | SUM(revenue) per product, top 10 descending |
| X-axis | Revenue (USD) |
| Y-axis | Product |
| Legend | None; value labels on bars |
| Colour | Blue |
| Filters | All global filters |
| Why this chart type | Horizontal bars keep long product names readable and make rank order obvious. |
| How to read it | The top of the list is the biggest earner; compare bar lengths, not just order. |
| Limitations | Revenue uses static list prices, some of which are unrealistic (e.g. Apple Music $1,965), so rank reflects the dataset, not Apple. |

## OV-3 · Revenue by category (Overview)

| Item | Detail |
| --- | --- |
| Chart type | Donut chart |
| Business question | How is revenue split across the product portfolio? |
| Data source | /api/products/categories |
| Data fields | revenue; dim_category.category_name |
| Aggregation | SUM(revenue) per category, share of total |
| X-axis | – |
| Y-axis | – |
| Legend | Right-hand legend with share % |
| Colour | Category palette |
| Filters | All global filters |
| Why this chart type | Ten parts of one whole; a donut with a percentage legend shows composition without precise comparison needs. |
| How to read it | Read the legend percentages; slices of similar size should not be ranked by eye. |
| Limitations | Share is driven mostly by how many products each category has (Smart Speaker has 2, Accessories 14). |

## OV-4 · Revenue by country (map) (Overview / Geography)

| Item | Detail |
| --- | --- |
| Chart type | Bubble map (amCharts map, Natural Earth projection) |
| Business question | Where is revenue generated? |
| Data source | /api/geo/countries |
| Data fields | revenue; dim_store.country; ref_country.iso2 |
| Aggregation | SUM(revenue) per country |
| X-axis | Geographic position |
| Y-axis | – |
| Legend | Tooltip: revenue, stores, revenue per store |
| Colour | Blue bubbles; countries with stores in a lighter grey |
| Filters | All global filters |
| Why this chart type | Bubbles work for small countries (Singapore, UAE) that a filled map would hide. |
| How to read it | Bigger bubble = more revenue; hover for stores and revenue per store. |
| Limitations | Totals mostly reflect store count; Hong Kong and Macau stores are listed under China in the source. |

## OV-5 · Warranty claims by repair status (Overview)

| Item | Detail |
| --- | --- |
| Chart type | Donut chart |
| Business question | How much of the claim workload is resolved? |
| Data source | /api/warranty/summary |
| Data fields | fact_warranty.repair_status |
| Aggregation | COUNT(claims) per status |
| X-axis | – |
| Y-axis | – |
| Legend | Right-hand legend with share % |
| Colour | Status colours |
| Filters | Global filters (claim_date for the period) |
| Why this chart type | Four statuses of one workload; status colours carry meaning (green done, red rejected). |
| How to read it | Pending + In Progress = open backlog. |
| Limitations | Claims exist only from Jan 1 to Nov 12, 2024; the four statuses are almost equal (~25% each). |

## SL-1 · Revenue and transactions over time (Sales)

| Item | Detail |
| --- | --- |
| Chart type | Dual-axis line chart with grain toggle (week, month, quarter, year) |
| Business question | Is revenue growing, flat or declining, and does volume move with it? |
| Data source | /api/sales/trend?grain=… |
| Data fields | sale_date, revenue, sale_id |
| Aggregation | SUM(revenue) and COUNT(transactions) per period |
| X-axis | Period (date axis) |
| Y-axis | Left: revenue; right: transactions |
| Legend | Bottom legend |
| Colour | Blue area revenue; dashed sand transactions |
| Filters | All global filters |
| Why this chart type | Two related measures on one time axis show whether value and volume diverge. |
| How to read it | Parallel lines mean average transaction value is stable. |
| Limitations | Dual axes can suggest false correlation; the axes are labelled and the dashed line marks the secondary measure. |

## SL-2 · Cumulative revenue by year (Sales)

| Item | Detail |
| --- | --- |
| Chart type | Multi-line chart (category axis Jan–Dec) |
| Business question | Is each year ahead of or behind the previous one at the same point? |
| Data source | /api/sales/ytd |
| Data fields | sale_date, revenue |
| Aggregation | Running SUM(revenue) by month within each year |
| X-axis | Month |
| Y-axis | Cumulative revenue |
| Legend | Bottom legend (one line per year) |
| Colour | Greys for older years, sand for previous year, blue for latest |
| Filters | All global filters |
| Why this chart type | Year-to-date curves compare years fairly even when the latest year is incomplete. |
| How to read it | A line above another at the same month means the year is ahead. |
| Limitations | All years overlap almost exactly because the data is near-uniform. |

## SL-3 · Average daily revenue by year (Sales)

| Item | Detail |
| --- | --- |
| Chart type | Column chart |
| Business question | Which year performed best once partial years are normalised? |
| Data source | /api/sales/trend?grain=year |
| Data fields | sale_date, revenue |
| Aggregation | SUM(revenue) ÷ days with data, per year |
| X-axis | Year |
| Y-axis | Revenue per day |
| Legend | None; value labels |
| Colour | Blue; partial year (2024) in sand with * |
| Filters | All global filters |
| Why this chart type | Columns compare a handful of discrete periods; per-day values remove the partial-year distortion. |
| How to read it | Compare bar heights directly; 2024 is comparable despite ending Nov 12. |
| Limitations | Differences between years are under 1%. |

## SL-4 · Seasonality heatmap (weekday × month) (Sales)

| Item | Detail |
| --- | --- |
| Chart type | Heatmap |
| Business question | Are there peak months or weekdays? |
| Data source | /api/sales/heatmap |
| Data fields | sale_date, revenue |
| Aggregation | SUM(revenue) ÷ number of days, per weekday × month cell |
| X-axis | Month |
| Y-axis | Weekday |
| Legend | Heat legend (lower → higher) |
| Colour | Dark navy to blue sequential scale |
| Filters | All global filters |
| Why this chart type | A 7 × 12 grid of one measure is read faster as colour than as 84 bars. |
| How to read it | Bright cells are higher-revenue weekday/month combinations. |
| Limitations | The colour scale stretches a narrow range; the note states the actual min–max spread. |

## PR-1 · Category revenue and units (Products)

| Item | Detail |
| --- | --- |
| Chart type | Column chart with line on secondary axis |
| Business question | Which categories lead on value and on volume? |
| Data source | /api/products/categories |
| Data fields | revenue, quantity, category_name |
| Aggregation | SUM(revenue) and SUM(quantity) per category |
| X-axis | Category |
| Y-axis | Left: revenue; right: units |
| Legend | Bottom legend |
| Colour | Columns in category colours; sand line for units |
| Filters | All global filters |
| Why this chart type | Shows whether a category's revenue comes from price or from volume. |
| How to read it | A tall column with a lower line point means high price per unit. |
| Limitations | Category totals track the number of products in each category. |

## PR-2 · Product ranking (Products)

| Item | Detail |
| --- | --- |
| Chart type | Horizontal bar chart with metric (revenue/units) and top/bottom toggles |
| Business question | Which products lead or lag? |
| Data source | /api/products/ranking?metric=…&order=… |
| Data fields | revenue or quantity per product |
| Aggregation | SUM per product, top or bottom 10 |
| X-axis | Revenue or units |
| Y-axis | Product |
| Legend | Bar colour = category (legend below the price chart) |
| Colour | Category palette |
| Filters | All global filters |
| Why this chart type | One chart answers four questions (top/bottom × value/volume) without clutter. |
| How to read it | Switch to Units to see whether value leaders are also volume leaders. |
| Limitations | Units vary by only ~4% across products. |

## PR-3 · Price versus units sold (Products)

| Item | Detail |
| --- | --- |
| Chart type | Bubble scatter chart |
| Business question | Do cheaper products sell more units? |
| Data source | /api/products/matrix |
| Data fields | dim_product.price, quantity, revenue, category |
| Aggregation | Per product: list price, SUM(quantity), SUM(revenue) |
| X-axis | List price |
| Y-axis | Units sold |
| Legend | Category colour legend below chart |
| Colour | Category palette |
| Filters | All global filters |
| Why this chart type | A scatter is the standard view of a relationship between two numeric variables; bubble size adds revenue. |
| How to read it | A downward pattern would mean price-sensitive demand; a flat cloud means none. |
| Limitations | The y-axis does not start at zero (noted on the chart) to show the small spread. |

## GE-1 · Revenue by region (Geography)

| Item | Detail |
| --- | --- |
| Chart type | Donut chart |
| Business question | How do the four regions compare? |
| Data source | /api/geo/regions |
| Data fields | revenue; ref_country.region |
| Aggregation | SUM(revenue) per region |
| X-axis | – |
| Y-axis | – |
| Legend | Right-hand legend with share % |
| Colour | Fixed region colours |
| Filters | All global filters |
| Why this chart type | Four parts of a whole. |
| How to read it | Compare shares in the legend. |
| Limitations | Regions are a derived grouping added during integration, not source data. |

## GE-2 · Total revenue by country (Geography)

| Item | Detail |
| --- | --- |
| Chart type | Horizontal bar chart |
| Business question | Which markets bring the most revenue? |
| Data source | /api/geo/countries |
| Data fields | revenue, country, region |
| Aggregation | SUM(revenue) per country |
| X-axis | Revenue |
| Y-axis | Country |
| Legend | Region colour legend |
| Colour | Region colours |
| Filters | All global filters |
| Why this chart type | 19 named categories ranked by one measure. |
| How to read it | Longest bar = largest market. |
| Limitations | Driven by store count (US has 15 stores). |

## GE-3 · Revenue per store by country (Geography)

| Item | Detail |
| --- | --- |
| Chart type | Horizontal bar chart |
| Business question | Which markets have the most productive stores? |
| Data source | /api/geo/countries |
| Data fields | revenue, store count per country |
| Aggregation | SUM(revenue) ÷ number of stores |
| X-axis | Revenue per store |
| Y-axis | Country |
| Legend | Region colour legend |
| Colour | Region colours |
| Filters | All global filters |
| Why this chart type | Normalising by store count separates market size from store productivity. |
| How to read it | Compare with GE-2: a market can be small in total but strong per store. |
| Limitations | All countries fall within about 3% of each other. |

## WA-1 · Claims per month by repair status (Warranty)

| Item | Detail |
| --- | --- |
| Chart type | Stacked column chart |
| Business question | Is the claim workload rising, and how much is still open? |
| Data source | /api/warranty/trend |
| Data fields | claim_date, repair_status |
| Aggregation | COUNT(claims) per month per status |
| X-axis | Month (2024) |
| Y-axis | Claims |
| Legend | Bottom legend |
| Colour | Status colours |
| Filters | Global filters + repair status |
| Why this chart type | Stacks show both total volume and its composition per month. |
| How to read it | Column height = monthly claims; the red and amber share = rejected and pending. |
| Limitations | Nov 2024 is partial (marked *). |

## WA-2 · Repair status mix (Warranty)

| Item | Detail |
| --- | --- |
| Chart type | Donut chart |
| Business question | What share of claims is completed, open or rejected? |
| Data source | /api/warranty/summary |
| Data fields | repair_status |
| Aggregation | COUNT per status |
| X-axis | – |
| Y-axis | – |
| Legend | Share legend |
| Colour | Status colours |
| Filters | Global filters + repair status |
| Why this chart type | Composition of one workload. |
| How to read it | Open = Pending + In Progress. |
| Limitations | Snapshot; no status history exists. |

## WA-3 · Claim rate by category (Warranty)

| Item | Detail |
| --- | --- |
| Chart type | Horizontal bar chart |
| Business question | Which categories generate claims most often? |
| Data source | /api/warranty/by-category |
| Data fields | fact_warranty.sale_key, fact_sales.sale_date, category |
| Aggregation | Claims linked to sales in period ÷ sales in period |
| X-axis | Claim rate (%) |
| Y-axis | Category |
| Legend | None; value labels |
| Colour | Red (a problem measure) |
| Filters | Global filters + repair status |
| Why this chart type | A rate, not a count, is needed to compare categories of different sizes. |
| How to read it | Higher bar = claims more likely per sale. |
| Limitations | All categories lie between 2.7% and 3.0%; claims are observed only in 2024. |

## WA-4 · Time from sale to claim (Warranty)

| Item | Detail |
| --- | --- |
| Chart type | Histogram (90-day bins) |
| Business question | How long after purchase are claims filed? |
| Data source | /api/warranty/days-to-claim |
| Data fields | claim_date − sale_date (days_to_claim) |
| Aggregation | COUNT(claims) per 90-day bin, invalid dates excluded |
| X-axis | Days after sale |
| Y-axis | Claims |
| Legend | Note: blue within 1 year, sand later |
| Colour | Blue within 1 year, sand beyond |
| Filters | Global filters + repair status |
| Why this chart type | A histogram shows the distribution of a duration. |
| How to read it | Most claims arrive more than a year after the sale. |
| Limitations | 2,687 claims dated before their sale are excluded and counted in the note; warranty length is not in the data. |

## WA-5 · Claims by country and status (Warranty)

| Item | Detail |
| --- | --- |
| Chart type | Stacked column chart |
| Business question | Which markets carry the largest claim workload? |
| Data source | /api/warranty/by-country |
| Data fields | store country, repair_status |
| Aggregation | COUNT(claims) per country per status |
| X-axis | Country |
| Y-axis | Claims |
| Legend | Bottom legend |
| Colour | Status colours |
| Filters | Global filters + repair status |
| Why this chart type | Compares workload and its status mix across markets. |
| How to read it | Tall columns = more claims to handle. |
| Limitations | Counts follow sales volume (store count), not quality. |

## Tables

- **Products table** (Products, `/api/products/table`): Server-side sorted and paginated list of all 89 products (15 per page).
- **Store performance table** (Geography, `/api/geo/stores`): Server-side sorted and paginated list of all 75 stores (10 per page).
