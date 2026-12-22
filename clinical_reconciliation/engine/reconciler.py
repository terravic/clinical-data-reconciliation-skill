"""
Master Clinical Data Reconciler (Module B & C).
Coordinates multi-modal clinical scans (HL7v2, C-CDA), executes rule evaluations,
detects regulatory drift, scores providers, and compiles reconciliation reports.
"""

from dataclasses import dataclass
import uuid
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..rules.models import (
    ComplianceStatus,
    DomainType,
    DriftAlert,
    FieldScore,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    ReconciliationReport,
    USCDISpecification,
    overall_warning_threshold,
)
from ..rules.drift import DriftDetector
from ._common import ProviderStatDict, percent
from .hl7_evaluator import HL7DispositionEvaluator
from .ccda_evaluator import CCDAMedicationEvaluator


@dataclass(frozen=True)
class _DomainEvaluation:
    rule: Optional[FieldValidationRule]
    weight: float
    field_score: Optional[FieldScore]
    provider_stats: Dict[str, ProviderStatDict]

    @property
    def evaluated_count(self) -> int:
        return self.field_score.total_evaluated if self.field_score is not None else 0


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

    def _evaluate_domain(
        self,
        domain: DomainType,
        evaluator: Any,
        records: List[Dict[str, Any]],
    ) -> _DomainEvaluation:
        rule = self.rubric.get_rule_by_domain(domain)
        if rule is None:
            return _DomainEvaluation(rule=None, weight=0.0, field_score=None, provider_stats={})
        field_score, provider_stats = evaluator.evaluate_records(records, rule)
        return _DomainEvaluation(
            rule=rule,
            weight=self.rubric.get_effective_weight(rule),
            field_score=field_score,
            provider_stats=provider_stats,
        )

    @staticmethod
    def _build_single_provider_score(
        provider_id: str,
        hl7_eval: _DomainEvaluation,
        ccda_eval: _DomainEvaluation,
        *,
        pass_threshold: float,
        warn_threshold: float,
    ) -> ProviderScore:
        hl7_stat = hl7_eval.provider_stats.get(provider_id)
        ccda_stat = ccda_eval.provider_stats.get(provider_id)
        meta = hl7_stat if hl7_stat is not None else ccda_stat
        assert meta is not None

        hl7_total = hl7_stat["total"] if hl7_stat is not None else 0
        hl7_score = percent(hl7_stat["valid"], hl7_total) if hl7_stat is not None else 0.0
        ccda_total = ccda_stat["total"] if ccda_stat is not None else 0
        ccda_score = percent(ccda_stat["valid"], ccda_total) if ccda_stat is not None else 0.0

        active_domains: List[Tuple[float, float]] = []
        if hl7_total > 0:
            active_domains.append((hl7_score, hl7_eval.weight))
        if ccda_total > 0:
            active_domains.append((ccda_score, ccda_eval.weight))
        combined_score = _weighted_score(active_domains)

        reasons: List[str] = []
        non_std_codes: List[str] = []

        if (
            hl7_eval.rule
            and hl7_stat is not None
            and hl7_total > 0
            and hl7_score < hl7_eval.rule.minimum_valid_percent
        ):
            reasons.append(
                f"HL7 Disposition compliance {hl7_score}% below target {hl7_eval.rule.minimum_valid_percent}%"
            )
            non_std_codes.extend(
                f"HL7-Disp: '{code}' ({count}x)"
                for code, count in hl7_stat["invalid_codes"].items()
            )

        if (
            ccda_eval.rule
            and ccda_stat is not None
            and ccda_total > 0
            and ccda_score < ccda_eval.rule.minimum_valid_percent
        ):
            reasons.append(
                f"C-CDA RxNorm compliance {ccda_score}% below target {ccda_eval.rule.minimum_valid_percent}%"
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

    @classmethod
    def _build_provider_scores(
        cls,
        hl7_eval: _DomainEvaluation,
        ccda_eval: _DomainEvaluation,
        *,
        pass_threshold: float,
        warn_threshold: float,
    ) -> List[ProviderScore]:
        all_provider_ids = sorted(set(hl7_eval.provider_stats).union(ccda_eval.provider_stats))
        return [
            cls._build_single_provider_score(
                provider_id,
                hl7_eval,
                ccda_eval,
                pass_threshold=pass_threshold,
                warn_threshold=warn_threshold,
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
        hl7_eval = self._evaluate_domain(
            DomainType.HL7_DISCHARGE_DISPOSITION, HL7DispositionEvaluator, hl7_records
        )
        ccda_eval = self._evaluate_domain(
            DomainType.CCDA_MEDICATION_RXNORM, CCDAMedicationEvaluator, ccda_records
        )

        domain_evals = (hl7_eval, ccda_eval)
        field_scores = [ev.field_score for ev in domain_evals if ev.field_score is not None]
        evaluated_weighted_scores = [
            (ev.field_score.field_quality_percent, ev.weight)
            for ev in domain_evals
            if ev.field_score is not None and ev.evaluated_count > 0
        ]

        pass_threshold = self.rubric.overall_pass_threshold
        warn_threshold = overall_warning_threshold(pass_threshold)
        overall_score = _weighted_score(evaluated_weighted_scores)
        overall_status = ComplianceStatus.from_score(overall_score, pass_threshold, warn_threshold)

        provider_scores = self._build_provider_scores(
            hl7_eval,
            ccda_eval,
            pass_threshold=pass_threshold,
            warn_threshold=warn_threshold,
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
            total_hl7_evaluated=hl7_eval.evaluated_count,
            total_ccda_evaluated=ccda_eval.evaluated_count,
            overall_p4p_score=overall_score,
            overall_status=overall_status,
            field_scores=field_scores,
            provider_scores=provider_scores,
            drift_alerts=drift_alerts,
        )
