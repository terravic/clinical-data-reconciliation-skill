"""
Rule Ingestion & In-Memory Parsing (Module A).
Parses health plan scorecards, USCDI specifications, and legacy VBA macro rulesets
into standardized HealthPlanRubric and FieldValidationRule objects.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import yaml

from .models import (
    DEFAULT_OVERALL_PASS_THRESHOLD,
    DomainType,
    FieldValidationRule,
    HealthPlanRubric,
    RXNORM_OID,
    USCDISpecification,
    validate_finite_float,
)

_VBA_MATCH_CALL_RE = re.compile(r"\bMATCH\s*\(", re.IGNORECASE)
_VBA_QUOTED_CODE_RE = re.compile(r'"([A-Za-z0-9_-]+)"')


def _expect_list(mapping: Dict[str, Any], key: str, context: str = "") -> List[Any]:
    value = mapping.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        suffix = f" {context}" if context else f", got {type(value).__name__}"
        raise ValueError(f"Expected {key!r} to be a list{suffix}")
    return value


def _expect_dict(mapping: Dict[str, Any], key: str, context: str = "") -> Dict[str, Any]:
    value = mapping.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        suffix = f" {context}" if context else f", got {type(value).__name__}"
        raise ValueError(f"Expected {key!r} to be a mapping{suffix}")
    return value


def _get_float(
    mapping: Dict[str, Any],
    key: str,
    default: float,
    *,
    min_value: Optional[float] = None,
    label: Optional[str] = None,
) -> float:
    value = mapping.get(key)
    return (
        validate_finite_float(value, label or key, min_value=min_value)
        if value is not None
        else default
    )


def _get_int(mapping: Dict[str, Any], key: str, default: int) -> int:
    value = mapping.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        raise ValueError(f"Expected integer value for {key!r}, got bool")
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid integer value for {key!r}: {value!r}") from exc


def _read_text_or_raise(file_path: Union[str, Path], label: str) -> str:
    if not str(file_path).strip():
        raise ValueError(f"{label} path must not be empty")
    try:
        return Path(file_path).read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"{label} not found: {file_path}") from exc


def _parse_bool(value: Any, field_name: str) -> bool:
    """Strictly parses boolean values without evaluating string 'false'/'0' as True."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "1", "yes"):
            return True
        if normalized in ("false", "0", "no"):
            return False
    raise ValueError(f"Invalid boolean value for {field_name!r}: {value!r}")


def _parse_field_rule(raw_rule: Any, idx: int) -> FieldValidationRule:
    if not isinstance(raw_rule, dict):
        raise ValueError(f"Expected field rule #{idx} to be a mapping/object, got {type(raw_rule).__name__}")

    field_id_raw = raw_rule.get("field_id")
    domain_str = raw_rule.get("domain", DomainType.HL7_DISCHARGE_DISPOSITION.value)
    try:
        domain = DomainType(domain_str)
    except ValueError as exc:
        raise ValueError(f"Unsupported rule domain {domain_str!r} in field {field_id_raw!r}") from exc

    field_context = f"in field {field_id_raw!r}"
    raw_allowed = _expect_list(raw_rule, "allowed_codes", field_context)
    allowed_codes = [str(c).strip() for c in raw_allowed]

    raw_desc = _expect_dict(raw_rule, "code_descriptions", field_context)
    code_desc = {str(k): str(v) for k, v in raw_desc.items()}

    weight = _get_float(
        raw_rule, "weight", 1.0, min_value=0.0, label=f"weight {field_context}"
    )

    return FieldValidationRule(
        field_id=str(field_id_raw or f"F_{idx}"),
        field_name=str(raw_rule.get("field_name") or "Unnamed Field"),
        domain=domain,
        target_path=str(raw_rule.get("target_path") or ""),
        standard_vocabulary=str(raw_rule.get("standard_vocabulary") or ""),
        allowed_codes=allowed_codes,
        code_descriptions=code_desc,
        required=_parse_bool(raw_rule.get("required", True), "required"),
        minimum_valid_percent=_get_float(
            raw_rule,
            "minimum_valid_percent",
            90.0,
            label=f"minimum_valid_percent {field_context}",
        ),
        warning_valid_percent=_get_float(
            raw_rule,
            "warning_valid_percent",
            80.0,
            label=f"warning_valid_percent {field_context}",
        ),
        weight=weight,
        description=str(raw_rule.get("description") or ""),
    )


