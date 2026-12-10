"""
Canvas UI Dashboard Generator.
Renders standalone, interactive HTML5/JS/CSS executive dashboards and knowledge graph
visualizations designed for agent harness Canvas iframes.
"""

import html as html_lib
import json
from typing import Any, Dict, Optional
from ..bigquery.view_updater import BigQueryViewUpdater
from ..rules.models import ComplianceStatus, HealthPlanRubric, ReconciliationReport, USCDISpecification
from .knowledge_graph import ClinicalKnowledgeGraphBuilder
from .looker_sync import LookerSemanticLayerSync


class CanvasDashboardGenerator:
    """Generates standalone, reactive Canvas HTML dashboards with interactive graph visualizations."""

    def __init__(
        self,
        report: ReconciliationReport,
        rubric: Optional[HealthPlanRubric] = None,
        uscdi_spec: Optional[USCDISpecification] = None,
    ):
        self.report = report
        self.rubric = rubric
        self.uscdi_spec = uscdi_spec
        self.graph_data = ClinicalKnowledgeGraphBuilder.build_graph(report, rubric, uscdi_spec)

    def generate_html(self) -> str:
        """Generates a complete, self-contained single-page Canvas application."""
        rep = self.report
        sql_view_text = rep.recommended_sql_view
        lookml_text = rep.lookml_view_definition
        if self.rubric is not None:
            if not sql_view_text:
                try:
                    sql_view_text = BigQueryViewUpdater().generate_gold_view_ddl(
                        rubric=self.rubric,
                        transaction_month=rep.evaluated_period,
                    )
                except ValueError:
                    sql_view_text = ""
            if not lookml_text:
                try:
                    lookml_text = LookerSemanticLayerSync().generate_lookml_view(
                        rubric=self.rubric,
                        transaction_month=rep.evaluated_period,
                    )
                except ValueError:
                    lookml_text = ""

        report_dict = {
            "report_id": rep.report_id,
            "rubric_id": rep.rubric_id,
            "plan_name": rep.plan_name,
            "rubric_version": rep.rubric_version,
            "uscdi_version": rep.uscdi_version,
            "evaluated_period": rep.evaluated_period,
            "total_hl7_evaluated": rep.total_hl7_evaluated,
            "total_ccda_evaluated": rep.total_ccda_evaluated,
            "overall_p4p_score": rep.overall_p4p_score,
            "overall_status": rep.overall_status.value,
            "timestamp": rep.timestamp,
            "recommended_sql_view": sql_view_text,
            "lookml_view_definition": lookml_text,
            "field_scores": [
                {
                    "field_id": fs.field_id,
                    "field_name": fs.field_name,
                    "domain": fs.domain.value,
                    "total_evaluated": fs.total_evaluated,
                    "valid_count": fs.valid_count,
                    "invalid_count": fs.invalid_count,
                    "missing_count": fs.missing_count,
                    "field_quality_percent": fs.field_quality_percent,
                    "target_threshold": fs.target_threshold,
                    "status": fs.status.value,
                    "invalid_code_distribution": fs.invalid_code_distribution,
                    "remediation_notes": fs.remediation_notes,
                }
                for fs in rep.field_scores
            ],
            "provider_scores": [
                {
                    "provider_id": p.provider_id,
                    "provider_name": p.provider_name,
                    "facility_type": p.facility_type,
                    "ehr_system": p.ehr_system,
                    "total_records": p.total_records,
                    "hl7_records": p.hl7_records,
                    "ccda_records": p.ccda_records,
                    "hl7_disposition_score": p.hl7_disposition_score,
                    "ccda_rxnorm_score": p.ccda_rxnorm_score,
                    "combined_p4p_score": p.combined_p4p_score,
                    "status": p.status.value,
                    "non_compliant_reasons": p.non_compliant_reasons,
                    "non_standard_codes_detected": p.non_standard_codes_detected,
                }
                for p in rep.provider_scores
            ],
            "drift_alerts": [
                {
                    "severity": d.severity.value,
                    "drift_type": d.drift_type.value,
                    "title": d.title,
                    "description": d.description,
                    "affected_field_id": d.affected_field_id,
                    "previous_value": d.previous_value,
                    "new_value": d.new_value,
                    "recommended_action": d.recommended_action,
                    "detected_at": d.detected_at,
                }
                for d in rep.drift_alerts
            ],
        }

        full_payload = {
            "report": report_dict,
            "graph": self.graph_data,
        }
        json_data_str = (
            json.dumps(full_payload, indent=2)
            .replace("&", "\\u0026")
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029")
        )

        # Initialize simulator threshold from rubric overall_pass_threshold (never field_scores[0])
        target_thresh = (
            float(self.rubric.overall_pass_threshold)
            if self.rubric is not None
            else 85.0
        )

        esc = lambda val: html_lib.escape(str(val), quote=True)
        escaped_plan_name = esc(rep.plan_name)
        escaped_rubric_id = esc(rep.rubric_id)
        escaped_rubric_version = esc(rep.rubric_version)
        escaped_period = esc(rep.evaluated_period)
        escaped_uscdi = esc(rep.uscdi_version.upper())
        escaped_overall_status = esc(rep.overall_status.value)
        escaped_sql_view = esc(sql_view_text or "-- BigQuery DDL will appear here")
        escaped_lookml = esc(lookml_text or "# LookML view will appear here")

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Clinical Data Reconciliation Canvas Dashboard - {escaped_plan_name}</title>
  <!-- Cytoscape for interactive Knowledge Graph Visualization -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.28.1/cytoscape.min.js" integrity="sha512-RcuA+PEnJcg1caTn53YLhZ3bYVFXphzcPL1BjBoAwFiA3bErav+AndZz1xrqpAtv/8Waep2X+9zn8KWpwacUSA==" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
  <style>
    :root {{
      --primary: #2563EB;
      --primary-dark: #1E40AF;
      --bg: #F8FAFC;
      --card-bg: #FFFFFF;
      --text: #0F172A;
      --text-muted: #64748B;
      --border: #E2E8F0;
      --pass: #10B981;
      --pass-bg: #D1FAE5;
      --warn: #F59E0B;
      --warn-bg: #FEF3C7;
      --fail: #EF4444;
      --fail-bg: #FEE2E2;
      --purple: #7C3AED;
      --purple-bg: #EDE9FE;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 16px 20px;
    }}
    .app-container {{ max-width: 1440px; margin: 0 auto; }}
    
    /* Header Bar */
    .top-header {{
      background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
      color: white;
      padding: 20px 24px;
      border-radius: 12px;
      margin-bottom: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.15);
    }}
    .header-title h1 {{ font-size: 1.4rem; font-weight: 700; display: flex; align-items: center; gap: 8px; }}
    .header-title p {{ font-size: 0.85rem; color: #94A3B8; margin-top: 4px; }}
    .header-actions {{ display: flex; gap: 10px; align-items: center; }}
    .btn {{
      padding: 8px 14px;
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      border: 1px solid transparent;
      transition: all 0.15s ease;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}
    .btn-primary {{ background: var(--primary); color: white; }}
    .btn-primary:hover {{ background: var(--primary-dark); }}
    .btn-outline {{ background: rgba(255,255,255,0.1); color: white; border-color: rgba(255,255,255,0.2); }}
    .btn-outline:hover {{ background: rgba(255,255,255,0.2); }}
    .btn-secondary {{ background: #E2E8F0; color: #334155; }}
    .btn-secondary:hover {{ background: #CBD5E1; }}

    /* Navigation Tabs */
    .nav-tabs {{
      display: flex;
      gap: 8px;
      border-bottom: 2px solid var(--border);
      margin-bottom: 20px;
      padding-bottom: 2px;
    }}
    .tab-btn {{
      padding: 10px 18px;
      background: none;
      border: none;
      font-size: 0.95rem;
      font-weight: 600;
      color: var(--text-muted);
      cursor: pointer;
      border-radius: 8px 8px 0 0;
      display: flex;
      align-items: center;
      gap: 8px;
      transition: all 0.15s;
    }}
    .tab-btn.active {{
      color: var(--primary);
      border-bottom: 3px solid var(--primary);
      background: white;
      margin-bottom: -4px;
    }}
    .tab-btn:hover:not(.active) {{ color: var(--text); background: rgba(0,0,0,0.03); }}
    .tab-pane {{ display: none; }}
    .tab-pane.active {{ display: block; }}

    /* KPI Grid */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 16px;
      margin-bottom: 20px;
    }}
    .kpi-card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.05);
      position: relative;
    }}
    .kpi-label {{ font-size: 0.75rem; text-transform: uppercase; font-weight: 700; color: var(--text-muted); letter-spacing: 0.05em; }}
    .kpi-val {{ font-size: 1.9rem; font-weight: 800; margin: 4px 0 2px 0; color: var(--text); }}
    .kpi-sub {{ font-size: 0.8rem; color: var(--text-muted); }}

    /* Simulator Bar */
    .simulator-box {{
      background: #EFF6FF;
      border: 1px solid #BFDBFE;
      border-radius: 10px;
      padding: 16px 20px;
      margin-bottom: 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }}
    .sim-info h3 {{ font-size: 0.95rem; color: #1E40AF; }}
    .sim-info p {{ font-size: 0.8rem; color: #3B82F6; }}
    .sim-controls {{ display: flex; align-items: center; gap: 12px; }}
    .sim-slider {{ width: 180px; accent-color: var(--primary); cursor: pointer; }}
    .sim-badge {{ font-size: 1.1rem; font-weight: 800; color: #1E40AF; min-width: 55px; }}

    /* Cards & Tables */
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 20px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }}
    .card-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }}
    .card-title {{ font-size: 1.05rem; font-weight: 700; color: var(--text); }}
    .table-container {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 0.88rem; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    th {{ background: #F8FAFC; color: #475569; font-weight: 600; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.03em; }}
    tr:hover td {{ background: #F8FAFC; }}

    /* Badges & Tags */
    .badge {{
      display: inline-flex;
      align-items: center;
      padding: 3px 8px;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 700;
    }}
    .badge-pass {{ background: var(--pass-bg); color: #065F46; }}
    .badge-warn {{ background: var(--warn-bg); color: #92400E; }}
    .badge-fail {{ background: var(--fail-bg); color: #991B1B; }}
    .tag-ehr {{ background: #EEF2FF; color: #4338CA; padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 0.78rem; }}
    code {{ background: #F1F5F9; padding: 2px 5px; border-radius: 4px; font-family: ui-monospace, SFMono-Regular, monospace; font-size: 0.85em; color: #0F172A; }}

    /* Filters Bar */
    .filter-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 14px;
    }}
    .search-input, .select-input {{
      padding: 7px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 0.85rem;
      outline: none;
    }}
    .search-input:focus, .select-input:focus {{ border-color: var(--primary); }}
    .search-input {{ min-width: 220px; flex-grow: 1; }}

    /* Knowledge Graph Layout */
    .graph-wrapper {{
      display: grid;
      grid-template-columns: 1fr 340px;
      gap: 16px;
      height: 640px;
    }}
    #cy-container {{
      background: #FAFAFC;
      border: 1px solid var(--border);
      border-radius: 10px;
      width: 100%;
      height: 100%;
      position: relative;
    }}
    .graph-sidebar {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
      overflow-y: auto;
      height: 100%;
    }}
    .graph-toolbar {{
      position: absolute;
      top: 12px;
      left: 12px;
      z-index: 10;
      background: rgba(255,255,255,0.94);
      backdrop-filter: blur(6px);
      padding: 6px 10px;
      border-radius: 8px;
      border: 1px solid var(--border);
      display: flex;
      gap: 8px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }}
    .graph-legend {{
      position: absolute;
      bottom: 12px;
      left: 12px;
      z-index: 10;
      background: rgba(255,255,255,0.94);
      backdrop-filter: blur(6px);
      padding: 8px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      font-size: 0.72rem;
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      max-width: 560px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }}
    .legend-item {{ display: flex; align-items: center; gap: 5px; font-weight: 500; }}
    .legend-dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}

    /* Drift Explorer */
    .drift-alert-card {{
      border-left: 4px solid var(--fail);
      background: #FFF5F5;
      padding: 14px 18px;
      border-radius: 6px;
      margin-bottom: 12px;
    }}
    .drift-alert-card.warn {{ border-left-color: var(--warn); background: #FFFDF5; }}

    /* Remediation Sandbox & Code Box */
    .code-box {{
      background: #0F172A;
      color: #E2E8F0;
      padding: 16px;
      border-radius: 8px;
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-size: 0.85rem;
      overflow-x: auto;
      white-space: pre;
      position: relative;
    }}
    .copy-btn {{
      position: absolute;
      top: 10px;
      right: 10px;
      background: rgba(255,255,255,0.15);
      color: white;
      border: none;
      padding: 4px 8px;
      border-radius: 4px;
      font-size: 0.75rem;
      cursor: pointer;
    }}
    .copy-btn:hover {{ background: rgba(255,255,255,0.3); }}

    /* Drawer / Modal */
    .drawer-overlay {{
      position: fixed;
      top: 0; left: 0; right: 0; bottom: 0;
      background: rgba(0,0,0,0.4);
      display: none;
      justify-content: flex-end;
      z-index: 1000;
    }}
    .drawer {{
      background: white;
      width: 460px;
      max-width: 90vw;
      height: 100%;
      padding: 24px;
      box-shadow: -4px 0 16px rgba(0,0,0,0.2);
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }}
    .drawer-header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 16px; }}
    .close-btn {{ background: none; border: none; font-size: 1.4rem; cursor: pointer; color: var(--text-muted); }}

    @media (max-width: 960px) {{
      .graph-wrapper {{ grid-template-columns: 1fr; height: auto; }}
      #cy-container {{ height: 480px; }}
    }}
  </style>
</head>
<body>
  <div class="app-container">
    <!-- Top Header -->
    <header class="top-header">
      <div class="header-title">
        <h1>🏥 Clinical Data Quality & P4P Executive Dashboard</h1>
        <p>Health Plan: <strong>{escaped_plan_name}</strong> ({escaped_rubric_id} v{escaped_rubric_version}) &bull; Period: <strong>{escaped_period}</strong> &bull; USCDI: <strong>{escaped_uscdi}</strong></p>
      </div>
      <div class="header-actions">
        <button class="btn btn-outline" onclick="exportData('json')">📥 Export JSON</button>
        <button class="btn btn-outline" onclick="exportData('csv')">📄 Export CSV</button>
        <span class="badge" id="header-status-badge" style="background:{'#10B981' if rep.overall_status == ComplianceStatus.PASS else ('#F59E0B' if rep.overall_status == ComplianceStatus.WARNING else '#EF4444')}; color:white; font-size:0.9rem; padding:6px 14px;">
          {escaped_overall_status} ({rep.overall_p4p_score}%)
        </span>
      </div>
    </header>

    <!-- Navigation Tabs -->
    <nav class="nav-tabs">
      <button class="tab-btn active" onclick="switchTab('tab-overview', this)">📊 Executive P4P Dashboard</button>
      <button class="tab-btn" onclick="switchTab('tab-graph', this)">🕸️ Clinical Knowledge Graph</button>
      <button class="tab-btn" onclick="switchTab('tab-drift', this)">⚖️ Regulatory & Rubric Drift ({len(rep.drift_alerts)})</button>
      <button class="tab-btn" onclick="switchTab('tab-remediation', this)">🛠️ Provider Remediation & SQL</button>
    </nav>

    <!-- TAB 1: EXECUTIVE DASHBOARD -->
    <div id="tab-overview" class="tab-pane active">
      <!-- KPI Grid -->
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Overall P4P Quality Score</div>
          <div class="kpi-val" id="kpi-p4p-val" style="color:{'#10B981' if rep.overall_p4p_score >= target_thresh else '#EF4444'};">{rep.overall_p4p_score}%</div>
          <div class="kpi-sub">Target Threshold: <strong>{target_thresh}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Passing Facilities</div>
          <div class="kpi-val" id="kpi-passing-val" style="color:#10B981;">0 / {len(rep.provider_scores)}</div>
          <div class="kpi-sub" id="kpi-pass-rate-sub">0.0% Pass Rate</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Total Records Evaluated</div>
          <div class="kpi-val">{(rep.total_hl7_evaluated + rep.total_ccda_evaluated):,}</div>
          <div class="kpi-sub">HL7v2: {rep.total_hl7_evaluated:,} | C-CDA: {rep.total_ccda_evaluated:,}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Regulatory Drift Alerts</div>
          <div class="kpi-val" style="color:{'#EF4444' if rep.drift_alerts else '#10B981'};">{len(rep.drift_alerts)}</div>
          <div class="kpi-sub">{f'{len(rep.drift_alerts)} Action Items' if rep.drift_alerts else 'Fully Aligned'}</div>
        </div>
      </div>

      <!-- What-If Simulator -->
      <div class="simulator-box">
        <div class="sim-info">
          <h3>🎛️ P4P Passing Threshold Simulator ("What-If" Analysis)</h3>
          <p>Dynamically adjust the health plan's required pass threshold to model provider network compliance impact.</p>
        </div>
        <div class="sim-controls">
          <label style="font-size:0.85rem; font-weight:600;">Pass Threshold:</label>
          <input type="range" class="sim-slider" id="threshold-slider" min="50" max="100" step="0.5" value="{target_thresh}" oninput="updateThresholdSim(this.value)">
          <span class="sim-badge" id="sim-thresh-display">{target_thresh}%</span>
        </div>
      </div>

      <!-- Clinical Fields Compliance -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Clinical Field Standards Compliance</h2>
        </div>
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>Clinical Field</th>
                <th>Domain</th>
                <th>Target</th>
                <th>Total Records</th>
                <th>Valid</th>
                <th>Invalid</th>
                <th>Missing</th>
                <th>Score</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {"".join([f'''
              <tr>
                <td><strong>{esc(fs.field_name)}</strong><br><small style="color:#64748B;">{esc(fs.field_id)}</small></td>
                <td><code>{esc(fs.domain.value)}</code></td>
                <td>{fs.target_threshold}%</td>
                <td>{fs.total_evaluated:,}</td>
                <td><span style="color:#10B981; font-weight:600;">{fs.valid_count:,}</span></td>
                <td><span style="color:#EF4444; font-weight:600;">{fs.invalid_count:,}</span></td>
                <td><span style="color:#F59E0B; font-weight:600;">{fs.missing_count:,}</span></td>
                <td><strong>{fs.field_quality_percent}%</strong></td>
                <td><span class="badge {'badge-pass' if fs.status == ComplianceStatus.PASS else ('badge-warn' if fs.status == ComplianceStatus.WARNING else 'badge-fail')}">{esc(fs.status.value)}</span></td>
              </tr>
              ''' for fs in rep.field_scores])}
            </tbody>
          </table>
        </div>
      </div>

      <!-- Provider Facility Matrix -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Hospital & Facility Quality Matrix</h2>
        </div>
        <div class="filter-bar">
          <input type="text" class="search-input" id="prov-search" placeholder="🔍 Search facility name, EHR, or issue..." oninput="filterProviders()">
          <select class="select-input" id="ehr-filter" onchange="filterProviders()">
            <option value="ALL">All EHR Systems</option>
          </select>
          <select class="select-input" id="status-filter" onchange="filterProviders()">
            <option value="ALL">All Statuses</option>
            <option value="PASS">PASS Only</option>
            <option value="WARNING">WARNING Only</option>
            <option value="FAIL">FAIL Only</option>
          </select>
        </div>
        <div class="table-container">
          <table id="providers-table">
            <thead>
              <tr>
                <th>Facility Name</th>
                <th>EHR Vendor</th>
                <th>Records</th>
                <th>HL7 Disp (%)</th>
                <th>C-CDA RxNorm (%)</th>
                <th>Combined P4P (%)</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody id="providers-tbody">
              <!-- Rendered via JavaScript -->
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- TAB 2: CLINICAL KNOWLEDGE GRAPH -->
    <div id="tab-graph" class="tab-pane">
      <div class="graph-wrapper">
        <div id="cy-container">
          <div id="cy-canvas" style="width:100%; height:100%;"></div>
          <div class="graph-toolbar">
            <select class="select-input" id="graph-layout-select" onchange="changeGraphLayout(this.value)">
              <option value="cose">Force-Directed Layout</option>
              <option value="breadthfirst">Hierarchical Tree</option>
              <option value="concentric">Concentric Rings</option>
              <option value="circle">Circular Ring</option>
            </select>
            <select class="select-input" id="graph-category-filter" onchange="filterGraphCategory(this.value)">
              <option value="ALL">All Categories</option>
              <option value="Federal Regulatory Standard">Federal Standards</option>
              <option value="Standard Vocabulary">Standard Vocabularies</option>
              <option value="Health Plan Quality Rubric">Health Plan Rubrics</option>
              <option value="Clinical Quality Rule">Clinical Rules</option>
              <option value="EHR System Vendor">EHR Vendors</option>
              <option value="Provider Facility">Provider Facilities</option>
              <option value="Flagged Local Code Discrepancy">Invalid Codes</option>
              <option value="Regulatory & Rubric Drift">Drift Alerts</option>
            </select>
            <button class="btn btn-secondary" onclick="resetGraphView()">🔄 Center & Fit</button>
          </div>
          <div class="graph-legend">
            <div class="legend-item"><span class="legend-dot" style="background:#2563EB;"></span> Standard (USCDI)</div>
            <div class="legend-item"><span class="legend-dot" style="background:#0284C7;"></span> Vocabulary (RxNorm/UB04)</div>
            <div class="legend-item"><span class="legend-dot" style="background:#7C3AED;"></span> Rubric</div>
            <div class="legend-item"><span class="legend-dot" style="background:#0D9488;"></span> Rule</div>
            <div class="legend-item"><span class="legend-dot" style="background:#D97706;"></span> EHR</div>
            <div class="legend-item"><span class="legend-dot" style="background:#10B981;"></span> Pass Provider</div>
            <div class="legend-item"><span class="legend-dot" style="background:#F59E0B;"></span> Warn Provider</div>
            <div class="legend-item"><span class="legend-dot" style="background:#EF4444;"></span> Fail Provider</div>
            <div class="legend-item"><span class="legend-dot" style="background:#E11D48;"></span> Invalid Code</div>
            <div class="legend-item"><span class="legend-dot" style="background:#EA580C;"></span> Drift</div>
          </div>
        </div>
        <div class="graph-sidebar" id="graph-sidebar-info">
          <h3 style="font-size:1.05rem; margin-bottom:8px; color:#1E293B;">Node Inspector</h3>
          <p style="font-size:0.85rem; color:var(--text-muted);">Click on any circular node in the knowledge graph to focus its network connections, examine clinical rules, and view compliance remediation details.</p>
        </div>
      </div>
    </div>

    <!-- TAB 3: REGULATORY DRIFT EXPLORER -->
    <div id="tab-drift" class="tab-pane">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Regulatory & Health Plan Rubric Drift Analysis</h2>
        </div>
        <p style="font-size:0.88rem; color:var(--text-muted); margin-bottom:16px;">
          Detected discrepancies between active health plan rules, previous periods, and federal USCDI standards.
        </p>
        <div id="drift-cards-container">
          <!-- Rendered via JavaScript -->
        </div>
      </div>
    </div>

    <!-- TAB 4: REMEDIATION & CODE STUDIO -->
    <div id="tab-remediation" class="tab-pane">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Provider Remediation Action Plan Generator</h2>
        </div>
        <div style="display:flex; gap:12px; align-items:center; margin-bottom:16px;">
          <label style="font-size:0.88rem; font-weight:600;">Select Facility:</label>
          <select class="select-input" id="remediation-facility-select" onchange="generateRemediationMemo()">
            <!-- Populated via JS -->
          </select>
        </div>
        <div id="remediation-memo-output" style="background:#F8FAFC; border:1px solid var(--border); border-radius:8px; padding:16px; font-size:0.88rem;">
          <!-- Generated via JS -->
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">BigQuery Gold View DDL</h2>
        </div>
        <div class="code-box">
          <button class="copy-btn" onclick="copyText('bq-sql-code')">📋 Copy SQL</button>
          <pre id="bq-sql-code">{escaped_sql_view}</pre>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Looker LookML Semantic Layer</h2>
        </div>
        <div class="code-box">
          <button class="copy-btn" onclick="copyText('lookml-code')">📋 Copy LookML</button>
          <pre id="lookml-code">{escaped_lookml}</pre>
        </div>
      </div>
    </div>
  </div>

  <!-- Provider Detail Drawer -->
  <div class="drawer-overlay" id="drawer-overlay" onclick="closeDrawer(event)">
    <div class="drawer" id="drawer-content" onclick="event.stopPropagation()">
      <div class="drawer-header">
        <h3 id="drawer-title" style="font-size:1.1rem;">Facility Details</h3>
        <button class="close-btn" onclick="closeDrawer()">&times;</button>
      </div>
      <div id="drawer-body" style="font-size:0.88rem;"></div>
    </div>
  </div>

  <!-- EMBEDDED DATA ISLAND -->
  <script id="reconciliation-data" type="application/json">
{json_data_str}
  </script>

  <!-- APPLICATION JAVASCRIPT -->
  <script>
    const APP_DATA = JSON.parse(document.getElementById('reconciliation-data').textContent);
    let cyInstance = null;
    let currentPassThreshold = {target_thresh};

    function escapeHtml(val) {{
      return String(val ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }}

    function safeColor(val, fallback = '#3B82F6') {{
      return /^#[0-9a-fA-F]{{3,8}}$/.test(String(val || '')) ? val : fallback;
    }}

    function csvCell(val) {{
      return '"' + String(val ?? '').replace(/"/g, '""') + '"';
    }}

    // Initialize application on load
    document.addEventListener('DOMContentLoaded', () => {{
      document.getElementById('providers-tbody').addEventListener('click', (evt) => {{
        const btn = evt.target.closest('.inspect-provider-btn');
        if (btn) openDrawer(btn.dataset.providerId);
      }});
      populateEHRFilter();
      populateRemediationSelect();
      updateThresholdSim(currentPassThreshold);
      try {{
        initCytoscape();
      }} catch (err) {{
        console.error('Knowledge Graph initialization failed:', err);
        const canvas = document.getElementById('cy-canvas');
        if (canvas) {{
          canvas.innerHTML = '<div style="padding:80px 40px; text-align:center; color:#64748B;">Knowledge Graph could not be rendered.</div>';
        }}
      }}
      renderDriftAlerts();
      generateRemediationMemo();
    }});

    // Tab Navigation
    function switchTab(tabId, btn) {{
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-pane').forEach(pane => pane.classList.remove('active'));
      if (btn) btn.classList.add('active');
      document.getElementById(tabId).classList.add('active');

      if (tabId === 'tab-graph' && cyInstance) {{
        setTimeout(() => {{ cyInstance.resize(); cyInstance.fit(null, 30); }}, 60);
      }}
    }}

    // Threshold Simulator
    function updateThresholdSim(val) {{
      currentPassThreshold = parseFloat(val);
      document.getElementById('sim-thresh-display').textContent = val + '%';
      document.getElementById('threshold-slider').value = val;
      renderProviders();
    }}

    // Populate EHR filter dropdown
    function populateEHRFilter() {{
      const ehrSelect = document.getElementById('ehr-filter');
      const ehrs = [...new Set(APP_DATA.report.provider_scores.map(p => p.ehr_system).filter(Boolean))].sort();
      ehrs.forEach(ehr => {{
        const opt = document.createElement('option');
        opt.value = ehr;
        opt.textContent = ehr;
        ehrSelect.appendChild(opt);
      }});
    }}

    // Render Provider Table with Dynamic Threshold
    function renderProviders() {{
      const tbody = document.getElementById('providers-tbody');
      const search = (document.getElementById('prov-search').value || '').toLowerCase();
      const ehrFilter = document.getElementById('ehr-filter').value;
      const statusFilter = document.getElementById('status-filter').value;

      let passCount = 0;
      let html = '';

      APP_DATA.report.provider_scores.forEach(p => {{
        // Dynamic status based on threshold simulator
        const isPass = p.combined_p4p_score >= currentPassThreshold;
        const currentStatus = isPass ? 'PASS' : (p.combined_p4p_score >= (currentPassThreshold - 10) ? 'WARNING' : 'FAIL');
        if (isPass) passCount++;

        // Filters
        if (ehrFilter !== 'ALL' && p.ehr_system !== ehrFilter) return;
        if (statusFilter !== 'ALL' && currentStatus !== statusFilter) return;
        if (search && !p.provider_name.toLowerCase().includes(search) && !p.ehr_system.toLowerCase().includes(search) && !p.provider_id.toLowerCase().includes(search)) return;

        const badgeClass = currentStatus === 'PASS' ? 'badge-pass' : (currentStatus === 'WARNING' ? 'badge-warn' : 'badge-fail');
        const scoreColor = isPass ? '#10B981' : '#EF4444';

        html += `
          <tr>
            <td><strong>${{escapeHtml(p.provider_name)}}</strong><br><small style="color:#64748B;">ID: ${{escapeHtml(p.provider_id)}} &bull; ${{escapeHtml(p.facility_type)}}</small></td>
            <td><span class="tag-ehr">${{escapeHtml(p.ehr_system)}}</span></td>
            <td>${{Number(p.total_records).toLocaleString()}}</td>
            <td><strong>${{escapeHtml(p.hl7_disposition_score)}}%</strong></td>
            <td><strong>${{escapeHtml(p.ccda_rxnorm_score)}}%</strong></td>
            <td><strong style="color:${{scoreColor}}; font-size:1.05rem;">${{escapeHtml(p.combined_p4p_score)}}%</strong></td>
            <td><span class="badge ${{badgeClass}}">${{escapeHtml(currentStatus)}}</span></td>
            <td><button class="btn btn-secondary inspect-provider-btn" style="padding:4px 8px; font-size:0.75rem;" data-provider-id="${{escapeHtml(p.provider_id)}}">🔍 Inspect</button></td>
          </tr>
        `;
      }});

      tbody.innerHTML = html || '<tr><td colspan="8" style="text-align:center; color:#64748B; padding:20px;">No provider facilities matching filter criteria.</td></tr>';

      // Update KPI Tiles
      const totalProviders = APP_DATA.report.provider_scores.length;
      const passRate = totalProviders > 0 ? ((passCount / totalProviders) * 100).toFixed(1) : '0.0';
      document.getElementById('kpi-passing-val').innerHTML = `${{passCount}} <span style="font-size:1rem; color:#64748B;">/ ${{totalProviders}}</span>`;
      document.getElementById('kpi-pass-rate-sub').textContent = `${{passRate}}% Facility Pass Rate`;
    }}

    function filterProviders() {{
      renderProviders();
    }}

    // Cytoscape Knowledge Graph Setup
    function initCytoscape() {{
      const canvas = document.getElementById('cy-canvas');
      if (!window.cytoscape) {{
        canvas.innerHTML = '<div style="padding:80px 40px; text-align:center; color:#64748B;">Knowledge Graph renderer loaded in offline fallback mode.</div>';
        return;
      }}

      const elements = [];
      APP_DATA.graph.nodes.forEach(n => {{
        elements.push({{
          data: {{
            id: n.id,
            label: n.label,
            full_title: n.full_title || n.label,
            category: n.category,
            type: n.type,
            color: safeColor(n.color, '#3B82F6'),
            size: n.size || 30,
            raw: n
          }}
        }});
      }});

      APP_DATA.graph.edges.forEach(e => {{
        elements.push({{
          data: {{
            id: e.id,
            source: e.source,
            target: e.target,
            label: e.label || '',
            relation: e.relation
          }}
        }});
      }});

      cyInstance = cytoscape({{
        container: canvas,
        elements: elements,
        style: [
          {{
            selector: 'node',
            style: {{
              'shape': 'ellipse',
              'width': 'data(size)',
              'height': 'data(size)',
              'background-color': 'data(color)',
              'border-width': 2.5,
              'border-color': '#FFFFFF',
              'label': 'data(label)',
              'font-size': '10px',
              'font-weight': '600',
              'color': '#0F172A',
              'text-valign': 'bottom',
              'text-margin-y': 4,
              'text-background-opacity': 0.85,
              'text-background-color': '#FFFFFF',
              'text-background-padding': 2,
              'text-background-shape': 'roundrectangle',
              'transition-property': 'opacity, border-width, border-color',
              'transition-duration': '0.15s'
            }}
          }},
          {{
            selector: 'edge',
            style: {{
              'width': 1.3,
              'line-color': '#CBD5E1',
              'target-arrow-color': '#94A3B8',
              'target-arrow-shape': 'triangle',
              'arrow-scale': 0.75,
              'curve-style': 'bezier',
              'transition-property': 'opacity, width, line-color',
              'transition-duration': '0.15s'
            }}
          }},
          {{
            selector: 'node.highlighted',
            style: {{
              'border-width': 4,
              'border-color': '#2563EB',
              'opacity': 1.0
            }}
          }},
          {{
            selector: 'edge.highlighted',
            style: {{
              'line-color': '#2563EB',
              'target-arrow-color': '#2563EB',
              'width': 2.2,
              'opacity': 1.0,
              'label': 'data(label)',
              'font-size': '8px',
              'color': '#1E40AF',
              'text-rotation': 'autorotate'
            }}
          }},
          {{
            selector: '.dimmed',
            style: {{
              'opacity': 0.18
            }}
          }}
        ],
        layout: {{
          name: 'cose',
          animate: false,
          idealEdgeLength: 55,
          nodeOverlap: 18,
          refresh: 20
        }}
      }});

      // Tap on node -> Focus & Highlight
      cyInstance.on('tap', 'node', function(evt) {{
        const node = evt.target;
        highlightNode(node);
        showNodeDetails(node.data('raw'));
      }});

      // Tap on background -> Reset Highlight
      cyInstance.on('tap', function(evt) {{
        if (evt.target === cyInstance) {{
          resetHighlight();
        }}
      }});
    }}

    function highlightNode(node) {{
      cyInstance.elements().removeClass('highlighted dimmed');
      const neighborhood = node.neighborhood().add(node);
      cyInstance.elements().not(neighborhood).addClass('dimmed');
      node.addClass('highlighted');
      node.connectedEdges().addClass('highlighted');
    }}

    function resetHighlight() {{
      cyInstance.elements().removeClass('highlighted dimmed');
      const side = document.getElementById('graph-sidebar-info');
      side.innerHTML = `
        <h3 style="font-size:1.05rem; margin-bottom:8px; color:#1E293B;">Node Inspector</h3>
        <p style="font-size:0.85rem; color:var(--text-muted);">Click on any circular node in the knowledge graph to focus its network connections, examine clinical rules, and view compliance remediation details.</p>
      `;
    }}

    function showNodeDetails(n) {{
      const side = document.getElementById('graph-sidebar-info');
      const nodeColor = safeColor(n.color, '#3B82F6');
      let detailsHtml = `
        <div style="border-bottom:1px solid var(--border); padding-bottom:10px; margin-bottom:12px;">
          <span class="badge" style="background:${{nodeColor}}; color:white;">${{escapeHtml(n.category)}}</span>
          <h4 style="font-size:1.05rem; margin-top:8px; color:#0F172A;">${{escapeHtml(n.full_title || n.label)}}</h4>
        </div>
      `;

      if (n.type === 'provider') {{
        detailsHtml += `
          <p><strong>Provider ID:</strong> <code>${{escapeHtml(n.provider_id)}}</code></p>
          <p><strong>Facility Type:</strong> ${{escapeHtml(n.facility_type)}}</p>
          <p><strong>EHR Platform:</strong> <span class="tag-ehr">${{escapeHtml(n.ehr_system)}}</span></p>
          <p><strong>P4P Quality Score:</strong> <strong style="color:${{nodeColor}};">${{escapeHtml(n.combined_p4p_score)}}% (${{escapeHtml(n.status)}})</strong></p>
          <p><strong>HL7 Disposition:</strong> ${{escapeHtml(n.hl7_disposition_score)}}%</p>
          <p><strong>C-CDA RxNorm:</strong> ${{escapeHtml(n.ccda_rxnorm_score)}}%</p>
          <p><strong>Records Audited:</strong> ${{Number(n.total_records).toLocaleString()}}</p>
          <div style="margin-top:10px;">
            <strong>Detected Local Code Errors:</strong>
            <ul style="margin-left:16px; margin-top:4px; font-size:0.82rem; color:#EF4444;">
              ${{(n.non_standard_codes || []).map(c => `<li><code>${{escapeHtml(c)}}</code></li>`).join('') || '<li>None detected</li>'}}
            </ul>
          </div>
        `;
      }} else if (n.type === 'violation') {{
        detailsHtml += `
          <p><strong>Flagged Invalid Code:</strong> <code>${{escapeHtml(n.code_value)}}</code></p>
          <p><strong>Source Hospital:</strong> ${{escapeHtml(n.source_provider)}}</p>
          <p><strong>EHR Platform:</strong> ${{escapeHtml(n.ehr_vendor)}}</p>
          <p style="margin-top:10px; color:#DC2626; background:#FEF2F2; padding:8px; border-radius:6px;">
            <strong>Remediation:</strong> Map local EHR code to standard RxNorm CUI or UB-04 FL 17 code.
          </p>
        `;
      }} else if (n.type === 'clinical_rule') {{
        detailsHtml += `
          <p><strong>Domain:</strong> <code>${{escapeHtml(n.domain)}}</code></p>
          <p><strong>Quality Percent:</strong> ${{escapeHtml(n.quality_percent)}}% (Target: ${{escapeHtml(n.target_threshold)}}%)</p>
          <p><strong>Status:</strong> <span class="badge" style="background:${{nodeColor}}; color:white;">${{escapeHtml(n.status)}}</span></p>
          <p><strong>Valid Records:</strong> ${{n.valid_count?.toLocaleString()}}</p>
          <p><strong>Invalid Records:</strong> ${{n.invalid_count?.toLocaleString()}}</p>
          <p><strong>Missing Records:</strong> ${{n.missing_count?.toLocaleString()}}</p>
        `;
      }} else if (n.type === 'drift') {{
        detailsHtml += `
          <p><strong>Severity:</strong> <span class="badge badge-fail">${{escapeHtml(n.severity)}}</span></p>
          <p><strong>Description:</strong> ${{escapeHtml(n.description)}}</p>
          <p><strong>Recommended Action:</strong> ${{escapeHtml(n.recommended_action)}}</p>
        `;
      }} else if (n.type === 'ehr_vendor') {{
        detailsHtml += `
          <p><strong>EHR Platform:</strong> ${{escapeHtml(n.vendor_name)}}</p>
          <p style="margin-top:6px; color:var(--text-muted);">EHR platform transmitting monthly clinical messages and C-CDA payloads.</p>
        `;
      }} else {{
        detailsHtml += `<p style="color:var(--text-muted);">${{escapeHtml(n.description || 'Standard ontology node.')}}</p>`;
      }}

      side.innerHTML = detailsHtml;
    }}

    function changeGraphLayout(layoutName) {{
      if (!cyInstance) return;
      cyInstance.layout({{ name: layoutName, animate: true }}).run();
    }}

    function filterGraphCategory(cat) {{
      if (!cyInstance) return;
      resetHighlight();
      if (cat === 'ALL') {{
        cyInstance.elements().show();
      }} else {{
        cyInstance.elements().hide();
        cyInstance.nodes().filter(n => n.data('category') === cat).show().neighborhood().show();
      }}
    }}

    function resetGraphView() {{
      if (!cyInstance) return;
      resetHighlight();
      cyInstance.fit(null, 30);
    }}

    // Render Drift Alerts
    function renderDriftAlerts() {{
      const container = document.getElementById('drift-cards-container');
      if (!APP_DATA.report.drift_alerts || APP_DATA.report.drift_alerts.length === 0) {{
        container.innerHTML = '<div style="padding:20px; background:#D1FAE5; color:#065F46; border-radius:6px;">✅ No drift detected. All rules conform to active USCDI and rubric standards.</div>';
        return;
      }}

      let html = '';
      APP_DATA.report.drift_alerts.forEach((d, idx) => {{
        const isCrit = d.severity === 'CRITICAL' || d.severity === 'HIGH';
        html += `
          <div class="drift-alert-card ${{isCrit ? '' : 'warn'}}">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <strong style="color:${{isCrit ? '#991B1B' : '#92400E'}};">[${{escapeHtml(d.severity)}}] ${{escapeHtml(d.title)}}</strong>
              <span class="badge" style="background:${{isCrit ? '#FEE2E2' : '#FEF3C7'}}; color:${{isCrit ? '#991B1B' : '#92400E'}};">${{escapeHtml(d.drift_type)}}</span>
            </div>
            <p style="margin:6px 0; font-size:0.88rem; color:#334155;">${{escapeHtml(d.description)}}</p>
            <div style="font-size:0.82rem; color:#1E293B; background:rgba(255,255,255,0.7); padding:8px; border-radius:4px; margin-top:6px;">
              <strong>Recommended Action:</strong> ${{escapeHtml(d.recommended_action)}}
            </div>
          </div>
        `;
      }});
      container.innerHTML = html;
    }}

    // Remediation Generator
    function populateRemediationSelect() {{
      const sel = document.getElementById('remediation-facility-select');
      APP_DATA.report.provider_scores.forEach(p => {{
        const opt = document.createElement('option');
        opt.value = p.provider_id;
        opt.textContent = `${{p.provider_name}} (${{p.status}}) - ${{p.combined_p4p_score}}%`;
        sel.appendChild(opt);
      }});
    }}

    function generateRemediationMemo() {{
      const provId = document.getElementById('remediation-facility-select').value;
      const prov = APP_DATA.report.provider_scores.find(p => p.provider_id === provId);
      const output = document.getElementById('remediation-memo-output');
      if (!prov) {{
        output.textContent = 'No provider facilities available for remediation memo generation.';
        return;
      }}

      const flaggedCodesList = prov.non_standard_codes_detected.length > 0
        ? prov.non_standard_codes_detected.map(c => `  - Flagged EHR local code: <code>${{escapeHtml(c)}}</code> -> Remap to standard RxNorm or UB-04 code`).join('<br>')
        : '  - No unmapped code tokens detected; verify message completeness and segment delimiters.';

      const reasonsHtml = prov.non_compliant_reasons.length > 0
        ? prov.non_compliant_reasons.map(r => escapeHtml(r)).join('<br>')
        : 'None';

      output.innerHTML = `
        <h4 style="margin-bottom:8px; color:#1E293B;">EHR Remediation Action Item: ${{escapeHtml(prov.provider_name)}} (ID: ${{escapeHtml(prov.provider_id)}})</h4>
        <p><strong>EHR Vendor Platform:</strong> <span class="tag-ehr">${{escapeHtml(prov.ehr_system)}}</span> &bull; <strong>Current Score:</strong> ${{escapeHtml(prov.combined_p4p_score)}}% (${{escapeHtml(prov.status)}})</p>
        <hr style="margin:10px 0; border:none; border-top:1px solid #CBD5E1;">
        <p><strong>Primary Deficiencies:</strong></p>
        <div style="color:#DC2626; margin:6px 0;">${{reasonsHtml}}</div>
        <p style="margin-top:10px;"><strong>Terminology Remediation Instructions:</strong></p>
        <div style="background:white; padding:10px; border-radius:4px; border:1px solid #E2E8F0; margin-top:4px;">
          ${{flaggedCodesList}}
        </div>
      `;
    }}

    // Drawer functions
    function openDrawer(providerId) {{
      const prov = APP_DATA.report.provider_scores.find(p => p.provider_id === providerId);
      if (!prov) return;

      document.getElementById('drawer-title').textContent = prov.provider_name;
      document.getElementById('drawer-body').innerHTML = `
        <div style="margin-bottom:16px;">
          <p><strong>Provider ID:</strong> <code>${{escapeHtml(prov.provider_id)}}</code></p>
          <p><strong>Facility Type:</strong> ${{escapeHtml(prov.facility_type)}}</p>
          <p><strong>EHR Platform:</strong> <span class="tag-ehr">${{escapeHtml(prov.ehr_system)}}</span></p>
          <p><strong>Total Audited Records:</strong> ${{Number(prov.total_records).toLocaleString()}} (HL7: ${{escapeHtml(prov.hl7_records)}}, CCDA: ${{escapeHtml(prov.ccda_records)}})</p>
        </div>
        <div style="background:#F8FAFC; padding:12px; border-radius:6px; margin-bottom:16px;">
          <p><strong>HL7 Disposition Quality:</strong> ${{escapeHtml(prov.hl7_disposition_score)}}%</p>
          <p><strong>C-CDA RxNorm Quality:</strong> ${{escapeHtml(prov.ccda_rxnorm_score)}}%</p>
          <p style="font-size:1.1rem; margin-top:4px;"><strong>Composite P4P Score:</strong> <span style="color:${{prov.combined_p4p_score >= currentPassThreshold ? '#10B981' : '#EF4444'}};">${{escapeHtml(prov.combined_p4p_score)}}%</span></p>
        </div>
        <h4 style="margin-bottom:6px;">Non-Compliance Root Causes:</h4>
        <ul style="margin-left:18px; margin-bottom:16px; color:#EF4444;">
          ${{prov.non_compliant_reasons.map(r => `<li>${{escapeHtml(r)}}</li>`).join('') || '<li>All quality targets met.</li>'}}
        </ul>
        <h4 style="margin-bottom:6px;">Detected Non-Standard Codes:</h4>
        <div style="margin-bottom:16px;">
          ${{prov.non_standard_codes_detected.map(c => `<code>${{escapeHtml(c)}}</code> `).join('') || '<span style="color:#10B981;">No invalid codes</span>'}}
        </div>
      `;
      document.getElementById('drawer-overlay').style.display = 'flex';
    }}

    function closeDrawer() {{
      document.getElementById('drawer-overlay').style.display = 'none';
    }}

    // Export Helpers
    function exportData(format) {{
      if (format === 'json') {{
        const blob = new Blob([JSON.stringify(APP_DATA.report, null, 2)], {{ type: 'application/json' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `scorecard_${{APP_DATA.report.plan_name.toLowerCase().replace(/\\s+/g, '_')}}_${{APP_DATA.report.evaluated_period}}.json`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }} else if (format === 'csv') {{
        let csv = "Provider ID,Provider Name,EHR System,Combined Score (%),HL7 Score (%),CCDA Score (%),Status\\n";
        APP_DATA.report.provider_scores.forEach(p => {{
          csv += [
            csvCell(p.provider_id),
            csvCell(p.provider_name),
            csvCell(p.ehr_system),
            p.combined_p4p_score,
            p.hl7_disposition_score,
            p.ccda_rxnorm_score,
            csvCell(p.status),
          ].join(',') + "\\n";
        }});
        const blob = new Blob([csv], {{ type: 'text/csv;charset=utf-8' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `scorecard_${{APP_DATA.report.plan_name.toLowerCase().replace(/\\s+/g, '_')}}_${{APP_DATA.report.evaluated_period}}.csv`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }}
    }}

    function copyText(elemId) {{
      const text = document.getElementById(elemId).textContent;
      navigator.clipboard.writeText(text).then(() => {{
        alert('Copied to clipboard!');
      }});
    }}
  </script>
</body>
</html>
"""
        return html
