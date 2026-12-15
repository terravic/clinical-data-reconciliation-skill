"""
CLI for Clinical Data Reconciliation Skill.
Provides commands for scanning data, detecting drift, generating BigQuery SQL & LookML, and migrating legacy VBA.
"""

import argparse
import csv
import json
import re
from pathlib import Path
import sys
from typing import Any, Dict, List
import yaml

from .rules.parser import RuleIngestionEngine
from .rules.drift import DriftDetector
from .engine.reconciler import ClinicalDataReconciler
from .bigquery.view_updater import BigQueryViewUpdater
from .visualization.scorecard import ScorecardGenerator
from .visualization.looker_sync import LookerSemanticLayerSync


_FILE_TOKEN_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _configure_utf8_stdio() -> None:
    """Ensures UTF-8 stdout/stderr encoding on platforms defaulting to legacy codepages."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def load_json_or_csv(file_path: Path) -> List[Dict[str, Any]]:
    try:
        if file_path.suffix.lower() == ".csv":
            with file_path.open("r", encoding="utf-8-sig", newline="") as f:
                return list(csv.DictReader(f))
        raw = json.loads(file_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"File not found: {file_path}") from exc
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        raise ValueError(f"Expected a JSON array of record objects in {file_path}")
    return raw


def _sanitize_file_token(value: str, default: str) -> str:
    return _FILE_TOKEN_RE.sub("_", value).strip("_") or default


def cmd_scan(args):
    print("=" * 80)
    print("Running Clinical Data Reconciliation Quality Scan")
    print("=" * 80)
    rubric = RuleIngestionEngine.load_rubric_from_file(args.rubric)
    print(f"Loaded Rubric: {rubric.plan_name} ({rubric.rubric_id} v{rubric.version})")

    uscdi_spec = None
    if args.uscdi:
        uscdi_spec = RuleIngestionEngine.load_uscdi_spec(args.uscdi)
        print(f"Loaded USCDI Standard: {uscdi_spec.version} ({uscdi_spec.release_year})")

    previous_rubric = None
    if args.previous_rubric:
        previous_rubric = RuleIngestionEngine.load_rubric_from_file(args.previous_rubric)
        print(f"Loaded Comparison Rubric: {previous_rubric.rubric_id} v{previous_rubric.version}")

    hl7_records = load_json_or_csv(Path(args.hl7)) if args.hl7 else []
    ccda_records = load_json_or_csv(Path(args.ccda)) if args.ccda else []

    print(f"Ingested Records: {len(hl7_records)} HL7v2 messages, {len(ccda_records)} C-CDA entries")

    reconciler = ClinicalDataReconciler(rubric=rubric, uscdi_spec=uscdi_spec)
    report = reconciler.reconcile(
        hl7_records=hl7_records,
        ccda_records=ccda_records,
        evaluated_period=args.period,
        previous_rubric=previous_rubric,
    )

    # Skip optional BigQuery/LookML artifacts when --period is not a YYYY-MM partition month.
    try:
        report.recommended_sql_view = BigQueryViewUpdater().generate_gold_view_ddl(
            rubric=rubric,
            transaction_month=args.period,
        )
        report.lookml_view_definition = LookerSemanticLayerSync().generate_lookml_view(
            rubric=rubric,
            transaction_month=args.period,
        )
    except ValueError:
        pass

    scorecard = ScorecardGenerator(report, rubric=rubric, uscdi_spec=uscdi_spec)
    out_dir = Path(args.out_dir)
    plan_token = _sanitize_file_token(rubric.plan_id.lower(), "plan")
    period_token = _sanitize_file_token(args.period.replace("-", "_"), "period")
    saved = scorecard.save_all(out_dir, base_name=f"scorecard_{plan_token}_{period_token}")

    print("\n" + scorecard.to_markdown())
    print("=" * 80)
    print("Scorecard & Canvas Artifacts Saved:")
    for artifact_type, artifact_path in saved.items():
        print(f"  - [{artifact_type.upper()}]: {artifact_path}")
    print("=" * 80)


def cmd_drift(args):
    if not args.compare_rubric and not args.uscdi:
        print("Error: drift requires at least one of --compare-rubric or --uscdi.", file=sys.stderr)
        sys.exit(2)

    print("=" * 80)
    print("Running Regulatory & Rubric Drift Analysis")
    print("=" * 80)
    rubric = RuleIngestionEngine.load_rubric_from_file(args.rubric)
    print(f"Active Rubric: {rubric.plan_name} ({rubric.rubric_id} v{rubric.version})")

    alerts = []
    if args.compare_rubric:
        cmp_rubric = RuleIngestionEngine.load_rubric_from_file(args.compare_rubric)
        print(f"Target Comparison Rubric: {cmp_rubric.rubric_id} v{cmp_rubric.version}")
        alerts.extend(DriftDetector.compare_rubrics(rubric, cmp_rubric))

    if args.uscdi:
        uscdi = RuleIngestionEngine.load_uscdi_spec(args.uscdi)
        print(f"Federal Standard: USCDI {uscdi.version}")
        alerts.extend(DriftDetector.check_regulatory_uscdi_drift(rubric, uscdi))

    if not alerts:
        print("\n[OK] No drift or discrepancies detected. Active rubric is fully aligned.")
    else:
        print(f"\nDetected {len(alerts)} Drift Alerts:\n")
        for idx, alert in enumerate(alerts, 1):
            print(f"{idx}. [{alert.severity.value}] {alert.title}")
            print(f"   Description: {alert.description}")
            print(f"   Action:      {alert.recommended_action}\n")


def cmd_generate_sql(args):
    print("=" * 80)
    print("Generating BigQuery Standard SQL & Gold View DDL")
    print("=" * 80)
    rubric = RuleIngestionEngine.load_rubric_from_file(args.rubric)
    updater = BigQueryViewUpdater(
        project_id=args.project_id,
        dataset_silver=args.dataset_silver,
        dataset_gold=args.dataset_gold,
    )
    ddl = updater.generate_gold_view_ddl(
        rubric=rubric,
        transaction_month=args.period,
        is_versioned=not args.unversioned,
    )

    if args.out_file:
        out_path = Path(args.out_file)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(ddl, encoding="utf-8")
        print(f"Saved BigQuery DDL to: {out_path}")
    else:
        print(ddl)


def cmd_sync_looker(args):
    print("=" * 80)
    print("Generating Looker Semantic Layer (LookML)")
    print("=" * 80)
    rubric = RuleIngestionEngine.load_rubric_from_file(args.rubric)
    sync = LookerSemanticLayerSync(
        connection_name=args.connection,
        project_id=args.project_id,
        dataset_gold=args.dataset_gold,
    )
    is_versioned = not getattr(args, "unversioned", False)
    view_lkml = sync.generate_lookml_view(
        rubric=rubric,
        transaction_month=args.period,
        is_versioned=is_versioned,
    )
    model_lkml = sync.generate_lookml_model(transaction_month=args.period)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    view_file = out_dir / "clinical_quality_scores.view.lkml"
    model_file = out_dir / "clinical_data_reconciliation.model.lkml"

    view_file.write_text(view_lkml, encoding="utf-8")
    model_file.write_text(model_lkml, encoding="utf-8")

    print(f"Generated LookML View:  {view_file}")
    print(f"Generated LookML Model: {model_file}")


def cmd_migrate_vba(args):
    print("=" * 80)
    print("Migrating Legacy VBA Macro Rules to Modern Declarative Rubric")
    print("=" * 80)
    rubric = RuleIngestionEngine.parse_legacy_vba_rules(args.legacy_file)
    data = {
        "rubric_id": rubric.rubric_id,
        "plan_id": rubric.plan_id,
        "plan_name": rubric.plan_name,
        "version": rubric.version,
        "effective_date": rubric.effective_date,
        "uscdi_version": rubric.uscdi_version,
        "overall_pass_threshold": rubric.overall_pass_threshold,
        "field_rules": [
            {
                "field_id": r.field_id,
                "field_name": r.field_name,
                "domain": r.domain.value,
                "target_path": r.target_path,
                "standard_vocabulary": r.standard_vocabulary,
                "allowed_codes": r.allowed_codes,
                "required": r.required,
                "minimum_valid_percent": r.minimum_valid_percent,
                "warning_valid_percent": r.warning_valid_percent,
                "weight": r.weight,
                "description": r.description,
            }
            for r in rubric.field_rules
        ],
    }

    out_path = Path(args.out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    print(f"Successfully converted legacy rules into declarative YAML: {out_path}")


def cmd_demo(args):
    print("=" * 80)
    print("Running Clinical Data Reconciliation Skill End-to-End Demo")
    print("=" * 80)
    synthetic_dir = Path("synthetic_data")
    if not synthetic_dir.exists():
        synthetic_dir = Path(__file__).resolve().parent.parent / "synthetic_data"

    rubric_v1_file = synthetic_dir / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
    rubric_v2_file = synthetic_dir / "rulesets" / "health_plan_alpha_2026_p4p_v2_updated.yaml"
    uscdi_file = synthetic_dir / "rulesets" / "uscdi_v3_spec.json"
    hl7_file = synthetic_dir / "bronze_silver" / "hl7v2_messages.json"
    ccda_file = synthetic_dir / "bronze_silver" / "ccda_documents.json"
    out_dir = Path(getattr(args, "out_dir", "output_scorecards"))

    scan_args = argparse.Namespace(
        rubric=str(rubric_v2_file),
        previous_rubric=str(rubric_v1_file),
        uscdi=str(uscdi_file),
        hl7=str(hl7_file),
        ccda=str(ccda_file),
        period="2026-01",
        out_dir=str(out_dir),
    )
    cmd_scan(scan_args)

    print("\n" + "=" * 80)
    print("Demo: Generating BigQuery SQL & Gold View DDL...")
    sql_args = argparse.Namespace(
        rubric=str(rubric_v2_file),
        project_id="healthcare-dw-prod",
        dataset_silver="clinical_silver",
        dataset_gold="clinical_gold",
        period="2026-01",
        unversioned=False,
        out_file=str(out_dir / "v_gold_clinical_quality_scores.sql"),
    )
    cmd_generate_sql(sql_args)

    print("\n" + "=" * 80)
    print("Demo: Generating LookML Semantic Layer Sync...")
    looker_args = argparse.Namespace(
        rubric=str(rubric_v2_file),
        project_id="healthcare-dw-prod",
        dataset_gold="clinical_gold",
        connection="bigquery_clinical_dw",
        period="2026-01",
        unversioned=False,
        out_dir=str(out_dir / "lookml"),
    )
    cmd_sync_looker(looker_args)

    print("\nDemonstration complete: All 5 modules executed successfully.")


def main():
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="clinical-reconcile",
        description="Clinical Data Reconciliation Skill - Automates P4P scoring, HL7/C-CDA validation, Drift Detection, and BigQuery/Looker orchestration.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    p_scan = subparsers.add_parser("scan", help="Execute quality scan and compile scorecard")
    p_scan.add_argument("--rubric", required=True, help="Path to Health Plan Rubric YAML/JSON")
    p_scan.add_argument("--hl7", required=False, help="Path to parsed HL7v2 records (JSON/CSV)")
    p_scan.add_argument("--ccda", required=False, help="Path to parsed C-CDA records (JSON/CSV)")
    p_scan.add_argument("--uscdi", required=False, help="Path to USCDI spec JSON")
    p_scan.add_argument("--previous-rubric", required=False, help="Path to previous rubric for drift detection")
    p_scan.add_argument("--period", default="2026-01", help="Evaluation period (YYYY-MM)")
    p_scan.add_argument("--out-dir", default="./output_scorecards", help="Directory to save scorecards")
    p_scan.set_defaults(func=cmd_scan)

    p_drift = subparsers.add_parser("drift", help="Detect regulatory or rubric drift")
    p_drift.add_argument("--rubric", required=True, help="Path to active rubric YAML")
    p_drift.add_argument("--compare-rubric", required=False, help="Path to comparison rubric YAML")
    p_drift.add_argument("--uscdi", required=False, help="Path to USCDI spec JSON")
    p_drift.set_defaults(func=cmd_drift)

    p_sql = subparsers.add_parser("generate-sql", help="Generate BigQuery validation SQL and Gold view DDL")
    p_sql.add_argument("--rubric", required=True, help="Path to Health Plan Rubric YAML")
    p_sql.add_argument("--project-id", default="healthcare-dw-prod", help="GCP Project ID")
    p_sql.add_argument("--dataset-silver", default="clinical_silver", help="Silver dataset name")
    p_sql.add_argument("--dataset-gold", default="clinical_gold", help="Gold dataset name")
    p_sql.add_argument("--period", default="2026-01", help="Evaluation period (YYYY-MM)")
    p_sql.add_argument("--unversioned", action="store_true", help="Generate unversioned current view")
    p_sql.add_argument("--out-file", required=False, help="Path to save generated SQL/DDL file")
    p_sql.set_defaults(func=cmd_generate_sql)

    p_looker = subparsers.add_parser("sync-looker", help="Generate LookML view and explore files")
    p_looker.add_argument("--rubric", required=True, help="Path to Health Plan Rubric YAML")
    p_looker.add_argument("--project-id", default="healthcare-dw-prod", help="GCP Project ID")
    p_looker.add_argument("--dataset-gold", default="clinical_gold", help="Gold dataset name")
    p_looker.add_argument("--connection", default="bigquery_clinical_dw", help="Looker connection name")
    p_looker.add_argument("--period", default="2026-01", help="Evaluation period (YYYY-MM)")
    p_looker.add_argument("--unversioned", action="store_true", help="Target unversioned current Gold view")
    p_looker.add_argument("--out-dir", default="./output_lookml", help="Directory to save LookML files")
    p_looker.set_defaults(func=cmd_sync_looker)

    p_vba = subparsers.add_parser("migrate-vba", help="Migrate legacy Excel VBA macro logic to YAML rubric")
    p_vba.add_argument("--legacy-file", required=True, help="Path to legacy macro export JSON")
    p_vba.add_argument("--out-file", required=True, help="Target YAML rubric file path")
    p_vba.set_defaults(func=cmd_migrate_vba)

    p_demo = subparsers.add_parser("demo", help="Run end-to-end demo using synthetic data")
    p_demo.add_argument("--out-dir", default="output_scorecards", help="Directory to save demo artifacts")
    p_demo.set_defaults(func=cmd_demo)

    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
