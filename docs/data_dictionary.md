# Processed Data Dictionary

모든 결과 파일은 UTF-8 CSV입니다. 비율은 0과 1 사이의 숫자로 저장하며
Tableau에서 백분율 서식을 적용합니다.

## 공통 통계 정의

| Field | Definition |
|---|---|
| `treatment_*` | 광고(`ad`) 그룹의 표본 수, 전환 수, 전환율 |
| `control_*` | PSA(`psa`) 그룹의 표본 수, 전환 수, 전환율 |
| `absolute_lift` | 광고 전환율 - PSA 전환율 |
| `absolute_lift_ci_*` | Newcombe–Wilson 방식의 절대 차이 95% 신뢰구간 |
| `risk_ratio` | 광고 전환율 / PSA 전환율 |
| `relative_lift` | `risk_ratio - 1` |
| `relative_lift_ci_*` | 위험비 로그 신뢰구간에서 1을 뺀 상대 개선율 구간 |
| `z_statistic` | 귀무가설에서 합동 비율을 사용한 2표본 z 통계량 |
| `p_value` | 양측 2표본 비율 z-검정 p-value |
| `adjusted_p_value` | 차원별 Benjamini–Hochberg FDR 보정값 |

대조군 또는 실험군의 전환 수가 0인 세그먼트에서는 위험비와 상대 개선율을
안정적으로 계산할 수 없으므로 해당 필드를 빈 값으로 유지합니다. 절대 차이와
그 신뢰구간은 계속 제공합니다.

## `experiment_users.csv`

**행 단위:** 사용자 1명당 1행

| Field | Definition |
|---|---|
| `user_id` | 원본 사용자 식별자 |
| `variant` | `ad` 또는 `psa` |
| `group_role` | `treatment` 또는 `control` |
| `converted_flag` | 전환 여부, 0/1 |
| `total_exposures` | 배정 콘텐츠의 총 노출 횟수. 광고군은 광고, 대조군은 PSA |
| `peak_exposure_day` | 가장 많이 노출된 요일 |
| `peak_exposure_day_order` | 월요일=1부터 일요일=7까지 정렬값 |
| `peak_exposure_hour` | 가장 많이 노출된 시간, 0~23 |
| `hour_band` | `00-05`, `06-11`, `12-17`, `18-23` |
| `hour_band_order` | 시간대 정렬값 1~4 |
| `exposure_band` | `1-5`, `6-10`, `11-20`, `21-50`, `51-100`, `101+` |
| `exposure_band_order` | 노출 구간 정렬값 1~6 |

## `experiment_overall.csv`

**행 단위:** 실험 전체 1행

공통 통계 필드와 함께 다음을 포함합니다.

| Field | Definition |
|---|---|
| `experiment_id` | `marketing_ab_ad_vs_psa` |
| `alpha` | 유의수준 0.05 |
| `confidence_level` | 신뢰수준 0.95 |
| `significance_status` | `significant_positive`, `significant_negative`, `not_significant` |
| `quality_status` | Critical 품질 검사 통과 여부 |
| `rollout_recommendation` | 품질·p-value·절대 차이 신뢰구간에 따른 조건부 판단 |
| `interpretation_note` | 제공되지 않은 실험 메타데이터와 해석 제한 |

## `segment_effects.csv`

**행 단위:** 세그먼트 1개당 1행

| Field | Definition |
|---|---|
| `segment_dimension` | `peak_day`, `peak_hour`, `hour_band`, `exposure_band` |
| `segment_value` | 화면에 표시할 세그먼트 값 |
| `segment_sort_order` | Tableau 정렬값 |
| `inference_eligible_flag` | 양 그룹 표본 100명 이상·전환 5건 이상 여부 |
| `sample_stability_status` | `stable` 또는 `inadequate_sample` |
| `significance_status` | FDR 보정과 신뢰구간을 모두 반영한 상태 |
| `interpretation_scope` | 모든 행에서 `exploratory_post_treatment` |

## `day_hour_effects.csv`

**행 단위:** 주요 노출 요일×시간대 1행, 총 28행

`peak_exposure_day`, `hour_band`와 각 정렬값, 공통 통계 필드, 표본 안정성
필드를 포함합니다.

## 통계적 해석 제한

노출 횟수와 주요 노출 요일·시간은 실험 배정 이후에 관측되었습니다. 따라서
세그먼트 결과는 결과가 달라지는 구간을 탐색하는 용도이며, 광고 노출량을
늘리거나 특정 시간에 집행하면 전환이 인과적으로 증가한다는 의미가 아닙니다.
