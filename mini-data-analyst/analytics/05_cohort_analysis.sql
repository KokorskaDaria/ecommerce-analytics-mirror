-- 5.1. Формування когорт клієнтів

WITH first_orders AS (
    SELECT
        customer_id,
        MIN(order_time) AS first_order_date
    FROM ecommerce.orders
    GROUP BY customer_id
)

SELECT
    DATE_TRUNC(
        'month', first_order_date
    )::date AS cohort_month,

    COUNT(*) AS customers_count

FROM first_orders

GROUP BY cohort_month
ORDER BY cohort_month;


-- 5.2. Когортний аналіз утримання клієнтів

WITH first_orders AS (
    SELECT
        customer_id,
        DATE_TRUNC(
            'month', MIN(order_time)
        )::date AS cohort_month

    FROM ecommerce.orders
    GROUP BY customer_id
),

customer_activity AS (
    SELECT DISTINCT
        o.customer_id,
        f.cohort_month,

        (
            EXTRACT(YEAR FROM o.order_time)::int
            - EXTRACT(YEAR FROM f.cohort_month)::int
        ) * 12
        +
        (
            EXTRACT(MONTH FROM o.order_time)::int
            - EXTRACT(MONTH FROM f.cohort_month)::int
        ) AS month_number

    FROM ecommerce.orders o

    JOIN first_orders f
        ON o.customer_id = f.customer_id
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_size

    FROM first_orders
    GROUP BY cohort_month
)

SELECT
    ca.cohort_month,
    ca.month_number,

    cs.cohort_size,

    COUNT(DISTINCT ca.customer_id) AS active_customers,

    ROUND(
        100.0 * COUNT(DISTINCT ca.customer_id)
        / NULLIF(cs.cohort_size, 0),
        2
    ) AS retention_rate

FROM customer_activity ca

JOIN cohort_sizes cs
    ON ca.cohort_month = cs.cohort_month

WHERE ca.month_number BETWEEN 0 AND 12

GROUP BY
    ca.cohort_month,
    ca.month_number,
    cs.cohort_size

ORDER BY
    ca.cohort_month,
    ca.month_number;


-- 5.3. Когортна матриця утримання клієнтів

WITH first_orders AS (
    SELECT
        customer_id,
        DATE_TRUNC('month', MIN(order_time))::date
            AS cohort_month
    FROM ecommerce.orders
    GROUP BY customer_id
),
analysis_period AS (
    SELECT DATE_TRUNC('month', MAX(order_time))::date AS last_month
    FROM ecommerce.orders
),
customer_activity AS (
    SELECT DISTINCT
        o.customer_id,
        f.cohort_month,

        (
            EXTRACT(YEAR FROM o.order_time)::int
            - EXTRACT(YEAR FROM f.cohort_month)::int
        ) * 12
        +
        (
            EXTRACT(MONTH FROM o.order_time)::int
            - EXTRACT(MONTH FROM f.cohort_month)::int
        ) AS month_number

    FROM ecommerce.orders o
    JOIN first_orders f
        ON o.customer_id = f.customer_id
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_size
    FROM first_orders
    GROUP BY cohort_month
),

retention AS (
    SELECT
        ca.cohort_month,
        ca.month_number,

        ROUND(
            100.0 * COUNT(DISTINCT ca.customer_id)
            / NULLIF(cs.cohort_size, 0),
            2
        ) AS retention_rate

    FROM customer_activity ca
    JOIN cohort_sizes cs
        ON ca.cohort_month = cs.cohort_month

    WHERE ca.month_number BETWEEN 0 AND 12

    GROUP BY
        ca.cohort_month,
        ca.month_number,
        cs.cohort_size
)

