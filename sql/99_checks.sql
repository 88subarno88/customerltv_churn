-- Data validation: every row must say PASS. Run by src/checks.py.

SELECT 'raw orders = 99,441' AS check_name,
       CASE WHEN (SELECT COUNT(*) FROM orders) = 99441 THEN 'PASS' ELSE 'FAIL' END AS result,
       (SELECT COUNT(*) FROM orders)::VARCHAR AS detail
UNION ALL
SELECT 'every order has a customer',
       CASE WHEN (SELECT COUNT(*) FROM orders o LEFT JOIN customers c USING (customer_id)
                  WHERE c.customer_id IS NULL) = 0 THEN 'PASS' ELSE 'FAIL' END,
       ''
UNION ALL
SELECT 'order_facts has one row per order_id',
       CASE WHEN (SELECT COUNT(*) FROM order_facts) = (SELECT COUNT(DISTINCT order_id) FROM order_facts)
            THEN 'PASS' ELSE 'FAIL' END,
       (SELECT COUNT(*) FROM order_facts)::VARCHAR
UNION ALL
SELECT 'no canceled/unavailable orders in order_facts',
       CASE WHEN (SELECT COUNT(*) FROM order_facts
                  WHERE order_status IN ('canceled', 'unavailable')) = 0 THEN 'PASS' ELSE 'FAIL' END,
       ''
UNION ALL
SELECT 'no orders on/after data end',
       CASE WHEN (SELECT MAX(purchase_ts) FROM order_facts) < TIMESTAMP '{data_end}'
            THEN 'PASS' ELSE 'FAIL' END,
       (SELECT MAX(purchase_ts) FROM order_facts)::VARCHAR
UNION ALL
SELECT 'order value within 3% of payments (total)',
       CASE WHEN ABS(SUM(paid_value) / SUM(order_value) - 1) < 0.03 THEN 'PASS' ELSE 'FAIL' END,
       ROUND(SUM(paid_value) / SUM(order_value), 4)::VARCHAR
FROM order_facts
UNION ALL
SELECT 'customer_features one row per person',
       CASE WHEN (SELECT COUNT(*) FROM customer_features)
               = (SELECT COUNT(DISTINCT customer_unique_id) FROM order_facts) THEN 'PASS' ELSE 'FAIL' END,
       (SELECT COUNT(*) FROM customer_features)::VARCHAR
UNION ALL
SELECT 'customer_features revenue = order_facts revenue',
       CASE WHEN ABS((SELECT SUM(total_value) FROM customer_features)
                   - (SELECT SUM(order_value) FROM order_facts)) < 1 THEN 'PASS' ELSE 'FAIL' END,
       ''
UNION ALL
SELECT 'train snapshot uses only pre-cutoff orders',
       CASE WHEN (SELECT MAX(last_purchase) FROM churn_train) < DATE '{cutoff_train}'
            THEN 'PASS' ELSE 'FAIL' END,
       (SELECT MAX(last_purchase) FROM churn_train)::VARCHAR
UNION ALL
SELECT 'test label window ends inside the data',
       CASE WHEN DATE '{cutoff_test}' + INTERVAL {label_days} DAY <= DATE '{data_end}'
            THEN 'PASS' ELSE 'FAIL' END,
       (DATE '{cutoff_test}' + INTERVAL {label_days} DAY)::VARCHAR
UNION ALL
SELECT 'RFM covers every customer',
       CASE WHEN (SELECT COUNT(*) FROM customer_rfm) = (SELECT COUNT(*) FROM customer_features)
            THEN 'PASS' ELSE 'FAIL' END,
       ''
UNION ALL
SELECT 'first_orders: one row per customer',
       CASE WHEN (SELECT COUNT(*) FROM first_orders)
               = (SELECT COUNT(DISTINCT customer_unique_id) FROM first_orders) THEN 'PASS' ELSE 'FAIL' END,
       (SELECT COUNT(*) FROM first_orders)::VARCHAR;
