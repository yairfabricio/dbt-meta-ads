{{ config(materialized='table') }}

WITH date_spine AS (
    SELECT
        generate_series(
            '2022-01-01'::date,
            '2028-12-31'::date,
            '1 day'::interval
        )::date AS date_day
)

SELECT
    date_day AS date_id, -- PK (se une con fact_campaign.date_start y fact_ads.date_start)
    EXTRACT(YEAR FROM date_day)::INT AS year,
    EXTRACT(MONTH FROM date_day)::INT AS month,
    TO_CHAR(date_day, 'Month') AS month_name,
    EXTRACT(QUARTER FROM date_day)::INT AS quarter,
    EXTRACT(WEEK FROM date_day)::INT AS week_of_year,
    TO_CHAR(date_day, 'Day') AS day_name,
    CASE WHEN EXTRACT(ISODOW FROM date_day) IN (6, 7) THEN TRUE ELSE FALSE END AS is_weekend
FROM date_spine

UNION ALL

-- Miembro desconocido (-1) 
SELECT
    '1900-01-01' AS date_id,
    -1 AS year,
    -1 AS month,
    'Desconocido' AS month_name,
    -1 AS quarter,
    -1 AS week_of_year,
    'Desconocido' AS day_name,
    FALSE AS is_weekend