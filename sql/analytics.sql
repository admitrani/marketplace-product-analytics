-- Representative methods adapted from the source PostgreSQL analysis to DuckDB.
-- Monetary metrics use paid bookings only, and time-dependent metrics use a fixed snapshot.
CREATE OR REPLACE VIEW paid_bookings AS
SELECT * FROM bookings WHERE status = 'paid';

CREATE OR REPLACE VIEW marketplace_health AS
SELECT date_trunc('month', created_at)::DATE AS month, service_type,
       COUNT(*) AS paid_bookings,
       SUM(total_amount) AS gmv,
       SUM(fee_amount) AS platform_revenue,
       SUM(fee_amount) / NULLIF(SUM(total_amount), 0) AS take_rate
FROM paid_bookings
GROUP BY 1, 2;

-- Stage counts deliberately retain their source grain. This is not a user-level
-- sequential funnel: stages mix app-event aggregates, conversations and bookings.
CREATE OR REPLACE VIEW booking_funnel AS
WITH stages AS (
    SELECT 1 AS stage_order, 'App install' AS stage_name, SUM(observations) AS observations
      FROM monthly_events WHERE stage = 'install'
    UNION ALL SELECT 2, 'App open', SUM(observations) FROM monthly_events WHERE stage = 'open'
    UNION ALL SELECT 3, 'Session start', SUM(observations) FROM monthly_events WHERE stage = 'session'
    UNION ALL SELECT 4, 'User engagement', SUM(observations) FROM monthly_events WHERE stage = 'engagement'
    UNION ALL SELECT 5, 'Provider profile viewed', SUM(observations) FROM monthly_events WHERE stage = 'profile_view'
    UNION ALL SELECT 6, 'Chat initiated', COUNT(*) FROM conversations
    UNION ALL SELECT 7, 'Chat engagement', COUNT(*) FROM (
        SELECT conversation_id FROM messages GROUP BY conversation_id HAVING COUNT(*) >= 2
    )
    UNION ALL SELECT 8, 'Booking intent expressed', COUNT(DISTINCT conversation_id)
      FROM messages WHERE expresses_booking_intent
    UNION ALL SELECT 9, 'Booking created', COUNT(*) FROM bookings
    UNION ALL SELECT 10, 'Booking paid', COUNT(*) FROM paid_bookings
)
SELECT *, observations::DOUBLE / NULLIF(LAG(observations) OVER (ORDER BY stage_order), 0)
         AS relative_stage_volume
FROM stages;

-- First and second paid orders, repeat interval, and observed lifetime revenue.
-- Non-paying accounts are not included in the buyer-retention population.
CREATE OR REPLACE VIEW owner_retention AS
WITH ordered_bookings AS (
    SELECT owner_id, created_at,
           ROW_NUMBER() OVER (PARTITION BY owner_id ORDER BY created_at, booking_id) AS booking_rank
    FROM paid_bookings
), first_second AS (
    SELECT owner_id,
           MIN(created_at) FILTER (WHERE booking_rank = 1) AS first_booking_date,
           MIN(created_at) FILTER (WHERE booking_rank = 2) AS second_booking_date
    FROM ordered_bookings GROUP BY owner_id
), value AS (
    SELECT owner_id, COUNT(*) AS paid_bookings, SUM(fee_amount) AS observed_lifetime_revenue,
           MAX(created_at)::DATE AS last_booking_date
    FROM paid_bookings GROUP BY owner_id
)
SELECT f.owner_id, first_booking_date, second_booking_date,
       date_diff('day', first_booking_date, second_booking_date) AS days_to_second_booking,
       v.paid_bookings, v.observed_lifetime_revenue, v.last_booking_date,
       date_diff('day', v.last_booking_date, DATE '2024-07-01') AS days_since_last_booking,
       date_diff('day', v.last_booking_date, DATE '2024-07-01') > 90 AS inactive_90d
FROM first_second f JOIN value v USING (owner_id);

CREATE OR REPLACE VIEW owner_cohorts AS
WITH buyer_activity AS (
    SELECT DISTINCT owner_id, date_trunc('month', created_at)::DATE AS activity_month
    FROM paid_bookings
), first_booking AS (
    SELECT owner_id, MIN(activity_month) AS cohort_month
    FROM buyer_activity GROUP BY owner_id
), cohort_sizes AS (
    SELECT cohort_month, COUNT(*) AS cohort_size FROM first_booking GROUP BY cohort_month
), offsets AS (
    SELECT s.cohort_month, s.cohort_size, n.month_offset
    FROM cohort_sizes s
    CROSS JOIN range(6) n(month_offset)
    WHERE s.cohort_month + n.month_offset * INTERVAL '1 month' < DATE '2024-07-01'
)
SELECT o.cohort_month, o.month_offset, o.cohort_size, COUNT(a.owner_id) AS active_buyers,
       COUNT(a.owner_id)::DOUBLE / o.cohort_size AS retention_rate
FROM offsets o
LEFT JOIN first_booking f ON f.cohort_month = o.cohort_month
LEFT JOIN buyer_activity a ON a.owner_id = f.owner_id
    AND a.activity_month = o.cohort_month + o.month_offset * INTERVAL '1 month'
GROUP BY 1, 2, 3;

-- Transparent directional forecast: three observed months as a base and mean
-- month-over-month growth over those observations. Not a validated prediction.
CREATE OR REPLACE VIEW monthly_forecast AS
WITH base AS (
    SELECT date_trunc('month', created_at)::DATE AS month,
           COUNT(*) AS bookings, SUM(total_amount) AS gmv
    FROM paid_bookings GROUP BY 1
), last_three AS (
    SELECT * FROM base ORDER BY month DESC LIMIT 3
), ordered AS (
    SELECT *, LAG(bookings) OVER (ORDER BY month) AS prev_bookings,
              LAG(gmv) OVER (ORDER BY month) AS prev_gmv FROM last_three
), trend AS (
    SELECT AVG(bookings) AS mean_bookings, AVG(gmv) AS mean_gmv, MAX(month) AS last_month,
           COALESCE(AVG(bookings::DOUBLE / NULLIF(prev_bookings, 0)), 1) AS growth_bookings,
           COALESCE(AVG(gmv::DOUBLE / NULLIF(prev_gmv, 0)), 1) AS growth_gmv
    FROM ordered
)
SELECT month, bookings, gmv::DOUBLE AS gmv, 'observed' AS data_type FROM base
UNION ALL
SELECT (last_month + n * INTERVAL '1 month')::DATE,
       ROUND(mean_bookings * POWER(growth_bookings, n))::BIGINT,
       ROUND(mean_gmv * POWER(growth_gmv, n), 2), 'projection'
FROM trend CROSS JOIN range(1, 7) series(n);
