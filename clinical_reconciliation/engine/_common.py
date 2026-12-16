"""Shared internal helpers for HL7v2 and C-CDA quality evaluators."""

from collections import Counter
from typing import Any, Dict, List, Tuple

from ..rules.models import ComplianceStatus, DomainType, FieldScore, FieldValidationRule

NULL_SENTINELS = frozenset({"NULL", "NONE"})
MISSING_CODE_LABEL = "[BLANK/MISSING]"


def first_non_empty(rec: Dict[str, Any], keys: Tuple[str, ...], default: str) -> str:
    """Returns the first non-None, non-blank string value for the given keys."""
    for key in keys:
        val = rec.get(key)
        if val is None:
            continue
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


def percent(valid: int, total: int) -> float:
    """Returns a zero-safe percentage rounded to two decimal places."""
    return round((valid / total) * 100.0, 2) if total > 0 else 0.0


def top_non_missing_codes(invalid_dist: Counter, limit: int = 5) -> List[Tuple[str, int]]:
    """Returns the top non-missing invalid codes, excluding MISSING_CODE_LABEL."""
    # Fetch limit + 1 so excluding MISSING_CODE_LABEL still leaves up to `limit` items.
    return [
        (code, count)
        for code, count in invalid_dist.most_common(limit + 1)
        if code != MISSING_CODE_LABEL
    ][:limit]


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
