"""
Canvas UI Dashboard Generator.
Renders standalone, interactive HTML5/JS/CSS executive dashboards and knowledge graph
visualizations designed for agent harness Canvas iframes.
"""

import base64
from dataclasses import asdict
import hashlib
import html as html_lib
import json
from typing import Any, Dict, Optional, Tuple
from ..bigquery.sql_generator import validate_transaction_month
from ..bigquery.view_updater import BigQueryViewUpdater
from ..rules.models import (
    ComplianceStatus,
    DEFAULT_OVERALL_PASS_THRESHOLD,
    DEFAULT_WARNING_MARGIN,
    HealthPlanRubric,
    ReconciliationReport,
    USCDISpecification,
    validate_finite_float,
)
from ._canvas_assets import DASHBOARD_CSS, DASHBOARD_JS_TEMPLATE, THEME_INIT_JS_TEMPLATE
from .knowledge_graph import (
    ClinicalKnowledgeGraphBuilder,
    GRAPH_CATEGORY_OPTIONS,
    GRAPH_LEGEND_ITEMS,
)
from .looker_sync import LookerSemanticLayerSync

_THEME_STORAGE_KEY = "clinical-dashboard-theme"

_JSON_HTML_ESCAPE_TABLE = str.maketrans({
    "&": "\\u0026",
    "<": "\\u003c",
    ">": "\\u003e",
    "\u2028": "\\u2028",
    "\u2029": "\\u2029",
})

_STATUS_BADGE_CLASSES = {
    ComplianceStatus.PASS: "badge-pass",
    ComplianceStatus.WARNING: "badge-warn",
    ComplianceStatus.FAIL: "badge-fail",
}

_HEADER_STATUS_CLASSES = {
    ComplianceStatus.PASS: "header-status-pass",
    ComplianceStatus.WARNING: "header-status-warn",
    ComplianceStatus.FAIL: "header-status-fail",
}


_CYTOSCAPE_CDN_URL = "https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.28.1/cytoscape.min.js"


def _escape_html(val: Any) -> str:
    return html_lib.escape(str(val), quote=True)


def _csp_sha256(content: str) -> str:
    """Computes a CSP `'sha256-...'` digest over exact inline script or style text."""
    digest = hashlib.sha256(content.encode("utf-8")).digest()
    return f"'sha256-{base64.b64encode(digest).decode('ascii')}'"


def resolve_code_artifacts(
    report: ReconciliationReport,
    rubric: Optional[HealthPlanRubric],
) -> Tuple[str, str]:
    """Resolves BigQuery Gold DDL and LookML view strings for valid YYYY-MM periods."""
    sql_view_text = report.recommended_sql_view
    lookml_text = report.lookml_view_definition
    if rubric is None or (sql_view_text and lookml_text):
        return sql_view_text, lookml_text

    # Custom non-YYYY-MM evaluation periods cannot be formatted into monthly BigQuery/LookML views.
    try:
        transaction_month = validate_transaction_month(report.evaluated_period)
    except ValueError:
        return sql_view_text, lookml_text

    if not sql_view_text:
        sql_view_text = BigQueryViewUpdater().generate_gold_view_ddl(
            rubric=rubric,
            transaction_month=transaction_month,
        )
    if not lookml_text:
        lookml_text = LookerSemanticLayerSync().generate_lookml_view(
            rubric=rubric,
            transaction_month=transaction_month,
        )
    return sql_view_text, lookml_text


_GRAPH_CATEGORY_OPTIONS_HTML = "\n".join(
    f'              <option value="{_escape_html(category)}">{_escape_html(label)}</option>'
    for category, label in GRAPH_CATEGORY_OPTIONS
)

_GRAPH_LEGEND_CSS = "\n".join(
    f"    .legend-dot-{idx} {{ background: {color}; }}"
    for idx, (color, _) in enumerate(GRAPH_LEGEND_ITEMS)
)

