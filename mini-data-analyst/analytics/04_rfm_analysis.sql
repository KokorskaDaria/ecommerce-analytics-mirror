-- 4.1. Розрахунок RFM-показників

WITH analysis_date AS (
    SELECT
        MAX(order_time)::date + 1 AS current_date
    FROM ecommerce.orders
)

SELECT
    o.customer_id,

    a.current_date
        - MAX(o.order_time)::date AS recency,

    COUNT(o.order_id) AS frequency,

    ROUND(
        SUM(o.total_usd), 2
    ) AS monetary

FROM ecommerce.orders o
CROSS JOIN analysis_date a

GROUP BY
    o.customer_id,
    a.current_date

ORDER BY monetary DESC;



-- 4.2. Присвоєння RFM-оцінок клієнтам

WITH analysis_date AS (
    SELECT
        MAX(order_time)::date + 1 AS current_date
    FROM ecommerce.orders
),

rfm AS (
    SELECT
        o.customer_id,

        a.current_date
            - MAX(o.order_time)::date AS recency,

        COUNT(o.order_id) AS frequency,

        ROUND(
            SUM(o.total_usd), 2
        ) AS monetary

    FROM ecommerce.orders o
    CROSS JOIN analysis_date a

    GROUP BY
        o.customer_id,
        a.current_date
),

rfm_scores AS (
    SELECT
        *,

        -- R: давність останньої покупки
        NTILE(5) OVER (
            ORDER BY recency DESC, customer_id
        ) AS r_score,

        -- F: кількість покупок
        CASE
            WHEN frequency = 1 THEN 1
            WHEN frequency = 2 THEN 2
            WHEN frequency = 3 THEN 3
            WHEN frequency = 4 THEN 4
            ELSE 5
        END AS f_score,

        -- M: загальна сума покупок
        NTILE(5) OVER (
            ORDER BY monetary ASC, customer_id
        ) AS m_score

    FROM rfm
)

SELECT
    customer_id,
    recency,
    frequency,
    monetary,

    r_score,
    f_score,
    m_score,

    r_score + f_score + m_score AS rfm_total

FROM rfm_scores

ORDER BY rfm_total DESC, monetary DESC;


-- 4.3. RFM-сегментація клієнтів

WITH analysis_date AS (
    SELECT
        MAX(order_time)::date + 1 AS current_date
    FROM ecommerce.orders
),

rfm AS (
    SELECT
        o.customer_id,

        a.current_date
            - MAX(o.order_time)::date AS recency,

        COUNT(o.order_id) AS frequency,

        ROUND(
            SUM(o.total_usd), 2
        ) AS monetary

    FROM ecommerce.orders o
    CROSS JOIN analysis_date a

    GROUP BY
        o.customer_id,
        a.current_date
),

rfm_scores AS (
    SELECT
        *,

        NTILE(5) OVER (
            ORDER BY recency DESC, customer_id
        ) AS r_score,

        CASE
            WHEN frequency = 1 THEN 1
            WHEN frequency = 2 THEN 2
            WHEN frequency = 3 THEN 3
            WHEN frequency = 4 THEN 4
            ELSE 5
        END AS f_score,

        NTILE(5) OVER (
            ORDER BY monetary ASC, customer_id
        ) AS m_score

    FROM rfm
),

rfm_segments AS (
    SELECT
        *,

        CASE
            WHEN r_score >= 4
                 AND f_score >= 4
                 AND m_score >= 4
                THEN 'Champions'

            WHEN r_score >= 3
                 AND f_score >= 4
                THEN 'Loyal Customers'

            WHEN r_score >= 4
                 AND f_score <= 2
                THEN 'New Customers'

            WHEN r_score <= 2
                 AND f_score >= 3
                THEN 'At Risk'

            ELSE 'Others'

        END AS segment

    FROM rfm_scores
)

SELECT
    segment,

    COUNT(*) AS customers_count,

    ROUND(
        AVG(recency), 2
    ) AS avg_recency,

    ROUND(
        AVG(frequency), 2
    ) AS avg_frequency,

    ROUND(
        AVG(monetary), 2
    ) AS avg_monetary,

    ROUND(
        SUM(monetary), 2
    ) AS total_revenue,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS customers_share_pct

FROM rfm_segments

GROUP BY segment

ORDER BY total_revenue DESC;

-- 4.4. Аналіз частоти покупок клієнтів

WITH customer_orders AS (
    SELECT
        customer_id,
        COUNT(order_id) AS frequency
    FROM ecommerce.orders
    GROUP BY customer_id
)

SELECT
    frequency,
    COUNT(*) AS customers_count,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS customers_share_pct

FROM customer_orders

GROUP BY frequency
ORDER BY frequency;



-- 4.5. Частота покупок без дат і сум замовлень

SELECT
    customer_id,
    COUNT(DISTINCT order_id) AS orders_count
FROM ecommerce.orders
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY orders_count DESC, customer_id;

