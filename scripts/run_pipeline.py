#!/usr/bin/env python3
"""Build Tableau-ready marketing A/B test datasets with SQLite and Python."""

from __future__ import annotations

import csv
from dataclasses import fields
from pathlib import Path
import sqlite3
from typing import Iterable, Mapping, Sequence

from ab_statistics import (
    EffectResult,
    calculate_segment_effects,
    effect_from_counts,
    overall_significance_status,
    rollout_recommendation,
)


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
SQL_DIR = ROOT / "sql"
BUILD_DIR = ROOT / "build"
REPORTS_DIR = ROOT / "reports"
DATABASE_PATH = BUILD_DIR / "marketing_ab_analytics.sqlite"
RAW_PATH = DATA_DIR / "marketing_AB.csv"

EXPECTED_RAW_HEADERS = [
    "",
    "user id",
    "test group",
    "converted",
    "total ads",
    "most ads day",
    "most ads hour",
]
SQL_PHASE_ONE = [
    SQL_DIR / "00_staging.sql",
    SQL_DIR / "01_user_mart.sql",
    SQL_DIR / "02_aggregate_counts.sql",
]
QUALITY_SQL = SQL_DIR / "99_quality_checks.sql"

EXPORT_QUERIES = {
    PROCESSED_DIR / "experiment_users.csv": (
        "SELECT * FROM mart_experiment_users ORDER BY user_id"
    ),
    PROCESSED_DIR / "experiment_overall.csv": (
        "SELECT * FROM mart_experiment_overall"
    ),
    PROCESSED_DIR / "segment_effects.csv": (
        "SELECT * FROM mart_segment_effects "
        "ORDER BY segment_dimension, segment_sort_order"
    ),
    PROCESSED_DIR / "day_hour_effects.csv": (
        "SELECT * FROM mart_day_hour_effects "
        "ORDER BY peak_exposure_day_order, hour_band_order"
    ),
}


OVERALL_COLUMNS = [
    "experiment_id",
    "treatment_variant",
    "control_variant",
    *[field.name for field in fields(EffectResult)],
    "alpha",
    "confidence_level",
    "significance_status",
    "quality_status",
    "rollout_recommendation",
    "interpretation_note",
]

EFFECT_COLUMNS = [
    *[field.name for field in fields(EffectResult)],
    "adjusted_p_value",
    "inference_eligible_flag",
    "sample_stability_status",
    "significance_status",
    "interpretation_scope",
]

SEGMENT_COLUMNS = [
    "segment_dimension",
    "segment_value",
    "segment_sort_order",
    *EFFECT_COLUMNS,
]

DAY_HOUR_COLUMNS = [
    "peak_exposure_day",
    "peak_exposure_day_order",
    "hour_band",
    "hour_band_order",
    *EFFECT_COLUMNS,
]


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _column_declaration(column: str) -> str:
    integer_columns = {
        "treatment_users",
        "treatment_conversions",
        "control_users",
        "control_conversions",
        "segment_sort_order",
        "peak_exposure_day_order",
        "hour_band_order",
        "inference_eligible_flag",
    }
    text_columns = {
        "experiment_id",
        "treatment_variant",
        "control_variant",
        "segment_dimension",
        "segment_value",
        "peak_exposure_day",
        "hour_band",
        "sample_stability_status",
        "significance_status",
        "interpretation_scope",
        "quality_status",
        "rollout_recommendation",
        "interpretation_note",
    }
    if column in integer_columns:
        return f"{quote_identifier(column)} INTEGER"
    if column in text_columns:
        return f"{quote_identifier(column)} TEXT"
    return f"{quote_identifier(column)} REAL"


def replace_table(
    connection: sqlite3.Connection,
    table_name: str,
    columns: Sequence[str],
    rows: Iterable[Mapping[str, object]],
) -> None:
    connection.execute(f"DROP TABLE IF EXISTS {quote_identifier(table_name)}")
    declarations = ", ".join(_column_declaration(column) for column in columns)
    connection.execute(
        f"CREATE TABLE {quote_identifier(table_name)} ({declarations})"
    )
    placeholders = ", ".join("?" for _ in columns)
    column_sql = ", ".join(quote_identifier(column) for column in columns)
    insert_sql = (
        f"INSERT INTO {quote_identifier(table_name)} ({column_sql}) "
        f"VALUES ({placeholders})"
    )
    connection.executemany(
        insert_sql,
        ([row.get(column) for column in columns] for row in rows),
    )


