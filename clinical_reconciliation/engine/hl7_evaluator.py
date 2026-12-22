"""
HL7v2 Discharge Disposition Evaluation Engine (Module B).
Scans HL7v2 records, validates PV1-36 (Discharge Disposition) against health plan approved codes,
computes quality percentages, and identifies invalid/unmapped source codes.
"""

from collections import Counter
from typing import Any, Dict, List, Tuple
from ..rules.models import (
    DomainType,
    FieldScore,
    FieldValidationRule,
)
from ._common import (
    MISSING_CODE_LABEL,
    NULL_SENTINELS,
    ProviderStatDict,
    build_field_score,
    first_present,
    get_or_init_provider_stat,
    top_non_missing_codes,
)

_HL7_DISP_KEYS = ("discharge_disposition_code", "PV1_36", "discharge_disposition")


class HL7DispositionEvaluator:
    """Evaluates HL7v2 discharge disposition compliance against health plan whitelists."""

    @classmethod
    def evaluate_records(
        cls,
        records: List[Dict[str, Any]],
        rule: FieldValidationRule,
    ) -> Tuple[FieldScore, Dict[str, ProviderStatDict]]:
        """
        Evaluates a batch of parsed HL7v2 message records.
        Returns:
            - FieldScore summarizing dataset-level metrics.
            - Provider breakdown mapping provider_id -> provider stats.
        """
        total_evaluated = len(records)
        if total_evaluated == 0:
            return build_field_score(rule, DomainType.HL7_DISCHARGE_DISPOSITION), {}

        valid_count = 0
        invalid_count = 0
        missing_count = 0
        invalid_dist: Counter = Counter()
        provider_stats: Dict[str, ProviderStatDict] = {}

        allowed_codes_set = {str(c).strip().upper() for c in rule.allowed_codes}

        for rec in records:
            stats = get_or_init_provider_stat(provider_stats, rec)
            stats["total"] += 1

            raw_disp = first_present(rec, _HL7_DISP_KEYS)
            code_str = str(raw_disp).strip().upper() if raw_disp is not None else ""

            if not code_str or code_str in NULL_SENTINELS:
                missing_count += 1
                stats["missing"] += 1
                invalid_dist[MISSING_CODE_LABEL] += 1
                stats["invalid_codes"][MISSING_CODE_LABEL] += 1
            elif code_str in allowed_codes_set:
                valid_count += 1
                stats["valid"] += 1
            else:
                invalid_count += 1
                stats["invalid"] += 1
                invalid_dist[code_str] += 1
                stats["invalid_codes"][code_str] += 1

        remediation_notes = []
        if missing_count > 0:
            remediation_notes.append(
                f"{missing_count} records ({round(missing_count / total_evaluated * 100, 1)}%) missing discharge disposition in PV1-36."
            )
        if invalid_count > 0:
            top_invalid = top_non_missing_codes(invalid_dist)
            invalid_summary = ", ".join(f"'{c}' ({n}x)" for c, n in top_invalid)
            remediation_notes.append(
                f"Encountered unapproved or legacy code values: {invalid_summary}. Allowed codes: {sorted(allowed_codes_set)}"
            )

        field_score = build_field_score(
            rule,
            DomainType.HL7_DISCHARGE_DISPOSITION,
            total_evaluated=total_evaluated,
            valid_count=valid_count,
            invalid_count=invalid_count,
            missing_count=missing_count,
            invalid_dist=invalid_dist,
            remediation_notes=remediation_notes,
        )

        return field_score, provider_stats
