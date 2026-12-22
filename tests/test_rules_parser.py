"""
Unit tests for Module A: Rule Ingestion & In-Memory Parsing.
Compatible with both standard python -m unittest and pytest.
"""

import json
import tempfile
import unittest
from pathlib import Path

from clinical_reconciliation.rules.models import DomainType
from clinical_reconciliation.rules.parser import RuleIngestionEngine

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = REPO_ROOT / "synthetic_data"


class TestRuleIngestion(unittest.TestCase):

    def test_load_yaml_rubric(self):
        path = SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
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
        path = SYNTHETIC_DIR / "rulesets" / "uscdi_v3_spec.json"
        spec = RuleIngestionEngine.load_uscdi_spec(path)

        self.assertEqual(spec.version, "v3")
        self.assertEqual(spec.release_year, 2022)
        self.assertTrue(spec.sdoh_required)
        self.assertIn("Medications", spec.mandatory_data_classes)

    def test_parse_legacy_vba_macro_rules(self):
        path = SYNTHETIC_DIR / "rulesets" / "legacy_vba_ruleset_macro_export.json"
        rubric = RuleIngestionEngine.parse_legacy_vba_rules(path)

        self.assertEqual(rubric.plan_id, "LEGACY-ALPHA")
        self.assertEqual(len(rubric.field_rules), 2)
        hl7_rule = rubric.get_rule_by_domain(DomainType.HL7_DISCHARGE_DISPOSITION)
        self.assertIsNotNone(hl7_rule)
        self.assertIn("01", hl7_rule.allowed_codes)
        self.assertEqual(hl7_rule.minimum_valid_percent, 90.0)

    def test_vba_formula_regex_ignores_non_match_literals(self):
        payload = {
            "macro_workbook_name": "Test.xlsm",
            "plan_id": "VBA-TEST",
            "legacy_rules": [
                {
                    "target_column": "PV1_36_DISPOSITION",
                    "field_name": "HL7 Discharge Disposition",
                    "vba_formula": '=IF(AND(A2="HL7", ISNUMBER(MATCH(M2, {"01","02","03"}, 0))), 1, 0)',
                    "approved_code_list": [],
                    "pass_threshold_percent": 90.0,
                    "warning_valid_percent": 82.0,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            vba_path = Path(tmp_dir) / "vba.json"
            vba_path.write_text(json.dumps(payload), encoding="utf-8-sig")
            rubric = RuleIngestionEngine.parse_legacy_vba_rules(vba_path)
            self.assertEqual(rubric.field_rules[0].allowed_codes, ["01", "02", "03"])
            self.assertNotIn("HL7", rubric.field_rules[0].allowed_codes)
            self.assertEqual(rubric.field_rules[0].warning_valid_percent, 82.0)

        # Nested function calls inside MATCH(...) must still extract the array literal
        nested_payload = {
            **payload,
            "legacy_rules": [
                {
                    **payload["legacy_rules"][0],
                    "vba_formula": '=IF(ISNUMBER(MATCH(TRIM(UPPER(M2)), {"01","06","20"}, 0)), 1, 0)',
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            vba_path = Path(tmp_dir) / "vba_nested.json"
            vba_path.write_text(json.dumps(nested_payload), encoding="utf-8")
            rubric = RuleIngestionEngine.parse_legacy_vba_rules(vba_path)
            self.assertEqual(rubric.field_rules[0].allowed_codes, ["01", "06", "20"])

    def test_parser_rejects_non_finite_bool_negative_vba_weight_and_empty_paths(self):
        for bad_num in (float("nan"), float("inf"), float("-inf"), True, False, 10**400, -(10**400)):
            with self.assertRaises(ValueError):
                RuleIngestionEngine.parse_rubric_dict({"overall_pass_threshold": bad_num})
            with self.assertRaises(ValueError):
                RuleIngestionEngine.parse_rubric_dict(
                    {"field_rules": [{"field_id": "F1", "domain": "hl7_discharge_disposition", "weight": bad_num}]}
                )
            with self.assertRaises(ValueError):
                RuleIngestionEngine.parse_rubric_dict({"scoring_weights": {"F1": bad_num}})

        with self.assertRaisesRegex(ValueError, r"in field 'F_NEG'"):
            RuleIngestionEngine.parse_rubric_dict(
                {"field_rules": [{"field_id": "F_NEG", "domain": "hl7_discharge_disposition", "weight": -0.5}]}
            )

        with self.assertRaises(ValueError):
            RuleIngestionEngine.parse_rubric_dict({"scoring_weights": {"F1": None}})

        with self.assertRaises(ValueError):
            RuleIngestionEngine.load_rubric_from_file("")
        with self.assertRaises(ValueError):
            RuleIngestionEngine.load_uscdi_spec("   ")

        with tempfile.TemporaryDirectory() as tmp_dir:
            vba_path = Path(tmp_dir) / "neg_weight.json"
            vba_path.write_text(
                json.dumps(
                    {
                        "plan_id": "VBA-NEG",
                        "legacy_rules": [
                            {"target_column": "PV1_36", "approved_code_list": ["01"], "weight": -0.5}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, r"in legacy rule #1"):
                RuleIngestionEngine.parse_legacy_vba_rules(vba_path)

    def test_parser_fails_closed_on_invalid_domain_and_malformed_shapes(self):
        with self.assertRaises(ValueError):
            RuleIngestionEngine.parse_rubric_dict(None)
        with self.assertRaises(ValueError):
            RuleIngestionEngine.parse_rubric_dict(["not", "a", "dict"])
        with self.assertRaises(ValueError):
            RuleIngestionEngine.parse_rubric_dict(
                {"field_rules": [{"field_id": "F1", "domain": "invalid_typo"}]}
            )
        with self.assertRaises(ValueError):
            RuleIngestionEngine.parse_rubric_dict(
                {"field_rules": [{"field_id": "F1", "domain": "hl7_discharge_disposition", "required": "maybe"}]}
            )

        # String "false" parses to False, null collections default safely
        rubric = RuleIngestionEngine.parse_rubric_dict(
            {
                "rubric_id": "R-NULLS",
                "scoring_weights": None,
                "metadata": None,
                "field_rules": [
                    {
                        "field_id": "F1",
                        "domain": "hl7_discharge_disposition",
                        "allowed_codes": None,
                        "code_descriptions": None,
                        "required": "false",
                        "weight": 0.0,
                    }
                ],
            }
        )
        self.assertFalse(rubric.field_rules[0].required)
        self.assertEqual(rubric.field_rules[0].allowed_codes, [])
        self.assertEqual(rubric.scoring_weights["F1"], 0.0)

    def test_bom_and_uppercase_suffix_loading(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            yaml_path = tmp_path / "RUBRIC.YAML"
            yaml_path.write_bytes(
                b"\xef\xbb\xbf"
                b"rubric_id: R-BOM\nplan_id: P-BOM\nfield_rules:\n"
                b"  - field_id: F1\n    domain: hl7_discharge_disposition\n    allowed_codes: ['01']\n"
            )
            rubric = RuleIngestionEngine.load_rubric_from_file(yaml_path)
            self.assertEqual(rubric.rubric_id, "R-BOM")

            uscdi_path = tmp_path / "USCDI.JSON"
            uscdi_path.write_bytes(
                b"\xef\xbb\xbf"
                + json.dumps({"version": "v3", "release_year": 2022, "sdoh_required": "false"}).encode("utf-8")
            )
            spec = RuleIngestionEngine.load_uscdi_spec(uscdi_path)
            self.assertFalse(spec.sdoh_required)

            bad_uscdi = tmp_path / "BAD.JSON"
            bad_uscdi.write_text('["not-an-object"]', encoding="utf-8")
            with self.assertRaises(ValueError):
                RuleIngestionEngine.load_uscdi_spec(bad_uscdi)


if __name__ == "__main__":
    unittest.main()
