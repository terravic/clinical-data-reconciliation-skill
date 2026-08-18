"""
Rule Ingestion & In-Memory Parsing (Module A).
Parses health plan scorecards, USCDI specifications, and legacy VBA macro rulesets
into standardized HealthPlanRubric and FieldValidationRule objects.
"""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import yaml

from .models import (
    ComplianceStatus,
    DomainType,
    FieldValidationRule,
    HealthPlanRubric,
    USCDISpecification,
)


class RuleIngestionEngine:
    """Ingests and parses quality scoring rubrics from YAML, JSON, and legacy formats."""

    @classmethod
    def load_rubric_from_file(cls, file_path: Union[str, Path]) -> HealthPlanRubric:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Rubric file not found: {file_path}")

        content = path.read_text(encoding="utf-8")
        if path.suffix in (".yaml", ".yml"):
            raw_data = yaml.safe_load(content)
        elif path.suffix == ".json":
            raw_data = json.loads(content)
        else:
            # Attempt yaml then json
            try:
                raw_data = yaml.safe_load(content)
            except Exception:
                raw_data = json.loads(content)

        return cls.parse_rubric_dict(raw_data)

    @classmethod
    def parse_rubric_dict(cls, data: Dict[str, Any]) -> HealthPlanRubric:
        rubric_id = data.get("rubric_id", "RUBRIC-UNKNOWN")
        plan_id = data.get("plan_id", "PLAN-UNKNOWN")
        plan_name = data.get("plan_name", "Unnamed Health Plan")
        version = str(data.get("version", "1.0"))
        effective_date = data.get("effective_date", "2026-01-01")
        uscdi_version = data.get("uscdi_version", "v2")
        overall_pass_threshold = float(data.get("overall_pass_threshold", 85.0))

        raw_rules = data.get("field_rules", [])
        field_rules: List[FieldValidationRule] = []

        for r in raw_rules:
            domain_str = r.get("domain", "hl7_discharge_disposition")
            try:
                domain = DomainType(domain_str)
            except ValueError:
                domain = DomainType.HL7_DISCHARGE_DISPOSITION

            allowed_codes = [str(c).strip() for c in r.get("allowed_codes", [])]
            code_desc = {str(k): str(v) for k, v in r.get("code_descriptions", {}).items()}

            rule = FieldValidationRule(
                field_id=r.get("field_id", f"F_{len(field_rules)+1}"),
                field_name=r.get("field_name", "Unnamed Field"),
                domain=domain,
                target_path=r.get("target_path", ""),
                standard_vocabulary=r.get("standard_vocabulary", ""),
                allowed_codes=allowed_codes,
                code_descriptions=code_desc,
                required=bool(r.get("required", True)),
                minimum_valid_percent=float(r.get("minimum_valid_percent", 90.0)),
                warning_valid_percent=float(r.get("warning_valid_percent", 80.0)),
                weight=float(r.get("weight", 1.0)),
                description=r.get("description", ""),
            )
            field_rules.append(rule)

        scoring_weights = data.get("scoring_weights", {})
        if not scoring_weights and field_rules:
            total_w = sum(r.weight for r in field_rules) or 1.0
            scoring_weights = {r.field_id: round(r.weight / total_w, 4) for r in field_rules}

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
            metadata=data.get("metadata", {}),
        )

    @classmethod
    def load_uscdi_spec(cls, file_path: Union[str, Path]) -> USCDISpecification:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"USCDI spec file not found: {file_path}")

        data = json.loads(path.read_text(encoding="utf-8"))
        return USCDISpecification(
            version=data.get("version", "v2"),
            release_year=int(data.get("release_year", 2021)),
            mandatory_data_classes=data.get("mandatory_data_classes", []),
            medication_terminology=data.get("medication_terminology", "RxNorm"),
            discharge_disposition_required=bool(data.get("discharge_disposition_required", True)),
            sdoh_required=bool(data.get("sdoh_required", False)),
            required_vocabularies=data.get("required_vocabularies", {}),
        )

    @classmethod
    def parse_legacy_vba_rules(cls, legacy_file: Union[str, Path]) -> HealthPlanRubric:
        """
        Converts exported legacy VBA macro workbook logic into declarative HealthPlanRubric.
        Handles legacy Excel formula syntax (MATCH, VLOOKUP, ISNUMBER, IF).
        """
        path = Path(file_path := legacy_file)
        if not path.exists():
            raise FileNotFoundError(f"Legacy rule file not found: {legacy_file}")

        data = json.loads(path.read_text(encoding="utf-8"))
        macro_name = data.get("macro_workbook_name", "Legacy_P4P_Macro.xlsm")
        plan_id = data.get("plan_id", "LEGACY-PLAN")
        plan_name = data.get("plan_name", f"Legacy Macro Import: {macro_name}")
        
        field_rules: List[FieldValidationRule] = []
        raw_rules = data.get("legacy_rules", [])

        for idx, lr in enumerate(raw_rules, 1):
            formula = lr.get("vba_formula", "")
            column_target = lr.get("target_column", "")
            field_name = lr.get("field_name", column_target)
            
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

            allowed_codes = lr.get("approved_code_list", [])
            # Extract allowed codes from VBA formula if present in formula string
            if not allowed_codes and "MATCH" in formula:
                matches = re.findall(r'"([A-Za-z0-9_]+)"', formula)
                if matches:
                    allowed_codes = matches

            field_rules.append(
                FieldValidationRule(
                    field_id=f"LEGACY_{idx}",
                    field_name=field_name,
                    domain=domain,
                    target_path=target_path,
                    standard_vocabulary=std_vocab,
                    allowed_codes=[str(c).strip() for c in allowed_codes],
                    required=True,
                    minimum_valid_percent=float(lr.get("pass_threshold_percent", 90.0)),
                    warning_valid_percent=80.0,
                    weight=float(lr.get("weight", 1.0)),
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
            overall_pass_threshold=float(data.get("overall_pass_threshold", 85.0)),
            field_rules=field_rules,
            metadata={"legacy_macro_source": macro_name},
        )
