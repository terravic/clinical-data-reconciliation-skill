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
)
from .hl7_evaluator import _first_non_empty

RXNORM_OID = "2.16.840.1.113883.6.88"
RXNORM_NAMES = frozenset({"RXNORM", "RX-NORM", "2.16.840.1.113883.6.88", "URN:OID:2.16.840.1.113883.6.88"})
PROPRIETARY_CODE_PATTERN = r"(LOCAL|CUSTOM|INTERNAL|HOSP|EPIC_|CERNER_|MED_CATALOG)"
RXCUI_PATTERN = r"^[1-9][0-9]{0,7}$"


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

        if not code_str or code_str.upper() in ("NULL", "NONE"):
            return False, "MISSING_MEDICATION_CODE"

        # Check for obvious local proprietary patterns
        if re.search(PROPRIETARY_CODE_PATTERN, code_str, re.IGNORECASE):
            return False, f"LOCAL_PROPRIETARY_CODE ({code_str})"

        # Explicit OID is authoritative: never allow a conflicting name to override a non-RxNorm OID.
        if oid_str:
            if oid_str not in RXNORM_NAMES:
                return False, f"NON_RXNORM_CODE_SYSTEM ({oid_str})"
            is_rxnorm_system = True
        elif name_str:
            if name_str not in RXNORM_NAMES and "RXNORM" not in name_str:
                return False, f"NON_RXNORM_CODE_SYSTEM ({name_str})"
            is_rxnorm_system = True
        else:
            is_rxnorm_system = False

        # RxNorm RxCUI is strictly positive ASCII numeric (1-8 digits)
        if not re.fullmatch(RXCUI_PATTERN, code_str, re.ASCII):
            return False, f"INVALID_RXCUI_FORMAT ({code_str})"

        if not is_rxnorm_system:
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
            return (
                FieldScore(
                    field_id=rule.field_id,
                    field_name=rule.field_name,
                    domain=DomainType.CCDA_MEDICATION_RXNORM,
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
                    "unmapped_examples": [],
                }

            p = provider_stats[provider_id]
            p["total"] += 1

            code = rec.get("medication_code", rec.get("code", rec.get("rxcui", "")))
            oid = rec.get("medication_code_system_oid", rec.get("code_system_oid", rec.get("code_system", "")))
            sys_name = rec.get("medication_code_system_name", rec.get("code_system_name", ""))
            display_name = _first_non_empty(rec, ("medication_display_name", "display_name", "name"), "Unknown Drug")

            code_str = str(code).strip() if code is not None else ""
            if not code_str or code_str.upper() in ("NULL", "NONE"):
                missing_count += 1
                p["missing"] += 1
                invalid_dist["[BLANK/MISSING]"] += 1
                p["invalid_codes"]["[BLANK/MISSING]"] += 1
                continue

            is_valid, reason = cls.is_valid_rxnorm(code, oid, sys_name)
            if is_valid:
                valid_count += 1
                p["valid"] += 1
            else:
                invalid_count += 1
                p["invalid"] += 1
                code_label = f"{code_str} ({display_name})"
                invalid_dist[code_label] += 1
                p["invalid_codes"][code_label] += 1
                example_entry = f"{code_str}: {display_name} [{reason}]"
                if example_entry not in p["unmapped_examples"] and len(p["unmapped_examples"]) < 5:
                    p["unmapped_examples"].append(example_entry)

        quality_pct = round((valid_count / total_evaluated) * 100.0, 2)
        if quality_pct >= rule.minimum_valid_percent:
            status = ComplianceStatus.PASS
        elif quality_pct >= rule.warning_valid_percent:
            status = ComplianceStatus.WARNING
        else:
            status = ComplianceStatus.FAIL

        remediation_notes = []
        if invalid_count > 0:
            top_invalid = [(c, n) for c, n in invalid_dist.most_common() if c != "[BLANK/MISSING]"][:5]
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
