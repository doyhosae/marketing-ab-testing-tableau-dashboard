# Tableau Connection Guide

## 1. 데이터 연결

`03` 프로젝트와 같이 각 분석 목적에 맞는 CSV를 독립 데이터 원본으로
연결합니다. 파일끼리 물리 조인하지 않습니다.

| Dashboard area | Tableau data source |
|---|---|
| 실험군·대조군 사용자 수 및 전환율 | `experiment_overall.csv` |
| 절대 차이·상대 개선율·신뢰구간·확대 판단 | `experiment_overall.csv` |
| 요일·시간·노출 수준별 효과 | `segment_effects.csv` |
| 요일×시간대 히트맵 | `day_hour_effects.csv` |
| 사용자 상세 검산·분포 | `experiment_users.csv` |

## 2. KPI 표시

`experiment_overall.csv`는 한 행이므로 다음 필드를 그대로 사용합니다.

- 실험군 사용자 수: `treatment_users`
- 대조군 사용자 수: `control_users`
- 실험군 전환율: `treatment_conversion_rate`
- 대조군 전환율: `control_conversion_rate`
- 절대 전환율 차이: `absolute_lift`
- 상대 개선율: `relative_lift`
- p-value: `p_value`
- 유의성 판단: `significance_status`
- 확대 여부: `rollout_recommendation`

전환율과 상대 개선율은 백분율 소수 둘째 자리, 절대 차이는 `%p` 단위를
제목이나 툴팁에 명시합니다. p-value가 0.001 미만이면 화면에는 `< 0.001`로
표시하고 정확한 값은 툴팁에 둡니다.

## 3. 신뢰구간 차트

절대 효과 도트-구간 차트는 다음 필드를 사용합니다.

- 점: `absolute_lift`
- 하한: `absolute_lift_ci_lower`
- 상한: `absolute_lift_ci_upper`
- 기준선: 0

신뢰구간 전체가 0보다 큰 경우에만 통계적으로 유의한 양의 효과 색상을
사용합니다.

## 4. 요일·시간·노출 수준

`segment_effects.csv`에서 `segment_dimension`을 필터 또는 매개변수로
사용합니다.

- 요일: `peak_day`
- 정확한 시간: `peak_hour`
- 4개 시간대: `hour_band`
- 노출 구간: `exposure_band`

정렬은 반드시 `segment_sort_order`를 사용합니다. 막대 또는 점에는
`absolute_lift`, 오차 막대에는 신뢰구간을 배치하고 툴팁에는 양 그룹 표본 수,
전환율, `adjusted_p_value`, `sample_stability_status`를 표시합니다.

`inference_eligible_flag = 0`인 마크는 회색으로 표시하고 “표본 부족—기술
통계만 제공”이라는 주석을 노출합니다.

## 5. 요일×시간대 히트맵

`day_hour_effects.csv`를 사용합니다.

- Rows: `peak_exposure_day`, 정렬 `peak_exposure_day_order`
- Columns: `hour_band`, 정렬 `hour_band_order`
- Color: `absolute_lift`
- Label 또는 Tooltip: 광고 전환율, PSA 전환율, 양 그룹 사용자 수

발산형 색상 축의 중심을 0으로 고정합니다. 표본 안정성 기준을 충족하지 못한
셀은 유의성 색상 대신 중립 회색이나 해칭으로 구분합니다.

## 6. 대시보드 해석 문구

다음 문구를 대시보드 하단에 고정 표시합니다.

> 데이터 안내: Kaggle에 공개된 광고 효과 실험 자료입니다. 588,101명 중 한
> 그룹은 일반 광고, 다른 그룹은 공익광고(PSA)를 보았고 이후 구매 여부를
> 비교했습니다.
>
> 읽을 때 주의: PSA 그룹도 공익광고를 본 그룹입니다. 회사명·실험
> 기간·광고비 정보가 없으므로 요일·시간·노출 횟수별 결과는 참고용으로만
> 봐주세요. 출처: Kaggle ‘Marketing A/B Testing’(Favio Vázquez, CC0)

추천 문구가 `조건부 단계적 확대 권고`인 경우에도 비용, 전환가치, 가드레일
지표가 제공되지 않았음을 함께 표시합니다.
