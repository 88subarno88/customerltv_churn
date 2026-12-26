-- One row per valid order, keyed to the real person (customer_unique_id).
--
-- Notes on the raw data:
--   * customers.customer_id is created per ORDER. The person is
--     customer_unique_id (99,441 customer_ids -> 96,096 people).
--   * canceled / unavailable orders are not purchases; 775 orders have no items.
--   * order value = item price + freight. Payments are ~1% higher because of
--     card installment interest, which is not revenue for the shop.
--   * 547 orders have more than one review: average them.
--   * orders from {data_end} onward are dropped (the export tails off).

CREATE OR REPLACE TABLE order_facts AS
WITH items AS (
    SELECT
        i.order_id,
        SUM(i.price)                     AS items_value,
        SUM(i.freight_value)             AS freight_value,
        COUNT(*)                         AS n_items,
        COUNT(DISTINCT i.seller_id)      AS n_sellers,
        COUNT(DISTINCT p.product_category_name) AS n_categories,
        -- category of the most expensive item in the order
        -- (ties broken by name so the result never changes between runs)
        ARG_MAX(COALESCE(t.product_category_name_english, p.product_category_name, 'unknown'),
                (i.price, COALESCE(t.product_category_name_english,
                                   p.product_category_name, 'unknown'))) AS main_category
    FROM order_items i
    LEFT JOIN products p USING (product_id)
    LEFT JOIN category_translation t USING (product_category_name)
    GROUP BY i.order_id
),
pay AS (
    SELECT
        order_id,
        SUM(payment_value)               AS paid_value,
        MAX(payment_installments)        AS installments,
        ARG_MAX(payment_type, (payment_value, payment_type)) AS main_payment_type,
        MAX(CASE WHEN payment_type = 'voucher' THEN 1 ELSE 0 END) AS used_voucher
    FROM order_payments
    GROUP BY order_id
),
rev AS (
    SELECT order_id, AVG(review_score) AS review_score,
           MIN(review_creation_date) AS review_ts
    FROM order_reviews
    GROUP BY order_id
)
SELECT
    o.order_id,
    c.customer_unique_id,
    c.customer_state,
    o.order_status,
    o.order_purchase_timestamp                         AS purchase_ts,
    CAST(o.order_purchase_timestamp AS DATE)           AS purchase_date,
    it.items_value + it.freight_value                  AS order_value,
    it.items_value,
    it.freight_value,
    it.freight_value / NULLIF(it.items_value + it.freight_value, 0) AS freight_share,
    it.n_items,
    it.n_sellers,
    it.n_categories,
    it.main_category,
    py.paid_value,
    py.installments,
    py.main_payment_type,
    py.used_voucher,
    rv.review_score,
    rv.review_ts,
    o.order_delivered_customer_date                    AS delivered_ts,
    o.order_delivered_customer_date IS NOT NULL         AS is_delivered,
    DATE_DIFF('day', o.order_purchase_timestamp, o.order_delivered_customer_date)  AS delivery_days,
    DATE_DIFF('day', o.order_purchase_timestamp, o.order_estimated_delivery_date)  AS promised_days,
    -- positive = arrived after the promised date
    DATE_DIFF('day', CAST(o.order_estimated_delivery_date AS DATE),
                     CAST(o.order_delivered_customer_date AS DATE))                AS days_late,
    CASE WHEN o.order_delivered_customer_date IS NULL THEN NULL
         WHEN CAST(o.order_delivered_customer_date AS DATE)
              > CAST(o.order_estimated_delivery_date AS DATE) THEN 1 ELSE 0 END    AS is_late
FROM orders o
JOIN customers c USING (customer_id)
JOIN items it USING (order_id)
LEFT JOIN pay py USING (order_id)
LEFT JOIN rev rv USING (order_id)
WHERE o.order_status NOT IN ('canceled', 'unavailable')
  AND o.order_purchase_timestamp < DATE '{data_end}';
