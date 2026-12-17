-- 8.1. Розрахунок виручки за товарами

SELECT
    oi.product_id,

    SUM(oi.quantity) AS units_sold,

    COUNT(DISTINCT oi.order_id) AS orders_count,

    ROUND(
        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        ),
        2
    ) AS revenue,

    ROUND(
        SUM(
            oi.unit_cost_usd * oi.quantity
        ),
        2
    ) AS total_cost,

    ROUND(
        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
            - oi.unit_cost_usd * oi.quantity
        ),
        2
    ) AS gross_profit

FROM ecommerce.order_items oi

JOIN ecommerce.orders o
    ON oi.order_id = o.order_id

GROUP BY oi.product_id

ORDER BY revenue DESC;




-- 8.2. ABC-класифікація товарів
-- за накопичувальною часткою виручки

WITH product_revenue AS (
    SELECT
        oi.product_id,

        SUM(oi.quantity) AS units_sold,

        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        ) AS revenue

    FROM ecommerce.order_items oi

    JOIN ecommerce.orders o
        ON oi.order_id = o.order_id

    GROUP BY oi.product_id
),

abc_calculation AS (
    SELECT
        product_id,
        units_sold,
        revenue,

        SUM(revenue) OVER (
            ORDER BY revenue DESC, product_id
            ROWS BETWEEN UNBOUNDED PRECEDING
            AND CURRENT ROW
        ) AS cumulative_revenue,

        SUM(revenue) OVER () AS total_revenue

    FROM product_revenue
),

abc_shares AS (
    SELECT
        *,

        ROUND(
            100.0 * revenue
            / NULLIF(total_revenue, 0),
            2
        ) AS revenue_share_pct,

        ROUND(
            100.0 * cumulative_revenue
            / NULLIF(total_revenue, 0),
            2
        ) AS cumulative_share_pct

    FROM abc_calculation
)

SELECT
    product_id,

    units_sold,

    ROUND(revenue, 2) AS revenue,

    revenue_share_pct,

    cumulative_share_pct,

    CASE
        WHEN cumulative_revenue - revenue
             < total_revenue * 0.80
            THEN 'A'

        WHEN cumulative_revenue - revenue
             < total_revenue * 0.95
            THEN 'B'

        ELSE 'C'
    END AS abc_category

FROM abc_shares

ORDER BY revenue DESC, product_id;




-- 8.3. Підсумкова статистика ABC-категорій

WITH product_revenue AS (
    SELECT
        oi.product_id,

        SUM(oi.quantity) AS units_sold,

        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        ) AS revenue

    FROM ecommerce.order_items oi

    JOIN ecommerce.orders o
        ON oi.order_id = o.order_id

    GROUP BY oi.product_id
),

abc_calculation AS (
    SELECT
        product_id,
        units_sold,
        revenue,

        SUM(revenue) OVER (
            ORDER BY revenue DESC, product_id
            ROWS BETWEEN UNBOUNDED PRECEDING
            AND CURRENT ROW
        ) AS cumulative_revenue,

        SUM(revenue) OVER () AS total_revenue

    FROM product_revenue
),

abc_categories AS (
    SELECT
        product_id,
        units_sold,
        revenue,

        CASE
            WHEN cumulative_revenue - revenue
                 < total_revenue * 0.80
                THEN 'A'

            WHEN cumulative_revenue - revenue
                 < total_revenue * 0.95
                THEN 'B'

            ELSE 'C'
        END AS abc_category

    FROM abc_calculation
)

SELECT
    abc_category,

    COUNT(*) AS products_count,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS products_share_pct,

    SUM(units_sold) AS units_sold,

    ROUND(
        SUM(revenue), 2
    ) AS revenue,

    ROUND(
        100.0 * SUM(revenue)
        / NULLIF(SUM(SUM(revenue)) OVER (), 0),
        2
    ) AS revenue_share_pct

FROM abc_categories

GROUP BY abc_category

ORDER BY abc_category;





-- 8.4. Виручка за товарами без даних про собівартість

SELECT
    oi.product_id,
    SUM(oi.quantity) AS units_sold,
    ROUND(
        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - o.discount_pct / 100.0)
        ), 2
    ) AS revenue_usd
FROM ecommerce.order_items AS oi
JOIN ecommerce.orders AS o
    ON oi.order_id = o.order_id
GROUP BY oi.product_id
ORDER BY revenue_usd DESC;


SELECT current_database();







