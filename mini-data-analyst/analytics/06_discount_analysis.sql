-- 6.1. Перевірка полів для аналізу знижок

SELECT
    table_name,
    column_name,
    data_type

FROM information_schema.columns

WHERE table_schema = 'ecommerce'
  AND table_name IN ('orders', 'order_items')
  AND (
      column_name ILIKE '%discount%'
      OR column_name ILIKE '%price%'
      OR column_name ILIKE '%cost%'
      OR column_name ILIKE '%total%'
      OR column_name ILIKE '%quantity%'
  )

ORDER BY table_name, ordinal_position;




-- 6.2. Перевірка розрахунку знижок

SELECT
    o.order_id,

    ROUND(
        SUM(oi.unit_price_usd * oi.quantity),
        2
    ) AS original_amount,

    ROUND(
        SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        ),
        2
    ) AS discounted_amount,

    o.total_usd AS actual_order_total,

    ROUND(
        o.total_usd
        - SUM(
            oi.unit_price_usd
            * oi.quantity
            * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        ),
        2
    ) AS difference

FROM ecommerce.orders o

JOIN ecommerce.order_items oi
    ON o.order_id = oi.order_id

GROUP BY
    o.order_id,
    o.total_usd,
    o.discount_pct

ORDER BY o.order_id

LIMIT 10;




-- 6.3. Розподіл замовлень за розміром знижки

SELECT
    COALESCE(discount_pct, 0) AS discount_pct,

    COUNT(*) AS total_orders,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS orders_share_pct,

    ROUND(
        SUM(total_usd), 2
    ) AS revenue,

    ROUND(
        AVG(total_usd), 2
    ) AS avg_order_value

FROM ecommerce.orders

GROUP BY COALESCE(discount_pct, 0)

ORDER BY discount_pct;



-- 6.4. Аналіз валового прибутку та маржі
-- за рівнями знижок

WITH order_costs AS (
    SELECT
        order_id,

        SUM(
            unit_cost_usd * quantity
        ) AS total_cost

    FROM ecommerce.order_items

    GROUP BY order_id
)

SELECT
    COALESCE(o.discount_pct, 0) AS discount_pct,

    COUNT(*) AS total_orders,

    ROUND(
        SUM(o.total_usd), 2
    ) AS revenue,

    ROUND(
        SUM(oc.total_cost), 2
    ) AS total_cost,

    ROUND(
        SUM(o.total_usd - oc.total_cost), 2
    ) AS gross_profit,

    ROUND(
        100.0 * SUM(o.total_usd - oc.total_cost)
        / NULLIF(SUM(o.total_usd), 0),
        2
    ) AS gross_margin_pct,

    ROUND(
        AVG(o.total_usd - oc.total_cost),
        2
    ) AS avg_profit_per_order

FROM ecommerce.orders o

JOIN order_costs oc
    ON o.order_id = oc.order_id

GROUP BY COALESCE(o.discount_pct, 0)

ORDER BY discount_pct;




-- 6.5. Аналіз загальної суми наданих знижок

WITH order_values AS (
    SELECT
        o.order_id,
        COALESCE(o.discount_pct, 0) AS discount_pct,
        o.total_usd,

        SUM(
            oi.unit_price_usd * oi.quantity
        ) AS original_amount

    FROM ecommerce.orders o

    JOIN ecommerce.order_items oi
        ON o.order_id = oi.order_id

    GROUP BY
        o.order_id,
        o.discount_pct,
        o.total_usd
)

SELECT
    discount_pct,

    COUNT(*) AS total_orders,

    ROUND(
        SUM(original_amount), 2
    ) AS original_revenue,

    ROUND(
        SUM(original_amount - total_usd), 2
    ) AS total_discount_amount,

    ROUND(
        SUM(total_usd), 2
    ) AS actual_revenue,

    ROUND(
        100.0 * SUM(original_amount - total_usd)
        / NULLIF(SUM(original_amount), 0),
        2
    ) AS effective_discount_pct

FROM order_values

GROUP BY discount_pct

ORDER BY discount_pct;





-- 6.6. Розподіл замовлень за розміром знижки

SELECT
    CASE
        WHEN discount_pct IS NULL THEN 'Невідомо'
        WHEN discount_pct = 0 THEN 'Без знижки'
        WHEN discount_pct <= 10 THEN '0-10%'
        WHEN discount_pct <= 20 THEN '10-20%'
        WHEN discount_pct <= 30 THEN '20-30%'
        ELSE 'Понад 30%'
    END AS discount_group,
    COUNT(*) AS orders_count,
    ROUND(AVG(total_usd), 2) AS avg_order_value_usd,
    ROUND(SUM(total_usd), 2) AS revenue_usd
FROM ecommerce.orders
GROUP BY 1
ORDER BY MIN(discount_pct) NULLS LAST;

