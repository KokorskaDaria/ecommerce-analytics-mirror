-- 7.1. Розподіл проданих товарів
-- за ціновими сегментами

WITH price_segments AS (
    SELECT
        oi.order_id,
        oi.unit_price_usd,
        oi.unit_cost_usd,
        oi.quantity,

        CASE
            WHEN oi.unit_price_usd < 25
                THEN '1. Budget (< $25)'

            WHEN oi.unit_price_usd < 50
                THEN '2. Economy ($25-49)'

            WHEN oi.unit_price_usd < 100
                THEN '3. Mid-range ($50-99)'

            WHEN oi.unit_price_usd < 200
                THEN '4. Premium ($100-199)'

            ELSE '5. Luxury ($200+)'
        END AS price_segment

    FROM ecommerce.order_items oi
)

SELECT
    price_segment,

    COUNT(*) AS order_items_count,

    SUM(quantity) AS units_sold,

    ROUND(
        AVG(unit_price_usd), 2
    ) AS avg_unit_price,

    ROUND(
        SUM(unit_price_usd * quantity), 2
    ) AS revenue_before_discounts,

    ROUND(
        SUM(unit_cost_usd * quantity), 2
    ) AS total_cost

FROM price_segments

GROUP BY price_segment

ORDER BY price_segment;



-- 7.2. Аналіз валового прибутку та маржі
-- за ціновими сегментами

WITH price_segments AS (
    SELECT
        oi.order_id,
        oi.quantity,
        oi.unit_price_usd,
        oi.unit_cost_usd,

        COALESCE(o.discount_pct, 0) AS discount_pct,

        CASE
            WHEN oi.unit_price_usd < 25
                THEN '1. Budget (< $25)'

            WHEN oi.unit_price_usd < 50
                THEN '2. Economy ($25-49)'

            WHEN oi.unit_price_usd < 100
                THEN '3. Mid-range ($50-99)'

            WHEN oi.unit_price_usd < 200
                THEN '4. Premium ($100-199)'

            ELSE '5. Luxury ($200+)'
        END AS price_segment

    FROM ecommerce.order_items oi

    JOIN ecommerce.orders o
        ON oi.order_id = o.order_id
),

segment_finances AS (
    SELECT
        price_segment,
        quantity,

        unit_price_usd * quantity
            * (1 - discount_pct / 100.0)
            AS revenue,

        unit_cost_usd * quantity
            AS total_cost

    FROM price_segments
)

SELECT
    price_segment,

    SUM(quantity) AS units_sold,

    ROUND(
        SUM(revenue), 2
    ) AS revenue,

    ROUND(
        SUM(total_cost), 2
    ) AS total_cost,

    ROUND(
        SUM(revenue - total_cost), 2
    ) AS gross_profit,

    ROUND(
        100.0 * SUM(revenue - total_cost)
        / NULLIF(SUM(revenue), 0),
        2
    ) AS gross_margin_pct,

    ROUND(
        SUM(revenue - total_cost)
        / NULLIF(SUM(quantity), 0),
        2
    ) AS avg_profit_per_unit

FROM segment_finances

GROUP BY price_segment

ORDER BY price_segment;




-- 7.3. Частка цінових сегментів
-- у загальному валовому прибутку

WITH segment_data AS (
    SELECT
        CASE
            WHEN oi.unit_price_usd < 25
                THEN '1. Budget'
            WHEN oi.unit_price_usd < 50
                THEN '2. Economy'
            WHEN oi.unit_price_usd < 100
                THEN '3. Mid-range'
            WHEN oi.unit_price_usd < 200
                THEN '4. Premium'
            ELSE '5. Luxury'
        END AS price_segment,

        oi.quantity,

        oi.unit_price_usd * oi.quantity
        * (1 - COALESCE(o.discount_pct, 0) / 100.0)
        AS revenue,

        oi.unit_cost_usd * oi.quantity
        AS total_cost

    FROM ecommerce.order_items oi

    JOIN ecommerce.orders o
        ON oi.order_id = o.order_id
),

segment_profit AS (
    SELECT
        price_segment,

        SUM(quantity) AS units_sold,

        SUM(revenue - total_cost) AS gross_profit

    FROM segment_data

    GROUP BY price_segment
)

SELECT
    price_segment,

    units_sold,

    ROUND(
        gross_profit, 2
    ) AS gross_profit,

    ROUND(
        100.0 * gross_profit
        / NULLIF(SUM(gross_profit) OVER (), 0),
        2
    ) AS profit_share_pct,

    ROUND(
        100.0 * units_sold
        / NULLIF(SUM(units_sold) OVER (), 0),
        2
    ) AS units_share_pct

FROM segment_profit

ORDER BY gross_profit DESC;





-- 7.4. Цінові сегменти без собівартості

WITH price_segments AS (
    SELECT
        oi.product_id,
        oi.quantity,
        oi.unit_price_usd,
        CASE
            WHEN oi.unit_price_usd < 25 THEN 'До 25 USD'
            WHEN oi.unit_price_usd < 50 THEN '25-49.99 USD'
            WHEN oi.unit_price_usd < 100 THEN '50-99.99 USD'
            WHEN oi.unit_price_usd < 200 THEN '100-199.99 USD'
            ELSE '200+ USD'
        END AS price_segment
    FROM ecommerce.order_items AS oi
)
SELECT
    price_segment,
    COUNT(*) AS order_item_rows,
    SUM(quantity) AS units_sold,
    ROUND(AVG(unit_price_usd), 2) AS avg_unit_price_usd,
    ROUND(SUM(unit_price_usd * quantity), 2)
        AS gross_sales_before_discount_usd
FROM price_segments
GROUP BY price_segment
ORDER BY MIN(unit_price_usd);

