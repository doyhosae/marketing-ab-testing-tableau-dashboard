-- Aggregate sufficient statistics. Python adds confidence intervals and tests.

DROP TABLE IF EXISTS agg_overall_counts;
CREATE TABLE agg_overall_counts AS
SELECT
    variant,
    group_role,
    COUNT(*) AS users,
    SUM(converted_flag) AS conversions
FROM mart_experiment_users
GROUP BY variant, group_role;

CREATE UNIQUE INDEX idx_overall_counts_variant
    ON agg_overall_counts (variant);

DROP TABLE IF EXISTS agg_segment_counts;
CREATE TABLE agg_segment_counts AS
SELECT
    'peak_day' AS segment_dimension,
    peak_exposure_day AS segment_value,
    peak_exposure_day_order AS segment_sort_order,
    variant,
    group_role,
    COUNT(*) AS users,
    SUM(converted_flag) AS conversions
FROM mart_experiment_users
GROUP BY
    peak_exposure_day,
    peak_exposure_day_order,
    variant,
    group_role
UNION ALL
SELECT
    'peak_hour' AS segment_dimension,
    printf('%02d', peak_exposure_hour) AS segment_value,
    peak_exposure_hour AS segment_sort_order,
    variant,
    group_role,
    COUNT(*) AS users,
    SUM(converted_flag) AS conversions
FROM mart_experiment_users
GROUP BY peak_exposure_hour, variant, group_role
UNION ALL
SELECT
    'hour_band' AS segment_dimension,
    hour_band AS segment_value,
    hour_band_order AS segment_sort_order,
    variant,
    group_role,
    COUNT(*) AS users,
    SUM(converted_flag) AS conversions
FROM mart_experiment_users
GROUP BY hour_band, hour_band_order, variant, group_role
UNION ALL
SELECT
    'exposure_band' AS segment_dimension,
    exposure_band AS segment_value,
    exposure_band_order AS segment_sort_order,
    variant,
    group_role,
    COUNT(*) AS users,
    SUM(converted_flag) AS conversions
FROM mart_experiment_users
GROUP BY exposure_band, exposure_band_order, variant, group_role;

CREATE UNIQUE INDEX idx_segment_counts_grain
    ON agg_segment_counts (
        segment_dimension,
        segment_value,
        variant
    );

DROP TABLE IF EXISTS dim_peak_days;
CREATE TABLE dim_peak_days (
    peak_exposure_day TEXT PRIMARY KEY,
    peak_exposure_day_order INTEGER NOT NULL UNIQUE
);

INSERT INTO dim_peak_days VALUES
    ('Monday', 1),
    ('Tuesday', 2),
    ('Wednesday', 3),
    ('Thursday', 4),
    ('Friday', 5),
    ('Saturday', 6),
    ('Sunday', 7);

DROP TABLE IF EXISTS dim_hour_bands;
CREATE TABLE dim_hour_bands (
    hour_band TEXT PRIMARY KEY,
    hour_band_order INTEGER NOT NULL UNIQUE
);

INSERT INTO dim_hour_bands VALUES
    ('00-05', 1),
    ('06-11', 2),
    ('12-17', 3),
    ('18-23', 4);

DROP TABLE IF EXISTS dim_variants;
CREATE TABLE dim_variants (
    variant TEXT PRIMARY KEY,
    group_role TEXT NOT NULL
);

INSERT INTO dim_variants VALUES
    ('ad', 'treatment'),
    ('psa', 'control');

DROP TABLE IF EXISTS agg_day_hour_counts;
CREATE TABLE agg_day_hour_counts AS
WITH observed AS (
    SELECT
        peak_exposure_day,
        peak_exposure_day_order,
        hour_band,
        hour_band_order,
        variant,
        COUNT(*) AS users,
        SUM(converted_flag) AS conversions
    FROM mart_experiment_users
    GROUP BY
        peak_exposure_day,
        peak_exposure_day_order,
        hour_band,
        hour_band_order,
        variant
)
SELECT
    d.peak_exposure_day,
    d.peak_exposure_day_order,
    h.hour_band,
    h.hour_band_order,
    v.variant,
    v.group_role,
    COALESCE(o.users, 0) AS users,
    COALESCE(o.conversions, 0) AS conversions
FROM dim_peak_days AS d
CROSS JOIN dim_hour_bands AS h
CROSS JOIN dim_variants AS v
LEFT JOIN observed AS o
    ON d.peak_exposure_day = o.peak_exposure_day
   AND h.hour_band = o.hour_band
   AND v.variant = o.variant;

CREATE UNIQUE INDEX idx_day_hour_counts_grain
    ON agg_day_hour_counts (
        peak_exposure_day,
        hour_band,
        variant
    );
