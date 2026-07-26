-- Machine-readable quality checks. Critical failures block Tableau exports.

DROP TABLE IF EXISTS quality_checks;
CREATE TABLE quality_checks (
    check_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    observed_value TEXT NOT NULL,
    expected_rule TEXT NOT NULL,
    notes TEXT NOT NULL
);

INSERT INTO quality_checks
SELECT
    'source_row_count',
    'critical',
    CASE
        WHEN COUNT(*) = CAST((
            SELECT config_value
            FROM pipeline_config
            WHERE config_key = 'expected_source_rows'
        ) AS INTEGER)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(COUNT(*) AS TEXT),
    (SELECT config_value FROM pipeline_config
     WHERE config_key = 'expected_source_rows') || ' rows',
    'Snapshot guard for the supplied source file'
FROM raw_marketing_ab
UNION ALL
SELECT
    'source_row_index_sequence',
    'critical',
    CASE
        WHEN SUM(
            CASE
                WHEN CAST(source_row_index AS INTEGER) <> rowid - 1
                THEN 1 ELSE 0
            END
        ) = 0
         AND COUNT(DISTINCT source_row_index) = COUNT(*)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(SUM(
        CASE
            WHEN CAST(source_row_index AS INTEGER) <> rowid - 1
            THEN 1 ELSE 0
        END
    ) AS TEXT),
    '0 rows outside the zero-based source sequence',
    'The unnamed CSV index must equal SQLite rowid minus one'
FROM raw_marketing_ab
UNION ALL
SELECT
    'source_required_fields_complete',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 rows with missing required values',
    'Every source field is required for the experiment analysis'
FROM raw_marketing_ab
WHERE NULLIF(TRIM(source_row_index), '') IS NULL
   OR NULLIF(TRIM("user id"), '') IS NULL
   OR NULLIF(TRIM("test group"), '') IS NULL
   OR NULLIF(TRIM(converted), '') IS NULL
   OR NULLIF(TRIM("total ads"), '') IS NULL
   OR NULLIF(TRIM("most ads day"), '') IS NULL
   OR NULLIF(TRIM("most ads hour"), '') IS NULL
UNION ALL
SELECT
    'source_ad_snapshot',
    'critical',
    CASE
        WHEN COUNT(*) = CAST((
            SELECT config_value FROM pipeline_config
            WHERE config_key = 'expected_ad_users'
        ) AS INTEGER)
         AND SUM(CASE WHEN LOWER(TRIM(converted)) = 'true' THEN 1 ELSE 0 END)
             = CAST((
                 SELECT config_value FROM pipeline_config
                 WHERE config_key = 'expected_ad_conversions'
             ) AS INTEGER)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(COUNT(*) AS TEXT) || ' users / '
        || CAST(SUM(CASE WHEN LOWER(TRIM(converted)) = 'true'
                        THEN 1 ELSE 0 END) AS TEXT) || ' conversions',
    (SELECT config_value FROM pipeline_config
     WHERE config_key = 'expected_ad_users') || ' users / '
        || (SELECT config_value FROM pipeline_config
            WHERE config_key = 'expected_ad_conversions') || ' conversions',
    'Snapshot guard for the advertising group'
FROM raw_marketing_ab
WHERE LOWER(TRIM("test group")) = 'ad'
UNION ALL
SELECT
    'source_psa_snapshot',
    'critical',
    CASE
        WHEN COUNT(*) = CAST((
            SELECT config_value FROM pipeline_config
            WHERE config_key = 'expected_psa_users'
        ) AS INTEGER)
         AND SUM(CASE WHEN LOWER(TRIM(converted)) = 'true' THEN 1 ELSE 0 END)
             = CAST((
                 SELECT config_value FROM pipeline_config
                 WHERE config_key = 'expected_psa_conversions'
             ) AS INTEGER)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(COUNT(*) AS TEXT) || ' users / '
        || CAST(SUM(CASE WHEN LOWER(TRIM(converted)) = 'true'
                        THEN 1 ELSE 0 END) AS TEXT) || ' conversions',
    (SELECT config_value FROM pipeline_config
     WHERE config_key = 'expected_psa_users') || ' users / '
        || (SELECT config_value FROM pipeline_config
            WHERE config_key = 'expected_psa_conversions') || ' conversions',
    'Snapshot guard for the PSA control group'
