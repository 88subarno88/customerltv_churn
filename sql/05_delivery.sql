-- Late delivery -> review score -> repurchase.
--
-- Unit: each customer's FIRST purchase occasion, delivered, with a full
-- {label_days}-day follow-up inside the data (first purchase before
-- {data_end} - {label_days} days). Repurchase = any order on a LATER day within
-- {label_days} days (same-day extra orders are split baskets, not repeats).

CREATE OR REPLACE TABLE first_orders AS
WITH ranked AS (
    SELECT f.*,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_ts, order_id) AS rn
    FROM order_facts f
),
first_o AS (
    SELECT * FROM ranked WHERE rn = 1
),
nxt AS (
    SELECT fo.customer_unique_id,
           MIN(f.purchase_date) AS next_purchase_date
    FROM first_o fo
    JOIN order_facts f
      ON f.customer_unique_id = fo.customer_unique_id
     AND f.purchase_date > fo.purchase_date
    GROUP BY fo.customer_unique_id
)
SELECT
    fo.customer_unique_id,
    fo.order_id,
    fo.purchase_date,
    fo.customer_state,
    fo.main_category,
    fo.order_value,
    fo.freight_share,
    fo.installments,
    fo.main_payment_type,
    fo.n_items,
    fo.n_sellers,
    fo.promised_days,
    fo.delivery_days,
    fo.days_late,
    fo.is_late,
    fo.review_score,
    CASE WHEN fo.days_late <= 0  THEN '0: on time'
         WHEN fo.days_late <= 3  THEN '1: 1-3 days late'
         WHEN fo.days_late <= 7  THEN '2: 4-7 days late'
         WHEN fo.days_late <= 14 THEN '3: 8-14 days late'
         ELSE                         '4: 15+ days late' END            AS late_bucket,
    CASE WHEN n.next_purchase_date IS NOT NULL
          AND n.next_purchase_date < fo.purchase_date + INTERVAL {label_days} DAY
         THEN 1 ELSE 0 END                                               AS repurchase_180d
FROM first_o fo
LEFT JOIN nxt n USING (customer_unique_id)
WHERE fo.is_delivered
  AND fo.purchase_date < DATE '{data_end}' - INTERVAL {label_days} DAY;

CREATE OR REPLACE TABLE delivery_summary AS
SELECT
    late_bucket,
    COUNT(*)                                   AS customers,
    ROUND(AVG(review_score), 3)                AS avg_review,
    ROUND(100.0 * AVG(CASE WHEN review_score <= 2 THEN 1 ELSE 0 END), 1) AS pct_review_1_2,
    ROUND(100.0 * AVG(repurchase_180d), 2)     AS repurchase_pct
FROM first_orders
GROUP BY late_bucket
ORDER BY late_bucket;
