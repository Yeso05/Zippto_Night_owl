-- =============================================================================
-- 03_mart_unit_economics.sql
-- Purpose: Semantic Mart Views (the ONLY objects exposed to Streamlit & Gen AI).
-- Includes the full post-launch store-night calendar spine so zero-order
-- store-nights are never dropped from night fixed cost allocation.
-- =============================================================================

-- 1. Clean Delivered Orders Semantic View
CREATE OR REPLACE VIEW vw_clean_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist,
    order_date_ist,
    hour_ist,
    week_num,
    since_launch,
    is_night,
    period,
    experiment_group,
    promo_code,
    gmv,
    discount,
    delivery_fee,
    refund_amt,
    is_refunded,
    net_gmv,
    promised_minutes,
    delivered_minutes,
    is_on_time,
    net_revenue,
    net_revenue_refund_adj,
    rider_cost,
    packaging_cost,
    variable_cm,
    night_enabled
FROM stg_delivered_orders;

-- 2. Full Post-Launch Store-Night Spine (16 night-enabled stores x 56 nights = 896 rows)
CREATE OR REPLACE VIEW vw_store_night_spine AS
WITH post_launch_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM range(DATE '2026-09-28', DATE '2026-11-23', INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT store_id, city
    FROM raw_stores
    WHERE night_enabled = TRUE
),
night_agg AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amt) AS refunded_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(net_revenue_refund_adj) AS total_net_revenue_refund_adj,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(variable_cm) AS total_variable_cm
    FROM stg_delivered_orders
    WHERE since_launch = TRUE
      AND is_night = TRUE
    GROUP BY 1, 2
)
SELECT
    ns.store_id,
    ns.city,
    pd.night_date,
    COALESCE(na.night_orders, 0) AS night_orders,
    COALESCE(na.gross_gmv, 0.0) AS gross_gmv,
    COALESCE(na.refunded_gmv, 0.0) AS refunded_gmv,
    COALESCE(na.net_gmv, 0.0) AS net_gmv,
    COALESCE(na.total_discount, 0.0) AS total_discount,
    COALESCE(na.total_delivery_fee, 0.0) AS total_delivery_fee,
    COALESCE(na.total_net_revenue, 0.0) AS total_net_revenue,
    COALESCE(na.total_net_revenue_refund_adj, 0.0) AS total_net_revenue_refund_adj,
    COALESCE(na.total_rider_cost, 0.0) AS total_rider_cost,
    COALESCE(na.total_packaging_cost, 0.0) AS total_packaging_cost,
    COALESCE(na.total_variable_cm, 0.0) AS total_variable_cm,
    CAST(cs.night_store_cost_per_store_per_night_inr AS DOUBLE) AS night_store_cost,
    COALESCE(na.total_variable_cm, 0.0) - CAST(cs.night_store_cost_per_store_per_night_inr AS DOUBLE)
        AS store_night_cm
FROM post_launch_dates pd
CROSS JOIN night_stores ns
CROSS JOIN raw_cost_sheet cs
LEFT JOIN night_agg na
    ON ns.store_id = na.store_id
   AND pd.night_date = na.night_date;

-- 3. Post-Launch Period Unit Economics Summary (Night vs Day)
CREATE OR REPLACE VIEW vw_night_unit_economics AS
WITH period_orders AS (
    SELECT
        period,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amt) AS refunded_gmv,
        SUM(net_gmv) AS net_gmv,
        AVG(gmv) AS aov,
        100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
        100.0 * SUM(refund_amt) / SUM(gmv) AS refund_gmv_pct,
        SUM(net_revenue) AS total_net_revenue,
        SUM(net_revenue_refund_adj) AS total_net_revenue_refund_adj,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(variable_cm) AS total_variable_cm
    FROM stg_delivered_orders
    WHERE since_launch = TRUE
    GROUP BY period
),
night_fixed AS (
    SELECT 'Night' AS period, SUM(night_store_cost) AS total_store_cost
    FROM vw_store_night_spine
)
SELECT
    p.period,
    p.orders,
    p.gross_gmv,
    p.refunded_gmv,
    p.net_gmv,
    p.aov,
    p.on_time_pct,
    p.refund_gmv_pct,
    p.total_net_revenue / p.orders AS net_revenue_per_order,
    p.total_rider_cost / p.orders AS rider_cost_per_order,
    p.total_packaging_cost / p.orders AS packaging_cost_per_order,
    COALESCE(nf.total_store_cost, 0.0) / p.orders AS store_cost_per_order,
    p.total_variable_cm - COALESCE(nf.total_store_cost, 0.0) AS total_cm,
    (p.total_variable_cm - COALESCE(nf.total_store_cost, 0.0)) / p.orders AS cm_per_order,
    (p.total_net_revenue_refund_adj - p.total_rider_cost - p.total_packaging_cost - COALESCE(nf.total_store_cost, 0.0)) / p.orders
        AS cm_per_order_refund_adj