FROM raw_marketing_ab
WHERE LOWER(TRIM("test group")) = 'psa'
UNION ALL
SELECT
    'user_primary_key',
    'critical',
    CASE
        WHEN COUNT(*) = COUNT(DISTINCT user_id)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(COUNT(*) - COUNT(DISTINCT user_id) AS TEXT),
    '0 duplicate user_id values',
    'The analysis grain is one row per experiment user'
FROM mart_experiment_users
UNION ALL
SELECT
    'variant_domain',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 values outside ad and psa',
    'ad is treatment; psa is control'
FROM mart_experiment_users
WHERE variant NOT IN ('ad', 'psa') OR variant IS NULL
UNION ALL
SELECT
    'converted_flag_domain',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 values outside 0 and 1',
    'Conversion is a binary user-level outcome'
FROM mart_experiment_users
WHERE converted_flag NOT IN (0, 1) OR converted_flag IS NULL
UNION ALL
SELECT
    'positive_exposure_count',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 users with fewer than one exposure',
    'The source contains exposed ad or PSA users'
FROM mart_experiment_users
WHERE total_exposures < 1 OR total_exposures IS NULL
UNION ALL
SELECT
    'peak_day_domain',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 invalid weekday values',
    'Peak exposure day must map to Monday through Sunday'
FROM mart_experiment_users
WHERE peak_exposure_day_order NOT BETWEEN 1 AND 7
   OR peak_exposure_day IS NULL
UNION ALL
SELECT
    'peak_hour_domain',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 hours outside 0 through 23',
    'Peak exposure hour must be a valid clock hour'
FROM mart_experiment_users
WHERE peak_exposure_hour NOT BETWEEN 0 AND 23
   OR peak_exposure_hour IS NULL
UNION ALL
SELECT
    'derived_band_coverage',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 users without time and exposure bands',
    'Every valid user must map to both dashboard band dimensions'
FROM mart_experiment_users
WHERE hour_band IS NULL
   OR hour_band_order IS NULL
   OR exposure_band IS NULL
   OR exposure_band_order IS NULL
UNION ALL
SELECT
    'overall_result_single_row',
    'critical',
    CASE WHEN COUNT(*) = 1 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '1 experiment result row',
    'The KPI data source must have one row'
FROM mart_experiment_overall
UNION ALL
SELECT
    'overall_count_reconciliation',
    'critical',
    CASE
        WHEN treatment_users + control_users
             = (SELECT COUNT(*) FROM mart_experiment_users)
         AND treatment_conversions + control_conversions
             = (SELECT SUM(converted_flag) FROM mart_experiment_users)
        THEN 'PASS' ELSE 'FAIL'
    END,
    CAST(treatment_users + control_users AS TEXT) || ' users / '
        || CAST(treatment_conversions + control_conversions AS TEXT)
        || ' conversions',
    CAST((SELECT COUNT(*) FROM mart_experiment_users) AS TEXT)
        || ' users / '
        || CAST((SELECT SUM(converted_flag)
                 FROM mart_experiment_users) AS TEXT)
        || ' conversions',
    'Overall Python statistics must reconcile to the user mart'
FROM mart_experiment_overall
UNION ALL
SELECT
    'overall_statistical_bounds',
    'critical',
    CASE
        WHEN treatment_conversion_rate BETWEEN 0 AND 1
         AND control_conversion_rate BETWEEN 0 AND 1
         AND absolute_lift BETWEEN -1 AND 1
         AND absolute_lift_ci_lower <= absolute_lift
         AND absolute_lift <= absolute_lift_ci_upper
         AND p_value BETWEEN 0 AND 1
        THEN 'PASS' ELSE 'FAIL'
    END,
    printf(
        'lift=%.8f, CI=[%.8f, %.8f], p=%.4e',
        absolute_lift,
        absolute_lift_ci_lower,
        absolute_lift_ci_upper,
        p_value
    ),
    'bounded rates, ordered confidence interval, and p-value',
    'Guards the primary experiment result'
