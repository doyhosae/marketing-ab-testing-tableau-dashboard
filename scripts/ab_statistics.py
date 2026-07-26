#!/usr/bin/env python3
"""Dependency-free statistical helpers for the marketing A/B test.

The primary comparison is the conversion rate for the advertising variant
against the PSA control. Segment results are exploratory because exposure
volume and peak exposure time are measured after assignment.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from statistics import NormalDist
from typing import Iterable, Mapping, Sequence


DEFAULT_ALPHA = 0.05
DEFAULT_CONFIDENCE_LEVEL = 0.95


@dataclass(frozen=True)
class EffectResult:
    treatment_users: int
    treatment_conversions: int
    treatment_conversion_rate: float
    control_users: int
    control_conversions: int
    control_conversion_rate: float
    absolute_lift: float
    absolute_lift_ci_lower: float
    absolute_lift_ci_upper: float
    risk_ratio: float | None
    relative_lift: float | None
    relative_lift_ci_lower: float | None
    relative_lift_ci_upper: float | None
    z_statistic: float
    p_value: float

    def to_dict(self) -> dict[str, int | float | None]:
        return asdict(self)


def _validate_counts(conversions: int, users: int) -> None:
    if users <= 0:
        raise ValueError("users must be positive")
    if conversions < 0 or conversions > users:
        raise ValueError("conversions must be between 0 and users")


def critical_z(confidence_level: float = DEFAULT_CONFIDENCE_LEVEL) -> float:
    if not 0 < confidence_level < 1:
        raise ValueError("confidence_level must be between 0 and 1")
    return NormalDist().inv_cdf(0.5 + confidence_level / 2)


def wilson_interval(
    conversions: int,
    users: int,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
) -> tuple[float, float]:
    """Wilson score interval for a single binomial proportion."""

    _validate_counts(conversions, users)
    z = critical_z(confidence_level)
    proportion = conversions / users
    denominator = 1 + z * z / users
    center = (proportion + z * z / (2 * users)) / denominator
    half_width = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / users
            + z * z / (4 * users * users)
        )
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def newcombe_difference_interval(
    treatment_conversions: int,
    treatment_users: int,
    control_conversions: int,
    control_users: int,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
) -> tuple[float, float]:
    """Newcombe hybrid-score interval for two independent proportions."""

    treatment_rate = treatment_conversions / treatment_users
    control_rate = control_conversions / control_users
    difference = treatment_rate - control_rate
    treatment_lower, treatment_upper = wilson_interval(
        treatment_conversions, treatment_users, confidence_level
    )
    control_lower, control_upper = wilson_interval(
        control_conversions, control_users, confidence_level
    )
    lower = difference - math.sqrt(
        (treatment_rate - treatment_lower) ** 2
        + (control_upper - control_rate) ** 2
    )
    upper = difference + math.sqrt(
        (treatment_upper - treatment_rate) ** 2
        + (control_rate - control_lower) ** 2
    )
    return max(-1.0, lower), min(1.0, upper)


def two_proportion_z_test(
    treatment_conversions: int,
    treatment_users: int,
    control_conversions: int,
    control_users: int,
) -> tuple[float, float]:
    """Return the pooled two-sided z statistic and p-value."""

    _validate_counts(treatment_conversions, treatment_users)
    _validate_counts(control_conversions, control_users)
    pooled_rate = (
        treatment_conversions + control_conversions
    ) / (treatment_users + control_users)
    variance = pooled_rate * (1 - pooled_rate) * (
        1 / treatment_users + 1 / control_users
    )
    difference = (
        treatment_conversions / treatment_users
        - control_conversions / control_users
    )
    if variance == 0:
        return 0.0, 1.0
    z_statistic = difference / math.sqrt(variance)
    # erfc is stable in the extreme tail, unlike 2 * (1 - cdf).
    p_value = math.erfc(abs(z_statistic) / math.sqrt(2))
    return z_statistic, p_value


def effect_from_counts(
    treatment_conversions: int,
    treatment_users: int,
    control_conversions: int,
    control_users: int,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
) -> EffectResult:
    """Calculate rates, absolute lift, relative lift, CIs, and z-test."""

    _validate_counts(treatment_conversions, treatment_users)
    _validate_counts(control_conversions, control_users)
    treatment_rate = treatment_conversions / treatment_users
    control_rate = control_conversions / control_users
    absolute_lift = treatment_rate - control_rate
    absolute_ci = newcombe_difference_interval(
        treatment_conversions,
        treatment_users,
        control_conversions,
        control_users,
        confidence_level,
    )
    z_statistic, p_value = two_proportion_z_test(
        treatment_conversions,
        treatment_users,
        control_conversions,
        control_users,
    )

    risk_ratio: float | None = None
    relative_lift: float | None = None
    relative_ci_lower: float | None = None
    relative_ci_upper: float | None = None
    if treatment_conversions > 0 and control_conversions > 0:
        risk_ratio = treatment_rate / control_rate
        relative_lift = risk_ratio - 1
        z = critical_z(confidence_level)
        log_standard_error = math.sqrt(
            1 / treatment_conversions
            - 1 / treatment_users
            + 1 / control_conversions
            - 1 / control_users
        )
        rr_lower = math.exp(math.log(risk_ratio) - z * log_standard_error)
        rr_upper = math.exp(math.log(risk_ratio) + z * log_standard_error)
        relative_ci_lower = rr_lower - 1
        relative_ci_upper = rr_upper - 1

    return EffectResult(
        treatment_users=treatment_users,
        treatment_conversions=treatment_conversions,
        treatment_conversion_rate=treatment_rate,
        control_users=control_users,
        control_conversions=control_conversions,
        control_conversion_rate=control_rate,
        absolute_lift=absolute_lift,
        absolute_lift_ci_lower=absolute_ci[0],
        absolute_lift_ci_upper=absolute_ci[1],
        risk_ratio=risk_ratio,
        relative_lift=relative_lift,
        relative_lift_ci_lower=relative_ci_lower,
        relative_lift_ci_upper=relative_ci_upper,
        z_statistic=z_statistic,
        p_value=p_value,
    )


def benjamini_hochberg(
    p_values: Sequence[float | None],
) -> list[float | None]:
    """Adjust p-values with the Benjamini-Hochberg FDR procedure."""

    valid = [
        (index, float(value))
        for index, value in enumerate(p_values)
        if value is not None and not math.isnan(float(value))
    ]
    if not valid:
        return [None] * len(p_values)

    ordered = sorted(valid, key=lambda item: item[1])
    adjusted_by_index: dict[int, float] = {}
    running_minimum = 1.0
    total = len(ordered)
    for reverse_position in range(total - 1, -1, -1):
        original_index, p_value = ordered[reverse_position]
        rank = reverse_position + 1
        candidate = min(1.0, p_value * total / rank)
        running_minimum = min(running_minimum, candidate)
        adjusted_by_index[original_index] = running_minimum

    return [
        adjusted_by_index.get(index)
        for index in range(len(p_values))
    ]


def inference_eligible(
    effect: EffectResult,
    minimum_group_users: int,
    minimum_group_conversions: int,
) -> bool:
    return (
        effect.treatment_users >= minimum_group_users
        and effect.control_users >= minimum_group_users
        and effect.treatment_conversions >= minimum_group_conversions
        and effect.control_conversions >= minimum_group_conversions
    )


def significance_status(
    effect: EffectResult,
    adjusted_p_value: float | None,
    eligible: bool,
    alpha: float = DEFAULT_ALPHA,
) -> str:
    if not eligible:
        return "descriptive_only"
    if (
        adjusted_p_value is not None
        and adjusted_p_value < alpha
        and effect.absolute_lift_ci_lower > 0
    ):
        return "significant_positive"
    if (
        adjusted_p_value is not None
        and adjusted_p_value < alpha
        and effect.absolute_lift_ci_upper < 0
    ):
        return "significant_negative"
    return "not_significant"


def calculate_segment_effects(
    rows: Iterable[Mapping[str, object]],
    *,
    alpha: float = DEFAULT_ALPHA,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    minimum_group_users: int = 100,
    minimum_group_conversions: int = 5,
) -> list[dict[str, object]]:
    """Calculate effects and FDR adjustment within each segment family."""

    calculated: list[dict[str, object]] = []
    for row in rows:
        effect = effect_from_counts(
            int(row["treatment_conversions"]),
            int(row["treatment_users"]),
            int(row["control_conversions"]),
            int(row["control_users"]),
            confidence_level,
        )
        calculated.append({**dict(row), **effect.to_dict()})

    dimensions = sorted(
        {str(row["segment_dimension"]) for row in calculated}
    )
    for dimension in dimensions:
        positions = [
            index
            for index, row in enumerate(calculated)
            if row["segment_dimension"] == dimension
        ]
        adjusted = benjamini_hochberg(
            [float(calculated[index]["p_value"]) for index in positions]
        )
        for index, adjusted_p_value in zip(positions, adjusted):
            row = calculated[index]
            effect = EffectResult(
                **{
                    field_name: row[field_name]
                    for field_name in EffectResult.__dataclass_fields__
                }
            )
            eligible = inference_eligible(
                effect, minimum_group_users, minimum_group_conversions
            )
            row["adjusted_p_value"] = adjusted_p_value
            row["inference_eligible_flag"] = int(eligible)
            row["sample_stability_status"] = (
                "stable" if eligible else "inadequate_sample"
            )
            row["significance_status"] = significance_status(
                effect, adjusted_p_value, eligible, alpha
            )
            row["interpretation_scope"] = "exploratory_post_treatment"
    return calculated


def overall_significance_status(
    effect: EffectResult, alpha: float = DEFAULT_ALPHA
) -> str:
    if effect.p_value < alpha and effect.absolute_lift_ci_lower > 0:
        return "significant_positive"
    if effect.p_value < alpha and effect.absolute_lift_ci_upper < 0:
        return "significant_negative"
    return "not_significant"


def rollout_recommendation(
    effect: EffectResult,
    *,
    quality_passed: bool,
    alpha: float = DEFAULT_ALPHA,
) -> str:
    if not quality_passed:
        return "품질 검사 실패 — 확대 판단 보류"
    if effect.p_value < alpha and effect.absolute_lift_ci_lower > 0:
        return "조건부 단계적 확대 권고"
    if effect.p_value < alpha and effect.absolute_lift_ci_upper < 0:
        return "확대 중단 권고"
    return "추가 실험 권고"
