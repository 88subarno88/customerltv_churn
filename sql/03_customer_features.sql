-- Customer snapshot as of {cutoff}, with a "bought again?" label for the
-- next {label_days} days. Run once per cutoff by src/build_db.py.
--
-- Leakage rule: a delivery date or a review only counts if it happened
-- BEFORE the cutoff. An order bought before the cutoff but delivered after it
-- is "pending" at the cutoff, so its lateness and review are unknown.

CREATE OR REPLACE TABLE {table} AS
WITH hist AS (
    SELECT
        f.*,
        CASE WHEN f.delivered_ts < TIMESTAMP '{cutoff}' THEN f.days_late END  AS k_days_late,
        CASE WHEN f.delivered_ts < TIMESTAMP '{cutoff}' THEN f.is_late END    AS k_is_late,
        CASE WHEN f.delivered_ts < TIMESTAMP '{cutoff}' THEN f.delivery_days END AS k_delivery_days,
        CASE WHEN f.review_ts    < TIMESTAMP '{cutoff}' THEN f.review_score END AS k_review,
        ROW_NUMBER() OVER (PARTITION BY f.customer_unique_id
                           ORDER BY f.purchase_ts DESC, f.order_id)            AS rn_last,
        ROW_NUMBER() OVER (PARTITION BY f.customer_unique_id
                           ORDER BY f.purchase_ts, f.order_id)                 AS rn_first
    FROM order_facts f
    WHERE f.purchase_ts < TIMESTAMP '{cutoff}'
),
agg AS (
    SELECT
        customer_unique_id,
        MIN(purchase_date)                                   AS first_purchase,
        MAX(purchase_date)                                   AS last_purchase,
        COUNT(*)                                             AS n_orders,
        COUNT(DISTINCT purchase_date)                        AS n_purchase_days,
        SUM(order_value)                                     AS total_value,
        SUM(order_value) / COUNT(DISTINCT purchase_date)     AS avg_occasion_value,
        MAX(order_value)                                     AS max_order_value,
        AVG(freight_share)                                   AS avg_freight_share,
        AVG(installments)                                    AS avg_installments,
        MAX(used_voucher)                                    AS ever_voucher,
        COUNT(DISTINCT main_category)                        AS n_distinct_categories,
        AVG(k_review)                                        AS avg_review,
        MIN(k_review)                                        AS min_review,
        AVG(k_is_late)                                       AS pct_late,
        MAX(k_days_late)                                     AS worst_days_late,
        AVG(k_delivery_days)                                 AS avg_delivery_days
    FROM hist
    GROUP BY customer_unique_id
),
last_o AS (
    SELECT
        customer_unique_id,
        customer_state,
        order_value          AS last_order_value,
        freight_share        AS last_freight_share,
        n_items              AS last_n_items,
        n_sellers            AS last_n_sellers,
        main_category        AS last_category,
        main_payment_type    AS last_payment_type,
        installments         AS last_installments,
        k_review             AS last_review,
        k_is_late            AS last_is_late,
        k_days_late          AS last_days_late,
        k_delivery_days      AS last_delivery_days,
        promised_days        AS last_promised_days,
        CASE WHEN k_delivery_days IS NULL THEN 1 ELSE 0 END AS last_pending
    FROM hist WHERE rn_last = 1
),
first_o AS (
    SELECT customer_unique_id, order_value AS first_order_value
    FROM hist WHERE rn_first = 1
),
label AS (
    SELECT DISTINCT customer_unique_id, 1 AS bought_again
    FROM order_facts
    WHERE purchase_ts >= TIMESTAMP '{cutoff}'
      AND purchase_ts <  TIMESTAMP '{cutoff}' + INTERVAL {label_days} DAY
)
SELECT
    DATE '{cutoff}'                                          AS cutoff,
    a.*,
    DATE_DIFF('day', a.last_purchase,  DATE '{cutoff}')      AS recency_days,
    DATE_DIFF('day', a.first_purchase, DATE '{cutoff}')      AS tenure_days,
    l.* EXCLUDE (customer_unique_id),
    fo.first_order_value,
    COALESCE(lb.bought_again, 0)                             AS bought_again
FROM agg a
JOIN last_o  l  USING (customer_unique_id)
JOIN first_o fo USING (customer_unique_id)
LEFT JOIN label lb USING (customer_unique_id);