FROM mart_experiment_overall
UNION ALL
SELECT
    'segment_count_reconciliation',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 dimension-variant count mismatches',
    'Every segment family must reconcile to the overall variant population'
FROM (
    SELECT
        s.segment_dimension,
        s.variant,
        SUM(s.users) AS segment_users,
        o.users AS overall_users
    FROM agg_segment_counts AS s
    JOIN agg_overall_counts AS o ON s.variant = o.variant
    GROUP BY s.segment_dimension, s.variant
    HAVING SUM(s.users) <> o.users
)
UNION ALL
SELECT
    'day_hour_count_reconciliation',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 variant count mismatches',
    'The day-by-time grid must reconcile to the overall population'
FROM (
    SELECT
        d.variant,
        SUM(d.users) AS grid_users,
        o.users AS overall_users
    FROM agg_day_hour_counts AS d
    JOIN agg_overall_counts AS o ON d.variant = o.variant
    GROUP BY d.variant
    HAVING SUM(d.users) <> o.users
)
UNION ALL
SELECT
    'day_hour_effect_grid',
    'critical',
    CASE WHEN COUNT(*) = 28 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '28 weekday-by-time-band rows',
    'Seven weekdays crossed with four time bands'
FROM mart_day_hour_effects
UNION ALL
SELECT
    'segment_statistical_bounds',
    'critical',
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT(*) AS TEXT),
    '0 invalid segment statistics',
    'Rates, confidence intervals, and adjusted p-values must be bounded'
FROM mart_segment_effects
WHERE treatment_conversion_rate NOT BETWEEN 0 AND 1
   OR control_conversion_rate NOT BETWEEN 0 AND 1
   OR absolute_lift NOT BETWEEN -1 AND 1
   OR absolute_lift_ci_lower > absolute_lift
   OR absolute_lift > absolute_lift_ci_upper
   OR p_value NOT BETWEEN 0 AND 1
   OR adjusted_p_value NOT BETWEEN 0 AND 1
UNION ALL
SELECT
    'allocation_ratio_metadata_missing',
    'warning',
    'WARN',
    printf(
        'ad %.4f%% / psa %.4f%%',
        100.0 * SUM(CASE WHEN variant = 'ad' THEN users ELSE 0 END)
            / SUM(users),
        100.0 * SUM(CASE WHEN variant = 'psa' THEN users ELSE 0 END)
            / SUM(users)
    ),
    'documented target allocation ratio',
    'Observed imbalance is reported, but SRM cannot be tested without the target ratio'
FROM agg_overall_counts
UNION ALL
SELECT
    'experiment_period_metadata_missing',
    'warning',
    'WARN',
    'No start or end date in source',
    'documented experiment period',
    'Time trends and novelty effects cannot be evaluated'
UNION ALL
SELECT
    'post_treatment_segment_interpretation',
    'warning',
    'WARN',
    'exposure count, peak day, and peak hour',
    'pre-treatment subgroup dimensions for causal heterogeneity',
    'Segment differences are exploratory and must not be presented as causal optimization'
UNION ALL
SELECT
    'unstable_segment_results',
    'warning',
    CASE WHEN COUNT(*) > 0 THEN 'WARN' ELSE 'PASS' END,
    CAST(COUNT(*) AS TEXT),
    '0 segments below inference thresholds',
    'Descriptive-only rows remain available but must be visually de-emphasized'
FROM (
    SELECT inference_eligible_flag FROM mart_segment_effects
    UNION ALL
    SELECT inference_eligible_flag FROM mart_day_hour_effects
)
WHERE inference_eligible_flag = 0;
