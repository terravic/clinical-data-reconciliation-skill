"""
Master Clinical Data Reconciler (Module B & C).
Coordinates multi-modal clinical scans (HL7v2, C-CDA), executes rule evaluations,
detects regulatory drift, scores providers, and compiles reconciliation reports.
"""

import uuid
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from ..rules.models import (
    ComplianceStatus,
    DomainType,
    DriftAlert,
    FieldScore,
    HealthPlanRubric,
    ProviderScore,
    ReconciliationReport,
    USCDISpecification,
)
from ..rules.drift import DriftDetector
from .hl7_evaluator import HL7DispositionEvaluator
from .ccda_evaluator import CCDAMedicationEvaluator


class ClinicalDataReconciler:
    """Orchestrates quality evaluation across clinical datasets against active rubrics."""

    def __init__(self, rubric: HealthPlanRubric, uscdi_spec: Optional[USCDISpecification] = None):
        self.rubric = rubric
        self.uscdi_spec = uscdi_spec

    def reconcile(
        self,
        hl7_records: List[Dict[str, Any]],
        ccda_records: List[Dict[str, Any]],
        evaluated_period: str = "2026-01",
        previous_rubric: Optional[HealthPlanRubric] = None,
    ) -> ReconciliationReport:
        """Executes full reconciliation scan on HL7v2 and C-CDA records."""
        field_scores: List[FieldScore] = []
        hl7_provider_stats: Dict[str, Dict[str, Any]] = {}
        ccda_provider_stats: Dict[str, Dict[str, Any]] = {}

        # 1. Evaluate HL7v2 Discharge Disposition rule
        hl7_rule = self.rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        if hl7_rule:
            hl7_score, hl7_provider_stats = HL7DispositionEvaluator.evaluate_records(
                hl7_records, hl7_rule
            )
            field_scores.append(hl7_score)

        # 2. Evaluate C-CDA Medication RxNorm rule
        ccda_rule = self.rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        if ccda_rule:
            ccda_score, ccda_provider_stats = CCDAMedicationEvaluator.evaluate_records(
                ccda_records, ccda_rule
            )
            field_scores.append(ccda_score)

        # 3. Compute overall P4P score across domains that actually had records evaluated
        evaluated_field_scores = [fs for fs in field_scores if fs.total_evaluated > 0]
        if evaluated_field_scores:
            weighted_sum = 0.0
            total_weight = 0.0
            for fs in evaluated_field_scores:
                rule = self.rubric.get_rule_by_id(fs.field_id)
                weight = self.rubric.get_effective_weight(rule) if rule else 1.0
                weighted_sum += fs.field_quality_percent * weight
                total_weight += weight
            overall_score = round(weighted_sum / total_weight, 2) if total_weight > 0 else 0.0
        else:
            overall_score = 0.0

        if overall_score >= self.rubric.overall_pass_threshold:
            overall_status = ComplianceStatus.PASS
        elif overall_score >= (self.rubric.overall_pass_threshold - 10.0):
            overall_status = ComplianceStatus.WARNING
        else:
            overall_status = ComplianceStatus.FAIL

        # 4. Consolidate Provider-level scores
        all_provider_ids = set(hl7_provider_stats.keys()).union(set(ccda_provider_stats.keys()))
        provider_scores: List[ProviderScore] = []

        hl7_weight = self.rubric.get_effective_weight(hl7_rule) if hl7_rule else 0.0
        ccda_weight = self.rubric.get_effective_weight(ccda_rule) if ccda_rule else 0.0
        total_p_weight = hl7_weight + ccda_weight

        for pid in sorted(all_provider_ids):
            h_stat = hl7_provider_stats.get(pid, {})
            c_stat = ccda_provider_stats.get(pid, {})

            p_name = h_stat.get("provider_name", c_stat.get("provider_name", pid))
            fac_type = h_stat.get("facility_type", c_stat.get("facility_type", "Hospital"))
            ehr = h_stat.get("ehr_system", c_stat.get("ehr_system", "Unknown EHR"))

            h_total = h_stat.get("total", 0)
            h_valid = h_stat.get("valid", 0)
            h_score = round((h_valid / h_total * 100.0), 2) if h_total > 0 else 0.0

            c_total = c_stat.get("total", 0)
            c_valid = c_stat.get("valid", 0)
            c_score = round((c_valid / c_total * 100.0), 2) if c_total > 0 else 0.0

            # Combined score re-normalizes across present domains and guards zero total weight
            if h_total > 0 and c_total > 0:
                p_combined = (
                    round(((h_score * hl7_weight) + (c_score * ccda_weight)) / total_p_weight, 2)
                    if total_p_weight > 0
                    else 0.0
                )
            elif h_total > 0:
                p_combined = h_score if hl7_weight > 0 else 0.0
            elif c_total > 0:
                p_combined = c_score if ccda_weight > 0 else 0.0
            else:
                p_combined = 0.0

            reasons: List[str] = []
            non_std_codes: List[str] = []

            if hl7_rule and h_total > 0 and h_score < hl7_rule.minimum_valid_percent:
                reasons.append(
                    f"HL7 Disposition compliance {h_score}% below target {hl7_rule.minimum_valid_percent}%"
                )
                for code, cnt in h_stat.get("invalid_codes", {}).items():
                    non_std_codes.append(f"HL7-Disp: '{code}' ({cnt}x)")

            if ccda_rule and c_total > 0 and c_score < ccda_rule.minimum_valid_percent:
                reasons.append(
                    f"C-CDA RxNorm compliance {c_score}% below target {ccda_rule.minimum_valid_percent}%"
                )
                for ex in c_stat.get("unmapped_examples", []):
                    non_std_codes.append(f"C-CDA-Med: {ex}")

            if p_combined >= self.rubric.overall_pass_threshold:
                p_status = ComplianceStatus.PASS
            elif p_combined >= (self.rubric.overall_pass_threshold - 10.0):
                p_status = ComplianceStatus.WARNING
            else:
                p_status = ComplianceStatus.FAIL

            provider_scores.append(
                ProviderScore(
                    provider_id=pid,
                    provider_name=p_name,
                    facility_type=fac_type,
                    ehr_system=ehr,
                    total_records=h_total + c_total,
                    hl7_records=h_total,
                    ccda_records=c_total,
                    hl7_disposition_score=h_score,
                    ccda_rxnorm_score=c_score,
                    combined_p4p_score=p_combined,
                    status=p_status,
                    non_compliant_reasons=reasons,
                    non_standard_codes_detected=non_std_codes,
                )
            )

        # 5. Drift Analysis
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
            total_hl7_evaluated=len(hl7_records),
            total_ccda_evaluated=len(ccda_records),
            overall_p4p_score=overall_score,
            overall_status=overall_status,
            field_scores=field_scores,
            provider_scores=provider_scores,
            drift_alerts=drift_alerts,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
