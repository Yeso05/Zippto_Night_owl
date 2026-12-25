-- =============================================================================
-- 02_staging_clean.sql
-- Purpose: Clean raw orders in strict deterministic order:
--   1. Standardize timestamps: legacy_pos (UTC 'Z') -> IST (+05:30), app -> IST
--   2. Standardize 13 city spellings -> 4 canonical cities
--   3. Deduplicate deterministically on order_id (removes 3,702 duplicate rows)
--   4. Exclude test orders (is_test = TRUE -> removes 900 deduped test rows)
--   5. Separate clean DELIVERED orders and link -R REFUNDED rows to parent order_id
--      (so refunds inherit parent order timestamp/period, avoiding the +6h refund lag trap)
-- =============================================================================

CREATE OR REPLACE TABLE stg_orders_clean AS
WITH standardized AS (
    SELECT
        order_id,
        customer_id,
        store_id,
        rider_id,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE TRIM(city)
        END AS city_clean,
        CASE
            WHEN source_system = 'legacy_pos'
                THEN STRPTIME(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL '5 hours 30 minutes'
            ELSE STRPTIME(created_at, '%Y-%m-%d %H:%M:%S')
        END AS created_at_ist,
        source_system,
        UPPER(TRIM(status)) AS status,
        CAST(gmv AS DOUBLE) AS gmv,
        CAST(discount AS DOUBLE) AS discount,
        CAST(delivery_fee AS DOUBLE) AS delivery_fee,
        NULLIF(TRIM(promo_code), '') AS promo_code,
        CAST(promised_minutes AS INTEGER) AS promised_minutes,
        CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
        CAST(is_test AS BOOLEAN) AS is_test
    FROM raw_orders
),
deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_ist
        ) AS rn
    FROM standardized
)
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city_clean,
    created_at_ist,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    CAST(EXTRACT(HOUR FROM created_at_ist) AS INTEGER) AS hour_ist,
    CAST(FLOOR(DATE_DIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7) + 1 AS INTEGER) AS week_num,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes
FROM deduped
WHERE rn = 1
  AND is_test = FALSE;

CREATE OR REPLACE TABLE stg_refunds AS
SELECT
    order_id AS refund_order_id,
    REPLACE(order_id, '-R', '') AS parent_order_id,
    created_at_ist AS refunded_at_ist,
    gmv AS refund_gmv_signed,
    ABS(gmv) AS refund_amt
FROM stg_orders_clean
WHERE status = 'REFUNDED';

CREATE OR REPLACE VIEW stg_delivered_orders AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city_clean AS city,
    d.created_at_ist,
    d.order_date_ist,
    d.hour_ist,
    d.week_num,
    (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (d.hour_ist >= 0 AND d.hour_ist < 4) AS is_night,
    CASE WHEN d.hour_ist >= 0 AND d.hour_ist < 4 THEN 'Night' ELSE 'Day' END AS period,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    (d.delivered_minutes <= d.promised_minutes) AS is_on_time,
    COALESCE(r.refund_amt, 0.0) AS refund_amt,
    (COALESCE(r.refund_amt, 0.0) > 0) AS is_refunded,
    d.gmv - COALESCE(r.refund_amt, 0.0) AS net_gmv,
    CAST(cr.rider_cost_per_order AS DOUBLE) AS rider_cost,
    CAST(cs.packaging_cost_per_order AS DOUBLE) AS packaging_cost,
    CAST(cs.gross_margin_on_goods AS DOUBLE) * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
    CAST(cs.gross_margin_on_goods AS DOUBLE) * ((d.gmv - COALESCE(r.refund_amt, 0.0)) - d.discount) + d.delivery_fee
        AS net_revenue_refund_adj,
    (CAST(cs.gross_margin_on_goods AS DOUBLE) * (d.gmv - d.discount) + d.delivery_fee)
        - CAST(cr.rider_cost_per_order AS DOUBLE)
        - CAST(cs.packaging_cost_per_order AS DOUBLE) AS variable_cm,
    s.night_enabled,
    e.experiment_group
FROM stg_orders_clean d
LEFT JOIN stg_refunds r
    ON d.order_id = r.parent_order_id
JOIN raw_cost_rider_by_hour cr
    ON d.hour_ist = cr.hour
CROSS JOIN raw_cost_sheet cs
JOIN raw_stores s
    ON d.store_id = s.store_id
LEFT JOIN raw_experiment_assignment e
    ON d.customer_id = e.customer_id
WHERE d.status = 'DELIVERED';
