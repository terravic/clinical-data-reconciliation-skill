"""
BigQuery SQL Generator (Module B & D).
Programmatically generates Google Cloud BigQuery Standard SQL queries for
validating HL7v2 and C-CDA data quality, calculating P4P scores, and diagnosing unmapped codes.
"""

import math
import re
from typing import Optional, Sequence, Tuple
from ..engine._common import NULL_SENTINELS
from ..engine.ccda_evaluator import PROPRIETARY_CODE_PATTERN, RXCUI_PATTERN, RXNORM_NAMES
from ..rules.models import DEFAULT_WARNING_MARGIN, DomainType, HealthPlanRubric

_BQ_PROJECT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$")
_BQ_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,1023}$")
_BQ_LABEL_RE = re.compile(r"[^a-z0-9_]+")
_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_SQL_STR_ESCAPE_TABLE = str.maketrans({"\\": "\\\\", "'": "\\'", "\r": "\\r", "\n": "\\n"})
_DOUBLE_QUOTE_ESCAPE_TABLE = str.maketrans({"\\": "\\\\", '"': '\\"', "\r": " ", "\n": " "})

DEFAULT_HL7_ALLOWED_CODES = ("01", "02", "03", "06", "20")


def validate_bq_project(project_id: str) -> str:
    if not isinstance(project_id, str) or not _BQ_PROJECT_RE.fullmatch(project_id):
        raise ValueError(f"Invalid BigQuery project_id: {project_id!r}")
    return project_id


def validate_bq_identifier(name: str, label: str = "identifier") -> str:
    if not isinstance(name, str) or not _BQ_IDENT_RE.fullmatch(name):
        raise ValueError(f"Invalid BigQuery {label}: {name!r}")
    return name


def validate_transaction_month(transaction_month: str) -> str:
    if not isinstance(transaction_month, str) or not _PERIOD_RE.fullmatch(transaction_month):
        raise ValueError(f"Invalid transaction_month (expected YYYY-MM): {transaction_month!r}")
    return transaction_month


def escape_sql_string(value: str) -> str:
    return str(value).translate(_SQL_STR_ESCAPE_TABLE)


def escape_double_quoted(value: str) -> str:
    """Escapes double quotes and flattens newlines for single-line BigQuery OPTIONS descriptions."""
    return str(value).translate(_DOUBLE_QUOTE_ESCAPE_TABLE)


def sanitize_comment(value: str) -> str:
    return str(value).replace("\r", " ").replace("\n", " ").replace("*/", "* /")


def sanitize_bq_label(value: str) -> str:
    return _BQ_LABEL_RE.sub("_", str(value).lower()).strip("_")[:63] or "unknown"


def _validate_finite_float(value: float, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"Expected numeric {label}, got bool")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"Invalid non-finite BigQuery {label}: {value!r}")
    return parsed


def resolve_gold_view_name(
    plan_id: str,
    transaction_month: str,
    *,
    view_name: Optional[str] = None,
    is_versioned: bool = True,
    label: str = "view_name",
) -> str:
    """Resolves and validates the canonical BigQuery Gold view name shared by DDL and LookML."""
    if view_name is not None:
        return validate_bq_identifier(view_name, label)
    sanitized_plan = sanitize_bq_label(plan_id)
    if is_versioned:
        month_suffix = sanitize_bq_label(transaction_month)
        return f"v_gold_quality_scores_{sanitized_plan}_{month_suffix}"
    return f"v_gold_clinical_quality_scores_{sanitized_plan}_current"


_SQL_NULL_SENTINELS = (
    "(" + ", ".join(f"'{escape_sql_string(s)}'" for s in ("", *sorted(NULL_SENTINELS))) + ")"
)


def _month_range_filter(date_col: str, transaction_month: str) -> str:
    """Builds a partition-prunable half-open monthly DATE filter (avoids FORMAT_DATE full scans)."""
    return (
        f"DATE({date_col}) >= DATE '{transaction_month}-01' "
        f"AND DATE({date_col}) < DATE_ADD(DATE '{transaction_month}-01', INTERVAL 1 MONTH)"
    )


