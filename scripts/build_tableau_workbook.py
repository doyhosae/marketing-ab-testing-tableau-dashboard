#!/usr/bin/env python3
"""Generate the Marketing A/B Testing Tableau workbook and package."""

from __future__ import annotations

import csv
import html
from pathlib import Path
from xml.etree import ElementTree
import zipfile

from tableauhyperapi import (
    Connection,
    CreateMode,
    HyperProcess,
    Inserter,
    SqlType,
    TableDefinition,
    TableName,
    Telemetry,
)


ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "processed"
TABLEAU_DIR = ROOT / "tableau"
BUILD_DIR = ROOT / "build"
WORKBOOK_NAME = "Marketing_AB_Testing_Dashboard"
TWB_PATH = TABLEAU_DIR / f"{WORKBOOK_NAME}.twb"
TWBX_PATH = TABLEAU_DIR / f"{WORKBOOK_NAME}.twbx"

SOURCES = {
    "overall": {
        "caption": "experiment_overall",
        "datasource": "federated.aboverall",
        "connection": "textscan.aboverall",
        "object_id": "experiment_overall_AB2026",
        "path": PROCESSED_DIR / "experiment_overall.csv",
        "hyper_path": BUILD_DIR / "experiment_overall.hyper",
    },
    "segment": {
        "caption": "segment_effects",
        "datasource": "federated.absegment",
        "connection": "textscan.absegment",
        "object_id": "segment_effects_AB2026",
        "path": PROCESSED_DIR / "segment_effects.csv",
        "hyper_path": BUILD_DIR / "segment_effects.hyper",
    },
    "day_hour": {
        "caption": "day_hour_effects",
        "datasource": "federated.abdayhour",
        "connection": "textscan.abdayhour",
        "object_id": "day_hour_effects_AB2026",
        "path": PROCESSED_DIR / "day_hour_effects.csv",
        "hyper_path": BUILD_DIR / "day_hour_effects.hyper",
    },
}

STRING_FIELDS = {
    "experiment_id",
    "treatment_variant",
    "control_variant",
    "significance_status",
    "quality_status",
    "rollout_recommendation",
    "interpretation_note",
    "segment_dimension",
    "segment_value",
    "sample_stability_status",
    "interpretation_scope",
    "peak_exposure_day",
    "hour_band",
}

INTEGER_FIELDS = {
    "treatment_users",
    "treatment_conversions",
    "control_users",
    "control_conversions",
    "segment_sort_order",
    "inference_eligible_flag",
    "peak_exposure_day_order",
    "hour_band_order",
}

PERCENT_FIELDS = {
    "treatment_conversion_rate",
    "control_conversion_rate",
    "absolute_lift",
    "absolute_lift_ci_lower",
    "absolute_lift_ci_upper",
    "relative_lift",
    "relative_lift_ci_lower",
    "relative_lift_ci_upper",
}

CAPTIONS = {
    "treatment_users": "광고군 사용자",
    "control_users": "PSA군 사용자",
    "treatment_conversions": "광고군 전환",
    "control_conversions": "PSA군 전환",
    "treatment_conversion_rate": "광고군 전환율",
    "control_conversion_rate": "PSA군 전환율",
    "absolute_lift": "절대 전환율 차이",
    "absolute_lift_ci_lower": "95% CI 하한",
    "absolute_lift_ci_upper": "95% CI 상한",
    "relative_lift": "상대 개선율",
    "risk_ratio": "위험비",
    "p_value": "p-value",
    "adjusted_p_value": "FDR 보정 p-value",
    "significance_status": "유의성 판단",
    "quality_status": "품질 상태",
    "rollout_recommendation": "실험 확대 판단",
    "segment_value": "세그먼트",
    "peak_exposure_day": "주요 노출 요일",
    "hour_band": "주요 노출 시간대",
    "sample_stability_status": "표본 안정성",
}

OVERALL = SOURCES["overall"]["datasource"]
SEGMENT = SOURCES["segment"]["datasource"]
DAY_HOUR = SOURCES["day_hour"]["datasource"]


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def field_type(field: str) -> str:
    if field in STRING_FIELDS:
        return "string"
    if field in INTEGER_FIELDS:
        return "integer"
    return "real"


def caption_for(field: str) -> str:
    return CAPTIONS.get(field, field.replace("_", " ").title())


def default_format(field: str) -> str:
    if field in PERCENT_FIELDS:
        return "p0.00%"
    if field in INTEGER_FIELDS:
        return "n#,##0"
    if field in {"p_value", "adjusted_p_value"}:
        return "n0.0000"
    return ""


