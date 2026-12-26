-- RFM segmentation on the latest snapshot (customer_features).
--
-- R and M are quintiles (5 = best). F cannot be a quintile here: 97% of
-- customers have exactly one purchase occasion, so NTILE(5) would split
-- identical customers into different "frequency" groups at random.
-- F is therefore a business rule: 1 = one occasion, 2 = two, 3 = three or more.
-- customer_unique_id breaks ties inside NTILE so quintiles are the same on every run.

CREATE OR REPLACE TABLE customer_rfm AS
WITH scored AS (
    SELECT
        customer_unique_id,
        recency_days,
        n_purchase_days                                   AS frequency,
        total_value                                       AS monetary,
        NTILE(5) OVER (ORDER BY recency_days DESC, customer_unique_id) AS r_score,
        CASE WHEN n_purchase_days >= 3 THEN 3
             ELSE n_purchase_days END                     AS f_score,
        NTILE(5) OVER (ORDER BY total_value, customer_unique_id)        AS m_score
    FROM customer_features
)
SELECT
    *,
    CASE
        WHEN f_score >= 2 AND r_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN f_score >= 2 AND r_score >= 3                  THEN 'Loyal'
        WHEN f_score >= 2                                   THEN 'At-risk repeaters'
        WHEN r_score >= 4 AND m_score >= 4                  THEN 'New big spenders'
        WHEN r_score >= 4                                   THEN 'New customers'
        WHEN r_score  = 3                                   THEN 'Cooling down'
        WHEN m_score >= 4                                   THEN 'Lapsed big spenders'
        ELSE                                                     'Hibernating'
    END AS segment
FROM scored;

CREATE OR REPLACE TABLE rfm_segment_summary AS
SELECT
    segment,
    COUNT(*)                               AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_customers,
    ROUND(AVG(recency_days), 0)            AS avg_recency_days,
    ROUND(AVG(frequency), 2)               AS avg_frequency,
    ROUND(AVG(monetary), 2)                AS avg_monetary,
    ROUND(SUM(monetary), 0)                AS total_revenue,
    ROUND(100.0 * SUM(monetary) / SUM(SUM(monetary)) OVER (), 1) AS pct_revenue
FROM customer_rfm
GROUP BY segment
ORDER BY total_revenue DESC;
