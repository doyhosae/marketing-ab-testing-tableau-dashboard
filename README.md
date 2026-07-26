# Marketing A/B Testing 대시보드 데이터 파이프라인

광고(`ad`)와 공익광고(`psa`) 노출군의 전환율을 비교하고, 주요 노출
요일·시간·노출 수준별 차이를 탐색하기 위한 Tableau 포트폴리오 프로젝트입니다.

> `psa`는 무노출군이 아니라 공익광고 노출군입니다. 따라서 1차 실험 결과는
> “광고 대 무광고”가 아닌 “광고 대 PSA” 효과입니다.

## 현재 실험 결과

- 광고군: 564,577명, 14,423건 전환, 전환율 2.55%
- PSA 대조군: 23,524명, 420건 전환, 전환율 1.79%
- 절대 전환율 차이: +0.77%p
- 상대 개선율: +43.09%
- 절대 차이의 95% 신뢰구간: +0.59%p ~ +0.94%p
- 판단: 통계적으로 유의한 양의 효과, 조건부 단계적 확대 권고

비용, 전환가치, 가드레일 지표, 실험 기간과 목표 배분 비율이 없으므로 전면
확대가 아닌 단계적 확대 판단을 사용합니다.

## 프로젝트 구조

```text
.
├── data/
│   ├── marketing_AB.csv
│   └── processed/
├── docs/
│   ├── data_dictionary.md
│   └── tableau_guide.md
├── reports/
│   ├── data_quality_report.md
│   ├── quality_checks.csv
│   └── statistical_summary.md
├── scripts/
│   ├── ab_statistics.py
│   └── run_pipeline.py
├── sql/
│   ├── 00_staging.sql
│   ├── 01_user_mart.sql
│   ├── 02_aggregate_counts.sql
│   └── 99_quality_checks.sql
├── tests/
├── build/
└── tableau/
```

## 실행 방법

전처리·통계 파이프라인은 외부 패키지 없이 Python 표준 라이브러리와
SQLite만 사용합니다. Tableau Public용 패키지를 만들 때만 공식
`tableauhyperapi`가 필요합니다.

```bash
python3 scripts/run_pipeline.py
python3 scripts/build_tableau_workbook.py  # tableauhyperapi 환경에서 실행
python3 -m unittest discover -s tests -v
```

파이프라인은 원본 CSV를 SQLite에 적재하고, SQL 전처리와 집계를 실행한 뒤
Python으로 비율 검정·신뢰구간·FDR 보정을 계산합니다. Critical 품질 검사가
실패하면 `data/processed` 내 Tableau용 CSV를 생성하지 않습니다.

## Tableau용 결과

- `experiment_users.csv`: 사용자당 1행, 상세 분석과 검산
- `experiment_overall.csv`: 핵심 KPI·신뢰구간·확대 판단
- `segment_effects.csv`: 요일·시간·시간대·노출 구간별 탐색적 효과
- `day_hour_effects.csv`: 요일×4개 시간대 히트맵

`total_exposures`, `peak_exposure_day`, `peak_exposure_hour`는 실험 배정 이후에
관측된 값입니다. 이들 세그먼트의 전환율 차이는 인과적인 최적 노출 빈도나
최적 집행 시간으로 해석하지 않습니다.

## Tableau 통합 문서

- `tableau/Marketing_AB_Testing_Dashboard.twb`: 로컬 CSV 연결 편집용
- `tableau/Marketing_AB_Testing_Dashboard.twbx`: 세 개의 분석 CSV와 Hyper
  추출이 포함된 재생성 가능한 패키지
- `tableau/Marketing_AB_Testing_Dashboard_final.twbx`: Tableau Public
  2026.2.1에서 렌더링을 확인하고 직접 저장한 최종 전달본

재생성용 대시보드는 1200×1000, Tableau에서 가독성을 다듬은 최종본은
1280×1000 고정 크기입니다. 실험 KPI, 효과 예상 범위, 단계적 확대 판단,
요일·시간대·노출 구간별 효과와 요일×시간대 히트맵으로 구성됩니다.

## 데이터 출처

원본은 Kaggle의
[`Marketing A/B Testing`](https://www.kaggle.com/datasets/faviovaz/marketing-ab-testing)
데이터셋입니다. 배포자는 Favio Vázquez이며 라이선스는 CC0(Public Domain)입니다.
원 회사, 실험 기간, 비용·매출과 목표 배분 비율은 공개되어 있지 않습니다.
