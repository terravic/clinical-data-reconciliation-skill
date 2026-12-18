"""
Master Clinical Data Reconciler (Module B & C).
Coordinates multi-modal clinical scans (HL7v2, C-CDA), executes rule evaluations,
detects regulatory drift, scores providers, and compiles reconciliation reports.
"""

import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..rules.models import (
    ComplianceStatus,
    DEFAULT_WARNING_MARGIN,
    DomainType,
    DriftAlert,
    FieldScore,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    ReconciliationReport,
    USCDISpecification,
)
from ..rules.drift import DriftDetector
from ._common import percent
from .hl7_evaluator import HL7DispositionEvaluator
from .ccda_evaluator import CCDAMedicationEvaluator


def _weighted_score(weighted_pairs: Sequence[Tuple[float, float]]) -> float:
    """Computes a weighted average over active domains, returning 0.0 if total weight is 0."""
    total_weight = sum(weight for _, weight in weighted_pairs)
    if total_weight <= 0:
        return 0.0
    weighted_sum = sum(score * weight for score, weight in weighted_pairs)
    return round(weighted_sum / total_weight, 2)


class ClinicalDataReconciler:
    """Orchestrates quality evaluation across clinical datasets against active rubrics."""

    def __init__(self, rubric: HealthPlanRubric, uscdi_spec: Optional[USCDISpecification] = None):
        self.rubric = rubric
        self.uscdi_spec = uscdi_spec

    def _build_single_provider_score(
        self,
        provider_id: str,
        hl7_stat: Dict[str, Any],
        ccda_stat: Dict[str, Any],
        hl7_rule: Optional[FieldValidationRule],
        ccda_rule: Optional[FieldValidationRule],
        hl7_weight: float,
        ccda_weight: float,
        pass_threshold: float,
        warn_threshold: float,
    ) -> ProviderScore:
        meta = hl7_stat or ccda_stat
        hl7_total = hl7_stat.get("total", 0)
        hl7_score = percent(hl7_stat.get("valid", 0), hl7_total)
        ccda_total = ccda_stat.get("total", 0)
        ccda_score = percent(ccda_stat.get("valid", 0), ccda_total)

        active_domains: List[Tuple[float, float]] = []
        if hl7_total > 0:
            active_domains.append((hl7_score, hl7_weight))
        if ccda_total > 0:
            active_domains.append((ccda_score, ccda_weight))
        combined_score = _weighted_score(active_domains)

        reasons: List[str] = []
        non_std_codes: List[str] = []

        if hl7_rule and hl7_total > 0 and hl7_score < hl7_rule.minimum_valid_percent:
            reasons.append(
                f"HL7 Disposition compliance {hl7_score}% below target {hl7_rule.minimum_valid_percent}%"
            )
            non_std_codes.extend(
                f"HL7-Disp: '{code}' ({count}x)"
                for code, count in hl7_stat.get("invalid_codes", {}).items()
            )

        if ccda_rule and ccda_total > 0 and ccda_score < ccda_rule.minimum_valid_percent:
            reasons.append(
                f"C-CDA RxNorm compliance {ccda_score}% below target {ccda_rule.minimum_valid_percent}%"
            )
            non_std_codes.extend(
                f"C-CDA-Med: {example}"
                for example in ccda_stat.get("unmapped_examples", [])
            )

        return ProviderScore(
            provider_id=provider_id,
            provider_name=meta["provider_name"],
            facility_type=meta["facility_type"],
            ehr_system=meta["ehr_system"],
            total_records=hl7_total + ccda_total,
            hl7_records=hl7_total,
            ccda_records=ccda_total,
            hl7_disposition_score=hl7_score,
            ccda_rxnorm_score=ccda_score,
            combined_p4p_score=combined_score,
            status=ComplianceStatus.from_score(combined_score, pass_threshold, warn_threshold),
            non_compliant_reasons=reasons,
            non_standard_codes_detected=non_std_codes,
        )

    def _build_provider_scores(
        self,
        hl7_provider_stats: Dict[str, Dict[str, Any]],
        ccda_provider_stats: Dict[str, Dict[str, Any]],
        hl7_rule: Optional[FieldValidationRule],
        ccda_rule: Optional[FieldValidationRule],
        hl7_weight: float,
        ccda_weight: float,
    ) -> List[ProviderScore]:
        all_provider_ids = sorted(set(hl7_provider_stats).union(ccda_provider_stats))
        pass_threshold = self.rubric.overall_pass_threshold
        warn_threshold = round(pass_threshold - DEFAULT_WARNING_MARGIN, 4)
        return [
            self._build_single_provider_score(
                provider_id,
                hl7_provider_stats.get(provider_id, {}),
                ccda_provider_stats.get(provider_id, {}),
                hl7_rule,
                ccda_rule,
                hl7_weight,
                ccda_weight,
                pass_threshold,
                warn_threshold,
            )
            for provider_id in all_provider_ids
        ]

    def reconcile(
        self,
        hl7_records: List[Dict[str, Any]],
        ccda_records: List[Dict[str, Any]],
        evaluated_period: str = "2026-01",
        previous_rubric: Optional[HealthPlanRubric] = None,
    ) -> ReconciliationReport:
        """Executes full reconciliation scan on HL7v2 and C-CDA records."""
        field_scores: List[FieldScore] = []
        evaluated_weighted_scores: List[Tuple[float, float]] = []
        hl7_provider_stats: Dict[str, Dict[str, Any]] = {}
        ccda_provider_stats: Dict[str, Dict[str, Any]] = {}

        hl7_rule = self.rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        hl7_weight = self.rubric.get_effective_weight(hl7_rule) if hl7_rule else 0.0
        hl7_evaluated = 0
        if hl7_rule:
            hl7_score, hl7_provider_stats = HL7DispositionEvaluator.evaluate_records(
                hl7_records, hl7_rule
            )
            hl7_evaluated = hl7_score.total_evaluated
            field_scores.append(hl7_score)
            if hl7_evaluated > 0:
                evaluated_weighted_scores.append((hl7_score.field_quality_percent, hl7_weight))

        ccda_rule = self.rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        ccda_weight = self.rubric.get_effective_weight(ccda_rule) if ccda_rule else 0.0
        ccda_evaluated = 0
        if ccda_rule:
            ccda_score, ccda_provider_stats = CCDAMedicationEvaluator.evaluate_records(
                ccda_records, ccda_rule
            )
            ccda_evaluated = ccda_score.total_evaluated
            field_scores.append(ccda_score)
            if ccda_evaluated > 0:
                evaluated_weighted_scores.append((ccda_score.field_quality_percent, ccda_weight))

        overall_score = _weighted_score(evaluated_weighted_scores)
        overall_status = ComplianceStatus.from_score(
            overall_score,
            self.rubric.overall_pass_threshold,
            round(self.rubric.overall_pass_threshold - DEFAULT_WARNING_MARGIN, 4),
        )

        provider_scores = self._build_provider_scores(
            hl7_provider_stats,
            ccda_provider_stats,
            hl7_rule,
            ccda_rule,
            hl7_weight,
            ccda_weight,
        )

        drift_alerts: List[DriftAlert] = []
        if previous_rubric:
            drift_alerts.extend(DriftDetector.compare_rubrics(previous_rubric, self.rubric))

        if self.uscdi_spec:
            drift_alerts.extend(DriftDetector.check_regulatory_uscdi_drift(self.rubric, self.uscdi_spec))

        report_id = f"REC-{self.rubric.plan_id}-{evaluated_period}-{uuid.uuid4().hex[:6].upper()}"

        return ReconciliationReport(
            report_id=report_id,
            rubric_id=self.rubric.rubric_id,
            plan_name=self.rubric.plan_name,
            rubric_version=self.rubric.version,
            uscdi_version=self.rubric.uscdi_version,
            evaluated_period=evaluated_period,
            total_hl7_evaluated=hl7_evaluated,
            total_ccda_evaluated=ccda_evaluated,
            overall_p4p_score=overall_score,
            overall_status=overall_status,
            field_scores=field_scores,
            provider_scores=provider_scores,
            drift_alerts=drift_alerts,
        )
