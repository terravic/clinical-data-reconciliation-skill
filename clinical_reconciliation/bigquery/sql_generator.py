"""
BigQuery SQL Generator (Module B & D).
Programmatically generates Google Cloud BigQuery Standard SQL queries for
validating HL7v2 and C-CDA data quality, calculating P4P scores, and diagnosing unmapped codes.
"""

from typing import List, Optional
from ..rules.models import DomainType, HealthPlanRubric


class BigQuerySQLGenerator:
    """Generates optimized BigQuery Standard SQL for clinical quality validation."""

    def __init__(
        self,
        project_id: str = "my-gcp-project",
        dataset_bronze: str = "clinical_bronze",
        dataset_silver: str = "clinical_silver",
        dataset_gold: str = "clinical_gold",
    ):
        self.project_id = project_id
        self.dataset_bronze = dataset_bronze
        self.dataset_silver = dataset_silver
        self.dataset_gold = dataset_gold

    def generate_hl7_validation_sql(
        self,
        rubric: HealthPlanRubric,
        table_name: str = "hl7_messages_parsed",
        transaction_month: str = "2026-01",
    ) -> str:
        """Generates BigQuery SQL to evaluate HL7v2 PV1-36 discharge disposition compliance."""
        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        allowed_codes = hl7_rule.allowed_codes if hl7_rule else ["01", "02", "03", "06", "20"]
        allowed_sql_list = ", ".join(f"'{c}'" for c in allowed_codes)
        min_pct = hl7_rule.minimum_valid_percent if hl7_rule else 90.0

        return f"""-- ============================================================================
-- HL7v2 PV1-36 Discharge Disposition Quality Evaluation Query
-- Rubric: {rubric.plan_name} ({rubric.rubric_id}) v{rubric.version}
-- Generated for Transaction Month: {transaction_month}
-- Target Threshold: {min_pct}% valid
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
      WHEN discharge_disposition_code IS NULL OR TRIM(discharge_disposition_code) = '' THEN 'MISSING'
      WHEN TRIM(UPPER(discharge_disposition_code)) IN ({allowed_sql_list}) THEN 'VALID'
      ELSE 'INVALID_CODE'
    END AS validation_status
  FROM
    `{self.project_id}.{self.dataset_silver}.{table_name}`
  WHERE
    FORMAT_DATE('%Y-%m', DATE(discharge_date)) = '{transaction_month}'
)

SELECT
  facility_id,
  facility_name,
  ehr_vendor,
  COUNT(1) AS total_hl7_records,
  COUNTIF(validation_status = 'VALID') AS valid_disposition_count,
  COUNTIF(validation_status = 'INVALID_CODE') AS invalid_disposition_count,
  COUNTIF(validation_status = 'MISSING') AS missing_disposition_count,
  ROUND(SAFE_DIVIDE(COUNTIF(validation_status = 'VALID') * 100.0, COUNT(1)), 2) AS hl7_quality_percent,
  {min_pct} AS target_threshold_percent,
  CASE
    WHEN SAFE_DIVIDE(COUNTIF(validation_status = 'VALID') * 100.0, COUNT(1)) >= {min_pct} THEN 'PASS'
    WHEN SAFE_DIVIDE(COUNTIF(validation_status = 'VALID') * 100.0, COUNT(1)) >= {min_pct - 10.0} THEN 'WARNING'
    ELSE 'FAIL'
  END AS compliance_status
FROM
  hl7_evaluated
GROUP BY
  facility_id,
  facility_name,
  ehr_vendor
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
        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        min_pct = ccda_rule.minimum_valid_percent if ccda_rule else 95.0

        return f"""-- ============================================================================
-- C-CDA Medication Activity Standard Terminology (RxNorm) Audit Query
-- Rubric: {rubric.plan_name} ({rubric.rubric_id}) v{rubric.version}
-- Generated for Transaction Month: {transaction_month}
-- Target Threshold: {min_pct}% RxNorm compliant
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
      WHEN medication_code IS NULL OR TRIM(medication_code) = '' THEN 'MISSING'
      WHEN REGEXP_CONTAINS(TRIM(UPPER(medication_code)), r'(LOCAL|CUSTOM|INTERNAL|HOSP|EPIC_|CERNER_)') THEN 'LOCAL_PROPRIETARY'
      WHEN (medication_code_system_oid = '2.16.840.1.113883.6.88' 
            OR UPPER(medication_code_system_name) LIKE '%RXNORM%')
           AND REGEXP_CONTAINS(TRIM(medication_code), r'^[0-9]+$') THEN 'VALID_RXNORM'
      WHEN REGEXP_CONTAINS(TRIM(medication_code), r'^[0-9]{3,8}$') THEN 'VALID_RXNORM'
      ELSE 'NON_RXNORM'
    END AS coding_status
  FROM
    `{self.project_id}.{self.dataset_silver}.{table_name}`
  WHERE
    FORMAT_DATE('%Y-%m', DATE(document_date)) = '{transaction_month}'
)

SELECT
  facility_id,
  facility_name,
  ehr_vendor,
  COUNT(1) AS total_medication_entries,
  COUNTIF(coding_status = 'VALID_RXNORM') AS valid_rxnorm_count,
  COUNTIF(coding_status = 'LOCAL_PROPRIETARY') AS local_proprietary_count,
  COUNTIF(coding_status = 'NON_RXNORM') AS non_rxnorm_other_count,
  COUNTIF(coding_status = 'MISSING') AS missing_code_count,
  ROUND(SAFE_DIVIDE(COUNTIF(coding_status = 'VALID_RXNORM') * 100.0, COUNT(1)), 2) AS rxnorm_standardization_percent,
  {min_pct} AS target_threshold_percent,
  CASE
    WHEN SAFE_DIVIDE(COUNTIF(coding_status = 'VALID_RXNORM') * 100.0, COUNT(1)) >= {min_pct} THEN 'PASS'
    WHEN SAFE_DIVIDE(COUNTIF(coding_status = 'VALID_RXNORM') * 100.0, COUNT(1)) >= {min_pct - 10.0} THEN 'WARNING'
    ELSE 'FAIL'
  END AS compliance_status
