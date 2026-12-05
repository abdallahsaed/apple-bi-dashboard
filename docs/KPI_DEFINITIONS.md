# KPI definitions

Revenue everywhere = Σ (quantity × list price). Source tables: fact_sales, dim_product, dim_store, dim_category, fact_warranty.
All KPIs respect the active filters. Validated against pandas in `tests/test_dashboard.py`.

| KPI | Business meaning | Columns | Formula | Level | Limitations |
| --- | --- | --- | --- | --- | --- |
| Revenue | Gross sales value | quantity, unit_price | Σ quantity × unit_price | any | List price; no discounts, returns or currency info (USD assumed) |
| Units sold | Volume | quantity | Σ quantity | any | – |
| Transactions | Number of sale lines | sale_id | COUNT(sale_id) | any | A sale_id is one product line, not a whole basket |
| Avg transaction value | Value per sale line | revenue, sale_id | Revenue ÷ Transactions | any | ≈ $5,900 everywhere because quantity is uniform 1–10 |
| Avg units per transaction | Basket depth for one product | quantity, sale_id | Units ÷ Transactions | any | ≈ 5.5 |
| Avg selling price | Revenue per unit | revenue, quantity | Revenue ÷ Units | any | Reflects product mix only (price is static) |
| Avg daily revenue | Run-rate, comparable across partial periods | revenue, sale_date | Revenue ÷ days with data in range | period | Uses calendar days with data |
| YoY growth | Change vs same dates one year earlier | revenue, sale_date | (Rev − Rev₋₁) ÷ Rev₋₁ | period | Only when the earlier window is inside the data (from 2021) |
| Category / product / country share | Contribution | revenue | Group revenue ÷ total revenue | group | Category share follows product count per category |
| Revenue per store | Store productivity by market | revenue, store_key | Country revenue ÷ stores in country | country | Stores sharing a name are counted separately (by ID) |
| Claims filed | After-sales workload | claim_id, claim_date | COUNT(claim_id) with claim_date in range | any | Claims exist only Jan 1 – Nov 12, 2024 |
| Claim rate | Share of sales that have a claim | sale_key, sale_date | Claims linked to sales in range ÷ transactions in range | any | Denominator = transactions (≤1 claim per sale). Claims observed only in 2024 |
| Open backlog | Claims still to handle | repair_status | COUNT(Pending + In Progress) | any | Snapshot; no status history |
| Resolution rate | Share closed | repair_status | (Completed + Rejected) ÷ claims | any | Treats Rejected as closed |
| Rejection rate | Share denied | repair_status | Rejected ÷ claims | any | – |
| Median days to claim | Typical time from sale to claim | claim_date, sale_date | median(claim_date − sale_date), valid claims only | any | 2,687 claims dated before their sale are excluded |

Not calculable from the data (deliberately omitted): profit, margin, cost, discounts, returns, customers, channel, repair cost, resolution time.
