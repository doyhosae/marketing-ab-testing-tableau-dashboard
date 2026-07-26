-- Tableau detail mart: one row per experiment user.

DROP TABLE IF EXISTS mart_experiment_users;
CREATE TABLE mart_experiment_users AS
SELECT
    user_id,
    variant,
    group_role,
    converted_flag,
    total_exposures,
    peak_exposure_day,
    peak_exposure_day_order,
    peak_exposure_hour,
    hour_band,
    hour_band_order,
    exposure_band,
    exposure_band_order
FROM stg_marketing_ab;

CREATE UNIQUE INDEX idx_experiment_users_user
    ON mart_experiment_users (user_id);
