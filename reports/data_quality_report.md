# Data Quality Report

| Check | Severity | Status | Observed | Expected | Notes |
|---|---|---:|---:|---|---|
| allocation_ratio_metadata_missing | warning | WARN | ad 96.0000% / psa 4.0000% | documented target allocation ratio | Observed imbalance is reported, but SRM cannot be tested without the target ratio |
| experiment_period_metadata_missing | warning | WARN | No start or end date in source | documented experiment period | Time trends and novelty effects cannot be evaluated |
| post_treatment_segment_interpretation | warning | WARN | exposure count, peak day, and peak hour | pre-treatment subgroup dimensions for causal heterogeneity | Segment differences are exploratory and must not be presented as causal optimization |
| unstable_segment_results | warning | WARN | 16 | 0 segments below inference thresholds | Descriptive-only rows remain available but must be visually de-emphasized |
| converted_flag_domain | critical | PASS | 0 | 0 values outside 0 and 1 | Conversion is a binary user-level outcome |
| day_hour_count_reconciliation | critical | PASS | 0 | 0 variant count mismatches | The day-by-time grid must reconcile to the overall population |
| day_hour_effect_grid | critical | PASS | 28 | 28 weekday-by-time-band rows | Seven weekdays crossed with four time bands |
| derived_band_coverage | critical | PASS | 0 | 0 users without time and exposure bands | Every valid user must map to both dashboard band dimensions |
| overall_count_reconciliation | critical | PASS | 588101 users / 14843 conversions | 588101 users / 14843 conversions | Overall Python statistics must reconcile to the user mart |
| overall_result_single_row | critical | PASS | 1 | 1 experiment result row | The KPI data source must have one row |
| overall_statistical_bounds | critical | PASS | lift=0.00769245, CI=[0.00587342, 0.00936003], p=1.7053e-13 | bounded rates, ordered confidence interval, and p-value | Guards the primary experiment result |
| peak_day_domain | critical | PASS | 0 | 0 invalid weekday values | Peak exposure day must map to Monday through Sunday |
| peak_hour_domain | critical | PASS | 0 | 0 hours outside 0 through 23 | Peak exposure hour must be a valid clock hour |
| positive_exposure_count | critical | PASS | 0 | 0 users with fewer than one exposure | The source contains exposed ad or PSA users |
| segment_count_reconciliation | critical | PASS | 0 | 0 dimension-variant count mismatches | Every segment family must reconcile to the overall variant population |
| segment_statistical_bounds | critical | PASS | 0 | 0 invalid segment statistics | Rates, confidence intervals, and adjusted p-values must be bounded |
| source_ad_snapshot | critical | PASS | 564577 users / 14423 conversions | 564577 users / 14423 conversions | Snapshot guard for the advertising group |
| source_psa_snapshot | critical | PASS | 23524 users / 420 conversions | 23524 users / 420 conversions | Snapshot guard for the PSA control group |
| source_required_fields_complete | critical | PASS | 0 | 0 rows with missing required values | Every source field is required for the experiment analysis |
| source_row_count | critical | PASS | 588101 | 588101 rows | Snapshot guard for the supplied source file |
| source_row_index_sequence | critical | PASS | 0 | 0 rows outside the zero-based source sequence | The unnamed CSV index must equal SQLite rowid minus one |
| user_primary_key | critical | PASS | 0 | 0 duplicate user_id values | The analysis grain is one row per experiment user |
| variant_domain | critical | PASS | 0 | 0 values outside ad and psa | ad is treatment; psa is control |

Critical failures block Tableau CSV exports. Warnings document
experimental-design or interpretation limitations.