FROM
  ccda_evaluated
GROUP BY
  facility_id,
  facility_name,
  ehr_vendor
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
        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)

        hl7_allowed = hl7_rule.allowed_codes if hl7_rule else ["01", "02", "03", "06", "20"]
        hl7_allowed_sql = ", ".join(f"'{c}'" for c in hl7_allowed)

        w_hl7 = hl7_rule.weight if hl7_rule else 1.0
        w_ccda = ccda_rule.weight if ccda_rule else 1.0
        w_total = w_hl7 + w_ccda
        pass_thresh = rubric.overall_pass_threshold

        return f"""-- ============================================================================
-- Gold Tier Multi-Domain P4P Scoring & Compliance Summary
-- Rubric: {rubric.plan_name} ({rubric.rubric_id}) v{rubric.version}
-- Transaction Period: {transaction_month}
-- Pass Threshold: {pass_thresh}%
-- ============================================================================

WITH hl7_summary AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS hl7_record_count,
    COUNTIF(TRIM(UPPER(discharge_disposition_code)) IN ({hl7_allowed_sql})) AS hl7_valid_count,
    ROUND(SAFE_DIVIDE(COUNTIF(TRIM(UPPER(discharge_disposition_code)) IN ({hl7_allowed_sql})) * 100.0, COUNT(1)), 2) AS hl7_score
  FROM
    `{self.project_id}.{self.dataset_silver}.{hl7_table}`
  WHERE
    FORMAT_DATE('%Y-%m', DATE(discharge_date)) = '{transaction_month}'
  GROUP BY
    facility_id, facility_name, ehr_vendor
),

ccda_summary AS (
  SELECT
    facility_id,
    facility_name,
    ehr_vendor,
    COUNT(1) AS ccda_record_count,
    COUNTIF(
      (medication_code_system_oid = '2.16.840.1.113883.6.88' OR UPPER(medication_code_system_name) LIKE '%RXNORM%')
      AND NOT REGEXP_CONTAINS(TRIM(UPPER(medication_code)), r'(LOCAL|CUSTOM|INTERNAL|HOSP|EPIC_|CERNER_)')
      AND REGEXP_CONTAINS(TRIM(medication_code), r'^[0-9]+$')
    ) AS ccda_valid_count,
    ROUND(SAFE_DIVIDE(
      COUNTIF(
        (medication_code_system_oid = '2.16.840.1.113883.6.88' OR UPPER(medication_code_system_name) LIKE '%RXNORM%')
        AND NOT REGEXP_CONTAINS(TRIM(UPPER(medication_code)), r'(LOCAL|CUSTOM|INTERNAL|HOSP|EPIC_|CERNER_)')
        AND REGEXP_CONTAINS(TRIM(medication_code), r'^[0-9]+$')
      ) * 100.0,
      COUNT(1)
    ), 2) AS ccda_score
  FROM
    `{self.project_id}.{self.dataset_silver}.{ccda_table}`
  WHERE
    FORMAT_DATE('%Y-%m', DATE(document_date)) = '{transaction_month}'
  GROUP BY
    facility_id, facility_name, ehr_vendor
)

SELECT
  '{transaction_month}' AS transaction_month,
  '{rubric.rubric_id}' AS rubric_id,
  '{rubric.version}' AS rubric_version,
  COALESCE(h.facility_id, c.facility_id) AS facility_id,
  COALESCE(h.facility_name, c.facility_name) AS facility_name,
  COALESCE(h.ehr_vendor, c.ehr_vendor) AS ehr_vendor,
  COALESCE(h.hl7_record_count, 0) AS hl7_record_count,
  COALESCE(h.hl7_score, 0.0) AS hl7_disposition_score,
  COALESCE(c.ccda_record_count, 0) AS ccda_record_count,
  COALESCE(c.ccda_score, 0.0) AS ccda_rxnorm_score,
  ROUND(
    SAFE_DIVIDE(
      (COALESCE(h.hl7_score, 0.0) * {w_hl7}) + (COALESCE(c.ccda_score, 0.0) * {w_ccda}),
      {w_total}
    ),
    2
  ) AS combined_p4p_score,
  {pass_thresh} AS target_pass_threshold,
  CASE
    WHEN ROUND(SAFE_DIVIDE((COALESCE(h.hl7_score, 0.0) * {w_hl7}) + (COALESCE(c.ccda_score, 0.0) * {w_ccda}), {w_total}), 2) >= {pass_thresh} THEN 'PASS'
    WHEN ROUND(SAFE_DIVIDE((COALESCE(h.hl7_score, 0.0) * {w_hl7}) + (COALESCE(c.ccda_score, 0.0) * {w_ccda}), {w_total}), 2) >= {pass_thresh - 10.0} THEN 'WARNING'
    ELSE 'FAIL'
  END AS p4p_compliance_status,
  CURRENT_TIMESTAMP() AS scored_at
FROM
  hl7_summary h
FULL OUTER JOIN
  ccda_summary c
ON
  h.facility_id = c.facility_id;
"""
