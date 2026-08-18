"""
Scorecard Generation Engine (Module E).
Consolidates reconciliation metrics into CSV, JSON, Markdown, and interactive HTML dashboards.
"""

import csv
import io
import json
from dataclasses import asdict
from pathlib import Path
from typing import Optional, Union

from ..rules.models import ComplianceStatus, ReconciliationReport


class ScorecardGenerator:
    """Generates multi-format executive scorecards and data extracts."""

    def __init__(self, report: ReconciliationReport):
        self.report = report

    def to_dict(self) -> dict:
        return asdict(self.report)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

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
        status_label = f"[{rep.overall_status.value}]"

        md = []
        md.append("# Clinical Data Quality & P4P Reconciliation Scorecard")
        md.append(f"**Health Plan:** {rep.plan_name} (`{rep.rubric_id}` v{rep.rubric_version}) | **USCDI Standard:** {rep.uscdi_version}")
        md.append(f"**Period:** {rep.evaluated_period} | **Report ID:** `{rep.report_id}` | **Status:** **{rep.overall_status.value}**")
        md.append("")
        md.append("## Executive Summary")
        md.append(f"- **Overall P4P Quality Score:** `{rep.overall_p4p_score}%`")
        md.append(f"- **HL7v2 Records Evaluated:** `{rep.total_hl7_evaluated:,}`")
        md.append(f"- **C-CDA Records Evaluated:** `{rep.total_ccda_evaluated:,}`")
        md.append(f"- **Total Provider Facilities Scored:** `{len(rep.provider_scores)}`")
        pass_count = sum(1 for p in rep.provider_scores if p.status == ComplianceStatus.PASS)
        md.append(f"- **Provider Pass Rate:** `{round(pass_count / (len(rep.provider_scores) or 1) * 100, 1)}%` ({pass_count}/{len(rep.provider_scores)} passing)")
        md.append("")

        if rep.drift_alerts:
            md.append("## Regulatory & Rubric Drift Alerts")
            for d in rep.drift_alerts:
                md.append(f"- **[{d.severity.value}] {d.title}**: {d.description}")
                md.append(f"  - *Action:* {d.recommended_action}")
            md.append("")

        md.append("## Clinical Field Quality Breakdown")
        md.append("| Field ID | Field Name | Domain | Evaluated | Valid | Invalid | Missing | Quality Score | Status |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for fs in rep.field_scores:
            s_badge = fs.status.value
            md.append(
                f"| `{fs.field_id}` | {fs.field_name} | {fs.domain.value} | {fs.total_evaluated:,} | "
                f"{fs.valid_count:,} | {fs.invalid_count:,} | {fs.missing_count:,} | "
                f"**{fs.field_quality_percent}%** (Target: {fs.target_threshold}%) | {s_badge} |"
            )
        md.append("")

        md.append("## Provider & Facility Performance Matrix")
        md.append("| Facility Name | EHR Vendor | HL7 Disposition (%) | C-CDA RxNorm (%) | Combined P4P (%) | Status | Top Flagged Issue |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for p in rep.provider_scores:
            s_badge = p.status.value
            top_issue = p.non_compliant_reasons[0] if p.non_compliant_reasons else "All thresholds met"
            md.append(
                f"| **{p.provider_name}** | {p.ehr_system} | {p.hl7_disposition_score}% | "
                f"{p.ccda_rxnorm_score}% | **{p.combined_p4p_score}%** | {s_badge} | {top_issue} |"
            )
        md.append("")

        return "\n".join(md)

    def to_html(self) -> str:
        """Generates a standalone, interactive HTML executive dashboard."""
        rep = self.report
        pass_count = sum(1 for p in rep.provider_scores if p.status == ComplianceStatus.PASS)
        fail_count = sum(1 for p in rep.provider_scores if p.status == ComplianceStatus.FAIL)
        warn_count = sum(1 for p in rep.provider_scores if p.status == ComplianceStatus.WARNING)

        status_color = "#10B981" if rep.overall_status == ComplianceStatus.PASS else ("#F59E0B" if rep.overall_status == ComplianceStatus.WARNING else "#EF4444")

        provider_rows = []
        for p in rep.provider_scores:
            badge_class = "badge-pass" if p.status == ComplianceStatus.PASS else ("badge-warn" if p.status == ComplianceStatus.WARNING else "badge-fail")
            issue_text = "<br>".join(p.non_compliant_reasons) if p.non_compliant_reasons else "<span style='color:#10B981;'>Meets standards</span>"
            codes_text = "<br>".join(f"<code>{c}</code>" for c in p.non_standard_codes_detected[:4]) if p.non_standard_codes_detected else "None"
            provider_rows.append(f"""
            <tr>
              <td><strong>{p.provider_name}</strong><br><small style="color:#6B7280;">ID: {p.provider_id} | {p.facility_type}</small></td>
              <td><span class="tag-ehr">{p.ehr_system}</span></td>
              <td>{p.total_records}</td>
              <td><strong>{p.hl7_disposition_score}%</strong></td>
              <td><strong>{p.ccda_rxnorm_score}%</strong></td>
              <td><span style="font-size:1.1em; font-weight:bold; color:{'#10B981' if p.combined_p4p_score >= 85 else '#EF4444'};">{p.combined_p4p_score}%</span></td>
              <td><span class="badge {badge_class}">{p.status.value}</span></td>
              <td style="font-size:0.85em;">{issue_text}</td>
              <td style="font-size:0.85em;">{codes_text}</td>
            </tr>
            """)

        field_rows = []
        for fs in rep.field_scores:
            fbadge = "badge-pass" if fs.status == ComplianceStatus.PASS else ("badge-warn" if fs.status == ComplianceStatus.WARNING else "badge-fail")
            notes = "<br>".join(fs.remediation_notes) if fs.remediation_notes else "Clean data"
            field_rows.append(f"""
            <tr>
              <td><strong>{fs.field_name}</strong><br><small>({fs.field_id})</small></td>
              <td><code>{fs.domain.value}</code></td>
              <td>{fs.total_evaluated:,}</td>
              <td><span style="color:#10B981;">{fs.valid_count:,}</span></td>
              <td><span style="color:#EF4444;">{fs.invalid_count:,}</span></td>
              <td><span style="color:#F59E0B;">{fs.missing_count:,}</span></td>
              <td><strong>{fs.field_quality_percent}%</strong> (Target: {fs.target_threshold}%)</td>
              <td><span class="badge {fbadge}">{fs.status.value}</span></td>
              <td style="font-size:0.85em;">{notes}</td>
            </tr>
            """)

        drift_cards = []
        for d in rep.drift_alerts:
            sev_color = "#EF4444" if d.severity.value in ("CRITICAL", "HIGH") else "#F59E0B"
            drift_cards.append(f"""
            <div style="border-left: 4px solid {sev_color}; background: #FEF2F2; padding: 12px 16px; margin-bottom: 12px; border-radius: 4px;">
              <strong style="color:{sev_color};">[{d.severity.value}] {d.title}</strong>
              <p style="margin: 4px 0 6px 0; color:#374151;">{d.description}</p>
              <small style="color:#1F2937;"><strong>Recommended Action:</strong> {d.recommended_action}</small>
            </div>
            """)

        drift_html_section = f"<div class='card' style='margin-bottom:24px;'><h3 style='margin-top:0;'>Regulatory & Rubric Drift Alerts</h3>{''.join(drift_cards)}</div>" if drift_cards else ""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Clinical Data Reconciliation Dashboard - {rep.plan_name}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: #F3F4F6; margin: 0; padding: 24px; color: #1F2937; }}
    .container {{ max-width: 1300px; margin: 0 auto; }}
    .header {{ background: #1E293B; color: white; padding: 24px 32px; border-radius: 12px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: center; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .card {{ background: white; padding: 20px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
    .card-title {{ font-size: 0.85em; color: #6B7280; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 6px; }}
    .card-value {{ font-size: 2em; font-weight: 700; color: #111827; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid #E5E7EB; }}
    th {{ background: #F9FAFB; font-weight: 600; font-size: 0.85em; color: #4B5563; text-transform: uppercase; }}
    .badge {{ display: inline-block; padding: 4px 10px; border-radius: 9999px; font-size: 0.75em; font-weight: 700; }}
    .badge-pass {{ background: #D1FAE5; color: #065F46; }}
    .badge-warn {{ background: #FEF3C7; color: #92400E; }}
    .badge-fail {{ background: #FEE2E2; color: #991B1B; }}
    .tag-ehr {{ background: #EEF2FF; color: #3730A3; padding: 2px 8px; border-radius: 4px; font-size: 0.8em; font-weight: 500; }}
    code {{ background: #F3F4F6; padding: 2px 4px; border-radius: 4px; font-family: monospace; font-size: 0.9em; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1 style="margin:0; font-size:1.6em;">Clinical Data Reconciliation Scorecard</h1>
        <p style="margin:6px 0 0 0; color:#94A3B8;">Health Plan: <strong>{rep.plan_name}</strong> ({rep.rubric_id} v{rep.rubric_version}) | Period: <strong>{rep.evaluated_period}</strong> | USCDI: <strong>{rep.uscdi_version}</strong></p>
      </div>
      <div>
        <span class="badge" style="background:{status_color}; color:white; font-size:1.1em; padding:8px 16px;">{rep.overall_status.value} ({rep.overall_p4p_score}%)</span>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="card">
        <div class="card-title">Overall P4P Score</div>
        <div class="card-value" style="color:{status_color};">{rep.overall_p4p_score}%</div>
        <small style="color:#6B7280;">Target: {rep.field_scores[0].target_threshold if rep.field_scores else 85.0}%</small>
      </div>
      <div class="card">
        <div class="card-title">Total Records Scored</div>
        <div class="card-value">{(rep.total_hl7_evaluated + rep.total_ccda_evaluated):,}</div>
        <small style="color:#6B7280;">HL7: {rep.total_hl7_evaluated:,} | C-CDA: {rep.total_ccda_evaluated:,}</small>
      </div>
      <div class="card">
        <div class="card-title">Passing Facilities</div>
        <div class="card-value" style="color:#10B981;">{pass_count} <span style="font-size:0.5em; color:#6B7280;">/ {len(rep.provider_scores)}</span></div>
        <small style="color:#6B7280;">{round(pass_count / (len(rep.provider_scores) or 1) * 100, 1)}% Facility Pass Rate</small>
      </div>
      <div class="card">
        <div class="card-title">Failing / Warning</div>
        <div class="card-value" style="color:#EF4444;">{fail_count + warn_count}</div>
        <small style="color:#6B7280;">Fail: {fail_count} | Warning: {warn_count}</small>
      </div>
    </div>

    {drift_html_section}

    <div class="card" style="margin-bottom:24px;">
      <h3 style="margin-top:0;">Clinical Field Standards Compliance</h3>
      <table>
        <thead>
          <tr>
            <th>Field</th>
            <th>Domain</th>
            <th>Total Records</th>
            <th>Valid</th>
            <th>Invalid</th>
            <th>Missing</th>
            <th>Quality %</th>
            <th>Status</th>
            <th>Remediation Notes</th>
          </tr>
        </thead>
        <tbody>
          {"".join(field_rows)}
        </tbody>
      </table>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Hospital & Provider Facility Performance Matrix</h3>
      <table>
        <thead>
          <tr>
            <th>Facility Name</th>
            <th>EHR Vendor</th>
            <th>Total Records</th>
            <th>HL7 Disp (%)</th>
            <th>C-CDA RxNorm (%)</th>
            <th>Combined P4P (%)</th>
            <th>Status</th>
            <th>Non-Compliance Root Cause</th>
            <th>Flagged Codes</th>
          </tr>
        </thead>
        <tbody>
          {"".join(provider_rows)}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
        return html

    def save_all(self, output_dir: Union[str, Path], base_name: str = "reconciliation_scorecard") -> dict:
        """Saves CSV, JSON, Markdown, and HTML reports to directory."""
        dir_path = Path(output_dir)
        dir_path.mkdir(parents=True, exist_ok=True)

        json_file = dir_path / f"{base_name}.json"
        csv_file = dir_path / f"{base_name}.csv"
        md_file = dir_path / f"{base_name}.md"
        html_file = dir_path / f"{base_name}.html"

        json_file.write_text(self.to_json(), encoding="utf-8")
        csv_file.write_text(self.to_csv(), encoding="utf-8")
        md_file.write_text(self.to_markdown(), encoding="utf-8")
        html_file.write_text(self.to_html(), encoding="utf-8")

        return {
            "json": str(json_file),
            "csv": str(csv_file),
            "markdown": str(md_file),
            "html": str(html_file),
        }
