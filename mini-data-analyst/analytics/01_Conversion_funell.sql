-- МОДУЛЬ 1. АНАЛІЗ ВОРОНКИ КОНВЕРСІЇ

-- 1.1. Загальна воронка конверсії

SELECT
    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
    ) AS add_to_cart,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 3
    ) AS checkout,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate

FROM ecommerce.v_session_funnel;


-- 1.2. Аналіз воронки конверсії за пристроями

SELECT
    device,

    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
    ) AS add_to_cart,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 3
    ) AS checkout,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate

FROM ecommerce.v_session_funnel

GROUP BY device
ORDER BY conversion_rate DESC;



-- 1.3. Аналіз воронки за джерелами трафіку

SELECT
    source,

    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
    ) AS add_to_cart,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 3
    ) AS checkout,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate

FROM ecommerce.v_session_funnel

GROUP BY source
ORDER BY conversion_rate DESC;



-- 1.4. Аналіз воронки конверсії за країнами

SELECT
    country,

    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 2
    ) AS add_to_cart,

    COUNT(*) FILTER (
        WHERE max_funnel_step >= 3
    ) AS checkout,

    COUNT(*) FILTER (
        WHERE has_order = TRUE
    ) AS purchases,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE has_order = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate

FROM ecommerce.v_session_funnel

GROUP BY country
ORDER BY conversion_rate DESC;


-- 1.5. Аналіз втрат між етапами воронки

WITH funnel AS (
    SELECT
        COUNT(*) AS total_sessions,

        COUNT(*) FILTER (
            WHERE max_funnel_step >= 2
        ) AS cart_sessions,

        COUNT(*) FILTER (
            WHERE max_funnel_step >= 3
        ) AS checkout_sessions,

        COUNT(*) FILTER (
            WHERE has_order = TRUE
        ) AS purchase_sessions

    FROM ecommerce.v_session_funnel
)
SELECT
    'Перегляд → Кошик' AS stage,
    total_sessions AS entered,
    cart_sessions AS continued,
    total_sessions - cart_sessions AS lost,
    ROUND(
        100.0 * (total_sessions - cart_sessions)
        / NULLIF(total_sessions, 0), 2
    ) AS drop_off_rate
FROM funnel

UNION ALL

SELECT
    'Кошик → Оформлення',
    cart_sessions,
    checkout_sessions,
    cart_sessions - checkout_sessions,
    ROUND(
        100.0 * (cart_sessions - checkout_sessions)
        / NULLIF(cart_sessions, 0), 2
    )
FROM funnel

UNION ALL

SELECT
    'Оформлення → Покупка',
    checkout_sessions,
    purchase_sessions,
    checkout_sessions - purchase_sessions,
    ROUND(
        100.0 * (checkout_sessions - purchase_sessions)
        / NULLIF(checkout_sessions, 0), 2
    )
FROM funnel;