def base_column(field: str, indent: str = "") -> str:
    datatype = field_type(field)
    role = "dimension" if datatype == "string" else "measure"
    type_value = "nominal" if role == "dimension" else "quantitative"
    format_attribute = (
        f" default-format='{default_format(field)}'"
        if default_format(field)
        else ""
    )
    return (
        f"{indent}<column caption='{esc(caption_for(field))}' "
        f"datatype='{datatype}'{format_attribute} name='[{field}]' "
        f"role='{role}' type='{type_value}' />"
    )


def column_instance(
    field: str,
    derivation: str,
    instance_name: str,
    type_value: str,
    indent: str = "            ",
) -> str:
    return (
        f"{indent}<column-instance column='[{field}]' "
        f"derivation='{derivation}' name='[{instance_name}]' pivot='key' "
        f"type='{type_value}' />"
    )


def read_headers(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle))


def hyper_type(field: str) -> SqlType:
    datatype = field_type(field)
    if datatype == "string":
        return SqlType.text()
    if datatype == "integer":
        return SqlType.big_int()
    return SqlType.double()


def convert_hyper_value(field: str, value: str) -> str | int | float | None:
    if value == "":
        return None
    datatype = field_type(field)
    if datatype == "string":
        return value
    if datatype == "integer":
        return int(value)
    return float(value)


def create_hyper_extract(source_key: str) -> int:
    source = SOURCES[source_key]
    csv_path = source["path"]
    hyper_path = source["hyper_path"]
    headers = read_headers(csv_path)
    hyper_path.parent.mkdir(parents=True, exist_ok=True)
    table_name = TableName("Extract", "Extract")
    table_definition = TableDefinition(
        table_name,
        [
            TableDefinition.Column(field, hyper_type(field))
            for field in headers
        ],
    )
    with HyperProcess(
        Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU,
        f"marketing_ab_{source_key}",
        parameters={"default_database_version": "2"},
    ) as hyper:
        with Connection(
            hyper.endpoint,
            hyper_path,
            CreateMode.CREATE_AND_REPLACE,
        ) as connection:
            connection.catalog.create_schema("Extract")
            connection.catalog.create_table(table_definition)
            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                with Inserter(connection, table_definition) as inserter:
                    inserter.add_rows(
                        [
                            convert_hyper_value(field, row[field])
                            for field in headers
                        ]
                        for row in reader
                    )
                    inserter.execute()
            return int(
                connection.execute_scalar_query(
                    'SELECT COUNT(*) FROM "Extract"."Extract"'
                )
            )