FROM period_orders p
LEFT JOIN night_fixed nf ON p.period = nf.period;

-- 4. City-Level Night P&L Summary
CREATE OR REPLACE VIEW vw_city_night_summary AS
SELECT
    city,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
    SUM(night_orders) AS night_orders,
    SUM(night_orders) * 1.0 / COUNT(*) AS avg_orders_per_store_night,
    SUM(gross_gmv) / NULLIF(SUM(night_orders), 0) AS night_aov,
    SUM(total_net_revenue) / NULLIF(SUM(night_orders), 0) AS net_rev_per_order,
    SUM(total_rider_cost) / NULLIF(SUM(night_orders), 0) AS rider_cost_per_order,
    SUM(total_packaging_cost) / NULLIF(SUM(night_orders), 0) AS pkg_cost_per_order,
    SUM(night_store_cost) / NULLIF(SUM(night_orders), 0) AS store_cost_per_order,
    SUM(total_variable_cm) AS total_variable_cm,
    SUM(night_store_cost) AS total_store_cost,
    SUM(store_night_cm) AS total_cm,
    SUM(store_night_cm) / NULLIF(SUM(night_orders), 0) AS cm_per_order
FROM vw_store_night_spine
GROUP BY city;

-- 5. Experiment Summary (Intent-to-Treat across all 42,000 assigned users)
CREATE OR REPLACE VIEW vw_experiment_summary AS
WITH user_metrics AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        c.city,
        COALESCE(SUM(CASE WHEN o.since_launch = FALSE THEN 1 ELSE 0 END), 0) AS pre_orders,
        COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = FALSE THEN 1 ELSE 0 END), 0) AS post_day_orders,
        COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = TRUE THEN 1 ELSE 0 END), 0) AS post_night_orders,
        COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = FALSE THEN o.variable_cm ELSE 0.0 END), 0.0) AS post_day_var_cm,
        COALESCE(SUM(CASE WHEN o.since_launch = TRUE AND o.is_night = TRUE THEN o.variable_cm ELSE 0.0 END), 0.0) AS post_night_var_cm
    FROM raw_experiment_assignment e
    JOIN raw_customers c ON e.customer_id = c.customer_id
    LEFT JOIN stg_delivered_orders o ON e.customer_id = o.customer_id
    GROUP BY 1, 2, 3
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(post_night_orders) AS total_night_orders,
    AVG(post_night_orders * 1.0) AS night_orders_per_user,
    AVG(pre_orders * 1.0) AS pre_orders_per_user,
    AVG(post_day_orders * 1.0) AS post_day_orders_per_user,
    AVG((post_day_var_cm + post_night_var_cm) * 1.0) AS total_post_var_cm_per_user,
    100.0 * AVG(CASE WHEN post_night_orders >= 1 THEN 1.0 ELSE 0.0 END) AS night_conversion_pct
FROM user_metrics
GROUP BY experiment_group;

-- 6. Week-by-Week Experiment Trend (Weeks 9–16 Decay Curve)
CREATE OR REPLACE VIEW vw_weekly_experiment_trend AS
WITH arm_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM raw_experiment_assignment
    GROUP BY experiment_group
),
wk AS (
    SELECT
        week_num,
        experiment_group,
        COUNT(*) AS night_orders,
        AVG(gmv) AS avg_gmv,
        SUM(variable_cm) AS total_var_cm
    FROM stg_delivered_orders
    WHERE since_launch = TRUE
      AND is_night = TRUE
    GROUP BY 1, 2
)
SELECT
    w.week_num,
    MAX(CASE WHEN w.experiment_group = 'control' THEN w.night_orders END) AS control_orders,
    MAX(CASE WHEN w.experiment_group = 'free_delivery' THEN w.night_orders END) AS free_delivery_orders,
    MAX(CASE WHEN w.experiment_group = 'control' THEN w.night_orders * 1.0 / a.assigned_users END) AS control_orders_per_user,
    MAX(CASE WHEN w.experiment_group = 'free_delivery' THEN w.night_orders * 1.0 / a.assigned_users END) AS free_orders_per_user,
    100.0 * (
        MAX(CASE WHEN w.experiment_group = 'free_delivery' THEN w.night_orders * 1.0 / a.assigned_users END)
        / NULLIF(MAX(CASE WHEN w.experiment_group = 'control' THEN w.night_orders * 1.0 / a.assigned_users END), 0)
        - 1.0
    ) AS lift_pct
FROM wk w
JOIN arm_sizes a ON w.experiment_group = a.experiment_group
GROUP BY w.week_num
ORDER BY w.week_num;
