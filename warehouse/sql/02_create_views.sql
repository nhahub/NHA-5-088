-- FlightLens read-only views for Power BI, the assistant and analysts
-- Percentages:
--   on_time_pct      = on-time flights / completed flights (completed = not cancelled and not diverted)
--   delay_pct        = delayed flights (15+ minutes late) / completed flights
--   cancellation_pct = cancelled flights / all scheduled flights

CREATE OR REPLACE VIEW gold.vw_flights AS
SELECT
    f.flight_key,
    f.date_key,
    d.full_date,
    d.year_month,
    d.month_name,
    d.day_name,
    d.day_of_week,
    d.is_weekend,
    d.is_holiday,
    d.holiday_name,
    c.carrier_code,
    c.carrier_name,
    o.airport_code  AS origin_code,
    o.airport_name  AS origin_name,
    o.city          AS origin_city,
    o.state_code    AS origin_state,
    a.airport_code  AS dest_code,
    a.airport_name  AS dest_name,
    a.city          AS dest_city,
    a.state_code    AS dest_state,
    r.route_code,
    r.distance_miles,
    r.distance_group,
    r.distance_group_order,
    f.sched_dep_time_key AS dep_hour,
    t.bts_time_block     AS dep_time_block,
    t.day_part           AS dep_day_part,
    f.flight_number,
    f.tail_number,
    f.sched_departure,
    f.actual_departure,
    f.sched_arrival,
    f.actual_arrival,
    f.dep_delay_min,
    f.arr_delay_min,
    f.is_dep_delayed_15,
    f.is_arr_delayed_15,
    f.taxi_out_min,
    f.taxi_in_min,
    f.sched_elapsed_min,
    f.actual_elapsed_min,
    f.air_time_min,
    f.is_cancelled,
    f.is_diverted,
    f.cancellation_code,
    CASE f.cancellation_code
        WHEN 'A' THEN 'Carrier'
        WHEN 'B' THEN 'Weather'
        WHEN 'C' THEN 'National Air System'
        WHEN 'D' THEN 'Security'
    END AS cancellation_reason,
    f.flight_status,
    f.carrier_delay_min,
    f.weather_delay_min,
    f.nas_delay_min,
    f.security_delay_min,
    f.late_aircraft_delay_min,
    -- Weather at the departure airport in the hour of the scheduled departure (empty until weather is loaded)
    w.weather_category AS dep_weather_category,
    w.temperature_c    AS dep_temperature_c,
    w.precipitation_mm AS dep_precipitation_mm,
    w.snowfall_cm      AS dep_snowfall_cm,
    w.wind_gust_kmh    AS dep_wind_gust_kmh
FROM gold.fact_flights f
JOIN gold.dim_date    d ON d.date_key    = f.date_key
JOIN gold.dim_carrier c ON c.carrier_key = f.carrier_key
JOIN gold.dim_airport o ON o.airport_key = f.origin_airport_key
JOIN gold.dim_airport a ON a.airport_key = f.dest_airport_key
JOIN gold.dim_route   r ON r.route_key   = f.route_key
JOIN gold.dim_time    t ON t.time_key    = f.sched_dep_time_key
LEFT JOIN gold.weather_hourly w
       ON w.airport_key = f.origin_airport_key AND w.date_key = f.date_key AND w.hour = f.sched_dep_time_key;


-- Delays by the weather at the departure airport, per month and airport
CREATE OR REPLACE VIEW gold.vw_weather_delay AS
SELECT
    d.year_month,
    o.airport_code AS origin_code,
    o.state_code   AS origin_state,
    w.weather_category,
    w.category_order,
    COUNT(*)                                                         AS flights,
    COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted) AS completed_flights,
    COUNT(*) FILTER (WHERE f.flight_status = 'Delayed')              AS delayed_flights,
    COUNT(*) FILTER (WHERE f.is_cancelled)                           AS cancelled_flights,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.flight_status = 'Delayed')
          / NULLIF(COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted), 0), 1) AS delay_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.is_cancelled) / COUNT(*), 1)                     AS cancellation_pct
FROM gold.fact_flights f
JOIN gold.weather_hourly w
  ON w.airport_key = f.origin_airport_key AND w.date_key = f.date_key AND w.hour = f.sched_dep_time_key
JOIN gold.dim_date    d ON d.date_key    = f.date_key
JOIN gold.dim_airport o ON o.airport_key = f.origin_airport_key
GROUP BY d.year_month, o.airport_code, o.state_code, w.weather_category, w.category_order;


CREATE OR REPLACE VIEW gold.vw_carrier_monthly AS
SELECT
    c.carrier_code,
    c.carrier_name,
    d.year_month,
    COUNT(*)                                               AS flights,
    COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted) AS completed_flights,
    COUNT(*) FILTER (WHERE f.flight_status = 'On time')    AS on_time_flights,
    COUNT(*) FILTER (WHERE f.flight_status = 'Delayed')    AS delayed_flights,
    COUNT(*) FILTER (WHERE f.is_cancelled)                 AS cancelled_flights,
    COUNT(*) FILTER (WHERE f.is_diverted)                  AS diverted_flights,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.flight_status = 'On time')
          / NULLIF(COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted), 0), 1) AS on_time_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.is_cancelled) / COUNT(*), 1)                     AS cancellation_pct,
    ROUND(AVG(f.arr_delay_min) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted), 1)  AS avg_arr_delay_min