def _rubric_comment_fields(rubric: HealthPlanRubric) -> Tuple[str, str, str]:
    return (
        sanitize_comment(rubric.plan_name),
        sanitize_comment(rubric.rubric_id),
        sanitize_comment(rubric.version),
    )


def _compliance_status_case(score_col: str, pass_pct: float, warn_pct: float, alias: str) -> str:
    return (
        "CASE\n"
        f"    WHEN {score_col} >= {pass_pct} THEN 'PASS'\n"
        f"    WHEN {score_col} >= {warn_pct} THEN 'WARNING'\n"
        "    ELSE 'FAIL'\n"
        f"  END AS {alias}"
    )


def _hl7_valid_predicate(allowed_codes: Sequence[str]) -> str:
    normalized = [str(c).strip().upper() for c in allowed_codes if str(c).strip()]
    if not normalized:
        return "FALSE"
    allowed_sql_list = ", ".join(f"'{escape_sql_string(c)}'" for c in normalized)
    return (
        "discharge_disposition_code IS NOT NULL "
        f"AND TRIM(UPPER(discharge_disposition_code)) NOT IN {_SQL_NULL_SENTINELS} "
        f"AND TRIM(UPPER(discharge_disposition_code)) IN ({allowed_sql_list})"
    )


def _ccda_oid_system_predicate() -> str:
    rxnorm_list = ", ".join(f"'{escape_sql_string(name)}'" for name in sorted(RXNORM_NAMES))
    return (
        "CASE "
        "WHEN medication_code_system_oid IS NOT NULL AND TRIM(medication_code_system_oid) != '' THEN "
        f"TRIM(UPPER(medication_code_system_oid)) IN ({rxnorm_list}) "
        "WHEN medication_code_system_name IS NOT NULL AND TRIM(medication_code_system_name) != '' THEN "
        f"(TRIM(UPPER(medication_code_system_name)) IN ({rxnorm_list}) "
        "OR UPPER(medication_code_system_name) LIKE '%RXNORM%') "
        "ELSE TRUE END"
    )


def _ccda_valid_rxnorm_predicate() -> str:
    return (
        "medication_code IS NOT NULL "
        f"AND TRIM(UPPER(medication_code)) NOT IN {_SQL_NULL_SENTINELS} "
        f"AND NOT REGEXP_CONTAINS(TRIM(UPPER(medication_code)), r'{PROPRIETARY_CODE_PATTERN}') "
        f"AND ({_ccda_oid_system_predicate()}) "
        f"AND REGEXP_CONTAINS(TRIM(medication_code), r'{RXCUI_PATTERN}')"
    )