def _parse_scoring_weights(
    data: Dict[str, Any], field_rules: List[FieldValidationRule]
) -> Dict[str, float]:
    raw_weights = _expect_dict(data, "scoring_weights")
    scoring_weights: Dict[str, float] = {}
    for field_id, raw_weight in raw_weights.items():
        scoring_weights[str(field_id)] = validate_finite_float(
            raw_weight, f"scoring_weights.{field_id}", min_value=0.0
        )

    if not scoring_weights and field_rules:
        total_w = sum(rule.weight for rule in field_rules)
        if total_w > 0:
            return {rule.field_id: round(rule.weight / total_w, 4) for rule in field_rules}
        return {rule.field_id: 0.0 for rule in field_rules}
    return scoring_weights


def _infer_legacy_domain(column_target: str, field_name: str) -> Tuple[DomainType, str, str]:
    column_upper = column_target.upper()
    field_upper = field_name.upper()
    if "PV1" in column_upper or "DISPOSITION" in field_upper:
        return DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7 Table 0112"
    if "MED" in column_upper or "RXNORM" in field_upper:
        return DomainType.CCDA_MEDICATION_RXNORM, "Medications.MedicationActivity.Consumable.Code", f"RxNorm ({RXNORM_OID})"
    # Unrecognized legacy columns default to HL7 disposition so the migrated rule remains scannable.
    return DomainType.HL7_DISCHARGE_DISPOSITION, column_target, "Custom Vocabulary"


