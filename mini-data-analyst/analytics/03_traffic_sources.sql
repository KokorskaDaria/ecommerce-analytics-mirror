-- 3.1. Аналіз фінансових показників
-- за джерелами трафіку

SELECT
    s.source,

    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE s.has_order = TRUE
    ) AS total_orders,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE s.has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate,

    COALESCE(
        ROUND(SUM(o.total_usd), 2), 0
    ) AS revenue,

    ROUND(
        AVG(o.total_usd), 2
    ) AS avg_order_value

FROM ecommerce.v_session_funnel s

LEFT JOIN ecommerce.orders o
    ON o.session_id = s.session_id

GROUP BY s.source
ORDER BY revenue DESC;


-- 3.2. Частка джерел трафіку в загальній виручці

SELECT
    s.source,

    COUNT(o.order_id) AS total_orders,

    ROUND(
        SUM(o.total_usd), 2
    ) AS revenue,

    ROUND(
        100.0 * SUM(o.total_usd)
        / NULLIF(
            SUM(SUM(o.total_usd)) OVER (), 0
        ),
        2
    ) AS revenue_share_pct

FROM ecommerce.v_session_funnel s

JOIN ecommerce.orders o
    ON o.session_id = s.session_id

GROUP BY s.source
ORDER BY revenue_share_pct DESC;


-- 3.3. Аналіз валового прибутку
-- за джерелами трафіку

WITH order_costs AS (
    SELECT
        oi.order_id,
        SUM(
            oi.unit_cost_usd * oi.quantity
        ) AS total_cost
    FROM ecommerce.order_items oi
    GROUP BY oi.order_id
)

SELECT
    s.source,

    COUNT(o.order_id) AS total_orders,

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
    ) AS gross_margin_pct

FROM ecommerce.orders o

JOIN ecommerce.v_session_funnel s
    ON s.session_id = o.session_id

JOIN order_costs oc
    ON oc.order_id = o.order_id

GROUP BY s.source

ORDER BY gross_profit DESC;


-- 3.4. Аналіз джерел трафіку за пристроями

SELECT
    s.source,
    s.device,

    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE s.has_order = TRUE
    ) AS total_orders,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE s.has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate,

    ROUND(
        COALESCE(SUM(o.total_usd), 0),
        2
    ) AS revenue,

    ROUND(
        AVG(o.total_usd),
        2
    ) AS avg_order_value

FROM ecommerce.v_session_funnel s

LEFT JOIN ecommerce.orders o
    ON o.session_id = s.session_id

GROUP BY
    s.source,
    s.device

ORDER BY
    s.source,
    revenue DESC;





-- 3.5. Кількість сесій за джерелами трафіку
-- Без використання orders та order_items

SELECT
    COALESCE(ts.name, 'Невідоме джерело')
        AS traffic_source,
    COUNT(s.session_id) AS sessions_count,
    ROUND(
        COUNT(s.session_id) * 100.0
        / NULLIF(
            (SELECT COUNT(*) FROM ecommerce.sessions),
            0
        ), 2
    ) AS sessions_share_pct
FROM ecommerce.sessions AS s
LEFT JOIN ecommerce.traffic_sources AS ts
    ON s.source_id = ts.source_id
GROUP BY ts.name
ORDER BY sessions_count DESC;

