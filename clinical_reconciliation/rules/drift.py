"""
Drift & Discrepancy Detection (Module C).
Detects regulatory drift (USCDI v2 vs v3), health plan rubric modifications,
and flags non-compliant hospital/provider sources sending unmapped or invalid data.
"""

import re
from typing import Any, Dict, List, Optional, Tuple
from .models import (
    ComplianceStatus,
    DomainType,
    DriftAlert,
    DriftSeverity,
    DriftType,
    FieldScore,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    USCDISpecification,
)


def _parse_version_tuple(version: str) -> Tuple[int, ...]:
    """Extracts numeric version components (e.g., 'v3.1' -> (3, 1)) for ordering."""
    cleaned = version.strip().lower().lstrip("v")
    parts = re.findall(r"\d+", cleaned)
    return tuple(int(p) for p in parts)


class DriftDetector:
    """Analyzes rubrics, standards, and evaluation outcomes for drift and discrepancies."""

    @classmethod
    def compare_rubrics(
        cls, old_rubric: HealthPlanRubric, new_rubric: HealthPlanRubric
    ) -> List[DriftAlert]:
        """Detects changes between an older and newer health plan rubric."""
        alerts: List[DriftAlert] = []

        # 1. Compare USCDI version requirements (case-insensitive)
        if old_rubric.uscdi_version.strip().lower() != new_rubric.uscdi_version.strip().lower():
            alerts.append(
                DriftAlert(
                    drift_type=DriftType.REGULATORY_VERSION_BUMP,
                    severity=DriftSeverity.HIGH,
                    title=f"USCDI Version Shift ({old_rubric.uscdi_version} -> {new_rubric.uscdi_version})",
                    description=(
                        f"Health plan {new_rubric.plan_name} updated USCDI baseline from "
                        f"{old_rubric.uscdi_version} to {new_rubric.uscdi_version}."
                    ),
                    affected_field_id="REGULATORY_STANDARD",
                    previous_value=old_rubric.uscdi_version,
                    new_value=new_rubric.uscdi_version,
                    recommended_action="Update clinical ingestion pipelines and BigQuery views to conform with USCDI specs.",
                )
            )

        # 2. Overall pass threshold changes
        if old_rubric.overall_pass_threshold != new_rubric.overall_pass_threshold:
            alerts.append(
                DriftAlert(
                    drift_type=DriftType.THRESHOLD_CHANGED,
                    severity=DriftSeverity.MEDIUM,
                    title="Overall P4P Pass Threshold Changed",
                    description=(
                        f"Overall score pass threshold changed from {old_rubric.overall_pass_threshold}% "
                        f"to {new_rubric.overall_pass_threshold}%."
                    ),
                    affected_field_id="OVERALL_THRESHOLD",
                    previous_value=old_rubric.overall_pass_threshold,
                    new_value=new_rubric.overall_pass_threshold,
                    recommended_action="Notify quality committee and audit providers near borderline thresholds.",
                )
            )

        # 3. Field-level rule comparisons
        old_rules_map = {r.field_id: r for r in old_rubric.field_rules}
        new_rules_map = {r.field_id: r for r in new_rubric.field_rules}

        # Check for modified or removed rules
        for fid, old_r in old_rules_map.items():
            if fid not in new_rules_map:
                alerts.append(
                    DriftAlert(
                        drift_type=DriftType.CODE_SET_CHANGED,
                        severity=DriftSeverity.MEDIUM,
                        title=f"Field Rule Removed: {old_r.field_name}",
                        description=f"Rule {fid} ({old_r.field_name}) was removed in rubric version {new_rubric.version}.",
                        affected_field_id=fid,
                        previous_value=old_r.field_name,
                        new_value=None,
                        recommended_action="Archive historical scoring queries for this field.",
                    )
                )
            else:
                new_r = new_rules_map[fid]
                # Compare allowed codes (deterministically sorted)
                old_set = set(old_r.allowed_codes)
                new_set = set(new_r.allowed_codes)
                if old_set != new_set:
                    added = sorted(new_set - old_set)
                    removed = sorted(old_set - new_set)
                    alerts.append(
                        DriftAlert(
                            drift_type=DriftType.CODE_SET_CHANGED,
                            severity=DriftSeverity.HIGH,
                            title=f"Allowed Code Whitelist Modified: {new_r.field_name}",
                            description=(
                                f"Allowed codes for {fid} ({new_r.field_name}) modified. "
                                f"Added: {added or 'None'}, Removed: {removed or 'None'}."
                            ),
                            affected_field_id=fid,
                            previous_value=sorted(old_set),
                            new_value=sorted(new_set),
                            recommended_action="Regenerate BigQuery Gold view and SQL validation filters.",
                        )
                    )

                # Compare thresholds
                if old_r.minimum_valid_percent != new_r.minimum_valid_percent:
                    alerts.append(
                        DriftAlert(
                            drift_type=DriftType.THRESHOLD_CHANGED,
                            severity=DriftSeverity.MEDIUM,
                            title=f"Minimum Field Threshold Changed: {new_r.field_name}",
                            description=(
                                f"Field pass threshold adjusted from {old_r.minimum_valid_percent}% "
                                f"to {new_r.minimum_valid_percent}%."
                            ),
                            affected_field_id=fid,
                            previous_value=old_r.minimum_valid_percent,
                            new_value=new_r.minimum_valid_percent,
                            recommended_action="Adjust automated alerting thresholds in Looker dashboard.",
                        )
                    )

                # Compare effective scoring weights
                old_eff_w = old_rubric.get_effective_weight(old_r)
                new_eff_w = new_rubric.get_effective_weight(new_r)
                if abs(old_eff_w - new_eff_w) > 1e-9 or abs(old_r.weight - new_r.weight) > 1e-9:
                    alerts.append(
                        DriftAlert(
                            drift_type=DriftType.WEIGHTING_ADJUSTED,
                            severity=DriftSeverity.MEDIUM,
                            title=f"Scoring Weight Adjusted: {new_r.field_name}",
                            description=(
                                f"Effective P4P weight for {fid} ({new_r.field_name}) changed from "
                                f"{old_eff_w} to {new_eff_w}."
                            ),
                            affected_field_id=fid,
                            previous_value=old_eff_w,
                            new_value=new_eff_w,
                            recommended_action="Update composite P4P weighting formulas in BigQuery Gold views.",
                        )
                    )

        # Check for newly added rules
        for fid, new_r in new_rules_map.items():
            if fid not in old_rules_map:
                alerts.append(
                    DriftAlert(
                        drift_type=DriftType.NEW_MANDATORY_FIELD,
                        severity=DriftSeverity.HIGH,
                        title=f"New Field Quality Requirement: {new_r.field_name}",
                        description=f"Rubric {new_rubric.version} introduced new field requirement: {new_r.field_name} ({fid}).",
                        affected_field_id=fid,
                        previous_value=None,
                        new_value=new_r.field_name,
                        recommended_action="Deploy new SQL validation logic and verify source ETL mappings.",
                    )
                )

        return alerts

    @classmethod
    def check_regulatory_uscdi_drift(
        cls, rubric: HealthPlanRubric, uscdi_spec: USCDISpecification
    ) -> List[DriftAlert]:
        """Compares a rubric against a target USCDI specification version."""
        alerts: List[DriftAlert] = []

        rubric_ver = rubric.uscdi_version.strip().lower()
        spec_ver = uscdi_spec.version.strip().lower()

        if rubric_ver != spec_ver:
            rubric_tuple = _parse_version_tuple(rubric_ver)
            spec_tuple = _parse_version_tuple(spec_ver)
            # Only flag a compliance gap when the rubric lags the federal spec (or versions cannot be ordered).
            if not (rubric_tuple and spec_tuple and rubric_tuple > spec_tuple):
                alerts.append(
                    DriftAlert(
                        drift_type=DriftType.REGULATORY_VERSION_BUMP,
                        severity=DriftSeverity.HIGH,
                        title=f"USCDI Compliance Gap: Rubric {rubric.uscdi_version} vs Standard {uscdi_spec.version}",
                        description=(
                            f"Plan rubric is pegged to USCDI {rubric.uscdi_version}, but federal standard "
                            f"requires USCDI {uscdi_spec.version} ({uscdi_spec.release_year})."
                        ),
                        affected_field_id="USCDI_VERSION",
                        previous_value=rubric.uscdi_version,
                        new_value=uscdi_spec.version,
                        recommended_action="Prepare migration plan to update scoring criteria to match USCDI " + uscdi_spec.version,
                    )
                )

        # Check RxNorm mandate
        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        if ccda_rule:
            if "rxnorm" not in ccda_rule.standard_vocabulary.lower():
                alerts.append(
                    DriftAlert(
                        drift_type=DriftType.CODE_SET_CHANGED,
                        severity=DriftSeverity.CRITICAL,
                        title="USCDI Medication Terminology Non-Conformance",
                        description="USCDI strictly requires RxNorm for medications. Current rubric specifies: " + ccda_rule.standard_vocabulary,
                        affected_field_id=ccda_rule.field_id,
                        previous_value=ccda_rule.standard_vocabulary,
                        new_value="RxNorm (2.16.840.1.113883.6.88)",
                        recommended_action="Enforce RxNorm OID validation in C-CDA ingest pipeline.",
                    )
                )

        # Check SDOH mandate (required starting in USCDI v3)
        if uscdi_spec.sdoh_required:
            has_sdoh = any(
                r.domain == DomainType.DEMOGRAPHICS_USCDI
                or "sdoh" in (f"{r.field_id} {r.field_name} {r.description}").lower()
                for r in rubric.field_rules
            )
            if not has_sdoh:
                alerts.append(
                    DriftAlert(
                        drift_type=DriftType.NEW_MANDATORY_FIELD,
                        severity=DriftSeverity.MEDIUM,
                        title=f"USCDI {uscdi_spec.version} SDOH Data Class Missing",
                        description=(
                            f"USCDI {uscdi_spec.version} mandates Social Determinants of Health (SDOH) "
                            f"capture, but rubric {rubric.rubric_id} defines no SDOH/USCDI demographics rule."
                        ),
                        affected_field_id="USCDI_SDOH",
                        previous_value=None,
                        new_value="Health Status / Social Determinants of Health (SDOH)",
                        recommended_action="Add a LOINC/SNOMED-CT SDOH validation rule to align with USCDI " + uscdi_spec.version + ".",
                    )
                )

        return alerts

    @classmethod
    def flag_non_compliant_sources(
        cls, provider_scores: List[ProviderScore], overall_threshold: float = 85.0
    ) -> List[Dict[str, Any]]:
        """Identifies hospitals, clinics, or EHR vendors failing quality standards."""
        flagged_sources: List[Dict[str, Any]] = []

        for p in provider_scores:
            if p.combined_p4p_score < overall_threshold or p.status in (ComplianceStatus.FAIL, ComplianceStatus.WARNING):
                flagged_sources.append({
                    "provider_id": p.provider_id,
                    "provider_name": p.provider_name,
                    "facility_type": p.facility_type,
                    "ehr_system": p.ehr_system,
                    "total_records": p.total_records,
                    "combined_score": p.combined_p4p_score,
                    "status": p.status.value,
                    "reasons": p.non_compliant_reasons,
                    "non_standard_codes": p.non_standard_codes_detected[:10],
                    "remediation_priority": "URGENT" if p.combined_p4p_score < 75.0 else "MODERATE",
                })

        return sorted(flagged_sources, key=lambda x: x["combined_score"])
