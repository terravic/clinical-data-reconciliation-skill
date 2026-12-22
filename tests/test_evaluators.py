"""
Unit tests for Module B: HL7 & C-CDA Evaluators and Master Reconciler.
Compatible with both standard python -m unittest and pytest.
"""

import unittest
from pathlib import Path
from clinical_reconciliation.rules.models import (
    ComplianceStatus,
    DomainType,
    FieldValidationRule,
    HealthPlanRubric,
)
from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.engine._common import build_field_score
from clinical_reconciliation.engine.hl7_evaluator import HL7DispositionEvaluator
from clinical_reconciliation.engine.ccda_evaluator import CCDAMedicationEvaluator
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = REPO_ROOT / "synthetic_data"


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
            warning_valid_percent=70.0,
        )

        records = [
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "01"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "02"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "06"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": "99"},
            {"facility_id": "H1", "facility_name": "Hospital 1", "discharge_disposition_code": ""},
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
        # Missing placeholder must not pollute unapproved-code remediation note
        unapproved_note = next(n for n in score.remediation_notes if "unapproved or legacy" in n)
        self.assertNotIn("[BLANK/MISSING]", unapproved_note)

        # Numeric counts in build_field_score must be keyword-only to prevent transposition bugs
        with self.assertRaises(TypeError):
            build_field_score(rule, DomainType.HL7_DISCHARGE_DISPOSITION, 5, 3, 1, 1)

    def test_ccda_evaluator_rxnorm(self):
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("866514", "2.16.840.1.113883.6.88", "RxNorm")
        self.assertTrue(is_valid)
        self.assertEqual(reason, "VALID_RXNORM")

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("HOSP-LOCAL-99", "1.2.3.4", "LocalCatalog")
        self.assertFalse(is_valid)
        self.assertIn("LOCAL_PROPRIETARY_CODE", reason)

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("MED_CATALOG_4402", "1.2.3.4", "LocalCatalog")
        self.assertFalse(is_valid)
        self.assertIn("LOCAL_PROPRIETARY_CODE", reason)

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("", "", "")
        self.assertFalse(is_valid)
        self.assertEqual(reason, "MISSING_MEDICATION_CODE")

    def test_ccda_evaluator_adversarial_oid_unicode_and_zero_handling(self):
        # Explicit non-RxNorm OID must fail closed even when system name claims RxNorm
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("387517", "2.16.840.1.113883.6.96", "RxNorm")
        self.assertFalse(is_valid)
        self.assertIn("NON_RXNORM_CODE_SYSTEM", reason)

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("387517", "2.16.840.1.113883.6.96", "SNOMED-CT")
        self.assertFalse(is_valid)
        self.assertIn("NON_RXNORM_CODE_SYSTEM", reason)

        # Spoofed OID containing RXNORM_OID as a prefix must be rejected
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("866514", "2.16.840.1.113883.6.88.999", "")
        self.assertFalse(is_valid)
        self.assertIn("NON_RXNORM_CODE_SYSTEM", reason)

        # Arabic-Indic Unicode digits must be rejected
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("١٢٣٤٥", "", "")
        self.assertFalse(is_valid)
        self.assertIn("INVALID_RXCUI_FORMAT", reason)

        # Valid 2-digit RxCUI accepted; "0" rejected as invalid (not valid and not missing)
        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm("44", "", "")
        self.assertTrue(is_valid)
        self.assertEqual(reason, "NUMERIC_CODE_WITHOUT_EXPLICIT_OID")

        is_valid, reason = CCDAMedicationEvaluator.is_valid_rxnorm(0, "2.16.840.1.113883.6.88", "RxNorm")
        self.assertFalse(is_valid)
        self.assertIn("INVALID_RXCUI_FORMAT", reason)

        # Lowercase "null" is treated as missing; integer 0 is counted as invalid (not missing);
        # facility_id=None maps to UNKNOWN_FACILITY; duplicate unmapped examples deduplicated;
        # [BLANK/MISSING] excluded from proprietary codes remediation note.
        rule = FieldValidationRule(
            field_id="F_CCDA",
            field_name="C-CDA Meds",
            domain=DomainType.CCDA_MEDICATION_RXNORM,
            target_path="Medications",
            standard_vocabulary="RxNorm",
        )
        records = [
            {"facility_id": None, "medication_code": "null"},
            {"facility_id": None, "medication_code": 0, "medication_display_name": "ZeroDrug"},
            {"facility_id": "H1", "medication_code": "LOCAL_DRUG_1", "medication_display_name": "Drug A"},
            {"facility_id": "H1", "medication_code": "LOCAL_DRUG_1", "medication_display_name": "Drug A"},
        ]
        score, p_stats = CCDAMedicationEvaluator.evaluate_records(records, rule)
        self.assertIn("UNKNOWN_FACILITY", p_stats)
        self.assertNotIn("None", p_stats)
        self.assertEqual(score.missing_count, 1)
        self.assertEqual(score.invalid_count, 3)
        self.assertEqual(len(p_stats["H1"]["unmapped_examples"]), 1)
        prop_note = next(n for n in score.remediation_notes if "non-RxNorm proprietary codes" in n)
        self.assertNotIn("[BLANK/MISSING]", prop_note)

    def test_full_reconciler_pipeline(self):
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        uscdi = RuleIngestionEngine.load_uscdi_spec(SYNTHETIC_DIR / "rulesets" / "uscdi_v2_spec.json")

        hl7_records = [
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "discharge_disposition_code": "01"},
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "discharge_disposition_code": "02"},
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

    def test_reconciler_single_domain_zero_weights_and_scoring_weights(self):
        # Single-domain: 100% HL7, 0 C-CDA -> both provider and overall score must be 100.0% PASS
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        hl7_only = [
            {"facility_id": "H1", "facility_name": "Hosp 1", "ehr_vendor": "Epic", "discharge_disposition_code": "01"},
        ]
        report = ClinicalDataReconciler(rubric=rubric).reconcile(hl7_only, [], evaluated_period="2026-01")
        self.assertEqual(report.overall_p4p_score, 100.0)
        self.assertEqual(report.overall_status, ComplianceStatus.PASS)
        self.assertEqual(report.provider_scores[0].combined_p4p_score, 100.0)
        self.assertEqual(report.provider_scores[0].status, ComplianceStatus.PASS)

        # Explicit scoring_weights (0.2 / 0.8) override rule.weight (1.0 / 1.0)
        weighted_rubric = HealthPlanRubric(
            rubric_id="R-W",
            plan_id="P-W",
            plan_name="Weighted Plan",
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v2",
            overall_pass_threshold=85.0,
            scoring_weights={"F_HL7": 0.2, "F_CCDA": 0.8},
            field_rules=[
                FieldValidationRule("F_HL7", "HL7", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", ["01"], weight=1.0),
                FieldValidationRule("F_CCDA", "CCDA", DomainType.CCDA_MEDICATION_RXNORM, "Med", "RxNorm", weight=1.0),
            ],
        )
        hl7_recs = [{"facility_id": "H1", "discharge_disposition_code": "01"}]  # 100%
        ccda_recs = [{"facility_id": "H1", "medication_code": "LOCAL_X"}]  # 0%
        w_report = ClinicalDataReconciler(rubric=weighted_rubric).reconcile(hl7_recs, ccda_recs)
        self.assertEqual(w_report.overall_p4p_score, 20.0)
        self.assertEqual(w_report.provider_scores[0].combined_p4p_score, 20.0)

        # Zero weights on all rules must not raise ZeroDivisionError
        zero_rubric = HealthPlanRubric(
            rubric_id="R-ZERO",
            plan_id="P-ZERO",
            plan_name="Zero Plan",
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v2",
            scoring_weights={"F_HL7": 0.0, "F_CCDA": 0.0},
            field_rules=[
                FieldValidationRule("F_HL7", "HL7", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", ["01"], weight=0.0),
                FieldValidationRule("F_CCDA", "CCDA", DomainType.CCDA_MEDICATION_RXNORM, "Med", "RxNorm", weight=0.0),
            ],
        )
        z_report = ClinicalDataReconciler(rubric=zero_rubric).reconcile(hl7_recs, ccda_recs)
        self.assertEqual(z_report.overall_p4p_score, 0.0)
        self.assertEqual(z_report.provider_scores[0].combined_p4p_score, 0.0)

    def test_reconciler_warning_threshold_float_parity_and_unevaluated_domain_count(self):
        # 64.4 - 10.0 is 54.400000000000006 in IEEE 754; rounding to 4 decimals keeps parity with BigQuery SQL
        hl7_only_rubric = HealthPlanRubric(
            rubric_id="R-FLOAT",
            plan_id="P-FLOAT",
            plan_name="Float Parity Plan",
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v2",
            overall_pass_threshold=64.4,
            field_rules=[
                FieldValidationRule("F_HL7", "HL7", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", ["01"]),
            ],
        )
        # 68 valid out of 125 = 54.40%
        hl7_recs = [{"facility_id": "H1", "discharge_disposition_code": "01"}] * 68 + [
            {"facility_id": "H1", "discharge_disposition_code": "99"}
        ] * 57
        # C-CDA records passed when rubric has no C-CDA rule must report total_ccda_evaluated == 0
        ccda_recs = [{"facility_id": "H1", "medication_code": "866514"}]
        report = ClinicalDataReconciler(rubric=hl7_only_rubric).reconcile(hl7_recs, ccda_recs)
        self.assertEqual(report.overall_p4p_score, 54.4)
        self.assertEqual(report.overall_status, ComplianceStatus.WARNING)
        self.assertEqual(report.provider_scores[0].status, ComplianceStatus.WARNING)
        self.assertEqual(report.total_hl7_evaluated, 125)
        self.assertEqual(report.total_ccda_evaluated, 0)


if __name__ == "__main__":
    unittest.main()