def build_datasource(
    source_key: str,
    directory: str,
    extract_dbname: str,
) -> str:
    source = SOURCES[source_key]
    path = source["path"]
    headers = read_headers(path)
    csv_name = path.name
    datasource = source["datasource"]
    connection = source["connection"]
    object_id = source["object_id"]

    relation_columns = []
    metadata = []
    extract_metadata = []
    datasource_columns = []
    object_columns = []
    for ordinal, field in enumerate(headers):
        datatype = field_type(field)
        relation_columns.append(
            f"            <column datatype='{datatype}' name='{field}' "
            f"ordinal='{ordinal}' />"
        )
        object_columns.append(
            f"                  <column datatype='{datatype}' name='{field}' "
            f"ordinal='{ordinal}' />"
        )
        remote_type = {"string": "129", "integer": "20", "real": "5"}[
            datatype
        ]
        aggregation = "Count" if datatype == "string" else "Sum"
        collation = (
            "\n              <collation flag='0' name='LKO_RKR' />"
            if datatype == "string"
            else ""
        )
        metadata.append(
            "          <metadata-record class='column'>\n"
            f"            <remote-name>{field}</remote-name>\n"
            f"            <remote-type>{remote_type}</remote-type>\n"
            f"            <local-name>[{field}]</local-name>\n"
            f"            <parent-name>[{csv_name}]</parent-name>\n"
            f"            <remote-alias>{field}</remote-alias>\n"
            f"            <ordinal>{ordinal}</ordinal>\n"
            f"            <local-type>{datatype}</local-type>\n"
            f"            <aggregation>{aggregation}</aggregation>\n"
            "            <contains-null>true</contains-null>"
            f"{collation}\n"
            f"            <object-id>[{object_id}]</object-id>\n"
            "          </metadata-record>"
        )
        extract_metadata.append(
            "            <metadata-record class='column'>\n"
            f"              <remote-name>{field}</remote-name>\n"
            f"              <remote-type>{remote_type}</remote-type>\n"
            f"              <local-name>[{field}]</local-name>\n"
            "              <parent-name>[Extract]</parent-name>\n"
            f"              <remote-alias>{field}</remote-alias>\n"
            f"              <ordinal>{ordinal}</ordinal>\n"
            f"              <family>{csv_name}</family>\n"
            f"              <local-type>{datatype}</local-type>\n"
            f"              <aggregation>{aggregation}</aggregation>\n"
            "              <contains-null>true</contains-null>"
            f"{collation}\n"
            "            </metadata-record>"
        )
        datasource_columns.append(base_column(field, "      "))

    return f"""    <datasource caption='{source["caption"]}' inline='true' name='{datasource}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='{source["caption"]}' name='{connection}'>
            <connection class='textscan' directory='{esc(directory)}' filename='{csv_name}' password='' server='' workgroup-auth-mode='as-is' />
          </named-connection>
        </named-connections>
        <relation connection='{connection}' name='{csv_name}' table='[{csv_name.replace(".", "#")}]' type='table'>
          <columns character-set='UTF-8' header='yes' locale='ko_KR' separator=','>
{chr(10).join(relation_columns)}
          </columns>
        </relation>
        <metadata-records>
          <metadata-record class='capability'>
            <remote-name />
            <remote-type>0</remote-type>
            <parent-name>[{csv_name}]</parent-name>
            <remote-alias />
            <aggregation>Count</aggregation>
            <contains-null>true</contains-null>
            <attributes>
              <attribute datatype='string' name='character-set'>&quot;UTF-8&quot;</attribute>
              <attribute datatype='string' name='collation'>&quot;ko&quot;</attribute>
              <attribute datatype='string' name='currency'>&quot;₩&quot;</attribute>
              <attribute datatype='string' name='field-delimiter'>&quot;,&quot;</attribute>
              <attribute datatype='string' name='header-row'>&quot;true&quot;</attribute>
              <attribute datatype='string' name='locale'>&quot;ko_KR&quot;</attribute>
            </attributes>
          </metadata-record>
{chr(10).join(metadata)}
        </metadata-records>
      </connection>
      <aliases enabled='yes' />
      <column caption='{csv_name}' datatype='table' name='[__tableau_internal_object_id__].[{object_id}]' role='measure' type='quantitative' />
{chr(10).join(datasource_columns)}
      <extract count='-1' enabled='true' object-id='' units='records' user-specific='false'>
        <connection access_mode='readonly' author-locale='ko_KR' class='hyper' dbname='{esc(extract_dbname)}' default-settings='hyper' schema='Extract' sslmode='' tablename='Extract' username='tableau_internal_user'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
          <metadata-records>
{chr(10).join(extract_metadata)}
          </metadata-records>
        </connection>
      </extract>
      <layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-structure='true' />
      <object-graph>
        <objects>
          <object caption='{csv_name}' id='{object_id}'>
            <properties context=''>
              <relation connection='{connection}' name='{csv_name}' table='[{csv_name.replace(".", "#")}]' type='table'>
                <columns character-set='UTF-8' header='yes' locale='ko_KR' separator=','>
{chr(10).join(object_columns)}
                </columns>
              </relation>
            </properties>
            <properties context='extract'>
              <relation name='Extract' table='[Extract].[Extract]' type='table' />
            </properties>
          </object>
        </objects>
      </object-graph>
    </datasource>"""


def datasource_dependency(
    datasource: str,
    source_caption: str,
    fields: list[str],
    instances: list[tuple[str, str, str, str]],
) -> str:
    columns = "\n".join(base_column(field, "            ") for field in fields)
    instance_xml = "\n".join(
        column_instance(field, derivation, name, type_value)
        for field, derivation, name, type_value in instances
    )
    return f"""          <datasources>
            <datasource caption='{source_caption}' name='{datasource}' />
          </datasources>
          <datasource-dependencies datasource='{datasource}'>
{columns}
{instance_xml}
          </datasource-dependencies>"""


