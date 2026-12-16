"""
Scorecard Generation Engine (Module E).
Consolidates reconciliation metrics into CSV, JSON, Markdown, Knowledge Graph JSON,
and interactive HTML Canvas dashboards.
"""

import csv
import io
import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional, Union

from ..rules.models import ComplianceStatus, HealthPlanRubric, ReconciliationReport, USCDISpecification
from .canvas_dashboard import CanvasDashboardGenerator
from .knowledge_graph import ClinicalKnowledgeGraphBuilder

_INVALID_BASENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MD_CELL_ESCAPE_TABLE = str.maketrans({"\\": "\\\\", "|": "\\|", "\n": " ", "\r": " "})


def _escape_md_cell(value: Any) -> str:
    """Escapes Markdown table cell delimiters and flattens newlines."""
    return str(value).replace("\r\n", "\n").translate(_MD_CELL_ESCAPE_TABLE)


def _validate_base_name(base_name: str) -> str:
    if (
        not isinstance(base_name, str)
        or not base_name.strip()
        or base_name in (".", "..")
        or Path(base_name).name != base_name
        or ".." in base_name
        or _INVALID_BASENAME_CHARS.search(base_name)
    ):
        raise ValueError(f"Invalid scorecard base_name: {base_name!r}")
    return base_name