_DASHBOARD_STYLE_TEXT = f"{DASHBOARD_CSS}{_GRAPH_LEGEND_CSS}\n"
_DASHBOARD_STYLE_HASH = _csp_sha256(_DASHBOARD_STYLE_TEXT)

_GRAPH_LEGEND_ITEMS_HTML = "\n".join(
    f'            <div class="legend-item"><span class="legend-dot legend-dot-{idx}"></span> {_escape_html(label)}</div>'
    for idx, (_, label) in enumerate(GRAPH_LEGEND_ITEMS)
)


class CanvasDashboardGenerator:
    """Generates standalone, reactive Canvas HTML dashboards with interactive graph visualizations."""

    def __init__(
        self,
        report: ReconciliationReport,
        rubric: Optional[HealthPlanRubric] = None,
        uscdi_spec: Optional[USCDISpecification] = None,
        graph_data: Optional[Dict[str, Any]] = None,
        report_dict: Optional[Dict[str, Any]] = None,
    ):
        self.report = report
        self.rubric = rubric
        self.uscdi_spec = uscdi_spec
        self._report_dict = report_dict
        self.graph_data = (
            graph_data
            if graph_data is not None
            else ClinicalKnowledgeGraphBuilder.build_graph(report, rubric, uscdi_spec)
        )

    def _build_payload_json(self, report_dict: Dict[str, Any]) -> str:
        full_payload = {
            "report": report_dict,
            "graph": self.graph_data,
        }
        return json.dumps(
            full_payload, separators=(",", ":"), allow_nan=False
        ).translate(_JSON_HTML_ESCAPE_TABLE)

    def _render_field_rows(self) -> str:
        rows = []
        for fs in self.report.field_scores:
            badge_class = _STATUS_BADGE_CLASSES.get(fs.status, "badge-fail")
            target_threshold = validate_finite_float(fs.target_threshold, "target_threshold")
            field_quality_percent = validate_finite_float(
                fs.field_quality_percent, "field_quality_percent"
            )
            rows.append(
                f"""
              <tr>
                <td><strong>{_escape_html(fs.field_name)}</strong><br><small class="text-muted">{_escape_html(fs.field_id)}</small></td>
                <td><code>{_escape_html(fs.domain.value)}</code></td>
                <td>{target_threshold}%</td>
                <td>{fs.total_evaluated:,}</td>
                <td><span class="count-pass">{fs.valid_count:,}</span></td>
                <td><span class="count-fail">{fs.invalid_count:,}</span></td>
                <td><span class="count-warn">{fs.missing_count:,}</span></td>
                <td><strong>{field_quality_percent}%</strong></td>
                <td><span class="badge {badge_class}">{_escape_html(fs.status.value)}</span></td>
              </tr>
              """
            )
        return "".join(rows)

    def _render_header(self, escaped_plan_name: str, overall_p4p_score: float) -> str:
        rep = self.report
        escaped_rubric_id = _escape_html(rep.rubric_id)
        escaped_rubric_version = _escape_html(rep.rubric_version)
        escaped_period = _escape_html(rep.evaluated_period)
        escaped_uscdi = _escape_html(rep.uscdi_version.upper())
        escaped_overall_status = _escape_html(rep.overall_status.value)
        header_status_class = _HEADER_STATUS_CLASSES.get(rep.overall_status, "header-status-fail")
        return f"""    <!-- Top Header -->
    <header class="top-header">
      <div class="header-title">
        <h1>🏥 Clinical Data Quality & P4P Executive Dashboard</h1>
        <p>Health Plan: <strong>{escaped_plan_name}</strong> ({escaped_rubric_id} v{escaped_rubric_version}) &bull; Period: <strong>{escaped_period}</strong> &bull; USCDI: <strong>{escaped_uscdi}</strong></p>
      </div>
      <div class="header-actions">
        <div id="themeSelector" class="theme-selector" role="group" aria-label="Color theme">
          <button type="button" id="themeBtnLight" class="theme-selector-btn" data-theme="light" title="Light theme" aria-label="Light theme" aria-pressed="false">
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="4"></circle>
              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>
            </svg>
          </button>
          <button type="button" id="themeBtnDark" class="theme-selector-btn" data-theme="dark" title="Dark theme" aria-label="Dark theme" aria-pressed="false">
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
            </svg>
          </button>
          <button type="button" id="themeBtnSystem" class="theme-selector-btn" data-theme="system" title="System theme" aria-label="System theme" aria-pressed="false">
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <rect x="2" y="3" width="20" height="14" rx="2"></rect>
              <path d="M8 21h8M12 17v4"></path>
            </svg>
          </button>
        </div>
        <button type="button" class="btn btn-outline" data-export-format="json">📥 Export JSON</button>
        <button type="button" class="btn btn-outline" data-export-format="csv">📄 Export CSV</button>
        <span class="badge header-status-badge {header_status_class}" id="header-status-badge">
          {escaped_overall_status} ({overall_p4p_score}%)
        </span>
      </div>
    </header>"""

    def _render_overview_tab(
        self, overall_p4p_score: float, target_thresh: float, slider_min: int
    ) -> str:
        rep = self.report
        p4p_val_class = "text-pass" if overall_p4p_score >= target_thresh else "text-fail"
        drift_count = len(rep.drift_alerts)
        drift_val_class = "text-fail" if drift_count else "text-pass"
        drift_sub_text = f"{drift_count} Action Items" if drift_count else "Fully Aligned"
        field_rows_html = self._render_field_rows()
        return f"""    <!-- TAB 1: EXECUTIVE DASHBOARD -->
    <div id="tab-overview" class="tab-pane active" role="tabpanel">
      <!-- KPI Grid -->
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Overall P4P Quality Score</div>
          <div class="kpi-val {p4p_val_class}" id="kpi-p4p-val">{overall_p4p_score}%</div>
          <div class="kpi-sub">Target Threshold: <strong>{target_thresh}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Passing Facilities</div>
          <div class="kpi-val text-pass" id="kpi-passing-val">0 / {len(rep.provider_scores)}</div>
          <div class="kpi-sub" id="kpi-pass-rate-sub">0.0% Pass Rate</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Total Records Evaluated</div>
          <div class="kpi-val">{(rep.total_hl7_evaluated + rep.total_ccda_evaluated):,}</div>
          <div class="kpi-sub">HL7v2: {rep.total_hl7_evaluated:,} | C-CDA: {rep.total_ccda_evaluated:,}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Regulatory Drift Alerts</div>
          <div class="kpi-val {drift_val_class}">{drift_count}</div>
          <div class="kpi-sub">{drift_sub_text}</div>
        </div>
      </div>

      <!-- What-If Simulator -->
      <div class="simulator-box">
        <div class="sim-info">
          <h3>🎛️ P4P Passing Threshold Simulator ("What-If" Analysis)</h3>
          <p>Dynamically adjust the health plan's required pass threshold to model provider network compliance impact.</p>
        </div>
        <div class="sim-controls">
          <label for="threshold-slider" class="sim-label">Pass Threshold:</label>
          <input type="range" class="sim-slider" id="threshold-slider" min="{slider_min}" max="100" step="0.5" value="{target_thresh}">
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
              {field_rows_html}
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
          <input type="text" class="search-input" id="prov-search" aria-label="Search facilities, EHR systems, or issues" placeholder="🔍 Search facility name, EHR, or issue...">
          <select class="select-input" id="ehr-filter" aria-label="Filter by EHR system">
            <option value="ALL">All EHR Systems</option>
          </select>
          <select class="select-input" id="status-filter" aria-label="Filter by compliance status">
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
    </div>"""

    @staticmethod
    def _render_graph_tab() -> str:
        return f"""    <!-- TAB 2: CLINICAL KNOWLEDGE GRAPH -->
    <div id="tab-graph" class="tab-pane" role="tabpanel">
      <div class="graph-wrapper">
        <div id="cy-container">
          <div id="cy-canvas"></div>
          <div class="graph-toolbar">
            <select class="select-input" id="graph-layout-select" aria-label="Knowledge graph layout">
              <option value="cose">Force-Directed Layout</option>
              <option value="breadthfirst">Hierarchical Tree</option>
              <option value="concentric">Concentric Rings</option>
              <option value="circle">Circular Ring</option>
            </select>
            <select class="select-input" id="graph-category-filter" aria-label="Filter knowledge graph category">
              <option value="ALL">All Categories</option>
{_GRAPH_CATEGORY_OPTIONS_HTML}
            </select>
            <button type="button" id="graph-reset-btn" class="btn btn-secondary">🔄 Center & Fit</button>
          </div>
          <div class="graph-legend">
{_GRAPH_LEGEND_ITEMS_HTML}
          </div>
        </div>
        <div class="graph-sidebar" id="graph-sidebar-info">
          <h3 class="graph-sidebar-heading">Node Inspector</h3>
          <p class="graph-sidebar-intro">Click on any circular node in the knowledge graph to focus its network connections, examine clinical rules, and view compliance remediation details.</p>
        </div>
      </div>
    </div>"""

    @staticmethod
    def _render_remediation_tab(sql_view_text: str, lookml_text: str) -> str:
        escaped_sql_view = _escape_html(sql_view_text or "-- BigQuery DDL will appear here")
        escaped_lookml = _escape_html(lookml_text or "# LookML view will appear here")
        return f"""    <!-- TAB 4: REMEDIATION & CODE STUDIO -->
    <div id="tab-remediation" class="tab-pane" role="tabpanel">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Provider Remediation Action Plan Generator</h2>
        </div>
        <div class="remediation-controls">
          <label for="remediation-facility-select" class="remediation-label">Select Facility:</label>
          <select class="select-input" id="remediation-facility-select">
            <!-- Populated via JS -->
          </select>
        </div>
        <div id="remediation-memo-output" class="remediation-memo">
          <!-- Generated via JS -->
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">BigQuery Gold View DDL</h2>
        </div>
        <div class="code-box">
          <button type="button" class="copy-btn" data-copy-target="bq-sql-code">📋 Copy SQL</button>
          <pre id="bq-sql-code">{escaped_sql_view}</pre>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Looker LookML Semantic Layer</h2>
        </div>
        <div class="code-box">
          <button type="button" class="copy-btn" data-copy-target="lookml-code">📋 Copy LookML</button>
          <pre id="lookml-code">{escaped_lookml}</pre>
        </div>
      </div>
    </div>"""

    def generate_html(self) -> str:
        """Generates a complete, self-contained single-page Canvas application."""
        rep = self.report
        base_report_dict = self._report_dict if self._report_dict is not None else asdict(rep)
        sql_view_text = base_report_dict.get("recommended_sql_view") or rep.recommended_sql_view
        lookml_text = base_report_dict.get("lookml_view_definition") or rep.lookml_view_definition
        if not (sql_view_text and lookml_text):
            resolved_sql, resolved_lookml = resolve_code_artifacts(rep, self.rubric)
            sql_view_text = sql_view_text or resolved_sql
            lookml_text = lookml_text or resolved_lookml

        report_dict = {
            **base_report_dict,
            "recommended_sql_view": sql_view_text,
            "lookml_view_definition": lookml_text,
        }
        json_data_str = self._build_payload_json(report_dict)

        # Initialize simulator threshold from rubric overall_pass_threshold (never field_scores[0])
        overall_p4p_score = validate_finite_float(rep.overall_p4p_score, "overall_p4p_score")
        target_thresh = (
            validate_finite_float(self.rubric.overall_pass_threshold, "overall_pass_threshold")
            if self.rubric is not None
            else DEFAULT_OVERALL_PASS_THRESHOLD
        )
        slider_min = min(50, max(0, int(target_thresh)))

        escaped_plan_name = _escape_html(rep.plan_name)
        theme_init_js = THEME_INIT_JS_TEMPLATE.replace("__THEME_STORAGE_KEY__", _THEME_STORAGE_KEY)
        app_js = (
            DASHBOARD_JS_TEMPLATE
            .replace("__TARGET_THRESH__", str(target_thresh))
            .replace("__WARNING_MARGIN__", str(DEFAULT_WARNING_MARGIN))
            .replace("__THEME_STORAGE_KEY__", _THEME_STORAGE_KEY)
        )
        csp_policy = (
            "default-src 'none'; "
            f"script-src {_csp_sha256(theme_init_js)} {_csp_sha256(app_js)} {_CYTOSCAPE_CDN_URL}; "
            f"style-src {_DASHBOARD_STYLE_HASH}; "
            "connect-src 'none'; "
            "img-src 'none'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "form-action 'none'"
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="Content-Security-Policy" content="{csp_policy}">
  <title>Clinical Data Reconciliation Canvas Dashboard - {escaped_plan_name}</title>
  <!-- Runs synchronously before CSS parses to prevent a light-mode flash (FOUC). -->
  <script>{theme_init_js}</script>
  <!-- Cytoscape for interactive Knowledge Graph Visualization (deferred since Tab 2 initializes lazily) -->
  <script defer src="{_CYTOSCAPE_CDN_URL}" integrity="sha512-RcuA+PEnJcg1caTn53YLhZ3bYVFXphzcPL1BjBoAwFiA3bErav+AndZz1xrqpAtv/8Waep2X+9zn8KWpwacUSA==" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
  <style>{_DASHBOARD_STYLE_TEXT}</style>
</head>
<body>
  <div class="app-container">
{self._render_header(escaped_plan_name, overall_p4p_score)}

    <!-- Navigation Tabs -->
    <nav class="nav-tabs" id="dashboard-nav-tabs" role="tablist" aria-label="Dashboard sections">
      <button type="button" class="tab-btn active" role="tab" aria-selected="true" aria-controls="tab-overview" data-tab-target="tab-overview">📊 Executive P4P Dashboard</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-graph" data-tab-target="tab-graph">🕸️ Clinical Knowledge Graph</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-drift" data-tab-target="tab-drift">⚖️ Regulatory & Rubric Drift ({len(rep.drift_alerts)})</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-remediation" data-tab-target="tab-remediation">🛠️ Provider Remediation & SQL</button>
    </nav>

{self._render_overview_tab(overall_p4p_score, target_thresh, slider_min)}

{self._render_graph_tab()}

    <!-- TAB 3: REGULATORY DRIFT EXPLORER -->
    <div id="tab-drift" class="tab-pane" role="tabpanel">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Regulatory & Health Plan Rubric Drift Analysis</h2>
        </div>
        <p class="section-intro">
          Detected discrepancies between active health plan rules, previous periods, and federal USCDI standards.
        </p>
        <div id="drift-cards-container">
          <!-- Rendered via JavaScript -->
        </div>
      </div>
    </div>

{self._render_remediation_tab(sql_view_text, lookml_text)}
  </div>

  <!-- Provider Detail Drawer -->
  <div class="drawer-overlay" id="drawer-overlay">
    <div class="drawer" id="drawer-content" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
      <div class="drawer-header">
        <h3 id="drawer-title" class="drawer-title">Facility Details</h3>
        <button type="button" id="drawer-close-btn" class="close-btn" aria-label="Close facility details">&times;</button>
      </div>
      <div id="drawer-body" class="drawer-body"></div>
    </div>
  </div>

  <!-- EMBEDDED DATA ISLAND -->
  <script id="reconciliation-data" type="application/json">
{json_data_str}
  </script>

  <!-- APPLICATION JAVASCRIPT -->
  <script>{app_js}</script>
</body>
</html>
"""
