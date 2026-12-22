"""
Data models for Clinical Data Reconciliation.
Includes specifications for Health Plan Rubrics, USCDI standards,
validation criteria, evaluation results, drift alerts, and provider scorecards.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Any, Dict, List, Optional

RXNORM_OID = "2.16.840.1.113883.6.88"
DEFAULT_OVERALL_PASS_THRESHOLD = 85.0
DEFAULT_WARNING_MARGIN = 10.0


def validate_finite_float(
    value: Any, label: str, *, min_value: Optional[float] = None
) -> float:
    """Validates and coerces a non-boolean finite float, optionally enforcing a lower bound."""
    if isinstance(value, bool):
        raise ValueError(f"Expected numeric value for {label!r}, got bool")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid numeric value for {label!r}: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Expected finite number for {label!r}, got {value!r}")
    if min_value is not None and parsed < min_value:
        raise ValueError(f"{label!r} must be >= {min_value}, got {parsed}")
    return parsed


def overall_warning_threshold(pass_threshold: float) -> float:
    """Computes the overall WARNING cutoff rounded to 4 decimals to prevent IEEE-754 drift vs BigQuery SQL/JS."""
    return round(pass_threshold - DEFAULT_WARNING_MARGIN, 4)


class DomainType(str, Enum):
    HL7_DISCHARGE_DISPOSITION = "hl7_discharge_disposition"
    CCDA_MEDICATION_RXNORM = "ccda_medication_rxnorm"
    DEMOGRAPHICS_USCDI = "demographics_uscdi"
    ENCOUNTER_DIAGNOSIS = "encounter_diagnosis"
    LAB_RESULTS_LOINC = "lab_results_loinc"


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    WARNING = "WARNING"
    FAIL = "FAIL"

    @classmethod
    def from_score(
        cls, score: float, pass_threshold: float, warning_threshold: float
    ) -> "ComplianceStatus":
        if score >= pass_threshold:
            return cls.PASS
        if score >= warning_threshold:
            return cls.WARNING
        return cls.FAIL


class DriftSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DriftType(str, Enum):
    CODE_SET_CHANGED = "CODE_SET_CHANGED"
    THRESHOLD_CHANGED = "THRESHOLD_CHANGED"
    REGULATORY_VERSION_BUMP = "REGULATORY_VERSION_BUMP"
    WEIGHTING_ADJUSTED = "WEIGHTING_ADJUSTED"
    NEW_MANDATORY_FIELD = "NEW_MANDATORY_FIELD"


@dataclass
class FieldValidationRule:
    """Validation rule for a specific clinical field or segment."""
    field_id: str
    field_name: str
    domain: DomainType
    target_path: str  # e.g. 'PV1-36' or 'Medications.MedicationActivity.Consumable.Code'
    standard_vocabulary: str  # e.g. 'HL7 Table 0112', 'RxNorm', 'LOINC', 'SNOMED-CT'
    allowed_codes: List[str] = field(default_factory=list)
    code_descriptions: Dict[str, str] = field(default_factory=dict)
    required: bool = True
    minimum_valid_percent: float = 90.0  # target percentage (0-100)
    warning_valid_percent: float = 80.0
    weight: float = 1.0  # Weight in overall P4P score calculation
    description: str = ""


@dataclass
class HealthPlanRubric:
    """Specification of a health plan's Pay-for-Performance (P4P) or quality scoring rubric."""
    rubric_id: str
    plan_id: str
    plan_name: str
    version: str
    effective_date: str
    uscdi_version: str  # e.g., 'v2', 'v3'
    overall_pass_threshold: float = DEFAULT_OVERALL_PASS_THRESHOLD  # Combined P4P score minimum for PASS
    field_rules: List[FieldValidationRule] = field(default_factory=list)
    scoring_weights: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def get_rule_by_id(self, field_id: str) -> Optional[FieldValidationRule]:
        for rule in self.field_rules:
            if rule.field_id == field_id:
                return rule
        return None

    def get_rule_by_domain(self, domain: DomainType) -> Optional[FieldValidationRule]:
        for rule in self.field_rules:
            if rule.domain == domain:
                return rule
        return None

    def get_effective_weight(self, rule: FieldValidationRule) -> float:
        """Returns explicit scoring_weights override if present, else rule.weight."""
        if self.scoring_weights and rule.field_id in self.scoring_weights:
            return float(self.scoring_weights[rule.field_id])
        return float(rule.weight)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes rubric to plain JSON/YAML-safe primitives (converting Enums to values)."""
        payload = asdict(self)
        for rule_dict in payload["field_rules"]:
            if isinstance(rule_dict.get("domain"), Enum):
                rule_dict["domain"] = rule_dict["domain"].value
        return payload


@dataclass
class USCDISpecification:
    """USCDI standard specification criteria."""
    version: str  # 'v2', 'v3', 'v4'
    release_year: int
    mandatory_data_classes: List[str]
    medication_terminology: str = "RxNorm"
    discharge_disposition_required: bool = True
    sdoh_required: bool = False
    required_vocabularies: Dict[str, str] = field(default_factory=dict)


@dataclass
class FieldScore:
    """Score summary for an individual clinical field across evaluated records."""
    field_id: str
    field_name: str
    domain: DomainType
    total_evaluated: int
    valid_count: int
    invalid_count: int
    missing_count: int
    field_quality_percent: float
    target_threshold: float
    status: ComplianceStatus
    invalid_code_distribution: Dict[str, int] = field(default_factory=dict)
    remediation_notes: List[str] = field(default_factory=list)


@dataclass
class ProviderScore:
    """Individual hospital or provider quality performance score."""
    provider_id: str
    provider_name: str
    facility_type: str
    ehr_system: str
    total_records: int
    hl7_records: int
    ccda_records: int
    hl7_disposition_score: float
    ccda_rxnorm_score: float
    combined_p4p_score: float
    status: ComplianceStatus
    non_compliant_reasons: List[str] = field(default_factory=list)
    non_standard_codes_detected: List[str] = field(default_factory=list)


@dataclass
class DriftAlert:
    """Represents a detected drift between rubrics or regulatory standards."""
    drift_type: DriftType
    severity: DriftSeverity
    title: str
    description: str
    affected_field_id: str
    previous_value: Any
    new_value: Any
    recommended_action: str
    detected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ReconciliationReport:
    """Comprehensive evaluation and reconciliation report."""
    report_id: str
    rubric_id: str
    plan_name: str
    rubric_version: str
    uscdi_version: str
    evaluated_period: str
    total_hl7_evaluated: int
    total_ccda_evaluated: int
    overall_p4p_score: float
    overall_status: ComplianceStatus
    field_scores: List[FieldScore] = field(default_factory=list)
    provider_scores: List[ProviderScore] = field(default_factory=list)
    drift_alerts: List[DriftAlert] = field(default_factory=list)
    recommended_sql_view: str = ""
    lookml_view_definition: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