SELECT
    cs.cohort_month,
    cs.cohort_size,

    MAX(r.retention_rate) FILTER (
        WHERE r.month_number = 0
    ) AS m0,

    CASE WHEN cs.cohort_month + INTERVAL '1 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 1), 0)
    END AS m1,

    CASE WHEN cs.cohort_month + INTERVAL '2 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 2), 0)
    END AS m2,

    CASE WHEN cs.cohort_month + INTERVAL '3 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 3), 0)
    END AS m3,

    CASE WHEN cs.cohort_month + INTERVAL '4 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 4), 0)
    END AS m4,

    CASE WHEN cs.cohort_month + INTERVAL '5 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 5), 0)
    END AS m5,

    CASE WHEN cs.cohort_month + INTERVAL '6 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 6), 0)
    END AS m6,

    CASE WHEN cs.cohort_month + INTERVAL '7 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 7), 0)
    END AS m7,

    CASE WHEN cs.cohort_month + INTERVAL '8 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 8), 0)
    END AS m8,

    CASE WHEN cs.cohort_month + INTERVAL '9 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 9), 0)
    END AS m9,

    CASE WHEN cs.cohort_month + INTERVAL '10 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 10), 0)
    END AS m10,

    CASE WHEN cs.cohort_month + INTERVAL '11 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 11), 0)
    END AS m11,

    CASE WHEN cs.cohort_month + INTERVAL '12 months' <= ap.last_month
        THEN COALESCE(MAX(r.retention_rate) FILTER (WHERE r.month_number = 12), 0)
    END AS m12

FROM cohort_sizes cs
CROSS JOIN analysis_period ap
LEFT JOIN retention r
    ON cs.cohort_month = r.cohort_month

GROUP BY
    cs.cohort_month,
    cs.cohort_size, ap.last_month

ORDER BY cs.cohort_month;



-- 5.4. Середній Retention Rate за місяцями

WITH first_orders AS (
    SELECT
        customer_id,
        DATE_TRUNC('month', MIN(order_time))::date
            AS cohort_month
    FROM ecommerce.orders
    GROUP BY customer_id
),

analysis_period AS (
    SELECT
        DATE_TRUNC('month', MAX(order_time))::date
            AS last_month
    FROM ecommerce.orders
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_size
    FROM first_orders
    GROUP BY cohort_month
),

customer_activity AS (
    SELECT DISTINCT
        o.customer_id,
        f.cohort_month,

        (
            EXTRACT(YEAR FROM o.order_time)::int
            - EXTRACT(YEAR FROM f.cohort_month)::int
        ) * 12
        +
        (
            EXTRACT(MONTH FROM o.order_time)::int
            - EXTRACT(MONTH FROM f.cohort_month)::int
        ) AS month_number

    FROM ecommerce.orders o
    JOIN first_orders f
        ON o.customer_id = f.customer_id
),

retention AS (
    SELECT
        cohort_month,
        month_number,
        COUNT(DISTINCT customer_id) AS active_customers
    FROM customer_activity
    WHERE month_number BETWEEN 0 AND 12
    GROUP BY cohort_month, month_number
),

cohort_months AS (
    SELECT
        cs.cohort_month,
        cs.cohort_size,
        m.month_number

    FROM cohort_sizes cs
    CROSS JOIN analysis_period ap
    CROSS JOIN generate_series(0, 12) AS m(month_number)

    WHERE cs.cohort_month
          + (m.month_number * INTERVAL '1 month')
          <= ap.last_month
)

SELECT
    cm.month_number,

    COUNT(*) AS cohorts_count,

    SUM(cm.cohort_size) AS total_cohort_customers,

    SUM(
        COALESCE(r.active_customers, 0)
    ) AS active_customers,

    ROUND(
        100.0 * SUM(COALESCE(r.active_customers, 0))
        / NULLIF(SUM(cm.cohort_size), 0),
        2
    ) AS avg_retention_rate

FROM cohort_months cm

LEFT JOIN retention r
    ON r.cohort_month = cm.cohort_month
    AND r.month_number = cm.month_number

GROUP BY cm.month_number
ORDER BY cm.month_number;
