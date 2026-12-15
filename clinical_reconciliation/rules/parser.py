"""
Rule Ingestion & In-Memory Parsing (Module A).
Parses health plan scorecards, USCDI specifications, and legacy VBA macro rulesets
into standardized HealthPlanRubric and FieldValidationRule objects.
"""

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, TypeVar, Union
import yaml

from .models import (
    DomainType,
    FieldValidationRule,
    HealthPlanRubric,
    RXNORM_OID,
    USCDISpecification,
)

_T = TypeVar("_T")
_VBA_MATCH_ARRAY_RE = re.compile(r"MATCH\s*\([^)]*\{([^}]*)\}", re.IGNORECASE)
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


def _get_number(mapping: Dict[str, Any], key: str, default: _T, caster: Callable[[Any], _T]) -> _T:
    value = mapping.get(key)
    return caster(value) if value is not None else default


def _read_text_or_raise(file_path: Union[str, Path], label: str) -> str:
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


class RuleIngestionEngine:
    """Ingests and parses quality scoring rubrics from YAML, JSON, and legacy formats."""

    @classmethod
    def load_rubric_from_file(cls, file_path: Union[str, Path]) -> HealthPlanRubric:
        path = Path(file_path)
        content = _read_text_or_raise(path, "Rubric file")
        suffix = path.suffix.lower()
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

        rubric_id = str(data.get("rubric_id") or "RUBRIC-UNKNOWN")
        plan_id = str(data.get("plan_id") or "PLAN-UNKNOWN")
        plan_name = str(data.get("plan_name") or "Unnamed Health Plan")
        raw_version = data.get("version")
        version = str(raw_version) if raw_version is not None else "1.0"
        effective_date = str(data.get("effective_date") or "2026-01-01")
        uscdi_version = str(data.get("uscdi_version") or "v2")
        overall_pass_threshold = _get_number(data, "overall_pass_threshold", 85.0, float)

        raw_rules = _expect_list(data, "field_rules")
        field_rules: List[FieldValidationRule] = []

        for idx, r in enumerate(raw_rules, 1):
            if not isinstance(r, dict):
                raise ValueError(f"Expected field rule #{idx} to be a mapping/object, got {type(r).__name__}")

            field_id_raw = r.get("field_id")
            domain_str = r.get("domain", "hl7_discharge_disposition")
            if not isinstance(domain_str, str):
                raise ValueError(f"Unsupported rule domain {domain_str!r} in field {field_id_raw!r}")
            try:
                domain = DomainType(domain_str)
            except ValueError as exc:
                raise ValueError(f"Unsupported rule domain {domain_str!r} in field {field_id_raw!r}") from exc

            raw_allowed = _expect_list(r, "allowed_codes", f"in field {field_id_raw!r}")
            allowed_codes = [str(c).strip() for c in raw_allowed]

            raw_desc = _expect_dict(r, "code_descriptions", f"in field {field_id_raw!r}")
            code_desc = {str(k): str(v) for k, v in raw_desc.items()}

            weight = _get_number(r, "weight", 1.0, float)
            if weight < 0:
                raise ValueError(f"Rule weight must be non-negative in field {field_id_raw!r}: {weight}")

            rule = FieldValidationRule(
                field_id=str(field_id_raw or f"F_{len(field_rules) + 1}"),
                field_name=str(r.get("field_name") or "Unnamed Field"),
                domain=domain,
                target_path=str(r.get("target_path") or ""),
                standard_vocabulary=str(r.get("standard_vocabulary") or ""),
                allowed_codes=allowed_codes,
                code_descriptions=code_desc,
                required=_parse_bool(r.get("required", True), "required"),
                minimum_valid_percent=_get_number(r, "minimum_valid_percent", 90.0, float),
                warning_valid_percent=_get_number(r, "warning_valid_percent", 80.0, float),
                weight=weight,
                description=str(r.get("description") or ""),
            )
            field_rules.append(rule)

        raw_weights = _expect_dict(data, "scoring_weights")
        scoring_weights: Dict[str, float] = {}
        for k, v in raw_weights.items():
            w_val = float(v)
            if w_val < 0:
                raise ValueError(f"Scoring weight for {k!r} must be non-negative: {w_val}")
            scoring_weights[str(k)] = w_val

        if not scoring_weights and field_rules:
            total_w = sum(r.weight for r in field_rules)
            if total_w > 0:
                scoring_weights = {r.field_id: round(r.weight / total_w, 4) for r in field_rules}
            else:
                scoring_weights = {r.field_id: 0.0 for r in field_rules}

        metadata = _expect_dict(data, "metadata")

        return HealthPlanRubric(
            rubric_id=rubric_id,
            plan_id=plan_id,
            plan_name=plan_name,
            version=version,
            effective_date=effective_date,
            uscdi_version=uscdi_version,
            overall_pass_threshold=overall_pass_threshold,
            field_rules=field_rules,
            scoring_weights=scoring_weights,
            metadata=metadata,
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
            release_year=_get_number(data, "release_year", 2021, int),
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

        for idx, lr in enumerate(raw_rules, 1):
            if not isinstance(lr, dict):
                raise ValueError(f"Expected legacy rule #{idx} to be a mapping, got {type(lr).__name__}")

            formula = str(lr.get("vba_formula") or "")
            column_target = str(lr.get("target_column") or "")
            field_name = str(lr.get("field_name") or column_target)

            column_upper = column_target.upper()
            field_upper = field_name.upper()
            if "PV1" in column_upper or "DISPOSITION" in field_upper:
                domain = DomainType.HL7_DISCHARGE_DISPOSITION
                target_path = "PV1-36"
                std_vocab = "HL7 Table 0112"
            elif "MED" in column_upper or "RXNORM" in field_upper:
                domain = DomainType.CCDA_MEDICATION_RXNORM
                target_path = "Medications.MedicationActivity.Consumable.Code"
                std_vocab = f"RxNorm ({RXNORM_OID})"
            else:
                domain = DomainType.HL7_DISCHARGE_DISPOSITION
                target_path = column_target
                std_vocab = "Custom Vocabulary"

            allowed_codes = list(_expect_list(lr, "approved_code_list", f"in legacy rule #{idx}"))

            # Extract allowed codes strictly from the MATCH(..., {...}) array literal
            if not allowed_codes and "MATCH" in formula.upper():
                array_match = _VBA_MATCH_ARRAY_RE.search(formula)
                if array_match:
                    allowed_codes = _VBA_QUOTED_CODE_RE.findall(array_match.group(1))

            field_rules.append(
                FieldValidationRule(
                    field_id=f"LEGACY_{idx}",
                    field_name=field_name,
                    domain=domain,
                    target_path=target_path,
                    standard_vocabulary=std_vocab,
                    allowed_codes=[str(c).strip() for c in allowed_codes],
                    required=True,
                    minimum_valid_percent=_get_number(lr, "pass_threshold_percent", 90.0, float),
                    warning_valid_percent=_get_number(lr, "warning_valid_percent", 80.0, float),
                    weight=_get_number(lr, "weight", 1.0, float),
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
            overall_pass_threshold=_get_number(data, "overall_pass_threshold", 85.0, float),
            field_rules=field_rules,
            metadata={"legacy_macro_source": macro_name},
        )
