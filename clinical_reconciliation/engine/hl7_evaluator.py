"""
HL7v2 Discharge Disposition Evaluation Engine (Module B).
Scans HL7v2 records, validates PV1-36 (Discharge Disposition) against health plan approved codes,
computes quality percentages, and identifies invalid/unmapped source codes.
"""

from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from ..rules.models import (
    ComplianceStatus,
    DomainType,
    FieldScore,
    FieldValidationRule,
)


def _first_non_empty(rec: Dict[str, Any], keys: Tuple[str, ...], default: str) -> str:
    """Returns the first non-None, non-blank string value for the given keys."""
    for key in keys:
        val = rec.get(key)
        if val is not None:
            text = str(val).strip()
            if text:
                return text
    return default


class HL7DispositionEvaluator:
    """Evaluates HL7v2 discharge disposition compliance against health plan whitelists."""

    @classmethod
    def evaluate_records(
        cls,
        records: List[Dict[str, Any]],
        rule: FieldValidationRule,
    ) -> Tuple[FieldScore, Dict[str, Dict[str, Any]]]:
        """
        Evaluates a batch of parsed HL7v2 message records.
        Returns:
            - FieldScore summarizing dataset-level metrics.
            - Provider breakdown mapping provider_id -> provider stats.
        """
        total_evaluated = len(records)
        if total_evaluated == 0:
            return (
                FieldScore(
                    field_id=rule.field_id,
                    field_name=rule.field_name,
                    domain=DomainType.HL7_DISCHARGE_DISPOSITION,
                    total_evaluated=0,
                    valid_count=0,
                    invalid_count=0,
                    missing_count=0,
                    field_quality_percent=0.0,
                    target_threshold=rule.minimum_valid_percent,
                    status=ComplianceStatus.FAIL,
                ),
                {},
            )

        valid_count = 0
        invalid_count = 0
        missing_count = 0
        invalid_dist: Counter = Counter()
        provider_stats: Dict[str, Dict[str, Any]] = {}

        allowed_codes_set = {str(c).strip().upper() for c in rule.allowed_codes}

        for rec in records:
            provider_id = _first_non_empty(rec, ("facility_id", "provider_id"), "UNKNOWN_FACILITY")
            provider_name = _first_non_empty(rec, ("facility_name", "provider_name"), provider_id)
            ehr_system = _first_non_empty(rec, ("ehr_vendor", "ehr_system"), "Unknown EHR")
            facility_type = _first_non_empty(rec, ("facility_type",), "Hospital")

            if provider_id not in provider_stats:
                provider_stats[provider_id] = {
                    "provider_id": provider_id,
                    "provider_name": provider_name,
                    "facility_type": facility_type,
                    "ehr_system": ehr_system,
                    "total": 0,
                    "valid": 0,
                    "invalid": 0,
                    "missing": 0,
                    "invalid_codes": Counter(),
                }

            p = provider_stats[provider_id]
            p["total"] += 1

            raw_disp = rec.get("discharge_disposition_code", rec.get("PV1_36", rec.get("discharge_disposition", "")))
            code_str = str(raw_disp).strip().upper() if raw_disp is not None else ""

            if not code_str or code_str in ("NULL", "NONE"):
                missing_count += 1
                p["missing"] += 1
                invalid_dist["[BLANK/MISSING]"] += 1
                p["invalid_codes"]["[BLANK/MISSING]"] += 1
            elif code_str in allowed_codes_set:
                valid_count += 1
                p["valid"] += 1
            else:
                invalid_count += 1
                p["invalid"] += 1
                invalid_dist[code_str] += 1
                p["invalid_codes"][code_str] += 1

        quality_pct = round((valid_count / total_evaluated) * 100.0, 2)
        if quality_pct >= rule.minimum_valid_percent:
            status = ComplianceStatus.PASS
        elif quality_pct >= rule.warning_valid_percent:
            status = ComplianceStatus.WARNING
        else:
            status = ComplianceStatus.FAIL

        remediation_notes = []
        if missing_count > 0:
            remediation_notes.append(
                f"{missing_count} records ({round(missing_count / total_evaluated * 100, 1)}%) missing discharge disposition in PV1-36."
            )
        if invalid_count > 0:
            top_invalid = [(c, n) for c, n in invalid_dist.most_common() if c != "[BLANK/MISSING]"][:5]
            invalid_summary = ", ".join(f"'{c}' ({n}x)" for c, n in top_invalid)
            remediation_notes.append(
                f"Encountered unapproved or legacy code values: {invalid_summary}. Allowed codes: {sorted(allowed_codes_set)}"
            )

        field_score = FieldScore(
            field_id=rule.field_id,
            field_name=rule.field_name,
            domain=DomainType.HL7_DISCHARGE_DISPOSITION,
            total_evaluated=total_evaluated,
            valid_count=valid_count,
            invalid_count=invalid_count,
            missing_count=missing_count,
            field_quality_percent=quality_pct,
            target_threshold=rule.minimum_valid_percent,
            status=status,
            invalid_code_distribution=dict(invalid_dist),
            remediation_notes=remediation_notes,
        )

        return field_score, provider_stats