def load_source_csv(connection: sqlite3.Connection) -> int:
    with RAW_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_RAW_HEADERS:
            raise ValueError(
                "Unexpected source headers.\n"
                f"Expected: {EXPECTED_RAW_HEADERS}\n"
                f"Observed: {reader.fieldnames}"
            )

        sqlite_columns = [
            "source_row_index" if name == "" else name
            for name in reader.fieldnames
        ]
        connection.execute("DROP TABLE IF EXISTS raw_marketing_ab")
        declarations = ", ".join(
            f"{quote_identifier(column)} TEXT" for column in sqlite_columns
        )
        connection.execute(f"CREATE TABLE raw_marketing_ab ({declarations})")
        placeholders = ", ".join("?" for _ in sqlite_columns)
        insert_sql = (
            "INSERT INTO raw_marketing_ab VALUES "
            f"({placeholders})"
        )

        row_count = 0
        batch: list[tuple[str | None, ...]] = []
        for source_row in reader:
            values = []
            for original_name in reader.fieldnames:
                value = source_row[original_name]
                values.append(None if value == "" else value)
            batch.append(tuple(values))
            if len(batch) >= 10_000:
                connection.executemany(insert_sql, batch)
                row_count += len(batch)
                batch.clear()
        if batch:
            connection.executemany(insert_sql, batch)
            row_count += len(batch)
        return row_count