def build_kpi_worksheet() -> str:
    measures = [
        ("sum:treatment_users:qk", "treatment_users"),
        ("sum:control_users:qk", "control_users"),
        ("sum:treatment_conversion_rate:qk", "treatment_conversion_rate"),
        ("sum:control_conversion_rate:qk", "control_conversion_rate"),
        ("sum:absolute_lift:qk", "absolute_lift"),
        ("sum:relative_lift:qk", "relative_lift"),
    ]
    dependency = datasource_dependency(
        OVERALL,
        "experiment_overall",
        [field for _, field in measures],
        [
            (field, "Sum", instance, "quantitative")
            for instance, field in measures
        ],
    )
    members = "\n".join(
        "              <groupfilter function='member' level='[:Measure Names]' "
        f"member='&quot;[{OVERALL}].[{instance}]&quot;' />"
        for instance, _ in measures
    )
    buckets = "\n".join(
        f"              <bucket>&quot;[{OVERALL}].[{instance}]&quot;</bucket>"
        for instance, _ in measures
    )
    formats = "\n".join(
        f"            <format attr='text-format' field='[{OVERALL}].[{instance}]' "
        f"value='{'n#,##0&quot;명&quot;' if field.endswith('users') else 'p0.00%'}' />"
        for instance, field in measures
    )
    return f"""    <worksheet name='01_Experiment_KPIs'>
      <layout-options>
        <title><formatted-text><run fontcolor='#172033' fontname='Benton Sans Book'>실험 핵심 지표</run></formatted-text></title>
      </layout-options>
      <table>
        <view>
{dependency}
          <filter class='categorical' column='[{OVERALL}].[:Measure Names]'>
            <groupfilter function='union' user:op='manual'>
{members}
            </groupfilter>
          </filter>
          <manual-sort column='[{OVERALL}].[:Measure Names]' direction='ASC'>
            <dictionary>
{buckets}
            </dictionary>
          </manual-sort>
          <slices><column>[{OVERALL}].[:Measure Names]</column></slices>
          <aggregation value='true' />
        </view>
        <style>
          <style-rule element='cell'>
{formats}
          </style-rule>
          <style-rule element='header'>
            <format attr='height' field='[{OVERALL}].[:Measure Names]' value='26' />
          </style-rule>
        </style>
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class='Automatic' />
            <encodings><text column='[{OVERALL}].[Multiple Values]' /></encodings>
            <customized-label>
              <formatted-text>
                <run fontcolor='#172033' fontsize='20'>&lt;</run>
                <run fontcolor='#172033' fontsize='20'>[{OVERALL}].[Multiple Values]</run>
                <run fontcolor='#172033' fontsize='20'>&gt;</run>
              </formatted-text>
            </customized-label>
            <style>
              <style-rule element='mark'>
                <format attr='mark-labels-show' value='true' />
              </style-rule>
            </style>
          </pane>
        </panes>
        <rows />
        <cols>[{OVERALL}].[:Measure Names]</cols>
      </table>
      <simple-id uuid='{{51000000-0000-4000-8000-000000000001}}' />
    </worksheet>"""


def build_ci_worksheet() -> str:
    measures = [
        ("sum:absolute_lift_ci_lower:qk", "absolute_lift_ci_lower"),
        ("sum:absolute_lift:qk", "absolute_lift"),
        ("sum:absolute_lift_ci_upper:qk", "absolute_lift_ci_upper"),
    ]
    dependency = datasource_dependency(
        OVERALL,
        "experiment_overall",
        [field for _, field in measures],
        [
            (field, "Sum", instance, "quantitative")
            for instance, field in measures
        ],
    )
    members = "\n".join(
        "              <groupfilter function='member' level='[:Measure Names]' "
        f"member='&quot;[{OVERALL}].[{instance}]&quot;' />"
        for instance, _ in measures
    )
    buckets = "\n".join(
        f"              <bucket>&quot;[{OVERALL}].[{instance}]&quot;</bucket>"
        for instance, _ in measures
    )
    return f"""    <worksheet name='02_Overall_Effect_CI'>
      <layout-options>
        <title><formatted-text><run fontcolor='#172033' fontname='Benton Sans Book'>광고 효과와 95% 신뢰구간</run></formatted-text></title>
      </layout-options>
      <table>
        <view>
{dependency}
          <filter class='categorical' column='[{OVERALL}].[:Measure Names]'>
            <groupfilter function='union' user:op='manual'>
{members}
            </groupfilter>
          </filter>
          <manual-sort column='[{OVERALL}].[:Measure Names]' direction='ASC'>
            <dictionary>
{buckets}
            </dictionary>
          </manual-sort>
          <slices><column>[{OVERALL}].[:Measure Names]</column></slices>
          <aggregation value='true' />
        </view>
        <style>
          <style-rule element='axis'>
            <format attr='text-format' field='[{OVERALL}].[Multiple Values]' value='p0.00%' />
            <format attr='title' class='0' field='[{OVERALL}].[Multiple Values]' scope='cols' value='전환율 차이' />
          </style-rule>
          <style-rule element='label'>
            <format attr='text-format' field='[{OVERALL}].[Multiple Values]' value='p0.00%' />
          </style-rule>
        </style>
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class='Bar' />
            <encodings>
              <color column='[{OVERALL}].[:Measure Names]' />
              <text column='[{OVERALL}].[Multiple Values]' />
            </encodings>
            <style>
              <style-rule element='mark'>
                <format attr='mark-labels-show' value='true' />
              </style-rule>
            </style>
          </pane>
        </panes>
        <rows>[{OVERALL}].[:Measure Names]</rows>
        <cols>[{OVERALL}].[Multiple Values]</cols>
      </table>
      <simple-id uuid='{{51000000-0000-4000-8000-000000000002}}' />
    </worksheet>"""


