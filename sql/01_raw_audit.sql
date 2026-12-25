-- =============================================================================
-- 01_raw_audit.sql
-- Purpose: Audit raw dataset anomalies BEFORE modifying or dropping any rows.
-- Locks exact answers for Q10 (duplicate rows) and Q11 (raw UTC rows).
-- Requires raw tables ingested by src/build_db.py with created_at AS VARCHAR.
-- =============================================================================

CREATE OR REPLACE TABLE raw_audit_summary AS
WITH ranked AS (
    SELECT
        order_id,
        status,
        is_test,
        source_system,
        created_at,
        city,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at
        ) AS rn
    FROM raw_orders
)
SELECT
    COUNT(*)                                                                AS total_raw_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' OR created_at LIKE '%Z' THEN 1 ELSE 0 END)
                                                                            AS raw_utc_rows,
    SUM(CASE WHEN rn > 1 THEN 1 ELSE 0 END)                                 AS duplicate_order_rows_removed,
    SUM(CASE WHEN rn > 1 AND NOT is_test THEN 1 ELSE 0 END)                 AS duplicate_non_test_rows,
    SUM(CASE WHEN rn > 1 AND NOT is_test AND status = 'DELIVERED' THEN 1 ELSE 0 END)
                                                                            AS duplicate_delivered_non_test_rows,
    SUM(CASE WHEN is_test THEN 1 ELSE 0 END)                                AS raw_test_rows,
    SUM(CASE WHEN rn = 1 AND is_test THEN 1 ELSE 0 END)                     AS deduped_test_rows,
    COUNT(DISTINCT city)                                                    AS distinct_raw_city_spellings
FROM ranked;