def execute_sql(connection: sqlite3.Connection, path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Missing SQL file: {path}")
    connection.executescript(path.read_text(encoding="utf-8"))
    print(f"Executed {path.relative_to(ROOT)}")


def load_config(connection: sqlite3.Connection) -> dict[str, str]:
    return dict(
        connection.execute(
            "SELECT config_key, config_value FROM pipeline_config"
        ).fetchall()
    )


def overall_counts(connection: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    return {
        row["variant"]: row
        for row in connection.execute(
            "SELECT variant, group_role, users, conversions "
            "FROM agg_overall_counts"
        )
    }


def build_overall_result(
    connection: sqlite3.Connection,
    config: Mapping[str, str],
) -> tuple[dict[str, object], EffectResult]:
    counts = overall_counts(connection)
    if set(counts) != {"ad", "psa"}:
        raise ValueError(f"Expected ad and psa groups, observed {sorted(counts)}")
    effect = effect_from_counts(
        int(counts["ad"]["conversions"]),
        int(counts["ad"]["users"]),
        int(counts["psa"]["conversions"]),
        int(counts["psa"]["users"]),
        float(config["confidence_level"]),
    )
    row: dict[str, object] = {
        "experiment_id": "marketing_ab_ad_vs_psa",
        "treatment_variant": "ad",
        "control_variant": "psa",
        **effect.to_dict(),
        "alpha": float(config["alpha"]),
        "confidence_level": float(config["confidence_level"]),
        "significance_status": overall_significance_status(
            effect, float(config["alpha"])
        ),
        "quality_status": "PENDING",
        "rollout_recommendation": "품질 검사 전 판단 보류",
        "interpretation_note": (
            "Primary causal comparison is ad versus PSA. Cost, conversion "
            "value, guardrails, target allocation ratio, and experiment dates "
            "are unavailable."
        ),
    }
    return row, effect


def build_segment_rows(connection: sqlite3.Connection) -> list[dict[str, object]]:
    query = """
        SELECT
            segment_dimension,
            segment_value,
            segment_sort_order,
            SUM(CASE WHEN variant = 'ad' THEN users ELSE 0 END)
                AS treatment_users,
            SUM(CASE WHEN variant = 'ad' THEN conversions ELSE 0 END)
                AS treatment_conversions,
            SUM(CASE WHEN variant = 'psa' THEN users ELSE 0 END)
                AS control_users,
            SUM(CASE WHEN variant = 'psa' THEN conversions ELSE 0 END)
                AS control_conversions
        FROM agg_segment_counts
        GROUP BY
            segment_dimension,
            segment_value,
            segment_sort_order
        ORDER BY segment_dimension, segment_sort_order
    """
    return [dict(row) for row in connection.execute(query)]


def build_day_hour_rows(
    connection: sqlite3.Connection,
) -> list[dict[str, object]]:
    query = """
        SELECT
            peak_exposure_day,
            peak_exposure_day_order,
            hour_band,
            hour_band_order,
            'day_hour' AS segment_dimension,
            peak_exposure_day || '|' || hour_band AS segment_value,
            (peak_exposure_day_order - 1) * 4 + hour_band_order
                AS segment_sort_order,
            SUM(CASE WHEN variant = 'ad' THEN users ELSE 0 END)
                AS treatment_users,
            SUM(CASE WHEN variant = 'ad' THEN conversions ELSE 0 END)
                AS treatment_conversions,
            SUM(CASE WHEN variant = 'psa' THEN users ELSE 0 END)
                AS control_users,
            SUM(CASE WHEN variant = 'psa' THEN conversions ELSE 0 END)
                AS control_conversions
        FROM agg_day_hour_counts
        GROUP BY
            peak_exposure_day,
            peak_exposure_day_order,
            hour_band,
            hour_band_order
        ORDER BY peak_exposure_day_order, hour_band_order
    """
    return [dict(row) for row in connection.execute(query)]


def calculate_and_store_statistics(
    connection: sqlite3.Connection,
) -> EffectResult:
    config = load_config(connection)
    alpha = float(config["alpha"])
    confidence_level = float(config["confidence_level"])
    minimum_users = int(config["minimum_group_users"])
    minimum_conversions = int(config["minimum_group_conversions"])

    overall_row, overall_effect = build_overall_result(connection, config)
    replace_table(
        connection,
        "mart_experiment_overall",
        OVERALL_COLUMNS,
        [overall_row],
    )

    segment_rows = calculate_segment_effects(
        build_segment_rows(connection),
        alpha=alpha,
        confidence_level=confidence_level,
        minimum_group_users=minimum_users,
        minimum_group_conversions=minimum_conversions,
    )
    replace_table(
        connection,
        "mart_segment_effects",
        SEGMENT_COLUMNS,
        segment_rows,
    )

    day_hour_rows = calculate_segment_effects(
        build_day_hour_rows(connection),
        alpha=alpha,
        confidence_level=confidence_level,
        minimum_group_users=minimum_users,
        minimum_group_conversions=minimum_conversions,
    )
    replace_table(
        connection,
        "mart_day_hour_effects",
        DAY_HOUR_COLUMNS,
        day_hour_rows,
    )
    return overall_effect


def finalize_recommendation(
    connection: sqlite3.Connection,
    effect: EffectResult,
) -> int:
    config = load_config(connection)
    critical_failures = connection.execute(
        """
        SELECT COUNT(*)
        FROM quality_checks
        WHERE severity = 'critical' AND status = 'FAIL'
        """
    ).fetchone()[0]
    quality_passed = critical_failures == 0
    connection.execute(
        """
        UPDATE mart_experiment_overall
        SET quality_status = ?,
            rollout_recommendation = ?
        """,
        (
            "PASS" if quality_passed else "FAIL",
            rollout_recommendation(
                effect,
                quality_passed=quality_passed,
                alpha=float(config["alpha"]),
            ),
        ),
    )
    return critical_failures


def export_query(
    connection: sqlite3.Connection,
    query: str,
    destination: Path,
) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    cursor = connection.execute(query)
    headers = [description[0] for description in cursor.description]
    row_count = 0
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        while True:
            rows = cursor.fetchmany(10_000)
            if not rows:
                break
            writer.writerows(rows)
            row_count += len(rows)
    return row_count


def write_quality_report(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        """
        SELECT check_name, severity, status, observed_value, expected_rule, notes
        FROM quality_checks
        ORDER BY
            CASE status WHEN 'FAIL' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END,
            CASE severity WHEN 'critical' THEN 1 ELSE 2 END,
            check_name
        """
    ).fetchall()
    lines = [
        "# Data Quality Report",
        "",
        "| Check | Severity | Status | Observed | Expected | Notes |",
        "|---|---|---:|---:|---|---|",
    ]
    for row in rows:
        values = [str(value or "").replace("|", "\\|") for value in row]
        lines.append(
            f"| {values[0]} | {values[1]} | {values[2]} | "
            f"{values[3]} | {values[4]} | {values[5]} |"
        )
    lines.extend(
        [
            "",
            "Critical failures block Tableau CSV exports. Warnings document",
            "experimental-design or interpretation limitations.",
            "",
        ]
    )
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "data_quality_report.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def write_statistical_summary(connection: sqlite3.Connection) -> None:
    row = connection.execute(
        "SELECT * FROM mart_experiment_overall"
    ).fetchone()
    lines = [
        "# Statistical Summary",
        "",
        "## Overall result",
        "",
        f"- Advertising: {row['treatment_users']:,} users, "
        f"{row['treatment_conversions']:,} conversions, "
        f"{row['treatment_conversion_rate']:.2%} conversion rate",
        f"- PSA control: {row['control_users']:,} users, "
        f"{row['control_conversions']:,} conversions, "
        f"{row['control_conversion_rate']:.2%} conversion rate",
        f"- Absolute lift: {100 * row['absolute_lift']:.2f}%p "
        f"(95% CI {100 * row['absolute_lift_ci_lower']:.2f}%p to "
        f"{100 * row['absolute_lift_ci_upper']:.2f}%p)",
        f"- Relative lift: {row['relative_lift']:.2%} "
        f"(95% CI {row['relative_lift_ci_lower']:.2%} to "
        f"{row['relative_lift_ci_upper']:.2%})",
        f"- Two-sided z-test: z = {row['z_statistic']:.4f}, "
        f"p = {row['p_value']:.4e}",
        f"- Quality status: {row['quality_status']}",
        f"- Recommendation: {row['rollout_recommendation']}",
        "",
        "## Interpretation boundary",
        "",
        "- The primary causal comparison is advertising versus PSA, not",
        "  advertising versus no exposure.",
        "- Exposure count, peak weekday, and peak hour are post-assignment",
        "  observations. Segment results are exploratory and do not identify",
        "  a causal optimal frequency or delivery time.",
        "- Cost, conversion value, guardrail metrics, experiment dates, and",
        "  the target allocation ratio are unavailable. The recommendation is",
        "  therefore conditional and should be implemented as a staged rollout.",
        "",
    ]
    (REPORTS_DIR / "statistical_summary.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def clear_generated_exports() -> None:
    generated = [
        *EXPORT_QUERIES.keys(),
        REPORTS_DIR / "quality_checks.csv",
        REPORTS_DIR / "data_quality_report.md",
        REPORTS_DIR / "statistical_summary.md",
    ]
    for path in generated:
        if path.exists():
            path.unlink()


def main() -> None:
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"Missing source file: {RAW_PATH}")
    clear_generated_exports()
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if DATABASE_PATH.exists():
        DATABASE_PATH.unlink()

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    try:
        source_rows = load_source_csv(connection)
        print(f"Loaded {RAW_PATH.relative_to(ROOT)}: {source_rows:,} rows")
        for sql_path in SQL_PHASE_ONE:
            execute_sql(connection, sql_path)

        overall_effect = calculate_and_store_statistics(connection)
        execute_sql(connection, QUALITY_SQL)
        critical_failures = finalize_recommendation(
            connection, overall_effect
        )
        connection.commit()

        export_query(
            connection,
            """
            SELECT
                check_name,
                severity,
                status,
                observed_value,
                expected_rule,
                notes
            FROM quality_checks
            ORDER BY
                CASE status WHEN 'FAIL' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END,
                check_name
            """,
            REPORTS_DIR / "quality_checks.csv",
        )
        write_quality_report(connection)
        write_statistical_summary(connection)

        if critical_failures:
            raise RuntimeError(
                f"Pipeline blocked by {critical_failures} critical quality "
                "check failure(s). Review reports/data_quality_report.md."
            )

        for destination, query in EXPORT_QUERIES.items():
            row_count = export_query(connection, query, destination)
            print(
                f"Exported {destination.relative_to(ROOT)}: "
                f"{row_count:,} rows"
            )
    finally:
        connection.close()

    print("Pipeline completed with no critical quality failures.")


if __name__ == "__main__":
    main()
