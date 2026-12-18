"""
Drift & Discrepancy Detection (Module C).
Detects regulatory drift (USCDI v2 vs v3), health plan rubric modifications,
and flags non-compliant hospital/provider sources sending unmapped or invalid data.
"""

import math
import re
from typing import Any, Dict, List, Tuple
from .models import (
    ComplianceStatus,
    DEFAULT_OVERALL_PASS_THRESHOLD,
    DomainType,
    DriftAlert,
    DriftSeverity,
    DriftType,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    RXNORM_OID,
    USCDISpecification,
)

_VERSION_NUM_RE = re.compile(r"\d+")
_WEIGHT_ABS_TOL = 1e-9
_URGENT_REMEDIATION_THRESHOLD = 75.0


def _parse_version_tuple(version: str) -> Tuple[int, ...]:
    """Extracts numeric version components (e.g., 'v3.0' -> (3,), 'v3.1' -> (3, 1)) for ordering."""
    parts = [int(p) for p in _VERSION_NUM_RE.findall(version)]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _is_rubric_behind_spec(rubric_ver: str, spec_ver: str) -> bool:
    """Returns True when rubric lags spec or versions cannot be ordered numerically."""
    if rubric_ver == spec_ver:
        return False
    rubric_tuple = _parse_version_tuple(rubric_ver)
    spec_tuple = _parse_version_tuple(spec_ver)
    if rubric_tuple and spec_tuple and rubric_tuple >= spec_tuple:
        return False
    return True


def _compare_field_rule(
    old_rule: FieldValidationRule,
    new_rule: FieldValidationRule,
    old_rubric: HealthPlanRubric,
    new_rubric: HealthPlanRubric,
) -> List[DriftAlert]:
    alerts: List[DriftAlert] = []
    fid = old_rule.field_id

    old_set = set(old_rule.allowed_codes)
    new_set = set(new_rule.allowed_codes)
    if old_set != new_set:
        added = sorted(new_set - old_set)
        removed = sorted(old_set - new_set)
        alerts.append(
            DriftAlert(
                drift_type=DriftType.CODE_SET_CHANGED,
                severity=DriftSeverity.HIGH,
                title=f"Allowed Code Whitelist Modified: {new_rule.field_name}",
                description=(
                    f"Allowed codes for {fid} ({new_rule.field_name}) modified. "
                    f"Added: {added or 'None'}, Removed: {removed or 'None'}."
                ),
                affected_field_id=fid,
                previous_value=sorted(old_set),
                new_value=sorted(new_set),
                recommended_action="Regenerate BigQuery Gold view and SQL validation filters.",
            )
        )

    if old_rule.minimum_valid_percent != new_rule.minimum_valid_percent:
        alerts.append(
            DriftAlert(
                drift_type=DriftType.THRESHOLD_CHANGED,
                severity=DriftSeverity.MEDIUM,
                title=f"Minimum Field Threshold Changed: {new_rule.field_name}",
                description=(
                    f"Field pass threshold adjusted from {old_rule.minimum_valid_percent}% "
                    f"to {new_rule.minimum_valid_percent}%."
                ),
                affected_field_id=fid,
                previous_value=old_rule.minimum_valid_percent,
                new_value=new_rule.minimum_valid_percent,
                recommended_action="Adjust automated alerting thresholds in Looker dashboard.",
            )
        )

    old_eff_w = old_rubric.get_effective_weight(old_rule)
    new_eff_w = new_rubric.get_effective_weight(new_rule)
    if not math.isclose(old_eff_w, new_eff_w, rel_tol=0.0, abs_tol=_WEIGHT_ABS_TOL) or not math.isclose(
        old_rule.weight, new_rule.weight, rel_tol=0.0, abs_tol=_WEIGHT_ABS_TOL
    ):
        alerts.append(
            DriftAlert(
                drift_type=DriftType.WEIGHTING_ADJUSTED,
                severity=DriftSeverity.MEDIUM,
                title=f"Scoring Weight Adjusted: {new_rule.field_name}",
                description=(
                    f"Effective P4P weight for {fid} ({new_rule.field_name}) changed from "
                    f"{old_eff_w} to {new_eff_w}."
                ),
                affected_field_id=fid,
                previous_value=old_eff_w,
                new_value=new_eff_w,
                recommended_action="Update composite P4P weighting formulas in BigQuery Gold views.",
            )
        )

    return alerts


class DriftDetector:
    """Analyzes rubrics, standards, and evaluation outcomes for drift and discrepancies."""

    @classmethod
    def compare_rubrics(
        cls, old_rubric: HealthPlanRubric, new_rubric: HealthPlanRubric
    ) -> List[DriftAlert]:
        """Detects changes between an older and newer health plan rubric."""
        alerts: List[DriftAlert] = []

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

        old_rules_map = {r.field_id: r for r in old_rubric.field_rules}
        new_rules_map = {r.field_id: r for r in new_rubric.field_rules}

        for fid, old_r in old_rules_map.items():
            new_r = new_rules_map.get(fid)
            if new_r is None:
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
                continue
            alerts.extend(_compare_field_rule(old_r, new_r, old_rubric, new_rubric))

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

        if _is_rubric_behind_spec(rubric_ver, spec_ver):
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
                    recommended_action=f"Prepare migration plan to update scoring criteria to match USCDI {uscdi_spec.version}",
                )
            )

        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        if ccda_rule and "rxnorm" not in ccda_rule.standard_vocabulary.lower():
            alerts.append(
                DriftAlert(
                    drift_type=DriftType.CODE_SET_CHANGED,
                    severity=DriftSeverity.CRITICAL,
                    title="USCDI Medication Terminology Non-Conformance",
                    description=f"USCDI strictly requires RxNorm for medications. Current rubric specifies: {ccda_rule.standard_vocabulary}",
                    affected_field_id=ccda_rule.field_id,
                    previous_value=ccda_rule.standard_vocabulary,
                    new_value=f"RxNorm ({RXNORM_OID})",
                    recommended_action="Enforce RxNorm OID validation in C-CDA ingest pipeline.",
                )
            )

        # SDOH capture became mandatory starting in USCDI v3.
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
                        recommended_action=f"Add a LOINC/SNOMED-CT SDOH validation rule to align with USCDI {uscdi_spec.version}.",
                    )
                )

        return alerts

    @classmethod
    def flag_non_compliant_sources(
        cls,
        provider_scores: List[ProviderScore],
        overall_threshold: float = DEFAULT_OVERALL_PASS_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """Identifies hospitals, clinics, or EHR vendors failing quality standards."""
        flagged_sources: List[Dict[str, Any]] = []

        for provider in provider_scores:
            if provider.combined_p4p_score < overall_threshold or provider.status in (
                ComplianceStatus.FAIL,
                ComplianceStatus.WARNING,
            ):
                flagged_sources.append({
                    "provider_id": provider.provider_id,
                    "provider_name": provider.provider_name,
                    "facility_type": provider.facility_type,
                    "ehr_system": provider.ehr_system,
                    "total_records": provider.total_records,
                    "combined_score": provider.combined_p4p_score,
                    "status": provider.status.value,
                    "reasons": provider.non_compliant_reasons,
                    "non_standard_codes": provider.non_standard_codes_detected[:10],
                    "remediation_priority": (
                        "URGENT" if provider.combined_p4p_score < _URGENT_REMEDIATION_THRESHOLD else "MODERATE"
                    ),
                })

        return sorted(flagged_sources, key=lambda x: x["combined_score"])
