-- Normalize the raw user-level export while preserving its source row index.

DROP TABLE IF EXISTS pipeline_config;
CREATE TABLE pipeline_config (
    config_key TEXT PRIMARY KEY,
    config_value TEXT NOT NULL
);

INSERT INTO pipeline_config (config_key, config_value) VALUES
    ('alpha', '0.05'),
    ('confidence_level', '0.95'),
    ('minimum_group_users', '100'),
    ('minimum_group_conversions', '5'),
    ('expected_source_rows', '588101'),
    ('expected_ad_users', '564577'),
    ('expected_ad_conversions', '14423'),
    ('expected_psa_users', '23524'),
    ('expected_psa_conversions', '420');

DROP TABLE IF EXISTS stg_marketing_ab;
CREATE TABLE stg_marketing_ab AS
SELECT
    CAST(TRIM(source_row_index) AS INTEGER) AS source_row_index,
    CAST(TRIM("user id") AS INTEGER) AS user_id,
    LOWER(TRIM("test group")) AS variant,
    CASE LOWER(TRIM("test group"))
        WHEN 'ad' THEN 'treatment'
        WHEN 'psa' THEN 'control'
    END AS group_role,
    CASE LOWER(TRIM(converted))
        WHEN 'true' THEN 1
        WHEN 'false' THEN 0
    END AS converted_flag,
    CAST(TRIM("total ads") AS INTEGER) AS total_exposures,
    CASE LOWER(TRIM("most ads day"))
        WHEN 'monday' THEN 'Monday'
        WHEN 'tuesday' THEN 'Tuesday'
        WHEN 'wednesday' THEN 'Wednesday'
        WHEN 'thursday' THEN 'Thursday'
        WHEN 'friday' THEN 'Friday'
        WHEN 'saturday' THEN 'Saturday'
        WHEN 'sunday' THEN 'Sunday'
    END AS peak_exposure_day,
    CASE LOWER(TRIM("most ads day"))
        WHEN 'monday' THEN 1
        WHEN 'tuesday' THEN 2
        WHEN 'wednesday' THEN 3
        WHEN 'thursday' THEN 4
        WHEN 'friday' THEN 5
        WHEN 'saturday' THEN 6
        WHEN 'sunday' THEN 7
    END AS peak_exposure_day_order,
    CAST(TRIM("most ads hour") AS INTEGER) AS peak_exposure_hour,
    CASE
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 0 AND 5
            THEN '00-05'
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 6 AND 11
            THEN '06-11'
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 12 AND 17
            THEN '12-17'
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 18 AND 23
            THEN '18-23'
    END AS hour_band,
    CASE
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 0 AND 5 THEN 1
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 6 AND 11 THEN 2
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 12 AND 17 THEN 3
        WHEN CAST(TRIM("most ads hour") AS INTEGER) BETWEEN 18 AND 23 THEN 4
    END AS hour_band_order,
    CASE
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 1 AND 5 THEN '1-5'
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 6 AND 10 THEN '6-10'
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 11 AND 20 THEN '11-20'
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 21 AND 50 THEN '21-50'
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 51 AND 100 THEN '51-100'
        WHEN CAST(TRIM("total ads") AS INTEGER) >= 101 THEN '101+'
    END AS exposure_band,
    CASE
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 1 AND 5 THEN 1
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 6 AND 10 THEN 2
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 11 AND 20 THEN 3
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 21 AND 50 THEN 4
        WHEN CAST(TRIM("total ads") AS INTEGER) BETWEEN 51 AND 100 THEN 5
        WHEN CAST(TRIM("total ads") AS INTEGER) >= 101 THEN 6
    END AS exposure_band_order
FROM raw_marketing_ab;

CREATE INDEX idx_stg_variant ON stg_marketing_ab (variant);
CREATE INDEX idx_stg_day_hour
    ON stg_marketing_ab (peak_exposure_day_order, peak_exposure_hour);
CREATE INDEX idx_stg_exposure_band
    ON stg_marketing_ab (exposure_band_order);
