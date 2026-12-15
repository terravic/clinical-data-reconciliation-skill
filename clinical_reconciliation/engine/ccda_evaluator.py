"""
C-CDA Medication Standard Audit Engine (Module B).
Scans C-CDA documents (Medication Activity sections), checks for valid RxNorm (OID 2.16.840.1.113883.6.88)
terminology vs proprietary local/EHR codes, and computes standardization compliance.
"""

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from ..rules.models import (
    ComplianceStatus,
    DomainType,
    FieldScore,
    FieldValidationRule,
    RXNORM_OID,
)
from ._common import (
    MISSING_CODE_LABEL,
    NULL_SENTINELS,
    empty_field_score,
    first_non_empty,
    first_present,
    get_or_init_provider_stat,
)

RXNORM_NAMES = frozenset({"RXNORM", "RX-NORM", RXNORM_OID, f"URN:OID:{RXNORM_OID}"})
PROPRIETARY_CODE_PATTERN = r"(LOCAL|CUSTOM|INTERNAL|HOSP|EPIC_|CERNER_|MED_CATALOG)"
RXCUI_PATTERN = r"^[1-9][0-9]{0,7}$"
_PROPRIETARY_CODE_RE = re.compile(PROPRIETARY_CODE_PATTERN, re.IGNORECASE)
_RXCUI_RE = re.compile(RXCUI_PATTERN, re.ASCII)

_CCDA_CODE_KEYS = ("medication_code", "code", "rxcui")
_CCDA_OID_KEYS = ("medication_code_system_oid", "code_system_oid", "code_system")
_CCDA_SYS_NAME_KEYS = ("medication_code_system_name", "code_system_name")
_CCDA_DISPLAY_KEYS = ("medication_display_name", "display_name", "name")


class CCDAMedicationEvaluator:
    """Audits C-CDA medication coding compliance against standard RxNorm vocabularies."""

    @classmethod
    def is_valid_rxnorm(
        cls,
        code: Any,
        code_system_oid: Optional[str] = None,
        code_system_name: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """
        Validates if a medication entry uses standard RxNorm coding.
        Returns (is_valid, reason).
        """
        code_str = str(code).strip() if code is not None else ""
        oid_str = str(code_system_oid).strip().upper() if code_system_oid is not None else ""
        name_str = str(code_system_name).strip().upper() if code_system_name is not None else ""

        if not code_str or code_str.upper() in NULL_SENTINELS:
            return False, "MISSING_MEDICATION_CODE"

        if _PROPRIETARY_CODE_RE.search(code_str):
            return False, f"LOCAL_PROPRIETARY_CODE ({code_str})"

        # Explicit OID is authoritative: never allow a conflicting name to override a non-RxNorm OID.
        if oid_str:
            if oid_str not in RXNORM_NAMES:
                return False, f"NON_RXNORM_CODE_SYSTEM ({oid_str})"
        elif name_str:
            if name_str not in RXNORM_NAMES and "RXNORM" not in name_str:
                return False, f"NON_RXNORM_CODE_SYSTEM ({name_str})"

        # RxNorm RxCUI is strictly positive ASCII numeric (1-8 digits)
        if not _RXCUI_RE.fullmatch(code_str):
            return False, f"INVALID_RXCUI_FORMAT ({code_str})"

        if not oid_str and not name_str:
            return True, "NUMERIC_CODE_WITHOUT_EXPLICIT_OID"

        return True, "VALID_RXNORM"

    @classmethod
    def evaluate_records(
        cls,
        records: List[Dict[str, Any]],
        rule: FieldValidationRule,
    ) -> Tuple[FieldScore, Dict[str, Dict[str, Any]]]:
        """
        Evaluates a batch of parsed C-CDA medication entries.
        Returns:
            - FieldScore summarizing medication standardization.
            - Provider breakdown mapping provider_id -> provider stats.
        """
        total_evaluated = len(records)
        if total_evaluated == 0:
            return empty_field_score(rule, DomainType.CCDA_MEDICATION_RXNORM), {}

        valid_count = 0
        invalid_count = 0
        missing_count = 0
        invalid_dist: Counter = Counter()
        provider_stats: Dict[str, Dict[str, Any]] = {}

        for rec in records:
            stats = get_or_init_provider_stat(provider_stats, rec, include_unmapped=True)
            stats["total"] += 1

            code = first_present(rec, _CCDA_CODE_KEYS)
            oid = first_present(rec, _CCDA_OID_KEYS)
            sys_name = first_present(rec, _CCDA_SYS_NAME_KEYS)

            is_valid, reason = cls.is_valid_rxnorm(code, oid, sys_name)
            if is_valid:
                valid_count += 1
                stats["valid"] += 1
            elif reason == "MISSING_MEDICATION_CODE":
                missing_count += 1
                stats["missing"] += 1
                invalid_dist[MISSING_CODE_LABEL] += 1
                stats["invalid_codes"][MISSING_CODE_LABEL] += 1
            else:
                invalid_count += 1
                stats["invalid"] += 1
                code_str = str(code).strip()
                display_name = first_non_empty(rec, _CCDA_DISPLAY_KEYS, "Unknown Drug")
                code_label = f"{code_str} ({display_name})"
                invalid_dist[code_label] += 1
                stats["invalid_codes"][code_label] += 1
                if len(stats["unmapped_examples"]) < 5:
                    example_entry = f"{code_str}: {display_name} [{reason}]"
                    if example_entry not in stats["unmapped_examples"]:
                        stats["unmapped_examples"].append(example_entry)

        quality_pct = round((valid_count / total_evaluated) * 100.0, 2)
        status = ComplianceStatus.from_score(
            quality_pct, rule.minimum_valid_percent, rule.warning_valid_percent
        )

        remediation_notes = []
        if invalid_count > 0:
            top_invalid = [
                (c, n) for c, n in invalid_dist.most_common(6) if c != MISSING_CODE_LABEL
            ][:5]
            remediation_notes.append(
                f"Identified {invalid_count} non-RxNorm proprietary codes (e.g., {', '.join(c for c, _ in top_invalid)}). "
                f"Hospital EHR interface engine must map local formulary codes to standard RxCUIs."
            )
        if missing_count > 0:
            remediation_notes.append(f"{missing_count} medication entries missing coding information.")

        field_score = FieldScore(
            field_id=rule.field_id,
            field_name=rule.field_name,
            domain=DomainType.CCDA_MEDICATION_RXNORM,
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
