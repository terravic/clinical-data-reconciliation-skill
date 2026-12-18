"""
Unit tests for CLI commands, legacy VBA migration, packaging, and provider source flagging.
Compatible with both standard python -m unittest and pytest.
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
import yaml

import clinical_reconciliation
from clinical_reconciliation.rules.models import ComplianceStatus, ProviderScore
from clinical_reconciliation.rules.drift import DriftDetector
from clinical_reconciliation.cli import (
    _configure_utf8_stdio,
    cmd_demo,
    cmd_drift,
    cmd_generate_sql,
    cmd_migrate_vba,
    cmd_scan,
    cmd_sync_looker,
    load_json_or_csv,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = REPO_ROOT / "synthetic_data"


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
                status=ComplianceStatus.PASS,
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
                non_standard_codes_detected=["LOCAL_CODE_1", "DISCH_TEXT"],
            ),
        ]

        flagged = DriftDetector.flag_non_compliant_sources(providers, overall_threshold=85.0)
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["provider_id"], "P2")
        self.assertEqual(flagged[0]["remediation_priority"], "URGENT")

    def test_cli_generate_sql_and_looker_and_vba(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            rubric_path = str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml")

            # Test SQL generation CLI
            sql_args = argparse.Namespace(
                rubric=rubric_path,
                project_id="test-gcp-dw",
                dataset_silver="silver_ds",
                dataset_gold="gold_ds",
                period="2026-05",
                unversioned=False,
                out_file=str(tmp_path / "gold_view.sql"),
            )
            cmd_generate_sql(sql_args)
            self.assertTrue((tmp_path / "gold_view.sql").exists())

            # Test Looker sync CLI with period rollover and --unversioned
            looker_args = argparse.Namespace(
                rubric=rubric_path,
                project_id="test-gcp-dw",
                dataset_gold="gold_ds",
                connection="conn_bigquery",
                period="2026-05",
                unversioned=True,
                out_dir=str(tmp_path / "looker"),
            )
            cmd_sync_looker(looker_args)
            v_text = (tmp_path / "looker" / "clinical_quality_scores.view.lkml").read_text(encoding="utf-8")
            m_text = (tmp_path / "looker" / "clinical_data_reconciliation.model.lkml").read_text(encoding="utf-8")
            self.assertIn("v_gold_clinical_quality_scores_plan_alpha_current", v_text)
            self.assertIn('transaction_month: "2026-05"', m_text)

            # Test VBA Migration CLI preserves warning_valid_percent
            vba_args = argparse.Namespace(
                legacy_file=str(SYNTHETIC_DIR / "rulesets" / "legacy_vba_ruleset_macro_export.json"),
                out_file=str(tmp_path / "migrated_rubric.yaml"),
            )
            cmd_migrate_vba(vba_args)
            migrated = yaml.safe_load((tmp_path / "migrated_rubric.yaml").read_text(encoding="utf-8"))
            self.assertEqual(migrated["field_rules"][0]["warning_valid_percent"], 80.0)

    def test_load_json_or_csv_bom_case_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            csv_path = tmp_path / "RECORDS.CSV"
            csv_path.write_bytes(b"\xef\xbb\xbffacility_id,discharge_disposition_code\r\nH1,01\r\n")
            rows = load_json_or_csv(csv_path)
            self.assertEqual(rows, [{"facility_id": "H1", "discharge_disposition_code": "01"}])

            bad_json = tmp_path / "object.json"
            bad_json.write_text('{"not": "a list"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_json_or_csv(bad_json)

    def test_cmd_scan_and_cmd_drift_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            csv_hl7 = tmp_path / "HL7.CSV"
            csv_hl7.write_bytes(b"\xef\xbb\xbffacility_id,facility_name,ehr_vendor,discharge_disposition_code\r\nH1,Hosp 1,Epic,01\r\n")

            scan_args = argparse.Namespace(
                rubric=str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"),
                hl7=str(csv_hl7),
                ccda=None,
                uscdi=str(SYNTHETIC_DIR / "rulesets" / "uscdi_v3_spec.json"),
                previous_rubric=None,
                period="2026-01",
                out_dir=str(tmp_path / "out"),
            )
            cmd_scan(scan_args)

            report_json = json.loads((tmp_path / "out" / "scorecard_plan-alpha_2026_01.json").read_text(encoding="utf-8"))
            self.assertEqual(report_json["overall_p4p_score"], 100.0)
            self.assertIn("CREATE OR REPLACE VIEW", report_json["recommended_sql_view"])
            self.assertIn("view: clinical_quality_scores", report_json["lookml_view_definition"])

        # cmd_drift without comparison target must fail closed with exit code 2
        drift_args = argparse.Namespace(
            rubric=str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"),
            compare_rubric=None,
            uscdi=None,
        )
        with self.assertRaises(SystemExit) as ctx:
            cmd_drift(drift_args)
        self.assertEqual(ctx.exception.code, 2)

        # Explicit empty path overrides must fail closed instead of silently skipping
        with self.assertRaises(ValueError):
            cmd_scan(
                argparse.Namespace(
                    rubric=str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"),
                    hl7="",
                    ccda=None,
                    uscdi=None,
                    previous_rubric=None,
                    period="2026-01",
                    out_dir=".",
                )
            )
        with self.assertRaises(ValueError):
            cmd_drift(
                argparse.Namespace(
                    rubric=str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"),
                    compare_rubric="",
                    uscdi=None,
                )
            )
        with self.assertRaises(ValueError):
            cmd_generate_sql(
                argparse.Namespace(
                    rubric=str(SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"),
                    project_id="test-gcp-dw",
                    dataset_silver="silver_ds",
                    dataset_gold="gold_ds",
                    period="2026-01",
                    unversioned=False,
                    out_file="",
                )
            )

    def test_cmd_demo_rubric_ordering_and_non_repo_cwd(self):
        orig_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            demo_args = argparse.Namespace(out_dir=str(tmp_path / "demo_out"))
            try:
                os.chdir(tmp_path)
                cmd_demo(demo_args)
            finally:
                os.chdir(orig_cwd)

            report = json.loads(
                (tmp_path / "demo_out" / "scorecard_plan-alpha_2026_01.json").read_text(encoding="utf-8")
            )
            self.assertEqual(report["rubric_version"], "2.0")
            titles = [a["title"] for a in report["drift_alerts"]]
            self.assertIn("USCDI Version Shift (v2 -> v3)", titles)
            self.assertNotIn("USCDI Version Shift (v3 -> v2)", titles)

    def test_configure_utf8_stdio(self):
        out_stream = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict")
        err_stream = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict")
        with mock.patch.object(sys, "stdout", out_stream), mock.patch.object(sys, "stderr", err_stream):
            _configure_utf8_stdio()
        self.assertEqual(out_stream.encoding.lower(), "utf-8")
        self.assertEqual(out_stream.errors, "replace")
        self.assertEqual(err_stream.encoding.lower(), "utf-8")
        self.assertEqual(err_stream.errors, "replace")

        # Streams without reconfigure (e.g., StringIO) must be a safe no-op
        with mock.patch.object(sys, "stdout", io.StringIO()), mock.patch.object(sys, "stderr", io.StringIO()):
            _configure_utf8_stdio()

    def test_packaging_wheel_build_and_oss_hygiene(self):
        pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{clinical_reconciliation.__version__}"', pyproject_text)
        self.assertNotIn("pandas", pyproject_text)
        self.assertNotIn("pandas", (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8"))

        # Verify no internal 'Spark' harness references remain
        for rel in (
            "clinical_reconciliation/visualization/canvas_dashboard.py",
            "README.md",
            "SKILL.md",
            "skills/clinical-data-reconciliation/SKILL.md",
        ):
            self.assertNotIn("Spark", (REPO_ROOT / rel).read_text(encoding="utf-8"))

        # Verify setuptools builds a complete wheel in an isolated copy (zero repo artifacts)
        with tempfile.TemporaryDirectory() as tmp_dir:
            src_copy = Path(tmp_dir) / "src"
            wheel_out = Path(tmp_dir) / "dist"
            wheel_out.mkdir()
            shutil.copytree(
                REPO_ROOT,
                src_copy,
                ignore=shutil.ignore_patterns(
                    ".git", ".pytest_cache", "__pycache__", "*.pyc", ".venv", "venv", "build", "dist", "*.egg-info"
                ),
            )
            res = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    f"import setuptools.build_meta as bm; print(bm.build_wheel({str(wheel_out)!r}))",
                ],
                cwd=src_copy,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=f"Wheel build failed: {res.stderr}")
            wheels = list(wheel_out.glob("*.whl"))
            self.assertEqual(len(wheels), 1)
            with zipfile.ZipFile(wheels[0]) as zf:
                names = set(zf.namelist())
            for expected in (
                "clinical_reconciliation/__init__.py",
                "clinical_reconciliation/rules/__init__.py",
                "clinical_reconciliation/rules/parser.py",
                "clinical_reconciliation/engine/__init__.py",
                "clinical_reconciliation/engine/reconciler.py",
                "clinical_reconciliation/bigquery/__init__.py",
                "clinical_reconciliation/bigquery/sql_generator.py",
                "clinical_reconciliation/visualization/__init__.py",
                "clinical_reconciliation/visualization/canvas_dashboard.py",
            ):
                self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