class ScorecardGenerator:
    """Generates multi-format executive scorecards, data extracts, and interactive Canvas UI dashboards."""

    def __init__(
        self,
        report: ReconciliationReport,
        rubric: Optional[HealthPlanRubric] = None,
        uscdi_spec: Optional[USCDISpecification] = None,
    ):
        self.report = report
        self.rubric = rubric
        self.uscdi_spec = uscdi_spec

    def to_dict(self) -> dict:
        return asdict(self.report)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def to_knowledge_graph_json(self, indent: int = 2) -> str:
        """Exports the complete Knowledge Graph model to JSON."""
        graph = ClinicalKnowledgeGraphBuilder.build_graph(self.report, self.rubric, self.uscdi_spec)
        return json.dumps(graph, indent=indent)

    def to_csv(self) -> str:
        """Exports provider-level scorecard metrics to CSV."""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Provider ID",
            "Provider Name",
            "Facility Type",
            "EHR Vendor",
            "Total Records",
            "HL7 Records",
            "HL7 Disposition Score (%)",
            "CCDA Records",
            "CCDA RxNorm Score (%)",
            "Combined P4P Score (%)",
            "Status",
            "Non-Compliant Reasons",
        ])
        for p in self.report.provider_scores:
            writer.writerow([
                p.provider_id,
                p.provider_name,
                p.facility_type,
                p.ehr_system,
                p.total_records,
                p.hl7_records,
                p.hl7_disposition_score,
                p.ccda_records,
                p.ccda_rxnorm_score,
                p.combined_p4p_score,
                p.status.value,
                " | ".join(p.non_compliant_reasons),
            ])
        return output.getvalue()

    def to_markdown(self) -> str:
        """Generates executive markdown summary report."""
        rep = self.report
        total_providers = len(rep.provider_scores)
        pass_count = sum(1 for p in rep.provider_scores if p.status == ComplianceStatus.PASS)
        pass_rate = round((pass_count / total_providers) * 100, 1) if total_providers else 0.0

        lines = [
            "# Clinical Data Quality & P4P Reconciliation Scorecard",
            f"**Health Plan:** {rep.plan_name} (`{rep.rubric_id}` v{rep.rubric_version}) | **USCDI Standard:** {rep.uscdi_version}",
            f"**Period:** {rep.evaluated_period} | **Report ID:** `{rep.report_id}` | **Status:** **{rep.overall_status.value}**",
            "",
            "## Executive Summary",
            f"- **Overall P4P Quality Score:** `{rep.overall_p4p_score}%`",
            f"- **HL7v2 Records Evaluated:** `{rep.total_hl7_evaluated:,}`",
            f"- **C-CDA Records Evaluated:** `{rep.total_ccda_evaluated:,}`",
            f"- **Total Provider Facilities Scored:** `{total_providers}`",
            f"- **Provider Pass Rate:** `{pass_rate}%` ({pass_count}/{total_providers} passing)",
            "",
        ]

        if rep.drift_alerts:
            lines.append("## Regulatory & Rubric Drift Alerts")
            for alert in rep.drift_alerts:
                lines.append(f"- **[{alert.severity.value}] {alert.title}**: {alert.description}")
                lines.append(f"  - *Action:* {alert.recommended_action}")
            lines.append("")

        lines.extend([
            "## Clinical Field Quality Breakdown",
            "| Field ID | Field Name | Domain | Evaluated | Valid | Invalid | Missing | Quality Score | Status |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for fs in rep.field_scores:
            cells = [
                f"`{_escape_md_cell(fs.field_id)}`",
                _escape_md_cell(fs.field_name),
                _escape_md_cell(fs.domain.value),
                f"{fs.total_evaluated:,}",
                f"{fs.valid_count:,}",
                f"{fs.invalid_count:,}",
                f"{fs.missing_count:,}",
                f"**{fs.field_quality_percent}%** (Target: {fs.target_threshold}%)",
                fs.status.value,
            ]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

        lines.extend([
            "## Provider & Facility Performance Matrix",
            "| Facility Name | EHR Vendor | HL7 Disposition (%) | C-CDA RxNorm (%) | Combined P4P (%) | Status | Top Flagged Issue |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for provider in rep.provider_scores:
            top_issue = provider.non_compliant_reasons[0] if provider.non_compliant_reasons else "All thresholds met"
            cells = [
                f"**{_escape_md_cell(provider.provider_name)}**",
                _escape_md_cell(provider.ehr_system),
                f"{provider.hl7_disposition_score}%",
                f"{provider.ccda_rxnorm_score}%",
                f"**{provider.combined_p4p_score}%**",
                provider.status.value,
                _escape_md_cell(top_issue),
            ]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

        return "\n".join(lines)

    def to_html(self) -> str:
        """Generates a standalone, reactive HTML Canvas dashboard with knowledge graph visualization."""
        generator = CanvasDashboardGenerator(
            report=self.report,
            rubric=self.rubric,
            uscdi_spec=self.uscdi_spec,
        )
        return generator.generate_html()

    def save_all(self, output_dir: Union[str, Path], base_name: str = "reconciliation_scorecard") -> dict:
        """Saves CSV, JSON, Markdown, Knowledge Graph JSON, and interactive HTML Canvas reports."""
        safe_base = _validate_base_name(base_name)
        dir_path = Path(output_dir)
        dir_path.mkdir(parents=True, exist_ok=True)
        resolved_dir = dir_path.resolve()

        json_file = dir_path / f"{safe_base}.json"
        graph_file = dir_path / f"{safe_base}_knowledge_graph.json"
        csv_file = dir_path / f"{safe_base}.csv"
        md_file = dir_path / f"{safe_base}.md"
        html_file = dir_path / f"{safe_base}.html"

        for target in (json_file, graph_file, csv_file, md_file, html_file):
            if target.resolve().parent != resolved_dir:
                raise ValueError(f"Refusing to write outside output_dir: {target}")

        # Build the knowledge graph and serialized report dict once and share them across exports.
        report_dict = self.to_dict()
        graph = ClinicalKnowledgeGraphBuilder.build_graph(self.report, self.rubric, self.uscdi_spec)
        canvas = CanvasDashboardGenerator(
            report=self.report,
            rubric=self.rubric,
            uscdi_spec=self.uscdi_spec,
            graph_data=graph,
            report_dict=report_dict,
        )

        json_file.write_text(json.dumps(report_dict, indent=2), encoding="utf-8")
        graph_file.write_text(json.dumps(graph, indent=2), encoding="utf-8")
        with csv_file.open("w", encoding="utf-8", newline="") as f:
            f.write(self.to_csv())
        md_file.write_text(self.to_markdown(), encoding="utf-8")
        html_file.write_text(canvas.generate_html(), encoding="utf-8")

        return {
            "json": str(json_file),
            "graph_json": str(graph_file),
            "csv": str(csv_file),
            "markdown": str(md_file),
            "html": str(html_file),
        }