FROM gold.fact_flights f
JOIN gold.dim_date    d ON d.date_key    = f.date_key
JOIN gold.dim_carrier c ON c.carrier_key = f.carrier_key
GROUP BY c.carrier_code, c.carrier_name, d.year_month;


CREATE OR REPLACE VIEW gold.vw_route_performance AS
SELECT
    r.route_code,
    o.airport_code AS origin_code,
    o.city         AS origin_city,
    o.state_code   AS origin_state,
    a.airport_code AS dest_code,
    a.city         AS dest_city,
    a.state_code   AS dest_state,
    r.distance_miles,
    r.distance_group,
    r.distance_group_order,
    c.carrier_code,
    c.carrier_name,
    d.year_month,
    COUNT(*)                                               AS flights,
    COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted) AS completed_flights,
    COUNT(*) FILTER (WHERE f.flight_status = 'Delayed')    AS delayed_flights,
    COUNT(*) FILTER (WHERE f.is_cancelled)                 AS cancelled_flights,
    ROUND(100.0 * COUNT(*) FILTER (WHERE f.flight_status = 'Delayed')
          / NULLIF(COUNT(*) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted), 0), 1) AS delay_pct,
    ROUND(AVG(f.arr_delay_min) FILTER (WHERE NOT f.is_cancelled AND NOT f.is_diverted), 1)  AS avg_arr_delay_min
FROM gold.fact_flights f
JOIN gold.dim_route   r ON r.route_key   = f.route_key
JOIN gold.dim_airport o ON o.airport_key = r.origin_airport_key
JOIN gold.dim_airport a ON a.airport_key = r.dest_airport_key
JOIN gold.dim_carrier c ON c.carrier_key = f.carrier_key
JOIN gold.dim_date    d ON d.date_key    = f.date_key
GROUP BY r.route_code, o.airport_code, o.city, o.state_code, a.airport_code, a.city, a.state_code,
         r.distance_miles, r.distance_group, r.distance_group_order, c.carrier_code, c.carrier_name, d.year_month;


-- One row per day, carrier, origin airport and delay cause
-- BTS records cause minutes only for flights that arrived 15 or more minutes late
CREATE OR REPLACE VIEW gold.vw_delay_causes AS
SELECT
    d.full_date,
    d.year_month,
    c.carrier_code,
    c.carrier_name,
    o.airport_code AS origin_code,
    o.city         AS origin_city,
    o.state_code   AS origin_state,
    x.cause,
    SUM(x.minutes) AS delay_minutes,
    COUNT(*) FILTER (WHERE x.minutes > 0) AS flights_with_cause
FROM gold.fact_flights f
JOIN gold.dim_date    d ON d.date_key    = f.date_key
JOIN gold.dim_carrier c ON c.carrier_key = f.carrier_key
JOIN gold.dim_airport o ON o.airport_key = f.origin_airport_key
CROSS JOIN LATERAL (VALUES
    ('Carrier',             f.carrier_delay_min),
    ('Weather',             f.weather_delay_min),
    ('National Air System', f.nas_delay_min),
    ('Security',            f.security_delay_min),
    ('Late aircraft',       f.late_aircraft_delay_min)
) AS x (cause, minutes)
WHERE f.flight_status = 'Delayed'
GROUP BY d.full_date, d.year_month, c.carrier_code, c.carrier_name, o.airport_code, o.city, o.state_code, x.cause;


CREATE OR REPLACE VIEW gold.vw_airport_daily AS
SELECT
    d.full_date,
    d.year_month,
    d.day_name,
    p.airport_code,
    p.airport_name,
    p.city,
    p.state_code,
    p.state_name,
    p.latitude,
    p.longitude,
    k.departures,
    k.departures_delayed_15,
    k.cancelled,
    k.diverted,
    k.avg_dep_delay_min,
    k.arrivals,
    k.arrivals_delayed_15,
    k.avg_arr_delay_min,
    k.carrier_delay_min,
    k.weather_delay_min,
    k.nas_delay_min,
    k.security_delay_min,
    k.late_aircraft_delay_min
FROM gold.agg_daily_airport_kpis k
JOIN gold.dim_date    d ON d.date_key    = k.date_key
JOIN gold.dim_airport p ON p.airport_key = k.airport_key;


-- Data-health page
CREATE OR REPLACE VIEW gold.vw_data_health AS
SELECT load_month, check_name, check_value, expected_value, passed, checked_at
FROM gold.load_audit;


-- Read-only access: the role can read the views and nothing else
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'flightlens_reader') THEN
        CREATE ROLE flightlens_reader NOLOGIN;
    END IF;
END
$$;

REVOKE ALL ON ALL TABLES IN SCHEMA gold FROM flightlens_reader;
GRANT USAGE ON SCHEMA gold TO flightlens_reader;
GRANT SELECT ON gold.vw_flights, gold.vw_carrier_monthly, gold.vw_route_performance,
                gold.vw_delay_causes, gold.vw_airport_daily, gold.vw_data_health,
                gold.vw_weather_delay
TO flightlens_reader;
