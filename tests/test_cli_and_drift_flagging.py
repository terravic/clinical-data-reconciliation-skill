"""
Unit tests for CLI commands, legacy VBA migration, and provider source flagging.
Compatible with both standard python -m unittest and pytest.
"""

import tempfile
import unittest
from pathlib import Path
from clinical_reconciliation.rules.models import ComplianceStatus, ProviderScore
from clinical_reconciliation.rules.drift import DriftDetector
from clinical_reconciliation.cli import cmd_drift, cmd_generate_sql, cmd_sync_looker, cmd_migrate_vba


class TestCLIAndSourceFlagging(unittest.TestCase):

    def test_flag_non_compliant_sources(self):
        providers = [
            ProviderScore(
                provider_id="P1",
                provider_name="Good Hospital",
                facility_type="Hospital",
                ehr_system="Epic",
                total_records=100,
                hl7_records=50,
                ccda_records=50,
                hl7_disposition_score=98.0,
                ccda_rxnorm_score=96.0,
                combined_p4p_score=97.0,
                status=ComplianceStatus.PASS
            ),
            ProviderScore(
                provider_id="P2",
                provider_name="Failing Hospital",
                facility_type="Hospital",
                ehr_system="Custom EHR",
                total_records=100,
                hl7_records=50,
                ccda_records=50,
                hl7_disposition_score=60.0,
                ccda_rxnorm_score=50.0,
                combined_p4p_score=55.0,
                status=ComplianceStatus.FAIL,
                non_compliant_reasons=["HL7 below threshold", "CCDA below threshold"],
                non_standard_codes_detected=["LOCAL_CODE_1", "DISCH_TEXT"]
            )
        ]

        flagged = DriftDetector.flag_non_compliant_sources(providers, overall_threshold=85.0)
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["provider_id"], "P2")
        self.assertEqual(flagged[0]["remediation_priority"], "URGENT")

    def test_cli_generate_sql_and_looker_and_vba(self):
        class Args:
            pass

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            # Test SQL generation CLI
            sql_args = Args()
            sql_args.rubric = "synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml"
            sql_args.project_id = "test-gcp-dw"
            sql_args.dataset_silver = "silver_ds"
            sql_args.dataset_gold = "gold_ds"
            sql_args.period = "2026-01"
            sql_args.unversioned = False
            sql_args.out_file = str(tmp_path / "gold_view.sql")
            cmd_generate_sql(sql_args)
            self.assertTrue((tmp_path / "gold_view.sql").exists())

            # Test Looker sync CLI
            looker_args = Args()
            looker_args.rubric = "synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml"
            looker_args.project_id = "test-gcp-dw"
            looker_args.dataset_gold = "gold_ds"
            looker_args.connection = "conn_bigquery"
            looker_args.period = "2026-01"
            looker_args.out_dir = str(tmp_path / "looker")
            cmd_sync_looker(looker_args)
            self.assertTrue((tmp_path / "looker" / "clinical_quality_scores.view.lkml").exists())
            self.assertTrue((tmp_path / "looker" / "clinical_data_reconciliation.model.lkml").exists())

            # Test VBA Migration CLI
            vba_args = Args()
            vba_args.legacy_file = "synthetic_data/rulesets/legacy_vba_ruleset_macro_export.json"
            vba_args.out_file = str(tmp_path / "migrated_rubric.yaml")
            cmd_migrate_vba(vba_args)
            self.assertTrue((tmp_path / "migrated_rubric.yaml").exists())


if __name__ == "__main__":
    unittest.main()
