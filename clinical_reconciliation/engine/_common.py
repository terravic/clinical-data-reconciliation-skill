"""Shared internal helpers for HL7v2 and C-CDA quality evaluators."""

from collections import Counter
from typing import Any, Dict, Tuple

from ..rules.models import ComplianceStatus, DomainType, FieldScore, FieldValidationRule

NULL_SENTINELS = frozenset({"NULL", "NONE"})
MISSING_CODE_LABEL = "[BLANK/MISSING]"


def first_non_empty(rec: Dict[str, Any], keys: Tuple[str, ...], default: str) -> str:
    """Returns the first non-None, non-blank string value for the given keys."""
    for key in keys:
        val = rec.get(key)
        if val is not None:
            text = str(val).strip()
            if text:
                return text
    return default


def first_present(rec: Dict[str, Any], keys: Tuple[str, ...], default: Any = "") -> Any:
    """Returns rec[key] for the first key present in rec, short-circuiting fallbacks."""
    for key in keys:
        if key in rec:
            return rec[key]
    return default


def empty_field_score(rule: FieldValidationRule, domain: DomainType) -> FieldScore:
    return FieldScore(
        field_id=rule.field_id,
        field_name=rule.field_name,
        domain=domain,
        total_evaluated=0,
        valid_count=0,
        invalid_count=0,
        missing_count=0,
        field_quality_percent=0.0,
        target_threshold=rule.minimum_valid_percent,
        status=ComplianceStatus.FAIL,
    )


def get_or_init_provider_stat(
    provider_stats: Dict[str, Dict[str, Any]],
    rec: Dict[str, Any],
    *,
    include_unmapped: bool = False,
) -> Dict[str, Any]:
    """Fetches or lazily initializes per-provider counters without re-parsing metadata on every record."""
    provider_id = first_non_empty(rec, ("facility_id", "provider_id"), "UNKNOWN_FACILITY")
    stats = provider_stats.get(provider_id)
    if stats is None:
        stats = {
            "provider_id": provider_id,
            "provider_name": first_non_empty(rec, ("facility_name", "provider_name"), provider_id),
            "facility_type": first_non_empty(rec, ("facility_type",), "Hospital"),
            "ehr_system": first_non_empty(rec, ("ehr_vendor", "ehr_system"), "Unknown EHR"),
            "total": 0,
            "valid": 0,
            "invalid": 0,
            "missing": 0,
            "invalid_codes": Counter(),
        }
        if include_unmapped:
            stats["unmapped_examples"] = []
        provider_stats[provider_id] = stats
    return stats
