-- =============================================================================
-- 04_business_questions.sql
-- Standalone canonical DuckDB SQL queries for Questions 1–12.
-- Each query block is tagged with `-- Q<N>:` so Python runners & tests can parse
-- and execute each question deterministically.
-- =============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS cleaned_delivered_orders
FROM vw_clean_orders;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amt), 2) AS refunds,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM vw_clean_orders
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM vw_clean_orders
WHERE since_launch = TRUE;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(MEDIAN(gmv), 2) AS median_gmv
FROM vw_clean_orders
WHERE since_launch = TRUE
GROUP BY period
ORDER BY period;

-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
SELECT
    period,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM vw_clean_orders
WHERE since_launch = TRUE
GROUP BY period
ORDER BY period;

-- Q6: Contribution margin per order for night and day orders since launch (including zero-order store-nights)
SELECT
    period,
    orders,
    ROUND(net_revenue_per_order, 2) AS net_revenue_per_order,
    ROUND(rider_cost_per_order, 2) AS rider_cost_per_order,
    ROUND(packaging_cost_per_order, 2) AS packaging_cost_per_order,
    ROUND(store_cost_per_order, 2) AS store_cost_per_order,
    ROUND(cm_per_order, 2) AS cm_per_order,
    ROUND(total_cm, 2) AS total_cm
FROM vw_night_unit_economics
ORDER BY period;

-- Q7: Which city has the most negative contribution margin per night order?
SELECT
    city,
    night_orders,
    ROUND(avg_orders_per_store_night, 2) AS orders_per_store_night,
    ROUND(store_cost_per_order, 2) AS store_cost_per_order,
    ROUND(cm_per_order, 2) AS cm_per_order,
    ROUND(total_cm, 2) AS total_cm
FROM vw_city_night_summary
ORDER BY cm_per_order ASC;

-- Q8: Night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM vw_clean_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    COUNT(*) AS total_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM per_customer;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and for day orders since launch
SELECT
    period,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amt), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amt) / SUM(gmv), 2) AS refund_gmv_pct
FROM vw_clean_orders
WHERE since_launch = TRUE
GROUP BY period
ORDER BY period;

-- Q10: How many duplicate order rows did you remove?
SELECT duplicate_order_rows_removed
FROM raw_audit_summary;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT raw_utc_rows
FROM raw_audit_summary;

-- Q12: Experiment: night orders per assigned user in free_delivery vs control since launch, and % lift
WITH pivoted AS (
    SELECT
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN assigned_users END) AS free_users,
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN total_night_orders END) AS free_orders,
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) AS free_orders_per_user,
        MAX(CASE WHEN experiment_group = 'control' THEN assigned_users END) AS control_users,
        MAX(CASE WHEN experiment_group = 'control' THEN total_night_orders END) AS control_orders,
        MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) AS control_orders_per_user
    FROM vw_experiment_summary
)
SELECT
    free_users,
    free_orders,
    ROUND(free_orders_per_user, 4) AS free_delivery_orders_per_user,
    control_users,
    control_orders,
    ROUND(control_orders_per_user, 4) AS control_orders_per_user,
    ROUND(100.0 * (free_orders_per_user - control_orders_per_user) / control_orders_per_user, 2) AS lift_pct
FROM pivoted;
