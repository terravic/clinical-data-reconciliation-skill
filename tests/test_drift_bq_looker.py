"""
Unit tests for Drift Detection (Module C), BigQuery SQL Generation (Module B/D), Looker Sync (Module E).
Compatible with both standard python -m unittest and pytest.
"""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from clinical_reconciliation.rules.models import (
    ComplianceStatus,
    DomainType,
    DriftType,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    ReconciliationReport,
    USCDISpecification,
)
from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.rules.drift import DriftDetector
from clinical_reconciliation.bigquery.sql_generator import BigQuerySQLGenerator
from clinical_reconciliation.bigquery.view_updater import BigQueryViewUpdater
from clinical_reconciliation.bigquery.version_matrix import VersionMatrixManager, VersionMatrixEntry
from clinical_reconciliation.visualization.looker_sync import LookerSemanticLayerSync
from clinical_reconciliation.visualization.scorecard import ScorecardGenerator
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = REPO_ROOT / "synthetic_data"


class TestDriftAndBigQueryAndLooker(unittest.TestCase):

    def test_drift_detection_between_rubrics(self):
        r1 = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        r2 = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p_v2_updated.yaml"
        )

        alerts = DriftDetector.compare_rubrics(r1, r2)
        self.assertGreaterEqual(len(alerts), 4)

        types = [a.drift_type for a in alerts]
        self.assertIn(DriftType.REGULATORY_VERSION_BUMP, types)
        self.assertIn(DriftType.CODE_SET_CHANGED, types)
        self.assertIn(DriftType.THRESHOLD_CHANGED, types)
        self.assertIn(DriftType.WEIGHTING_ADJUSTED, types)

        # Deterministic sorted code list order in description
        code_alert = next(a for a in alerts if a.drift_type == DriftType.CODE_SET_CHANGED)
        self.assertIn("Added: ['50', '51']", code_alert.description)

    def test_drift_effective_weight_only_detection(self):
        base_rule = FieldValidationRule(
            field_id="F_HL7",
            field_name="HL7 Disp",
            domain=DomainType.HL7_DISCHARGE_DISPOSITION,
            target_path="PV1-36",
            standard_vocabulary="HL7 Table 0112",
            allowed_codes=["01"],
            weight=0.5,
        )
        changed_raw_weight_rule = FieldValidationRule(**{**base_rule.__dict__, "weight": 0.9})

        # Shadowed by scoring_weights -> effective weight unchanged (0.6 == 0.6), no WEIGHTING_ADJUSTED alert
        old_shadowed = HealthPlanRubric(
            rubric_id="R1",
            plan_id="P1",
            plan_name="Plan",
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v3",
            field_rules=[base_rule],
            scoring_weights={"F_HL7": 0.6},
        )
        new_shadowed = HealthPlanRubric(
            rubric_id="R1",
            plan_id="P1",
            plan_name="Plan",
            version="2.0",
            effective_date="2026-02-01",
            uscdi_version="v3",
            field_rules=[changed_raw_weight_rule],
            scoring_weights={"F_HL7": 0.6},
        )
        shadowed_alerts = DriftDetector.compare_rubrics(old_shadowed, new_shadowed)
        self.assertFalse(any(a.drift_type == DriftType.WEIGHTING_ADJUSTED for a in shadowed_alerts))

        # Without scoring_weights override -> effective weight changes (0.5 -> 0.9), emits WEIGHTING_ADJUSTED
        old_unshadowed = HealthPlanRubric(**{**old_shadowed.__dict__, "scoring_weights": {}})
        new_unshadowed = HealthPlanRubric(**{**new_shadowed.__dict__, "scoring_weights": {}})
        unshadowed_alerts = DriftDetector.compare_rubrics(old_unshadowed, new_unshadowed)
        weight_alerts = [a for a in unshadowed_alerts if a.drift_type == DriftType.WEIGHTING_ADJUSTED]
        self.assertEqual(len(weight_alerts), 1)
        self.assertEqual(weight_alerts[0].previous_value, 0.5)
        self.assertEqual(weight_alerts[0].new_value, 0.9)

    def test_uscdi_drift_case_direction_and_sdoh(self):
        v2_spec = RuleIngestionEngine.load_uscdi_spec(SYNTHETIC_DIR / "rulesets" / "uscdi_v2_spec.json")
        v3_spec = RuleIngestionEngine.load_uscdi_spec(SYNTHETIC_DIR / "rulesets" / "uscdi_v3_spec.json")
        r1 = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        r2 = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p_v2_updated.yaml"
        )

        # Case-insensitive match ("V2" vs "v2") and equivalent numeric versions ("3", "v3.0") emit zero version drift
        r1_upper = HealthPlanRubric(**{**r1.__dict__, "uscdi_version": "V2"})
        self.assertEqual(DriftDetector.check_regulatory_uscdi_drift(r1_upper, v2_spec), [])
        for equiv_ver in ("2", "v2.0", "USCDI v2"):
            r1_equiv = HealthPlanRubric(**{**r1.__dict__, "uscdi_version": equiv_ver})
            self.assertEqual(DriftDetector.check_regulatory_uscdi_drift(r1_equiv, v2_spec), [])

        # Rubric ahead of target spec (v3 vs v2) is not flagged as a compliance gap
        self.assertEqual(DriftDetector.check_regulatory_uscdi_drift(r2, v2_spec), [])

        # v3 spec with sdoh_required=True flags missing SDOH rule even when versions match
        alerts_v3 = DriftDetector.check_regulatory_uscdi_drift(r2, v3_spec)
        self.assertTrue(any(a.affected_field_id == "USCDI_SDOH" for a in alerts_v3))

    def test_bigquery_sql_generation_and_parity(self):
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p_v2_updated.yaml"
        )
        sql_gen = BigQuerySQLGenerator(project_id="test-proj")

        hl7_sql = sql_gen.generate_hl7_validation_sql(rubric)
        self.assertIn("test-proj.clinical_silver.hl7_messages_parsed", hl7_sql)
        self.assertIn("'01', '02', '03', '06', '20', '50', '51'", hl7_sql)
        # Uses rule.warning_valid_percent (82.0) on rounded percentage
        self.assertIn("WHEN hl7_quality_percent >= 82.0 THEN 'WARNING'", hl7_sql)

        ccda_sql = sql_gen.generate_ccda_validation_sql(rubric)
        self.assertIn("2.16.840.1.113883.6.88", ccda_sql)
        self.assertIn("MED_CATALOG", ccda_sql)
        self.assertIn("^[1-9][0-9]{0,7}$", ccda_sql)
        # Uses rule.warning_valid_percent (90.0), NOT min_pct - 10 (88.0)
        self.assertIn("WHEN rxnorm_standardization_percent >= 90.0 THEN 'WARNING'", ccda_sql)
        # OID-authoritative CASE must be present (no unconditional numeric bypass)
        self.assertIn("WHEN medication_code_system_oid IS NOT NULL", ccda_sql)
        self.assertNotIn("^[0-9]{3,8}$", ccda_sql)

        gold_sql = sql_gen.generate_gold_scoring_sql(rubric)
        self.assertIn("combined_p4p_score", gold_sql)
        self.assertIn("MED_CATALOG", gold_sql)
        self.assertIn("^[1-9][0-9]{0,7}$", gold_sql)
        # Uses scoring_weights (0.4 / 0.6) and single-domain CASE weight re-normalization
        self.assertIn("h.hl7_score * 0.4", gold_sql)
        self.assertIn("c.ccda_score * 0.6", gold_sql)
        self.assertIn("WHEN COALESCE(h.hl7_record_count, 0) > 0 THEN 0.4", gold_sql)

    def test_bigquery_sql_empty_allowed_codes_and_sanitization(self):
        rubric = HealthPlanRubric(
            rubric_id="R'1",
            plan_id="PLAN.Alpha 1/2",
            plan_name='Plan "Evil"\nDROP TABLE x',
            version="2.0-rc.1",
            effective_date="2026-01-01",
            uscdi_version="v3.1",
            field_rules=[
                FieldValidationRule("F_HL7", "HL7", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", allowed_codes=[]),
            ],
        )
        sql_gen = BigQuerySQLGenerator(project_id="test-proj")
        hl7_sql = sql_gen.generate_hl7_validation_sql(rubric)
        self.assertNotIn("IN ()", hl7_sql)
        self.assertIn("WHEN FALSE THEN 'VALID'", hl7_sql)

        # Lowercase codes with quotes are uppercased and SQL-escaped
        rubric.field_rules[0].allowed_codes = ["ab'c"]
        hl7_sql_esc = sql_gen.generate_hl7_validation_sql(rubric)
        self.assertIn("IN ('AB\\'C')", hl7_sql_esc)

        # Invalid identifiers, explicit empty overrides, non-finite numbers, and periods fail closed
        with self.assertRaises(ValueError):
            BigQuerySQLGenerator(project_id="bad`proj;DROP")
        with self.assertRaises(ValueError):
            sql_gen.generate_hl7_validation_sql(rubric, table_name="bad;table")
        with self.assertRaises(ValueError):
            sql_gen.generate_hl7_validation_sql(rubric, transaction_month="2026-01' OR '1'='1")

        # DDL escapes double-quoted description, sanitizes labels and comments
        updater = BigQueryViewUpdater(project_id="test-proj")
        ddl = updater.generate_gold_view_ddl(rubric, transaction_month="2026-05")
        self.assertIn('("plan_id", "plan_alpha_1_2")', ddl)
        self.assertIn('("uscdi_version", "v3_1")', ddl)
        self.assertIn('\\"Evil\\"', ddl)
        self.assertNotIn('\nDROP TABLE x', ddl)

        with self.assertRaises(ValueError):
            updater.generate_gold_view_ddl(rubric, view_name="", transaction_month="2026-05")

        nan_rubric = HealthPlanRubric(**{**rubric.__dict__, "overall_pass_threshold": float("nan")})
        with self.assertRaises(ValueError):
            sql_gen.generate_gold_scoring_sql(nan_rubric)

    def test_view_updater_ddl(self):
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        updater = BigQueryViewUpdater(project_id="test-proj")
        ddl = updater.generate_gold_view_ddl(rubric, transaction_month="2026-01")

        self.assertIn("CREATE OR REPLACE VIEW `test-proj.clinical_gold.v_gold_quality_scores_plan_alpha_2026_01`", ddl)
        self.assertIn("OPTIONS(", ddl)

    def test_version_matrix_persistence_and_error_handling(self):
        entry = VersionMatrixEntry(
            plan_id="PLAN-ALPHA",
            plan_name="Plan Alpha",
            transaction_month="2026-01",
            rubric_id="RUBRIC-ALPHA-2026-Q1",
            rubric_version="1.0",
            uscdi_version="v2",
            gold_view_name="v_gold_scores_2026_01",
            overall_pass_threshold=85.0,
            effective_start="2026-01-01",
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            # Uppercase .YAML persists as YAML (not JSON) and reloads cleanly
            yaml_path = Path(tmp_dir) / "matrix.YAML"
            matrix = VersionMatrixManager(storage_path=str(yaml_path))
            matrix.register_entry(entry)
            raw_text = yaml_path.read_text(encoding="utf-8")
            self.assertFalse(raw_text.lstrip().startswith("["))

            reloaded = VersionMatrixManager(storage_path=str(yaml_path))
            fetched = reloaded.get_entry("PLAN-ALPHA", "2026-01")
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched.rubric_id, "RUBRIC-ALPHA-2026-Q1")

            # Corrupt non-list file raises descriptive ValueError
            corrupt_path = Path(tmp_dir) / "corrupt.json"
            corrupt_path.write_text('{"not": "a list"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                VersionMatrixManager(storage_path=str(corrupt_path))

            # Explicit empty storage_path fails closed; empty plan_id filter returns [] (not all)
            with self.assertRaises(ValueError):
                VersionMatrixManager(storage_path="")
            self.assertEqual(reloaded.list_entries(plan_id=""), [])

            # Atomic save leaves no leftover .tmp files
            self.assertEqual(list(Path(tmp_dir).glob("*.tmp")), [])

            # Failed save rolls back in-memory state; deleting file and calling load() clears cache
            entry2 = VersionMatrixEntry(
                plan_id="PLAN-BETA",
                plan_name="Plan Beta",
                transaction_month="2026-02",
                rubric_id="RUBRIC-BETA",
                rubric_version="1.0",
                uscdi_version="v3",
                gold_view_name="v_gold_beta",
                overall_pass_threshold=90.0,
                effective_start="2026-02-01",
            )
            with mock.patch.object(reloaded, "save", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    reloaded.register_entry(entry2)
            self.assertIsNone(reloaded.get_entry("PLAN-BETA", "2026-02"))

            yaml_path.unlink()
            reloaded.load()
            self.assertEqual(reloaded.entries, [])

    def test_looker_semantic_layer_sync(self):
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        sync = LookerSemanticLayerSync(connection_name="bq_clinical")
        view_lkml = sync.generate_lookml_view(rubric, transaction_month="2026-05")
        unversioned_lkml = sync.generate_lookml_view(rubric, transaction_month="2026-05", is_versioned=False)
        model_lkml = sync.generate_lookml_model(model_name="custom_model", transaction_month="2026-05")

        self.assertIn("view: clinical_quality_scores", view_lkml)
        self.assertIn("v_gold_quality_scores_plan_alpha_2026_05", view_lkml)
        self.assertIn("v_gold_clinical_quality_scores_plan_alpha_current", unversioned_lkml)
        self.assertIn("dimension: combined_p4p_score", view_lkml)
        self.assertIn("measure: count_passing_facilities", view_lkml)
        self.assertIn("explore: clinical_quality_scores", model_lkml)
        self.assertIn("LookML Model: custom_model", model_lkml)
        self.assertIn('filters: [clinical_quality_scores.transaction_month: "2026-05"]', model_lkml)

        with self.assertRaises(ValueError):
            LookerSemanticLayerSync(connection_name='bad"\ninject')
        with self.assertRaises(ValueError):
            sync.generate_lookml_view(rubric, gold_view_name="")

    def test_scorecard_multi_format_export_csv_newlines_traversal_and_md_escape(self):
        rubric = RuleIngestionEngine.load_rubric_from_file(
            SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        )
        hl7 = [
            {"facility_id": "H1", "facility_name": "St | Jude\nNorth", "ehr_vendor": "Epic|Cloud", "discharge_disposition_code": "01"}
        ]
        reconciler = ClinicalDataReconciler(rubric=rubric)
        report = reconciler.reconcile(hl7, [], evaluated_period="2026-01")

        with tempfile.TemporaryDirectory() as tmp_dir:
            scorecard = ScorecardGenerator(report, rubric=rubric)
            saved = scorecard.save_all(tmp_dir)

            self.assertTrue(Path(saved["json"]).exists())
            self.assertTrue(Path(saved["csv"]).exists())
            self.assertTrue(Path(saved["markdown"]).exists())
            self.assertTrue(Path(saved["html"]).exists())

            # Raw CSV bytes must use single CRLF (never double \r\r\n)
            csv_bytes = Path(saved["csv"]).read_bytes()
            self.assertIn(b"\r\n", csv_bytes)
            self.assertNotIn(b"\r\r\n", csv_bytes)

            # Markdown table cells escape pipes and flatten newlines
            md_content = Path(saved["markdown"]).read_text(encoding="utf-8")
            self.assertIn("# Clinical Data Quality & P4P Reconciliation Scorecard", md_content)
            self.assertIn("St \\| Jude North", md_content)
            self.assertIn("Epic\\|Cloud", md_content)

            # Path traversal base_name rejected
            with self.assertRaises(ValueError):
                scorecard.save_all(tmp_dir, base_name="../pwn")
            with self.assertRaises(ValueError):
                scorecard.save_all(tmp_dir, base_name="/tmp/evil")

    def test_scorecard_csv_neutralizes_formula_injection(self):
        report = ReconciliationReport(
            report_id="REC-CSV",
            rubric_id="R-CSV",
            plan_name="Plan CSV",
            rubric_version="1.0",
            uscdi_version="v3",
            evaluated_period="2026-01",
            total_hl7_evaluated=1,
            total_ccda_evaluated=0,
            overall_p4p_score=50.0,
            overall_status=ComplianceStatus.FAIL,
            provider_scores=[
                ProviderScore(
                    provider_id='=HYPERLINK("https://evil.example","Click")',
                    provider_name="  +1+1",
                    facility_type="\tHospital",
                    ehr_system="@SUM(A1:A2)",
                    total_records=10,
                    hl7_records=10,
                    ccda_records=0,
                    hl7_disposition_score=50.0,
                    ccda_rxnorm_score=0.0,
                    combined_p4p_score=50.0,
                    status=ComplianceStatus.FAIL,
                    non_compliant_reasons=["-2+3", "normal"],
                ),
                ProviderScore(
                    provider_id="\rCMD",
                    provider_name="Safe Hospital",
                    facility_type="Clinic",
                    ehr_system="Epic",
                    total_records=5,
                    hl7_records=5,
                    ccda_records=0,
                    hl7_disposition_score=100.0,
                    ccda_rxnorm_score=0.0,
                    combined_p4p_score=100.0,
                    status=ComplianceStatus.PASS,
                ),
                ProviderScore(
                    provider_id="\t=1+1",
                    provider_name="Hospital\t=1+1",
                    facility_type="Clinic",
                    ehr_system="Epic",
                    total_records=5,
                    hl7_records=5,
                    ccda_records=0,
                    hl7_disposition_score=100.0,
                    ccda_rxnorm_score=0.0,
                    combined_p4p_score=100.0,
                    status=ComplianceStatus.PASS,
                ),
            ],
        )
        csv_text = ScorecardGenerator(report).to_csv()
        # All cells (including leading or embedded tabs) must be double-quoted to prevent tab splitting
        self.assertIn('"\'\t=1+1"', csv_text)
        self.assertIn('"Hospital\t=1+1"', csv_text)
        rows = list(csv.reader(io.StringIO(csv_text)))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1][0], '\'=HYPERLINK("https://evil.example","Click")')
        self.assertEqual(rows[1][1], "'  +1+1")
        self.assertEqual(rows[1][2], "'\tHospital")
        self.assertEqual(rows[1][3], "'@SUM(A1:A2)")
        self.assertEqual(rows[1][9], "50.0")
        self.assertEqual(rows[1][11], "'-2+3 | normal")
        self.assertEqual(rows[2][0], "'\rCMD")
        self.assertEqual(rows[2][1], "Safe Hospital")
        self.assertEqual(rows[3][0], "'\t=1+1")
        self.assertEqual(rows[3][1], "Hospital\t=1+1")


if __name__ == "__main__":
    unittest.main()
