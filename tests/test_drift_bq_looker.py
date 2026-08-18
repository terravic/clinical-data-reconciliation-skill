"""
Unit tests for Drift Detection (Module C), BigQuery SQL Generation (Module B/D), Looker Sync (Module E).
Compatible with both standard python -m unittest and pytest.
"""

import tempfile
import unittest
from pathlib import Path
from clinical_reconciliation.rules.models import DriftSeverity, DriftType
from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.rules.drift import DriftDetector
from clinical_reconciliation.bigquery.sql_generator import BigQuerySQLGenerator
from clinical_reconciliation.bigquery.view_updater import BigQueryViewUpdater
from clinical_reconciliation.bigquery.version_matrix import VersionMatrixManager, VersionMatrixEntry
from clinical_reconciliation.visualization.looker_sync import LookerSemanticLayerSync
from clinical_reconciliation.visualization.scorecard import ScorecardGenerator
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler


class TestDriftAndBigQueryAndLooker(unittest.TestCase):

    def test_drift_detection_between_rubrics(self):
        r1 = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        r2 = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p_v2_updated.yaml")

        alerts = DriftDetector.compare_rubrics(r1, r2)
        self.assertGreaterEqual(len(alerts), 3)

        types = [a.drift_type for a in alerts]
        self.assertIn(DriftType.REGULATORY_VERSION_BUMP, types)
        self.assertIn(DriftType.CODE_SET_CHANGED, types)
        self.assertIn(DriftType.THRESHOLD_CHANGED, types)

    def test_bigquery_sql_generation(self):
        rubric = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        sql_gen = BigQuerySQLGenerator(project_id="test-proj")

        hl7_sql = sql_gen.generate_hl7_validation_sql(rubric)
        self.assertIn("test-proj.clinical_silver.hl7_messages_parsed", hl7_sql)
        self.assertIn("'01', '02', '03', '06', '20'", hl7_sql)

        ccda_sql = sql_gen.generate_ccda_validation_sql(rubric)
        self.assertIn("2.16.840.1.113883.6.88", ccda_sql)
        self.assertIn("rxnorm_standardization_percent", ccda_sql)

        gold_sql = sql_gen.generate_gold_scoring_sql(rubric)
        self.assertIn("combined_p4p_score", gold_sql)

    def test_view_updater_ddl(self):
        rubric = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        updater = BigQueryViewUpdater(project_id="test-proj")
        ddl = updater.generate_gold_view_ddl(rubric, transaction_month="2026-01")

        self.assertIn("CREATE OR REPLACE VIEW `test-proj.clinical_gold.v_gold_quality_scores_plan_alpha_2026_01`", ddl)
        self.assertIn("OPTIONS(", ddl)

    def test_version_matrix(self):
        matrix = VersionMatrixManager()
        entry = VersionMatrixEntry(
            plan_id="PLAN-ALPHA",
            plan_name="Plan Alpha",
            transaction_month="2026-01",
            rubric_id="RUBRIC-ALPHA-2026-Q1",
            rubric_version="1.0",
            uscdi_version="v2",
            gold_view_name="v_gold_scores_2026_01",
            overall_pass_threshold=85.0,
            effective_start="2026-01-01"
        )
        matrix.register_entry(entry)
        fetched = matrix.get_entry("PLAN-ALPHA", "2026-01")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.rubric_id, "RUBRIC-ALPHA-2026-Q1")

    def test_looker_semantic_layer_sync(self):
        rubric = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        sync = LookerSemanticLayerSync(connection_name="bq_clinical")
        view_lkml = sync.generate_lookml_view(rubric)
        model_lkml = sync.generate_lookml_model()

        self.assertIn("view: clinical_quality_scores", view_lkml)
        self.assertIn("dimension: combined_p4p_score", view_lkml)
        self.assertIn("measure: count_passing_facilities", view_lkml)
        self.assertIn("explore: clinical_quality_scores", model_lkml)

    def test_scorecard_multi_format_export(self):
        rubric = RuleIngestionEngine.load_rubric_from_file("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
        reconciler = ClinicalDataReconciler(rubric=rubric)
        report = reconciler.reconcile([], [], evaluated_period="2026-01")

        with tempfile.TemporaryDirectory() as tmp_dir:
            scorecard = ScorecardGenerator(report)
            saved = scorecard.save_all(tmp_dir)

            self.assertTrue(Path(saved["json"]).exists())
            self.assertTrue(Path(saved["csv"]).exists())
            self.assertTrue(Path(saved["markdown"]).exists())
            self.assertTrue(Path(saved["html"]).exists())

            md_content = Path(saved["markdown"]).read_text()
            self.assertIn("# Clinical Data Quality & P4P Reconciliation Scorecard", md_content)


if __name__ == "__main__":
    unittest.main()
