"""
Unit tests for Module B: HL7 & C-CDA Evaluators and Master Reconciler.
Compatible with both standard python -m unittest and pytest.
"""

import unittest
from pathlib import Path
from clinical_reconciliation.rules.models import DomainType, ComplianceStatus, FieldValidationRule
from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.engine.hl7_evaluator import HL7DispositionEvaluator
from clinical_reconciliation.engine.ccda_evaluator import CCDAMedicationEvaluator
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler


class TestEvaluators(unittest.TestCase):

    def test_hl7_evaluator_valid_and_invalid(self):
        rule = FieldValidationRule(
            field_id="F_HL7",
            field_name="HL7 Disp",
            domain=DomainType.HL7_DISCHARGE_DISPOSITION,
            target_path="PV1-36",
            standard_vocabulary="HL7 0112",
            allowed_codes=["01", "02", "06"],
            minimum_valid_percent=80.0,
            warning_valid_percent=70.0
        )

        records = [
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "01"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "02"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "06"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "99"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": ""}
        ]

        score, p_stats = HL7DispositionEvaluator.evaluate_records(records, rule)
        self.assertEqual(score.total_evaluated, 5)
        self.assertEqual(score.valid_count, 3)
        self.assertEqual(score.invalid_count, 1)
        self.assertEqual(score.missing_count, 1)
        self.assertEqual(score.field_quality_percent, 60.0)
        self.assertEqual(score.status, ComplianceStatus.FAIL)
        self.assertIn("H1", p_stats)
        self.assertEqual(p_stats["H1"]["valid"], 3)

    def test_ccda_evaluator_rxnorm(self):
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("866514", "2.16.840.1.113883.6.88", "RxNorm")
        self.assertTrue(is_valid)
        self.assertEqual(reason, "VALID_RXNORM")

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("HOSP-LOCAL-99", "1.2.3.4", "LocalCatalog")
        self.assertFalse(is_valid)
        self.assertIn("LOCAL_PROPRIETARY_CODE", reason)

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("", "", "")
        self.assertFalse(is_valid)
        self.assertEqual(reason, "MISSING_MEDICATION_CODE")

    def test_full_reconciler_pipeline(self):
        rubric = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        uscdi = RuleIngestionEngine.load_uscdi_spec("synthetic_data/rulesets/uscdi_v2_spec.json")

        hl7_records = [
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "discharge_disposition_code": "01"},
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "discharge_disposition_code": "02"}
        ]
        ccda_records = [
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "medication_code": "866514", "medication_code_system_oid": "2.16.840.1.113883.6.88"}
        ]

        reconciler = ClinicalDataReconciler(rubric=rubric, uscdi_spec=uscdi)
        report = reconciler.reconcile(hl7_records, ccda_records, evaluated_period="2026-01")

        self.assertEqual(report.total_hl7_evaluated, 2)
        self.assertEqual(report.total_ccda_evaluated, 1)
        self.assertEqual(report.overall_p4p_score, 100.0)
        self.assertEqual(report.overall_status, ComplianceStatus.PASS)
        self.assertEqual(len(report.provider_scores), 1)
        self.assertEqual(report.provider_scores[0].status, ComplianceStatus.PASS)


if __name__ == "__main__":
    unittest.main()