def _extract_vba_match_codes(formula: str) -> List[str]:
    """Extracts allowed codes strictly from a VBA MATCH(..., {...}) array literal."""
    for match in _VBA_MATCH_CALL_RE.finditer(formula):
        depth = 1
        pos = match.end()
        brace_start = -1
        while pos < len(formula) and depth > 0:
            ch = formula[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "{" and depth == 1 and brace_start == -1:
                brace_start = pos + 1
            elif ch == "}" and depth == 1 and brace_start != -1:
                return _VBA_QUOTED_CODE_RE.findall(formula[brace_start:pos])
            pos += 1
    return []


class RuleIngestionEngine:
    """Ingests and parses quality scoring rubrics from YAML, JSON, and legacy formats."""

    @classmethod
    def load_rubric_from_file(cls, file_path: Union[str, Path]) -> HealthPlanRubric:
        content = _read_text_or_raise(file_path, "Rubric file")
        suffix = Path(file_path).suffix.lower()
        if suffix in (".yaml", ".yml"):
            raw_data = yaml.safe_load(content)
        elif suffix == ".json":
            raw_data = json.loads(content)
        else:
            try:
                raw_data = yaml.safe_load(content)
            except yaml.YAMLError:
                raw_data = json.loads(content)

        return cls.parse_rubric_dict(raw_data)

    @classmethod
    def parse_rubric_dict(cls, data: Any) -> HealthPlanRubric:
        if not isinstance(data, dict):
            raise ValueError(f"Expected rubric mapping/object, got {type(data).__name__}")

        raw_version = data.get("version")
        raw_rules = _expect_list(data, "field_rules")
        field_rules = [_parse_field_rule(raw_rule, idx) for idx, raw_rule in enumerate(raw_rules, 1)]

        return HealthPlanRubric(
            rubric_id=str(data.get("rubric_id") or "RUBRIC-UNKNOWN"),
            plan_id=str(data.get("plan_id") or "PLAN-UNKNOWN"),
            plan_name=str(data.get("plan_name") or "Unnamed Health Plan"),
            version=str(raw_version) if raw_version is not None else "1.0",
            effective_date=str(data.get("effective_date") or "2026-01-01"),
            uscdi_version=str(data.get("uscdi_version") or "v2"),
            overall_pass_threshold=_get_float(data, "overall_pass_threshold", DEFAULT_OVERALL_PASS_THRESHOLD),
            field_rules=field_rules,
            scoring_weights=_parse_scoring_weights(data, field_rules),
            metadata=_expect_dict(data, "metadata"),
        )

    @classmethod
    def load_uscdi_spec(cls, file_path: Union[str, Path]) -> USCDISpecification:
        content = _read_text_or_raise(file_path, "USCDI spec file")
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError(f"Expected USCDI specification object, got {type(data).__name__}")

        raw_classes = _expect_list(data, "mandatory_data_classes")
        raw_vocabs = _expect_dict(data, "required_vocabularies")

        return USCDISpecification(
            version=str(data.get("version") or "v2"),
            release_year=_get_int(data, "release_year", 2021),
            mandatory_data_classes=[str(c) for c in raw_classes],
            medication_terminology=str(data.get("medication_terminology") or "RxNorm"),
            discharge_disposition_required=_parse_bool(
                data.get("discharge_disposition_required", True), "discharge_disposition_required"
            ),
            sdoh_required=_parse_bool(data.get("sdoh_required", False), "sdoh_required"),
            required_vocabularies={str(k): str(v) for k, v in raw_vocabs.items()},
        )

    @classmethod
    def parse_legacy_vba_rules(cls, legacy_file: Union[str, Path]) -> HealthPlanRubric:
        """
        Converts exported legacy VBA macro workbook logic into declarative HealthPlanRubric.
        Handles legacy Excel formula syntax (MATCH, VLOOKUP, ISNUMBER, IF).
        """
        content = _read_text_or_raise(legacy_file, "Legacy rule file")
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError(f"Expected legacy VBA macro object, got {type(data).__name__}")

        macro_name = str(data.get("macro_workbook_name") or "Legacy_P4P_Macro.xlsm")
        plan_id = str(data.get("plan_id") or "LEGACY-PLAN")
        plan_name = str(data.get("plan_name") or f"Legacy Macro Import: {macro_name}")

        raw_rules = _expect_list(data, "legacy_rules")
        field_rules: List[FieldValidationRule] = []

        for idx, legacy_rule in enumerate(raw_rules, 1):
            if not isinstance(legacy_rule, dict):
                raise ValueError(f"Expected legacy rule #{idx} to be a mapping, got {type(legacy_rule).__name__}")

            formula = str(legacy_rule.get("vba_formula") or "")
            column_target = str(legacy_rule.get("target_column") or "")
            field_name = str(legacy_rule.get("field_name") or column_target)
            domain, target_path, std_vocab = _infer_legacy_domain(column_target, field_name)

            legacy_context = f"in legacy rule #{idx}"
            allowed_codes = _expect_list(legacy_rule, "approved_code_list", legacy_context)
            if not allowed_codes:
                allowed_codes = _extract_vba_match_codes(formula)

            weight = _get_float(
                legacy_rule, "weight", 1.0, min_value=0.0, label=f"weight {legacy_context}"
            )

            field_rules.append(
                FieldValidationRule(
                    field_id=f"LEGACY_{idx}",
                    field_name=field_name,
                    domain=domain,
                    target_path=target_path,
                    standard_vocabulary=std_vocab,
                    allowed_codes=[str(c).strip() for c in allowed_codes],
                    required=True,
                    minimum_valid_percent=_get_float(
                        legacy_rule,
                        "pass_threshold_percent",
                        90.0,
                        label=f"pass_threshold_percent {legacy_context}",
                    ),
                    warning_valid_percent=_get_float(
                        legacy_rule,
                        "warning_valid_percent",
                        80.0,
                        label=f"warning_valid_percent {legacy_context}",
                    ),
                    weight=weight,
                    description=f"Migrated from VBA formula: {formula}",
                )
            )

        return HealthPlanRubric(
            rubric_id=f"RUBRIC-MIGRATED-{plan_id}",
            plan_id=plan_id,
            plan_name=plan_name,
            version="1.0-MIGRATED",
            effective_date="2026-01-01",
            uscdi_version="v2",
            overall_pass_threshold=_get_float(data, "overall_pass_threshold", DEFAULT_OVERALL_PASS_THRESHOLD),
            field_rules=field_rules,
            metadata={"legacy_macro_source": macro_name},
        )