def segment_chart(
    *,
    name: str,
    title: str,
    segment_dimension: str,
    sort_values: list[str],
    uuid_suffix: str,
) -> str:
    fields = [
        "segment_dimension",
        "segment_value",
        "absolute_lift",
        "treatment_conversion_rate",
        "control_conversion_rate",
        "adjusted_p_value",
        "inference_eligible_flag",
        "significance_status",
        "sample_stability_status",
    ]
    instances = [
        ("segment_dimension", "None", "none:segment_dimension:nk", "nominal"),
        ("segment_value", "None", "none:segment_value:nk", "nominal"),
        ("absolute_lift", "Sum", "sum:absolute_lift:qk", "quantitative"),
        (
            "treatment_conversion_rate",
            "Sum",
            "sum:treatment_conversion_rate:qk",
            "quantitative",
        ),
        (
            "control_conversion_rate",
            "Sum",
            "sum:control_conversion_rate:qk",
            "quantitative",
        ),
        (
            "adjusted_p_value",
            "Sum",
            "sum:adjusted_p_value:qk",
            "quantitative",
        ),
        (
            "inference_eligible_flag",
            "Sum",
            "sum:inference_eligible_flag:qk",
            "quantitative",
        ),
        (
            "significance_status",
            "None",
            "none:significance_status:nk",
            "nominal",
        ),
        (
            "sample_stability_status",
            "None",
            "none:sample_stability_status:nk",
            "nominal",
        ),
    ]
    dependency = datasource_dependency(
        SEGMENT, "segment_effects", fields, instances
    )
    buckets = "\n".join(
        f"              <bucket>&quot;{esc(value)}&quot;</bucket>"
        for value in sort_values
    )
    return f"""    <worksheet name='{name}'>
      <layout-options>
        <title><formatted-text><run fontcolor='#172033' fontname='Benton Sans Book'>{esc(title)}</run></formatted-text></title>
      </layout-options>
      <table>
        <view>
{dependency}
          <filter class='categorical' column='[{SEGMENT}].[none:segment_dimension:nk]'>
            <groupfilter function='member' level='[none:segment_dimension:nk]' member='&quot;{segment_dimension}&quot;' user:ui-domain='database' user:ui-enumeration='inclusive' user:ui-marker='enumerate' />
          </filter>
          <manual-sort column='[{SEGMENT}].[none:segment_value:nk]' direction='ASC'>
            <dictionary>
{buckets}
            </dictionary>
          </manual-sort>
          <slices><column>[{SEGMENT}].[none:segment_dimension:nk]</column></slices>
          <aggregation value='true' />
        </view>
        <style>
          <style-rule element='axis'>
            <format attr='text-format' field='[{SEGMENT}].[sum:absolute_lift:qk]' value='p0.00%' />
            <format attr='title' class='0' field='[{SEGMENT}].[sum:absolute_lift:qk]' scope='rows' value='광고 - PSA 전환율 차이' />
          </style-rule>
          <style-rule element='label'>
            <format attr='text-format' field='[{SEGMENT}].[sum:absolute_lift:qk]' value='p0.00%' />
          </style-rule>
        </style>
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class='Bar' />
            <encodings>
              <color column='[{SEGMENT}].[none:significance_status:nk]' />
              <text column='[{SEGMENT}].[sum:absolute_lift:qk]' />
              <lod column='[{SEGMENT}].[sum:treatment_conversion_rate:qk]' />
              <lod column='[{SEGMENT}].[sum:control_conversion_rate:qk]' />
              <lod column='[{SEGMENT}].[sum:adjusted_p_value:qk]' />
              <lod column='[{SEGMENT}].[sum:inference_eligible_flag:qk]' />
              <lod column='[{SEGMENT}].[none:sample_stability_status:nk]' />
            </encodings>
            <style>
              <style-rule element='mark'>
                <format attr='mark-labels-show' value='true' />
                <format attr='mark-labels-cull' value='true' />
              </style-rule>
            </style>
          </pane>
        </panes>
        <rows>[{SEGMENT}].[sum:absolute_lift:qk]</rows>
        <cols>[{SEGMENT}].[none:segment_value:nk]</cols>
      </table>
      <simple-id uuid='{{51000000-0000-4000-8000-{uuid_suffix}}}' />
    </worksheet>"""