class BigQuerySQLGenerator:
    """Generates optimized BigQuery Standard SQL for clinical quality validation."""

    def __init__(
        self,
        project_id: str = "my-gcp-project",
        dataset_bronze: str = "clinical_bronze",
        dataset_silver: str = "clinical_silver",
        dataset_gold: str = "clinical_gold",
    ):
        self.project_id = validate_bq_project(project_id)
        self.dataset_bronze = validate_bq_identifier(dataset_bronze, "dataset_bronze")
        self.dataset_silver = validate_bq_identifier(dataset_silver, "dataset_silver")
        self.dataset_gold = validate_bq_identifier(dataset_gold, "dataset_gold")

    def generate_hl7_validation_sql(
        self,
        rubric: HealthPlanRubric,
        table_name: str = "hl7_messages_parsed",
        transaction_month: str = "2026-01",
    ) -> str:
        """Generates BigQuery SQL to evaluate HL7v2 PV1-36 discharge disposition compliance."""
        table_name = validate_bq_identifier(table_name, "table_name")
        transaction_month = validate_transaction_month(transaction_month)

        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        allowed_codes = hl7_rule.allowed_codes if hl7_rule is not None else DEFAULT_HL7_ALLOWED_CODES
        valid_pred = _hl7_valid_predicate(allowed_codes)
        min_pct = _validate_finite_float(
            hl7_rule.minimum_valid_percent if hl7_rule is not None else 90.0, "minimum_valid_percent"
        )
        warn_pct = _validate_finite_float(
            hl7_rule.warning_valid_percent if hl7_rule is not None else 80.0, "warning_valid_percent"
        )
        status_case = _compliance_status_case("hl7_quality_percent", min_pct, warn_pct, "compliance_status")

        plan_comment, rubric_id_comment, version_comment = _rubric_comment_fields(rubric)
        date_filter = _month_range_filter("discharge_date", transaction_month)

        return f"""-- ============================================================================
-- HL7v2 PV1-36 Discharge Disposition Quality Evaluation Query
-- Rubric: {plan_comment} ({rubric_id_comment}) v{version_comment}
-- Generated for Transaction Month: {transaction_month}
-- Target Threshold: {min_pct}% valid (Warning: {warn_pct}%)
-- ============================================================================

WITH hl7_evaluated AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    message_id,
    patient_id,
    discharge_date,
    TRIM(UPPER(COALESCE(discharge_disposition_code, ''))) AS raw_disp_code,
    CASE
      WHEN discharge_disposition_code IS NULL OR TRIM(UPPER(discharge_disposition_code)) IN {_SQL_NULL_SENTINELS} THEN 'MISSING'
      WHEN {valid_pred} THEN 'VALID'
      ELSE 'INVALID_CODE'
    END AS validation_status
  FROM
    `{self.project_id}.{self.dataset_silver}.{table_name}`
  WHERE
    {date_filter}
),

hl7_scored AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS total_hl7_records,
    COUNTIF(validation_status = 'VALID') AS valid_disposition_count,
    COUNTIF(validation_status = 'INVALID_CODE') AS invalid_disposition_count,
    COUNTIF(validation_status = 'MISSING') AS missing_disposition_count,
    COALESCE(ROUND(SAFE_DIVIDE(COUNTIF(validation_status = 'VALID') * 100.0, COUNT(1)), 2), 0.0) AS hl7_quality_percent
  FROM
    hl7_evaluated
  GROUP BY
    facility_id,
    facility_name,
    ehr_vendor
)

SELECT
  facility_id,
  facility_name,
  ehr_vendor,
  total_hl7_records,
  valid_disposition_count,
  invalid_disposition_count,
  missing_disposition_count,
  hl7_quality_percent,
  {min_pct} AS target_threshold_percent,
  {status_case}
FROM
  hl7_scored
ORDER BY
  hl7_quality_percent ASC;
"""

    def generate_ccda_validation_sql(
        self,
        rubric: HealthPlanRubric,
        table_name: str = "ccda_medications_parsed",
        transaction_month: str = "2026-01",
    ) -> str:
        """Generates BigQuery SQL to audit C-CDA RxNorm medication mapping."""
        table_name = validate_bq_identifier(table_name, "table_name")
        transaction_month = validate_transaction_month(transaction_month)

        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        min_pct = _validate_finite_float(
            ccda_rule.minimum_valid_percent if ccda_rule is not None else 95.0, "minimum_valid_percent"
        )
        warn_pct = _validate_finite_float(
            ccda_rule.warning_valid_percent if ccda_rule is not None else 85.0, "warning_valid_percent"
        )
        status_case = _compliance_status_case(
            "rxnorm_standardization_percent", min_pct, warn_pct, "compliance_status"
        )

        plan_comment, rubric_id_comment, version_comment = _rubric_comment_fields(rubric)
        valid_rxnorm_pred = _ccda_valid_rxnorm_predicate()
        date_filter = _month_range_filter("document_date", transaction_month)

        return f"""-- ============================================================================
-- C-CDA Medication Activity Standard Terminology (RxNorm) Audit Query
-- Rubric: {plan_comment} ({rubric_id_comment}) v{version_comment}
-- Generated for Transaction Month: {transaction_month}
-- Target Threshold: {min_pct}% RxNorm compliant (Warning: {warn_pct}%)
-- ============================================================================

WITH ccda_evaluated AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    document_id,
    patient_id,
    medication_code,
    medication_code_system_oid,
    medication_code_system_name,
    medication_display_name,
    CASE
      WHEN medication_code IS NULL OR TRIM(UPPER(medication_code)) IN {_SQL_NULL_SENTINELS} THEN 'MISSING'
      WHEN REGEXP_CONTAINS(TRIM(UPPER(medication_code)), r'{PROPRIETARY_CODE_PATTERN}') THEN 'LOCAL_PROPRIETARY'
      WHEN {valid_rxnorm_pred} THEN 'VALID_RXNORM'
      ELSE 'NON_RXNORM'
    END AS coding_status
  FROM
    `{self.project_id}.{self.dataset_silver}.{table_name}`
  WHERE
    {date_filter}
),

ccda_scored AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS total_medication_entries,
    COUNTIF(coding_status = 'VALID_RXNORM') AS valid_rxnorm_count,
    COUNTIF(coding_status = 'LOCAL_PROPRIETARY') AS local_proprietary_count,
    COUNTIF(coding_status = 'NON_RXNORM') AS non_rxnorm_other_count,
    COUNTIF(coding_status = 'MISSING') AS missing_code_count,
    COALESCE(ROUND(SAFE_DIVIDE(COUNTIF(coding_status = 'VALID_RXNORM') * 100.0, COUNT(1)), 2), 0.0) AS rxnorm_standardization_percent
  FROM
    ccda_evaluated
  GROUP BY
    facility_id,
    facility_name,
    ehr_vendor
)

SELECT
  facility_id,
  facility_name,
  ehr_vendor,
  total_medication_entries,
  valid_rxnorm_count,
  local_proprietary_count,
  non_rxnorm_other_count,
  missing_code_count,
  rxnorm_standardization_percent,
  {min_pct} AS target_threshold_percent,
  {status_case}
FROM
  ccda_scored
ORDER BY
  rxnorm_standardization_percent ASC;
"""

    def generate_gold_scoring_sql(
        self,
        rubric: HealthPlanRubric,
        hl7_table: str = "hl7_messages_parsed",
        ccda_table: str = "ccda_medications_parsed",
        transaction_month: str = "2026-01",
    ) -> str:
        """Generates Gold Tier multi-domain P4P scored summary view query."""
        hl7_table = validate_bq_identifier(hl7_table, "hl7_table")
        ccda_table = validate_bq_identifier(ccda_table, "ccda_table")
        transaction_month = validate_transaction_month(transaction_month)

        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)

        hl7_allowed = hl7_rule.allowed_codes if hl7_rule is not None else DEFAULT_HL7_ALLOWED_CODES
        hl7_valid_pred = _hl7_valid_predicate(hl7_allowed)
        ccda_valid_pred = _ccda_valid_rxnorm_predicate()

        w_hl7 = _validate_finite_float(
            rubric.get_effective_weight(hl7_rule) if hl7_rule is not None else 0.0, "hl7_weight"
        )
        w_ccda = _validate_finite_float(
            rubric.get_effective_weight(ccda_rule) if ccda_rule is not None else 0.0, "ccda_weight"
        )
        if w_hl7 < 0 or w_ccda < 0:
            raise ValueError(f"Scoring weights must be non-negative: hl7={w_hl7}, ccda={w_ccda}")
        pass_thresh = _validate_finite_float(rubric.overall_pass_threshold, "overall_pass_threshold")
        warn_thresh = round(pass_thresh - DEFAULT_WARNING_MARGIN, 4)
        status_case = _compliance_status_case(
            "combined_p4p_score", pass_thresh, warn_thresh, "p4p_compliance_status"
        )

        plan_comment, rubric_id_comment, version_comment = _rubric_comment_fields(rubric)
        escaped_rubric_id = escape_sql_string(rubric.rubric_id)
        escaped_version = escape_sql_string(rubric.version)
        hl7_date_filter = _month_range_filter("discharge_date", transaction_month)
        ccda_date_filter = _month_range_filter("document_date", transaction_month)

        return f"""-- ============================================================================
-- Gold Tier Multi-Domain P4P Scoring & Compliance Summary
-- Rubric: {plan_comment} ({rubric_id_comment}) v{version_comment}
-- Transaction Period: {transaction_month}
-- Pass Threshold: {pass_thresh}%
-- ============================================================================

WITH hl7_counts AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS hl7_record_count,
    COUNTIF({hl7_valid_pred}) AS hl7_valid_count
  FROM
    `{self.project_id}.{self.dataset_silver}.{hl7_table}`
  WHERE
    {hl7_date_filter}
  GROUP BY
    facility_id, facility_name, ehr_vendor
),

hl7_summary AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    hl7_record_count,
    hl7_valid_count,
    COALESCE(ROUND(SAFE_DIVIDE(hl7_valid_count * 100.0, hl7_record_count), 2), 0.0) AS hl7_score
  FROM
    hl7_counts
),

ccda_counts AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS ccda_record_count,
    COUNTIF({ccda_valid_pred}) AS ccda_valid_count
  FROM
    `{self.project_id}.{self.dataset_silver}.{ccda_table}`
  WHERE
    {ccda_date_filter}
  GROUP BY
    facility_id, facility_name, ehr_vendor
),

ccda_summary AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    ccda_record_count,
    ccda_valid_count,
    COALESCE(ROUND(SAFE_DIVIDE(ccda_valid_count * 100.0, ccda_record_count), 2), 0.0) AS ccda_score
  FROM
    ccda_counts
),

combined_scores AS (
  SELECT
    COALESCE(h.facility_id, c.facility_id) AS facility_id,
    COALESCE(h.facility_name, c.facility_name) AS facility_name,
    COALESCE(h.ehr_vendor, c.ehr_vendor) AS ehr_vendor,
    COALESCE(h.hl7_record_count, 0) AS hl7_record_count,
    COALESCE(h.hl7_score, 0.0) AS hl7_disposition_score,
    COALESCE(c.ccda_record_count, 0) AS ccda_record_count,
    COALESCE(c.ccda_score, 0.0) AS ccda_rxnorm_score,
    COALESCE(
      ROUND(
        SAFE_DIVIDE(
          (CASE WHEN COALESCE(h.hl7_record_count, 0) > 0 THEN h.hl7_score * {w_hl7} ELSE 0.0 END) +
          (CASE WHEN COALESCE(c.ccda_record_count, 0) > 0 THEN c.ccda_score * {w_ccda} ELSE 0.0 END),
          (CASE WHEN COALESCE(h.hl7_record_count, 0) > 0 THEN {w_hl7} ELSE 0.0 END) +
          (CASE WHEN COALESCE(c.ccda_record_count, 0) > 0 THEN {w_ccda} ELSE 0.0 END)
        ),
        2
      ),
      0.0
    ) AS combined_p4p_score
  FROM
    hl7_summary h
  FULL OUTER JOIN
    ccda_summary c
  ON
    h.facility_id = c.facility_id
)

SELECT
  '{transaction_month}' AS transaction_month,
  '{escaped_rubric_id}' AS rubric_id,
  '{escaped_version}' AS rubric_version,
  facility_id,
  facility_name,
  ehr_vendor,
  hl7_record_count,
  hl7_disposition_score,
  ccda_record_count,
  ccda_rxnorm_score,
  combined_p4p_score,
  {pass_thresh} AS target_pass_threshold,
  {status_case},
  CURRENT_TIMESTAMP() AS scored_at
FROM
  combined_scores;
"""
