"""
Unit tests for Module A: Rule Ingestion & In-Memory Parsing.
Compatible with both standard python -m unittest and pytest.
"""

import unittest
from pathlib import Path
from clinical_reconciliation.rules.models import DomainType, ComplianceStatus
from clinical_reconciliation.rules.parser import RuleIngestionEngine


class TestRuleIngestion(unittest.TestCase):

    def test_load_yaml_rubric(self):
        path = Path("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        rubric = RuleIngestionEngine.load_rubric_from_file(path)

        self.assertEqual(rubric.rubric_id, "RUBRIC-ALPHA-2026-Q1")
        self.assertEqual(rubric.plan_id, "PLAN-ALPHA")
        self.assertEqual(rubric.uscdi_version, "v2")
        self.assertEqual(rubric.overall_pass_threshold, 85.0)
        self.assertEqual(len(rubric.field_rules), 2)

        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        self.assertIsNotNone(hl7_rule)
        self.assertEqual(hl7_rule.allowed_codes, ["01", "02", "03", "06", "20"])
        self.assertEqual(hl7_rule.minimum_valid_percent, 90.0)

        ccda_rule = rubric.get_rule_by_domain(DomainType.CCDA_MEDICATION_RXNORM)
        self.assertIsNotNone(ccda_rule)
        self.assertEqual(ccda_rule.minimum_valid_percent, 95.0)

    def test_load_uscdi_spec(self):
        path = Path("synthetic_data/rulesets/uscdi_v3_spec.json")
        spec = RuleIngestionEngine.load_uscdi_spec(path)

        self.assertEqual(spec.version, "v3")
        self.assertEqual(spec.release_year, 2022)
        self.assertTrue(spec.sdoh_required)
        self.assertIn("Medications", spec.mandatory_data_classes)

    def test_parse_legacy_vba_macro_rules(self):
        path = Path("synthetic_data/rulesets/legacy_vba_ruleset_macro_export.json")
        rubric = RuleIngestionEngine.parse_legacy_vba_rules(path)

        self.assertEqual(rubric.plan_id, "LEGACY-ALPHA")
        self.assertEqual(len(rubric.field_rules), 2)
        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        self.assertIsNotNone(hl7_rule)
        self.assertIn("01", hl7_rule.allowed_codes)
        self.assertEqual(hl7_rule.minimum_valid_percent, 90.0)


if __name__ == "__main__":
    unittest.main()