def build_heatmap() -> str:
    fields = [
        "peak_exposure_day",
        "peak_exposure_day_order",
        "hour_band",
        "hour_band_order",
        "absolute_lift",
        "treatment_conversion_rate",
        "control_conversion_rate",
        "adjusted_p_value",
        "inference_eligible_flag",
        "sample_stability_status",
    ]
    instances = [
        ("peak_exposure_day", "None", "none:peak_exposure_day:nk", "nominal"),
        ("hour_band", "None", "none:hour_band:nk", "nominal"),
        ("absolute_lift", "Sum", "sum:absolute_lift:qk", "quantitative"),
        (
            "treatment_conversion_rate",
            "Sum",
            "sum:treatment_conversion_rate:qk",
            "quantitative",
        ),
        (
            "control_conversion_rate",
            "Sum",
            "sum:control_conversion_rate:qk",
            "quantitative",
        ),
        (
            "adjusted_p_value",
            "Sum",
            "sum:adjusted_p_value:qk",
            "quantitative",
        ),
        (
            "inference_eligible_flag",
            "Sum",
            "sum:inference_eligible_flag:qk",
            "quantitative",
        ),
        (
            "sample_stability_status",
            "None",
            "none:sample_stability_status:nk",
            "nominal",
        ),
    ]
    dependency = datasource_dependency(
        DAY_HOUR, "day_hour_effects", fields, instances
    )
    day_buckets = "\n".join(
        f"              <bucket>&quot;{day}&quot;</bucket>"
        for day in [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
    )
    hour_buckets = "\n".join(
        f"              <bucket>&quot;{band}&quot;</bucket>"
        for band in ["00-05", "06-11", "12-17", "18-23"]
    )
    return f"""    <worksheet name='06_Day_Hour_Heatmap'>
      <layout-options>
        <title><formatted-text><run fontcolor='#172033' fontname='Benton Sans Book'>요일 × 주요 노출 시간대별 전환율 차이</run></formatted-text></title>
      </layout-options>
      <table>
        <view>
{dependency}
          <manual-sort column='[{DAY_HOUR}].[none:peak_exposure_day:nk]' direction='ASC'>
            <dictionary>
{day_buckets}
            </dictionary>
          </manual-sort>
          <manual-sort column='[{DAY_HOUR}].[none:hour_band:nk]' direction='ASC'>
            <dictionary>
{hour_buckets}
            </dictionary>
          </manual-sort>
          <aggregation value='true' />
        </view>
        <style>
          <style-rule element='label'>
            <format attr='text-format' field='[{DAY_HOUR}].[sum:absolute_lift:qk]' value='p0.00%' />
          </style-rule>
        </style>
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class='Square' />
            <encodings>
              <color column='[{DAY_HOUR}].[sum:absolute_lift:qk]' />
              <text column='[{DAY_HOUR}].[sum:absolute_lift:qk]' />
              <lod column='[{DAY_HOUR}].[sum:treatment_conversion_rate:qk]' />
              <lod column='[{DAY_HOUR}].[sum:control_conversion_rate:qk]' />
              <lod column='[{DAY_HOUR}].[sum:adjusted_p_value:qk]' />
              <lod column='[{DAY_HOUR}].[sum:inference_eligible_flag:qk]' />
              <lod column='[{DAY_HOUR}].[none:sample_stability_status:nk]' />
            </encodings>
            <style>
              <style-rule element='mark'>
                <format attr='mark-labels-show' value='true' />
              </style-rule>
            </style>
          </pane>
        </panes>
        <rows>[{DAY_HOUR}].[none:peak_exposure_day:nk]</rows>
        <cols>[{DAY_HOUR}].[none:hour_band:nk]</cols>
      </table>
      <simple-id uuid='{{51000000-0000-4000-8000-000000000006}}' />
    </worksheet>"""


def zone_style() -> str:
    return """            <zone-style>
              <format attr='border-color' value='#d9e1ea' />
              <format attr='border-style' value='none' />
              <format attr='border-width' value='0' />
              <format attr='margin' value='6' />
              <format attr='padding' value='3' />
            </zone-style>"""


def build_dashboard() -> str:
    style = zone_style()
    return f"""    <dashboard enable-sort-zone-taborder='true' name='Marketing A-B Testing Dashboard'>
      <layout-options>
        <title>
          <formatted-text>
            <run bold='true' fontcolor='#172033' fontname='Benton Sans Book' fontsize='22'>Marketing A/B Testing · 광고 효과와 확대 판단</run>
          </formatted-text>
        </title>
      </layout-options>
      <style>
        <style-rule element='dashboard'>
          <format attr='background-color' value='#f5f7fb' />
        </style-rule>
      </style>
      <size maxheight='1000' maxwidth='1200' minheight='1000' minwidth='1200' sizing-mode='fixed' />
      <zones>
        <zone h='100000' id='1' type-v2='layout-basic' w='100000' x='0' y='0'>
          <zone h='7000' id='2' type-v2='title' w='100000' x='0' y='0'>
{style}
          </zone>
          <zone h='13000' id='3' name='01_Experiment_KPIs' w='100000' x='0' y='7000'>
{style}
          </zone>
          <zone h='19000' id='4' name='02_Overall_Effect_CI' w='52000' x='0' y='20000'>
{style}
          </zone>
          <zone forceUpdate='true' h='19000' id='5' type-v2='text' w='48000' x='52000' y='20000'>
            <formatted-text>
              <run bold='true' fontcolor='#172033' fontsize='12'>실험 결론</run>
              <run>&#10;&#10;</run>
              <run bold='true' fontcolor='#18794e' fontsize='16'>조건부 단계적 확대 권고</run>
              <run>&#10;&#10;</run>
              <run fontcolor='#334155'>광고 전환율 2.55% · PSA 전환율 1.79%</run>
              <run>&#10;</run>
              <run fontcolor='#334155'>절대 개선 +0.77%p · 95% CI +0.59~+0.94%p</run>
              <run>&#10;</run>
              <run fontcolor='#334155'>상대 개선 +43.09% · p &lt; 0.001</run>
              <run>&#10;&#10;</run>
              <run fontcolor='#64748b' fontsize='9'>비용·전환가치·가드레일 지표가 없으므로 전면 확대가 아닌 단계적 롤아웃을 권고합니다.</run>
            </formatted-text>
{style}
          </zone>
          <zone h='26000' id='6' name='03_Lift_By_Day' w='34000' x='0' y='39000'>
{style}
          </zone>
          <zone h='26000' id='7' name='04_Lift_By_Hour_Band' w='32000' x='34000' y='39000'>
{style}
          </zone>
          <zone h='26000' id='8' name='05_Lift_By_Exposure' w='34000' x='66000' y='39000'>
{style}
          </zone>
          <zone h='29000' id='9' name='06_Day_Hour_Heatmap' w='100000' x='0' y='65000'>
{style}
          </zone>
          <zone forceUpdate='true' h='6000' id='10' type-v2='text' w='100000' x='0' y='94000'>
            <formatted-text>
              <run bold='true' fontcolor='#475569' fontsize='8'>데이터 안내</run>
              <run fontcolor='#64748b' fontsize='8'>  Kaggle에 공개된 광고 효과 실험 자료입니다. 588,101명 중 한 그룹은 일반 광고, 다른 그룹은 공익광고(PSA)를 보았고 이후 구매 여부를 비교했습니다.</run>
              <run>&#10;</run>
              <run bold='true' fontcolor='#475569' fontsize='8'>읽을 때 주의</run>
              <run fontcolor='#64748b' fontsize='8'>  PSA 그룹도 공익광고를 본 그룹입니다. 회사명·실험 기간·광고비 정보가 없으므로 요일·시간·노출 횟수별 결과는 참고용으로만 봐주세요. 출처: Kaggle ‘Marketing A/B Testing’(Favio Vázquez, CC0)</run>
            </formatted-text>
{style}
          </zone>
          <zone-style>
            <format attr='border-color' value='#000000' />
            <format attr='border-style' value='none' />
            <format attr='border-width' value='0' />
            <format attr='margin' value='8' />
          </zone-style>
        </zone>
      </zones>
      <simple-id uuid='{{52000000-0000-4000-8000-000000000001}}' />
    </dashboard>"""


def build_windows(sheet_names: list[str]) -> str:
    windows = []
    viewpoints = []
    for index, sheet_name in enumerate(sheet_names, start=1):
        windows.append(
            f"""    <window class='worksheet' name='{sheet_name}'>
      <cards>
        <edge name='left'>
          <strip size='160'>
            <card type='pages' />
            <card type='filters' />
            <card type='marks' />
            <card type='measures' />
          </strip>
        </edge>
        <edge name='top'>
          <strip size='2147483647'><card type='columns' /></strip>
          <strip size='2147483647'><card type='rows' /></strip>
          <strip size='31'><card type='title' /></strip>
        </edge>
      </cards>
      <viewpoint><zoom type='entire-view' /></viewpoint>
      <simple-id uuid='{{53000000-0000-4000-8000-{index:012d}}}' />
    </window>"""
        )
        viewpoints.append(
            f"        <viewpoint name='{sheet_name}'><zoom type='entire-view' /></viewpoint>"
        )
    windows.append(
        f"""    <window class='dashboard' maximized='true' name='Marketing A-B Testing Dashboard' tab-color='#2f6fed'>
      <viewpoints>
{chr(10).join(viewpoints)}
      </viewpoints>
      <active id='-1' />
      <simple-id uuid='{{53000000-0000-4000-8000-999999999999}}' />
    </window>"""
    )
    return "\n".join(windows)


def build_workbook(
    directory: str,
    extract_paths: dict[str, str],
) -> str:
    datasources = "\n".join(
        build_datasource(
            source_key,
            directory,
            extract_paths[source_key],
        )
        for source_key in ["overall", "segment", "day_hour"]
    )
    worksheets = [
        build_kpi_worksheet(),
        build_ci_worksheet(),
        segment_chart(
            name="03_Lift_By_Day",
            title="주요 노출 요일별 광고 효과",
            segment_dimension="peak_day",
            sort_values=[
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ],
            uuid_suffix="000000000003",
        ),
        segment_chart(
            name="04_Lift_By_Hour_Band",
            title="주요 노출 시간대별 광고 효과",
            segment_dimension="hour_band",
            sort_values=["00-05", "06-11", "12-17", "18-23"],
            uuid_suffix="000000000004",
        ),
        segment_chart(
            name="05_Lift_By_Exposure",
            title="노출 수준별 광고 효과",
            segment_dimension="exposure_band",
            sort_values=["1-5", "6-10", "11-20", "21-50", "51-100", "101+"],
            uuid_suffix="000000000005",
        ),
        build_heatmap(),
    ]
    sheet_names = [
        "01_Experiment_KPIs",
        "02_Overall_Effect_CI",
        "03_Lift_By_Day",
        "04_Lift_By_Hour_Band",
        "05_Lift_By_Exposure",
        "06_Day_Hour_Heatmap",
    ]
    return f"""<?xml version='1.0' encoding='utf-8'?>
<!-- build 20262.26.0603.1643 -->
<workbook original-version='18.1' source-build='2026.2.0 (20262.26.0603.1643)' source-platform='mac' version='18.1' xml:base='https://public.tableau.com' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <document-format-change-manifest>
    <AccessibleZoneTabOrder />
    <AnimationOnByDefault />
    <AutoCreateAndUpdateDSDPhoneLayouts />
    <MarkAnimation />
    <ObjectModelEncapsulateLegacy />
    <ObjectModelExtractV2 />
    <ObjectModelTableType />
    <SchemaViewerObjectModel />
    <SetMembershipControl />
    <SheetIdentifierTracking />
    <SortTagCleanup />
    <VConnDownstreamExtractsWithWarnings />
    <WindowsPersistSimpleIdentifiers />
    <WorksheetBackgroundTransparency />
  </document-format-change-manifest>
  <repository-location id='{WORKBOOK_NAME}' path='/workbooks' revision='1.0' />
  <preferences>
    <preference name='ui.encoding.shelf.height' value='24' />
    <preference name='ui.shelf.height' value='26' />
  </preferences>
  <datasources>
{datasources}
  </datasources>
  <worksheets>
{chr(10).join(worksheets)}
  </worksheets>
  <dashboards>
{build_dashboard()}
  </dashboards>
  <windows source-height='72'>
{build_windows(sheet_names)}
  </windows>
  <thumbnails />
</workbook>
"""


def validate_workbook(content: str) -> None:
    root = ElementTree.fromstring(content)
    worksheets = root.find("worksheets")
    dashboards = root.find("dashboards")
    datasources = root.find("datasources")
    if root.tag != "workbook":
        raise ValueError("Generated file does not have a workbook root")
    if datasources is None or len(datasources) != 3:
        raise ValueError("Expected three Tableau data sources")
    if worksheets is None or len(worksheets) != 6:
        raise ValueError("Expected six worksheets")
    if dashboards is None or len(dashboards) != 1:
        raise ValueError("Expected one dashboard")


def main() -> None:
    missing = [
        str(source["path"])
        for source in SOURCES.values()
        if not source["path"].exists()
    ]
    if missing:
        raise FileNotFoundError(
            "Run scripts/run_pipeline.py first. Missing:\n" + "\n".join(missing)
        )

    TABLEAU_DIR.mkdir(parents=True, exist_ok=True)
    expected_rows = {"overall": 1, "segment": 41, "day_hour": 28}
    for source_key, expected in expected_rows.items():
        observed = create_hyper_extract(source_key)
        if observed != expected:
            raise ValueError(
                f"{source_key} extract has {observed:,} rows; "
                f"expected {expected:,}"
            )

    local_extracts = {
        source_key: str(source["hyper_path"])
        for source_key, source in SOURCES.items()
    }
    local_content = build_workbook(str(PROCESSED_DIR), local_extracts)
    validate_workbook(local_content)
    TWB_PATH.write_text(local_content, encoding="utf-8")

    packaged_extracts = {
        source_key: f"Data/Extracts/{source['hyper_path'].name}"
        for source_key, source in SOURCES.items()
    }
    packaged_content = build_workbook("Data", packaged_extracts)
    validate_workbook(packaged_content)
    with zipfile.ZipFile(TWBX_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{WORKBOOK_NAME}.twb", packaged_content)
        for source in SOURCES.values():
            archive.write(source["path"], f"Data/{source['path'].name}")
            archive.write(
                source["hyper_path"],
                f"Data/Extracts/{source['hyper_path'].name}",
            )

    print(f"Created {TWB_PATH.relative_to(ROOT)}")
    print(f"Created {TWBX_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
