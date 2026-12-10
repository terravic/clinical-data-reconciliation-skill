"""
Rule Ingestion & In-Memory Parsing (Module A).
Parses health plan scorecards, USCDI specifications, and legacy VBA macro rulesets
into standardized HealthPlanRubric and FieldValidationRule objects.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import yaml

from .models import (
    DomainType,
    FieldValidationRule,
    HealthPlanRubric,
    USCDISpecification,
)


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
        if not path.exists():
            raise FileNotFoundError(f"Rubric file not found: {file_path}")

        content = path.read_text(encoding="utf-8-sig")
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
        version = str(data.get("version") if data.get("version") is not None else "1.0")
        effective_date = str(data.get("effective_date") or "2026-01-01")
        uscdi_version = str(data.get("uscdi_version") or "v2")
        overall_pass_threshold = float(
            data.get("overall_pass_threshold") if data.get("overall_pass_threshold") is not None else 85.0
        )

        raw_rules = data.get("field_rules")
        if raw_rules is None:
            raw_rules = []
        if not isinstance(raw_rules, list):
            raise ValueError(f"Expected 'field_rules' to be a list, got {type(raw_rules).__name__}")

        field_rules: List[FieldValidationRule] = []

        for idx, r in enumerate(raw_rules, 1):
            if not isinstance(r, dict):
                raise ValueError(f"Expected field rule #{idx} to be a mapping/object, got {type(r).__name__}")

            domain_str = r.get("domain", "hl7_discharge_disposition")
            if not isinstance(domain_str, str):
                raise ValueError(f"Unsupported rule domain {domain_str!r} in field {r.get('field_id')!r}")
            try:
                domain = DomainType(domain_str)
            except ValueError as exc:
                raise ValueError(f"Unsupported rule domain {domain_str!r} in field {r.get('field_id')!r}") from exc

            raw_allowed = r.get("allowed_codes")
            if raw_allowed is None:
                raw_allowed = []
            if not isinstance(raw_allowed, list):
                raise ValueError(f"Expected 'allowed_codes' to be a list in field {r.get('field_id')!r}")
            allowed_codes = [str(c).strip() for c in raw_allowed]

            raw_desc = r.get("code_descriptions")
            if raw_desc is None:
                raw_desc = {}
            if not isinstance(raw_desc, dict):
                raise ValueError(f"Expected 'code_descriptions' to be a mapping in field {r.get('field_id')!r}")
            code_desc = {str(k): str(v) for k, v in raw_desc.items()}

            weight = float(r.get("weight") if r.get("weight") is not None else 1.0)
            if weight < 0:
                raise ValueError(f"Rule weight must be non-negative in field {r.get('field_id')!r}: {weight}")

            rule = FieldValidationRule(
                field_id=str(r.get("field_id") or f"F_{len(field_rules) + 1}"),
                field_name=str(r.get("field_name") or "Unnamed Field"),
                domain=domain,
                target_path=str(r.get("target_path") or ""),
                standard_vocabulary=str(r.get("standard_vocabulary") or ""),
                allowed_codes=allowed_codes,
                code_descriptions=code_desc,
                required=_parse_bool(r.get("required", True), "required"),
                minimum_valid_percent=float(
                    r.get("minimum_valid_percent") if r.get("minimum_valid_percent") is not None else 90.0
                ),
                warning_valid_percent=float(
                    r.get("warning_valid_percent") if r.get("warning_valid_percent") is not None else 80.0
                ),
                weight=weight,
                description=str(r.get("description") or ""),
            )
            field_rules.append(rule)

        raw_weights = data.get("scoring_weights")
        if raw_weights is None:
            raw_weights = {}
        if not isinstance(raw_weights, dict):
            raise ValueError(f"Expected 'scoring_weights' to be a mapping, got {type(raw_weights).__name__}")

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

        metadata = data.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise ValueError(f"Expected 'metadata' to be a mapping, got {type(metadata).__name__}")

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
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"USCDI spec file not found: {file_path}")

        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError(f"Expected USCDI specification object, got {type(data).__name__}")

        raw_classes = data.get("mandatory_data_classes")
        if raw_classes is None:
            raw_classes = []
        if not isinstance(raw_classes, list):
            raise ValueError(f"Expected 'mandatory_data_classes' to be a list, got {type(raw_classes).__name__}")

        raw_vocabs = data.get("required_vocabularies")
        if raw_vocabs is None:
            raw_vocabs = {}
        if not isinstance(raw_vocabs, dict):
            raise ValueError(f"Expected 'required_vocabularies' to be a mapping, got {type(raw_vocabs).__name__}")

        return USCDISpecification(
            version=str(data.get("version") or "v2"),
            release_year=int(data.get("release_year") if data.get("release_year") is not None else 2021),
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
        path = Path(legacy_file)
        if not path.exists():
            raise FileNotFoundError(f"Legacy rule file not found: {legacy_file}")

        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError(f"Expected legacy VBA macro object, got {type(data).__name__}")

        macro_name = str(data.get("macro_workbook_name") or "Legacy_P4P_Macro.xlsm")
        plan_id = str(data.get("plan_id") or "LEGACY-PLAN")
        plan_name = str(data.get("plan_name") or f"Legacy Macro Import: {macro_name}")

        raw_rules = data.get("legacy_rules")
        if raw_rules is None:
            raw_rules = []
        if not isinstance(raw_rules, list):
            raise ValueError(f"Expected 'legacy_rules' to be a list, got {type(raw_rules).__name__}")

        field_rules: List[FieldValidationRule] = []

        for idx, lr in enumerate(raw_rules, 1):
            if not isinstance(lr, dict):
                raise ValueError(f"Expected legacy rule #{idx} to be a mapping, got {type(lr).__name__}")

            formula = str(lr.get("vba_formula") or "")
            column_target = str(lr.get("target_column") or "")
            field_name = str(lr.get("field_name") or column_target)

            # Detect domain
            if "PV1" in column_target.upper() or "DISPOSITION" in field_name.upper():
                domain = DomainType.HL7_DISCHARGE_DISPOSITION
                target_path = "PV1-36"
                std_vocab = "HL7 Table 0112"
            elif "MED" in column_target.upper() or "RXNORM" in field_name.upper():
                domain = DomainType.CCDA_MEDICATION_RXNORM
                target_path = "Medications.MedicationActivity.Consumable.Code"
                std_vocab = "RxNorm (2.16.840.1.113883.6.88)"
            else:
                domain = DomainType.HL7_DISCHARGE_DISPOSITION
                target_path = column_target
                std_vocab = "Custom Vocabulary"

            raw_allowed = lr.get("approved_code_list")
            if raw_allowed is None:
                raw_allowed = []
            if not isinstance(raw_allowed, list):
                raise ValueError(f"Expected 'approved_code_list' to be a list in legacy rule #{idx}")
            allowed_codes = list(raw_allowed)

            # Extract allowed codes strictly from the MATCH(..., {...}) array literal
            if not allowed_codes and "MATCH" in formula.upper():
                array_match = re.search(r"MATCH\s*\([^)]*\{([^}]*)\}", formula, re.IGNORECASE)
                if array_match:
                    allowed_codes = re.findall(r'"([A-Za-z0-9_-]+)"', array_match.group(1))

            field_rules.append(
                FieldValidationRule(
                    field_id=f"LEGACY_{idx}",
                    field_name=field_name,
                    domain=domain,
                    target_path=target_path,
                    standard_vocabulary=std_vocab,
                    allowed_codes=[str(c).strip() for c in allowed_codes],
                    required=True,
                    minimum_valid_percent=float(
                        lr.get("pass_threshold_percent") if lr.get("pass_threshold_percent") is not None else 90.0
                    ),
                    warning_valid_percent=float(
                        lr.get("warning_valid_percent") if lr.get("warning_valid_percent") is not None else 80.0
                    ),
                    weight=float(lr.get("weight") if lr.get("weight") is not None else 1.0),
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
            overall_pass_threshold=float(
                data.get("overall_pass_threshold") if data.get("overall_pass_threshold") is not None else 85.0
            ),
            field_rules=field_rules,
            metadata={"legacy_macro_source": macro_name},
        )
