-- 2.1. Загальний аналіз покинутих кошиків

SELECT
    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
    ) AS sessions_with_cart,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
          AND has_order = FALSE
    ) AS abandoned_carts,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
          AND has_order = TRUE
    ) AS completed_purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE max_funnel_step >= 2
              AND has_order = FALSE
        )
        / NULLIF(
            COUNT(*) FILTER (
                WHERE max_funnel_step >= 2
            ), 0
        ),
        2
    ) AS abandonment_rate

FROM ecommerce.v_session_funnel;


-- 2.2. Аналіз покинутих кошиків за пристроями

SELECT
    device,

    COUNT(*) AS sessions_with_cart,

    COUNT(*) FILTER (
        WHERE has_order = FALSE
    ) AS abandoned_carts,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS completed_purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = FALSE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS abandonment_rate

FROM ecommerce.v_session_funnel

WHERE max_funnel_step >= 2

GROUP BY device
ORDER BY abandonment_rate DESC;


-- 2.3. Аналіз покинутих кошиків за джерелами трафіку

SELECT
    source,

    COUNT(*) AS sessions_with_cart,

    COUNT(*) FILTER (
        WHERE has_order = FALSE
    ) AS abandoned_carts,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS completed_purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = FALSE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS abandonment_rate

FROM ecommerce.v_session_funnel

WHERE max_funnel_step >= 2

GROUP BY source
ORDER BY abandonment_rate DESC;


-- 2.4. Аналіз покинутих кошиків за країнами

SELECT
    country,

    COUNT(*) AS sessions_with_cart,

    COUNT(*) FILTER (
        WHERE has_order = FALSE
    ) AS abandoned_carts,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS completed_purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = FALSE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS abandonment_rate

FROM ecommerce.v_session_funnel

WHERE max_funnel_step >= 2

GROUP BY country
ORDER BY abandonment_rate DESC;


-- 2.5. Аналіз етапів покидання кошика

SELECT
    CASE
        WHEN max_funnel_step = 2
            THEN 'Покинуто до оформлення'
        WHEN max_funnel_step >= 3
            THEN 'Покинуто під час оформлення'
    END AS abandonment_stage,

    COUNT(*) AS abandoned_sessions,

    ROUND(
        100.0 * COUNT(*)
        / SUM(COUNT(*)) OVER (),
        2
    ) AS share_of_abandoned_pct

FROM ecommerce.v_session_funnel

WHERE max_funnel_step >= 2
  AND has_order = FALSE

GROUP BY
    CASE
        WHEN max_funnel_step = 2
            THEN 'Покинуто до оформлення'
        WHEN max_funnel_step >= 3
            THEN 'Покинуто під час оформлення'
    END

ORDER BY abandoned_sessions DESC;
