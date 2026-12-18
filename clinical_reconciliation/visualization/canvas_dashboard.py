"""
Canvas UI Dashboard Generator.
Renders standalone, interactive HTML5/JS/CSS executive dashboards and knowledge graph
visualizations designed for agent harness Canvas iframes.
"""

from dataclasses import asdict
import html as html_lib
import json
import math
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
)
from .knowledge_graph import (
    ClinicalKnowledgeGraphBuilder,
    GRAPH_CATEGORY_OPTIONS,
    GRAPH_LEGEND_ITEMS,
    STATUS_HEX_COLORS,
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


def _escape_html(val: Any) -> str:
    return html_lib.escape(str(val), quote=True)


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


_DASHBOARD_CSS = r"""
    :root {
      color-scheme: light;
      --primary: #2563EB;
      --bg: #F8FAFC;
      --card-bg: #FFFFFF;
      --surface-subtle: #F8FAFC;
      --text: #0F172A;
      --text-secondary: #334155;
      --text-muted: #64748B;
      --border: #E2E8F0;
      --border-strong: #CBD5E1;
      --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06);
      --shadow-md: 0 4px 12px rgba(15, 23, 42, 0.15);
      --shadow-drawer: -4px 0 16px rgba(15, 23, 42, 0.2);
      --header-bg: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
      --header-border: transparent;
      --pass: #10B981;
      --pass-bg: #D1FAE5;
      --pass-text: #065F46;
      --warn: #F59E0B;
      --warn-bg: #FEF3C7;
      --warn-text: #92400E;
      --fail: #EF4444;
      --fail-bg: #FEE2E2;
      --fail-text: #991B1B;
      --danger-text: #DC2626;
      --danger-bg: #FEF2F2;
      --sim-bg: #EFF6FF;
      --sim-border: #BFDBFE;
      --sim-title: #1E40AF;
      --sim-sub: #2563EB;
      --btn-sec-bg: #E2E8F0;
      --btn-sec-text: #334155;
      --tab-hover-bg: rgba(15, 23, 42, 0.04);
      --table-head-bg: #F8FAFC;
      --table-head-text: #475569;
      --table-row-hover: #F8FAFC;
      --input-bg: #FFFFFF;
      --tag-ehr-bg: #EEF2FF;
      --tag-ehr-text: #4338CA;
      --code-inline-bg: #F1F5F9;
      --code-inline-text: #0F172A;
      --code-block-bg: #0F172A;
      --graph-bg: #FAFAFC;
      --graph-overlay-bg: rgba(255, 255, 255, 0.94);
      --drift-crit-bg: #FFF5F5;
      --drift-warn-bg: #FFFDF5;
      --drift-action-bg: rgba(255, 255, 255, 0.75);
      --drawer-overlay: rgba(15, 23, 42, 0.45);
    }
    /* Scoped to :root so theme-selector buttons carrying data-theme attributes are unaffected. */
    :root[data-theme="dark"] {
      color-scheme: dark;
      --primary: #3B82F6;
      --bg: #0B1120;
      --card-bg: #111827;
      --surface-subtle: #1E293B;
      --text: #F1F5F9;
      --text-secondary: #CBD5E1;
      --text-muted: #94A3B8;
      --border: #273548;
      --border-strong: #334155;
      --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.35);
      --shadow-md: 0 4px 16px rgba(0, 0, 0, 0.45);
      --shadow-drawer: -4px 0 24px rgba(0, 0, 0, 0.55);
      --header-bg: linear-gradient(135deg, #111827 0%, #1E293B 100%);
      --header-border: #273548;
      --pass: #34D399;
      --pass-bg: rgba(16, 185, 129, 0.18);
      --pass-text: #6EE7B7;
      --warn: #FBBF24;
      --warn-bg: rgba(245, 158, 11, 0.18);
      --warn-text: #FCD34D;
      --fail: #F87171;
      --fail-bg: rgba(239, 68, 68, 0.18);
      --fail-text: #FCA5A5;
      --danger-text: #FCA5A5;
      --danger-bg: rgba(239, 68, 68, 0.14);
      --sim-bg: rgba(37, 99, 235, 0.14);
      --sim-border: rgba(59, 130, 246, 0.35);
      --sim-title: #93C5FD;
      --sim-sub: #BFDBFE;
      --btn-sec-bg: #1E293B;
      --btn-sec-text: #E2E8F0;
      --tab-hover-bg: rgba(255, 255, 255, 0.06);
      --table-head-bg: #162033;
      --table-head-text: #94A3B8;
      --table-row-hover: #182338;
      --input-bg: #0F172A;
      --tag-ehr-bg: rgba(99, 102, 241, 0.22);
      --tag-ehr-text: #C7D2FE;
      --code-inline-bg: #1E293B;
      --code-inline-text: #E2E8F0;
      --code-block-bg: #020617;
      --graph-bg: #0F172A;
      --graph-overlay-bg: rgba(17, 24, 39, 0.92);
      --drift-crit-bg: rgba(239, 68, 68, 0.12);
      --drift-warn-bg: rgba(245, 158, 11, 0.12);
      --drift-action-bg: rgba(15, 23, 42, 0.65);
      --drawer-overlay: rgba(2, 6, 23, 0.72);
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 16px 20px;
      transition: background-color 0.15s ease, color 0.15s ease;
    }
    .app-container { max-width: 1440px; margin: 0 auto; }

    /* Header Bar */
    .top-header {
      background: var(--header-bg);
      border: 1px solid var(--header-border);
      color: white;
      padding: 20px 24px;
      border-radius: 12px;
      margin-bottom: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      flex-wrap: wrap;
      box-shadow: var(--shadow-md);
    }
    .header-title h1 { font-size: 1.4rem; font-weight: 700; display: flex; align-items: center; gap: 8px; }
    .header-title p { font-size: 0.85rem; color: #94A3B8; margin-top: 4px; }
    .header-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
    .theme-selector {
      display: inline-flex;
      align-items: center;
      gap: 2px;
      padding: 3px;
      border-radius: 8px;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid rgba(255, 255, 255, 0.18);
    }
    .theme-selector-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      padding: 0;
      border: none;
      border-radius: 6px;
      background: transparent;
      color: #94A3B8;
      cursor: pointer;
      transition: background-color 0.15s ease, color 0.15s ease;
    }
    .theme-selector-btn:hover {
      color: #F8FAFC;
      background: rgba(255, 255, 255, 0.12);
    }
    .theme-selector-btn.active {
      background: rgba(255, 255, 255, 0.22);
      color: #FFFFFF;
    }
    .theme-selector-btn:focus-visible {
      outline: 2px solid #60A5FA;
      outline-offset: 1px;
    }
    .btn {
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
    }
    .btn-outline { background: rgba(255,255,255,0.1); color: white; border-color: rgba(255,255,255,0.2); }
    .btn-outline:hover { background: rgba(255,255,255,0.2); }
    .btn-secondary { background: var(--btn-sec-bg); color: var(--btn-sec-text); }
    .btn-secondary:hover { background: var(--border-strong); }

    /* Navigation Tabs */
    .nav-tabs {
      display: flex;
      gap: 8px;
      border-bottom: 2px solid var(--border);
      margin-bottom: 20px;
      padding-bottom: 2px;
    }
    .tab-btn {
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
    }
    .tab-btn.active {
      color: var(--primary);
      border-bottom: 3px solid var(--primary);
      background: var(--card-bg);
      margin-bottom: -4px;
    }
    .tab-btn:hover:not(.active) { color: var(--text); background: var(--tab-hover-bg); }
    .tab-pane { display: none; }
    .tab-pane.active { display: block; }

    /* KPI Grid */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 16px;
      margin-bottom: 20px;
    }
    .kpi-card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
      box-shadow: var(--shadow-sm);
      position: relative;
    }
    .kpi-label { font-size: 0.75rem; text-transform: uppercase; font-weight: 700; color: var(--text-muted); letter-spacing: 0.05em; }
    .kpi-val { font-size: 1.9rem; font-weight: 800; margin: 4px 0 2px 0; color: var(--text); }
    .kpi-sub { font-size: 0.8rem; color: var(--text-muted); }

    /* Simulator Bar */
    .simulator-box {
      background: var(--sim-bg);
      border: 1px solid var(--sim-border);
      border-radius: 10px;
      padding: 16px 20px;
      margin-bottom: 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .sim-info h3 { font-size: 0.95rem; color: var(--sim-title); }
    .sim-info p { font-size: 0.8rem; color: var(--sim-sub); }
    .sim-controls { display: flex; align-items: center; gap: 12px; }
    .sim-slider { width: 180px; accent-color: var(--primary); cursor: pointer; }
    .sim-badge { font-size: 1.1rem; font-weight: 800; color: var(--sim-title); min-width: 55px; }

    /* Cards & Tables */
    .card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 20px;
      box-shadow: var(--shadow-sm);
    }
    .card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
    .card-title { font-size: 1.05rem; font-weight: 700; color: var(--text); }
    .table-container { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; text-align: left; font-size: 0.88rem; }
    th, td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
    th { background: var(--table-head-bg); color: var(--table-head-text); font-weight: 600; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.03em; }
    tr:hover td { background: var(--table-row-hover); }

    /* Badges & Tags */
    .badge {
      display: inline-flex;
      align-items: center;
      padding: 3px 8px;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 700;
    }
    .badge-pass { background: var(--pass-bg); color: var(--pass-text); }
    .badge-warn { background: var(--warn-bg); color: var(--warn-text); }
    .badge-fail { background: var(--fail-bg); color: var(--fail-text); }
    .tag-ehr { background: var(--tag-ehr-bg); color: var(--tag-ehr-text); padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 0.78rem; }
    code { background: var(--code-inline-bg); padding: 2px 5px; border-radius: 4px; font-family: ui-monospace, SFMono-Regular, monospace; font-size: 0.85em; color: var(--code-inline-text); }

    /* Filters Bar */
    .filter-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 14px;
    }
    .search-input, .select-input {
      padding: 7px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 0.85rem;
      background: var(--input-bg);
      color: var(--text);
      outline: none;
    }
    .search-input::placeholder { color: var(--text-muted); }
    .search-input:focus, .select-input:focus { border-color: var(--primary); }
    .search-input { min-width: 220px; flex-grow: 1; }

    /* Knowledge Graph Layout */
    .graph-wrapper {
      display: grid;
      grid-template-columns: 1fr 340px;
      gap: 16px;
      height: 640px;
    }
    #cy-container {
      background: var(--graph-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      width: 100%;
      height: 100%;
      position: relative;
    }
    .graph-sidebar {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
      overflow-y: auto;
      height: 100%;
    }
    .graph-toolbar, .graph-legend {
      position: absolute;
      left: 12px;
      z-index: 10;
      background: var(--graph-overlay-bg);
      color: var(--text);
      backdrop-filter: blur(6px);
      border-radius: 8px;
      border: 1px solid var(--border);
      display: flex;
      box-shadow: var(--shadow-sm);
    }
    .graph-toolbar {
      top: 12px;
      padding: 6px 10px;
      gap: 8px;
    }
    .graph-legend {
      bottom: 12px;
      padding: 8px 12px;
      font-size: 0.72rem;
      flex-wrap: wrap;
      gap: 10px;
      max-width: 560px;
    }
    .legend-item { display: flex; align-items: center; gap: 5px; font-weight: 500; }
    .legend-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }

    /* Drift Explorer */
    .drift-alert-card {
      border-left: 4px solid var(--fail);
      background: var(--drift-crit-bg);
      padding: 14px 18px;
      border-radius: 6px;
      margin-bottom: 12px;
    }
    .drift-alert-card.warn { border-left-color: var(--warn); background: var(--drift-warn-bg); }

    /* Remediation Sandbox & Code Box */
    .code-box {
      background: var(--code-block-bg);
      color: #E2E8F0;
      border: 1px solid #1E293B;
      padding: 16px;
      border-radius: 8px;
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-size: 0.85rem;
      overflow-x: auto;
      white-space: pre;
      position: relative;
    }
    .copy-btn {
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
    }
    .copy-btn:hover { background: rgba(255,255,255,0.3); }

    /* Drawer / Modal */
    .drawer-overlay {
      position: fixed;
      top: 0; left: 0; right: 0; bottom: 0;
      background: var(--drawer-overlay);
      display: none;
      justify-content: flex-end;
      z-index: 1000;
    }
    .drawer {
      background: var(--card-bg);
      color: var(--text);
      width: 460px;
      max-width: 90vw;
      height: 100%;
      padding: 24px;
      box-shadow: var(--shadow-drawer);
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }
    .drawer-header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 16px; }
    .close-btn { background: none; border: none; font-size: 1.4rem; cursor: pointer; color: var(--text-muted); }
    .close-btn:hover { color: var(--text); }

    @media (max-width: 960px) {
      .graph-wrapper { grid-template-columns: 1fr; height: auto; }
      #cy-container { height: 480px; }
    }
"""

_DASHBOARD_JS_TEMPLATE = r"""
    const APP_DATA = JSON.parse(document.getElementById('reconciliation-data').textContent);
    const THEME_STORAGE_KEY = '__THEME_STORAGE_KEY__';
    const THEME_MEDIA_QUERY = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    const WARNING_MARGIN = __WARNING_MARGIN__;
    const STATUS_BADGE_CLASS = { PASS: 'badge-pass', WARNING: 'badge-warn', FAIL: 'badge-fail' };
    const STATUS_COLOR_VAR = { PASS: 'var(--pass)', WARNING: 'var(--warn)', FAIL: 'var(--fail)' };
    const CY_THEME_PALETTES = {
      light: {
        nodeBorder: '#FFFFFF',
        nodeText: '#0F172A',
        nodeTextBg: '#FFFFFF',
        edgeLine: '#CBD5E1',
        edgeArrow: '#94A3B8',
        highlight: '#2563EB',
        highlightLabel: '#1E40AF',
      },
      dark: {
        nodeBorder: '#0F172A',
        nodeText: '#F1F5F9',
        nodeTextBg: '#111827',
        edgeLine: '#475569',
        edgeArrow: '#64748B',
        highlight: '#60A5FA',
        highlightLabel: '#93C5FD',
      },
    };

    let cyInstance = null;
    let lastCyTheme = null;
    let graphInitialized = false;
    let currentPassThreshold = __TARGET_THRESH__;
    let defaultGraphSidebarHtml = '';
    let lastDrawerTrigger = null;
    const dom = {};

    function escapeHtml(val) {
      return String(val ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function safeColor(val, fallback = '#3B82F6') {
      return /^#[0-9a-fA-F]{3,8}$/.test(String(val || '')) ? val : fallback;
    }

    function csvCell(val) {
      return '"' + String(val ?? '').replace(/"/g, '""') + '"';
    }

    const PROVIDER_BY_ID = new Map();
    const PREPARED_PROVIDERS = APP_DATA.report.provider_scores.map(p => {
      PROVIDER_BY_ID.set(p.provider_id, p);
      const issuesText = [
        ...(p.non_compliant_reasons || []),
        ...(p.non_standard_codes_detected || []),
      ].join('\n');
      return {
        raw: p,
        searchText: `${p.provider_name}\n${p.ehr_system}\n${p.provider_id}\n${issuesText}`.toLowerCase(),
        escapedName: escapeHtml(p.provider_name),
        escapedId: escapeHtml(p.provider_id),
        escapedType: escapeHtml(p.facility_type),
        escapedEhr: escapeHtml(p.ehr_system),
        formattedRecords: Number(p.total_records).toLocaleString(),
        escapedHl7: escapeHtml(p.hl7_disposition_score),
        escapedCcda: escapeHtml(p.ccda_rxnorm_score),
        escapedCombined: escapeHtml(p.combined_p4p_score),
      };
    });

    function getThemeMode() {
      return document.documentElement.getAttribute('data-theme-mode') || 'system';
    }

    function resolveTheme(mode) {
      if (mode === 'light' || mode === 'dark') return mode;
      return (THEME_MEDIA_QUERY && THEME_MEDIA_QUERY.matches) ? 'dark' : 'light';
    }

    function updateThemeButtons(mode) {
      document.querySelectorAll('#themeSelector .theme-selector-btn').forEach(btn => {
        const isActive = btn.dataset.theme === mode;
        btn.classList.toggle('active', isActive);
        btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      });
    }

    function applyTheme(mode, { persist = false } = {}) {
      const normalized = (mode === 'light' || mode === 'dark' || mode === 'system') ? mode : 'system';
      const resolved = resolveTheme(normalized);
      document.documentElement.setAttribute('data-theme', resolved);
      document.documentElement.setAttribute('data-theme-mode', normalized);
      if (persist) {
        try {
          localStorage.setItem(THEME_STORAGE_KEY, normalized);
        } catch (e) {}
      }
      updateThemeButtons(normalized);
      if (cyInstance && resolved !== lastCyTheme) {
        lastCyTheme = resolved;
        cyInstance.style(buildCytoscapeStyles(resolved === 'dark')).update();
      }
    }

    function initThemeSelector() {
      const selector = document.getElementById('themeSelector');
      if (selector) {
        selector.addEventListener('click', (evt) => {
          const btn = evt.target.closest('.theme-selector-btn');
          if (!btn || !btn.dataset.theme) return;
          applyTheme(btn.dataset.theme, { persist: true });
        });
      }
      if (THEME_MEDIA_QUERY) {
        const handleSystemChange = () => {
          if (getThemeMode() === 'system') {
            applyTheme('system', { persist: false });
          }
        };
        if (typeof THEME_MEDIA_QUERY.addEventListener === 'function') {
          THEME_MEDIA_QUERY.addEventListener('change', handleSystemChange);
        } else if (typeof THEME_MEDIA_QUERY.addListener === 'function') {
          THEME_MEDIA_QUERY.addListener(handleSystemChange);
        }
      }
      applyTheme(getThemeMode(), { persist: false });
    }

    function buildCytoscapeStyles(isDark) {
      const p = CY_THEME_PALETTES[isDark ? 'dark' : 'light'];
      return [
        {
          selector: 'node',
          style: {
            'shape': 'ellipse',
            'width': 'data(size)',
            'height': 'data(size)',
            'background-color': 'data(color)',
            'border-width': 2.5,
            'border-color': p.nodeBorder,
            'label': 'data(label)',
            'font-size': '10px',
            'font-weight': '600',
            'color': p.nodeText,
            'text-valign': 'bottom',
            'text-margin-y': 4,
            'text-background-opacity': 0.88,
            'text-background-color': p.nodeTextBg,
            'text-background-padding': 2,
            'text-background-shape': 'roundrectangle',
            'transition-property': 'opacity, border-width, border-color',
            'transition-duration': '0.15s'
          }
        },
        {
          selector: 'edge',
          style: {
            'width': 1.3,
            'line-color': p.edgeLine,
            'target-arrow-color': p.edgeArrow,
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.75,
            'curve-style': 'bezier',
            'transition-property': 'opacity, width, line-color',
            'transition-duration': '0.15s'
          }
        },
        {
          selector: 'node.highlighted',
          style: {
            'border-width': 4,
            'border-color': p.highlight,
            'opacity': 1.0
          }
        },
        {
          selector: 'edge.highlighted',
          style: {
            'line-color': p.highlight,
            'target-arrow-color': p.highlight,
            'width': 2.2,
            'opacity': 1.0,
            'label': 'data(label)',
            'font-size': '8px',
            'color': p.highlightLabel,
            'text-rotation': 'autorotate'
          }
        },
        {
          selector: '.dimmed',
          style: {
            'opacity': 0.18
          }
        }
      ];
    }

    function renderGraphFallback(message) {
      const canvas = document.getElementById('cy-canvas');
      if (canvas) {
        canvas.innerHTML = `<div style="padding:80px 40px; text-align:center; color:var(--text-muted);">${escapeHtml(message)}</div>`;
      }
    }

    function ensureGraphInitialized() {
      if (graphInitialized) return;
      graphInitialized = true;
      try {
        initCytoscape();
      } catch (err) {
        console.error('Knowledge Graph initialization failed:', err);
        renderGraphFallback('Knowledge Graph could not be rendered.');
      }
    }

    document.addEventListener('DOMContentLoaded', () => {
      dom.providersTbody = document.getElementById('providers-tbody');
      dom.provSearch = document.getElementById('prov-search');
      dom.ehrFilter = document.getElementById('ehr-filter');
      dom.statusFilter = document.getElementById('status-filter');
      dom.simThreshDisplay = document.getElementById('sim-thresh-display');
      dom.thresholdSlider = document.getElementById('threshold-slider');
      dom.kpiPassingVal = document.getElementById('kpi-passing-val');
      dom.kpiPassRateSub = document.getElementById('kpi-pass-rate-sub');
      dom.graphSidebarInfo = document.getElementById('graph-sidebar-info');
      defaultGraphSidebarHtml = dom.graphSidebarInfo.innerHTML;

      initThemeSelector();
      dom.providersTbody.addEventListener('click', (evt) => {
        const btn = evt.target.closest('.inspect-provider-btn');
        if (btn) openDrawer(btn.dataset.providerId, btn);
      });
      document.addEventListener('keydown', (evt) => {
        if (evt.key === 'Escape' && document.getElementById('drawer-overlay').style.display === 'flex') {
          closeDrawer();
        }
      });
      populateEHRFilter();
      populateRemediationSelect();
      updateThresholdSim(currentPassThreshold);
      renderDriftAlerts();
      generateRemediationMemo();
    });

    function switchTab(tabId, btn) {
      document.querySelectorAll('.tab-btn').forEach(b => {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      document.querySelectorAll('.tab-pane').forEach(pane => pane.classList.remove('active'));
      if (btn) {
        btn.classList.add('active');
        btn.setAttribute('aria-selected', 'true');
      }
      document.getElementById(tabId).classList.add('active');

      if (tabId === 'tab-graph') {
        ensureGraphInitialized();
        if (cyInstance) {
          setTimeout(() => { cyInstance.resize(); cyInstance.fit(cyInstance.elements(':visible'), 30); }, 60);
        }
      }
    }

    function getComplianceStatus(score, passThreshold) {
      const warnThreshold = Math.round((passThreshold - WARNING_MARGIN) * 10000) / 10000;
      if (score >= passThreshold) return 'PASS';
      if (score >= warnThreshold) return 'WARNING';
      return 'FAIL';
    }

    function updateThresholdSim(val) {
      currentPassThreshold = parseFloat(val);
      dom.simThreshDisplay.textContent = val + '%';
      if (dom.thresholdSlider.value !== String(val)) {
        dom.thresholdSlider.value = val;
      }
      renderProviders();
    }

    function populateEHRFilter() {
      const frag = document.createDocumentFragment();
      const ehrs = [...new Set(APP_DATA.report.provider_scores.map(p => p.ehr_system).filter(Boolean))].sort();
      ehrs.forEach(ehr => {
        const opt = document.createElement('option');
        opt.value = ehr;
        opt.textContent = ehr;
        frag.appendChild(opt);
      });
      dom.ehrFilter.appendChild(frag);
    }

    function renderProviders() {
      const search = (dom.provSearch.value || '').toLowerCase();
      const ehrFilter = dom.ehrFilter.value;
      const statusFilter = dom.statusFilter.value;

      let passCount = 0;
      const rows = [];

      PREPARED_PROVIDERS.forEach(entry => {
        const p = entry.raw;
        const currentStatus = getComplianceStatus(p.combined_p4p_score, currentPassThreshold);
        const isPass = currentStatus === 'PASS';
        if (isPass) passCount++;

        if (ehrFilter !== 'ALL' && p.ehr_system !== ehrFilter) return;
        if (statusFilter !== 'ALL' && currentStatus !== statusFilter) return;
        if (search && !entry.searchText.includes(search)) return;

        const badgeClass = STATUS_BADGE_CLASS[currentStatus];
        const scoreColor = STATUS_COLOR_VAR[currentStatus] || 'var(--fail)';

        rows.push(`
          <tr>
            <td><strong>${entry.escapedName}</strong><br><small style="color:var(--text-muted);">ID: ${entry.escapedId} &bull; ${entry.escapedType}</small></td>
            <td><span class="tag-ehr">${entry.escapedEhr}</span></td>
            <td>${entry.formattedRecords}</td>
            <td><strong>${entry.escapedHl7}%</strong></td>
            <td><strong>${entry.escapedCcda}%</strong></td>
            <td><strong style="color:${scoreColor}; font-size:1.05rem;">${entry.escapedCombined}%</strong></td>
            <td><span class="badge ${badgeClass}">${currentStatus}</span></td>
            <td><button type="button" class="btn btn-secondary inspect-provider-btn" style="padding:4px 8px; font-size:0.75rem;" data-provider-id="${entry.escapedId}">🔍 Inspect</button></td>
          </tr>
        `);
      });

      dom.providersTbody.innerHTML = rows.join('') || '<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:20px;">No provider facilities matching filter criteria.</td></tr>';

      const totalProviders = PREPARED_PROVIDERS.length;
      const passRate = totalProviders > 0 ? ((passCount / totalProviders) * 100).toFixed(1) : '0.0';
      dom.kpiPassingVal.innerHTML = `${passCount} <span style="font-size:1rem; color:var(--text-muted);">/ ${totalProviders}</span>`;
      dom.kpiPassRateSub.textContent = `${passRate}% Facility Pass Rate`;
    }

    function initCytoscape() {
      const canvas = document.getElementById('cy-canvas');
      if (!window.cytoscape) {
        renderGraphFallback('Knowledge Graph renderer loaded in offline fallback mode.');
        return;
      }

      const elements = [
        ...APP_DATA.graph.nodes.map(n => ({
          data: {
            id: n.id,
            label: n.label,
            full_title: n.full_title || n.label,
            category: n.category,
            type: n.type,
            color: safeColor(n.color, '#3B82F6'),
            size: n.size || 30,
            raw: n
          }
        })),
        ...APP_DATA.graph.edges.map(e => ({
          data: {
            id: e.id,
            source: e.source,
            target: e.target,
            label: e.label || '',
            relation: e.relation
          }
        }))
      ];

      const currentTheme = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
      lastCyTheme = currentTheme;

      cyInstance = cytoscape({
        container: canvas,
        elements: elements,
        style: buildCytoscapeStyles(currentTheme === 'dark'),
        layout: {
          name: 'cose',
          animate: false,
          idealEdgeLength: 55,
          nodeOverlap: 18,
          refresh: 20
        }
      });

      cyInstance.on('tap', 'node', function(evt) {
        const node = evt.target;
        highlightNode(node);
        showNodeDetails(node.data('raw'));
      });

      cyInstance.on('tap', function(evt) {
        if (evt.target === cyInstance) {
          resetHighlight();
        }
      });
    }

    function highlightNode(node) {
      cyInstance.batch(() => {
        const allElements = cyInstance.elements();
        allElements.removeClass('highlighted dimmed');
        const neighborhood = node.neighborhood().add(node);
        allElements.not(neighborhood).addClass('dimmed');
        node.addClass('highlighted');
        node.connectedEdges().addClass('highlighted');
      });
    }

    function resetHighlight() {
      cyInstance.elements().removeClass('highlighted dimmed');
      dom.graphSidebarInfo.innerHTML = defaultGraphSidebarHtml;
    }

    const NODE_DETAIL_RENDERERS = {
      provider: (node, nodeColor) => `
        <p><strong>Provider ID:</strong> <code>${escapeHtml(node.provider_id)}</code></p>
        <p><strong>Facility Type:</strong> ${escapeHtml(node.facility_type)}</p>
        <p><strong>EHR Platform:</strong> <span class="tag-ehr">${escapeHtml(node.ehr_system)}</span></p>
        <p><strong>P4P Quality Score:</strong> <strong style="color:${nodeColor};">${escapeHtml(node.combined_p4p_score)}% (${escapeHtml(node.status)})</strong></p>
        <p><strong>HL7 Disposition:</strong> ${escapeHtml(node.hl7_disposition_score)}%</p>
        <p><strong>C-CDA RxNorm:</strong> ${escapeHtml(node.ccda_rxnorm_score)}%</p>
        <p><strong>Records Audited:</strong> ${Number(node.total_records).toLocaleString()}</p>
        <div style="margin-top:10px;">
          <strong>Detected Local Code Errors:</strong>
          <ul style="margin-left:16px; margin-top:4px; font-size:0.82rem; color:var(--fail);">
            ${(node.non_standard_codes || []).map(c => `<li><code>${escapeHtml(c)}</code></li>`).join('') || '<li>None detected</li>'}
          </ul>
        </div>
      `,
      violation: (node) => `
        <p><strong>Flagged Invalid Code:</strong> <code>${escapeHtml(node.code_value)}</code></p>
        <p><strong>Source Hospital:</strong> ${escapeHtml(node.source_provider)}</p>
        <p><strong>EHR Platform:</strong> ${escapeHtml(node.ehr_vendor)}</p>
        <p style="margin-top:10px; color:var(--danger-text); background:var(--danger-bg); padding:8px; border-radius:6px;">
          <strong>Remediation:</strong> Map local EHR code to standard RxNorm CUI or UB-04 FL 17 code.
        </p>
      `,
      clinical_rule: (node, nodeColor) => `
        <p><strong>Domain:</strong> <code>${escapeHtml(node.domain)}</code></p>
        <p><strong>Quality Percent:</strong> ${escapeHtml(node.quality_percent)}% (Target: ${escapeHtml(node.target_threshold)}%)</p>
        <p><strong>Status:</strong> <span class="badge" style="background:${nodeColor}; color:white;">${escapeHtml(node.status)}</span></p>
        <p><strong>Valid Records:</strong> ${Number(node.valid_count ?? 0).toLocaleString()}</p>
        <p><strong>Invalid Records:</strong> ${Number(node.invalid_count ?? 0).toLocaleString()}</p>
        <p><strong>Missing Records:</strong> ${Number(node.missing_count ?? 0).toLocaleString()}</p>
      `,
      drift: (node) => {
        const sevClass = (node.severity === 'CRITICAL' || node.severity === 'HIGH') ? 'badge-fail' : 'badge-warn';
        return `
        <p><strong>Severity:</strong> <span class="badge ${sevClass}">${escapeHtml(node.severity)}</span></p>
        <p><strong>Description:</strong> ${escapeHtml(node.description)}</p>
        <p><strong>Recommended Action:</strong> ${escapeHtml(node.recommended_action)}</p>
      `;
      },
      ehr_vendor: (node) => `
        <p><strong>EHR Platform:</strong> ${escapeHtml(node.vendor_name)}</p>
        <p style="margin-top:6px; color:var(--text-muted);">EHR platform transmitting monthly clinical messages and C-CDA payloads.</p>
      `,
    };

    function showNodeDetails(node) {
      const nodeColor = safeColor(node.color, '#3B82F6');
      const headerHtml = `
        <div style="border-bottom:1px solid var(--border); padding-bottom:10px; margin-bottom:12px;">
          <span class="badge" style="background:${nodeColor}; color:white;">${escapeHtml(node.category)}</span>
          <h4 style="font-size:1.05rem; margin-top:8px; color:var(--text);">${escapeHtml(node.full_title || node.label)}</h4>
        </div>
      `;
      const renderer = NODE_DETAIL_RENDERERS[node.type];
      const bodyHtml = renderer
        ? renderer(node, nodeColor)
        : `<p style="color:var(--text-muted);">${escapeHtml(node.description || 'Standard ontology node.')}</p>`;
      dom.graphSidebarInfo.innerHTML = headerHtml + bodyHtml;
    }

    function changeGraphLayout(layoutName) {
      if (!cyInstance) return;
      cyInstance.layout({ name: layoutName, animate: true }).run();
    }

    function filterGraphCategory(cat) {
      if (!cyInstance) return;
      cyInstance.batch(() => {
        resetHighlight();
        if (cat === 'ALL') {
          cyInstance.elements().show();
        } else {
          cyInstance.elements().hide();
          cyInstance.nodes().filter(n => n.data('category') === cat).show().neighborhood().show();
        }
      });
    }

    function resetGraphView() {
      if (!cyInstance) return;
      resetHighlight();
      const visible = cyInstance.elements(':visible');
      cyInstance.fit(visible.length ? visible : null, 30);
    }

    function renderDriftAlerts() {
      const container = document.getElementById('drift-cards-container');
      const alerts = APP_DATA.report.drift_alerts || [];
      if (alerts.length === 0) {
        container.innerHTML = '<div style="padding:20px; background:var(--pass-bg); color:var(--pass-text); border-radius:6px;">✅ No drift detected. All rules conform to active USCDI and rubric standards.</div>';
        return;
      }

      container.innerHTML = alerts.map(d => {
        const isCrit = d.severity === 'CRITICAL' || d.severity === 'HIGH';
        return `
          <div class="drift-alert-card ${isCrit ? '' : 'warn'}">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <strong style="color:${isCrit ? 'var(--fail-text)' : 'var(--warn-text)'};">[${escapeHtml(d.severity)}] ${escapeHtml(d.title)}</strong>
              <span class="badge ${isCrit ? 'badge-fail' : 'badge-warn'}">${escapeHtml(d.drift_type)}</span>
            </div>
            <p style="margin:6px 0; font-size:0.88rem; color:var(--text-secondary);">${escapeHtml(d.description)}</p>
            <div style="font-size:0.82rem; color:var(--text); background:var(--drift-action-bg); padding:8px; border-radius:4px; margin-top:6px;">
              <strong>Recommended Action:</strong> ${escapeHtml(d.recommended_action)}
            </div>
          </div>
        `;
      }).join('');
    }

    function populateRemediationSelect() {
      const sel = document.getElementById('remediation-facility-select');
      const frag = document.createDocumentFragment();
      APP_DATA.report.provider_scores.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.provider_id;
        opt.textContent = `${p.provider_name} (${p.status}) - ${p.combined_p4p_score}%`;
        frag.appendChild(opt);
      });
      sel.appendChild(frag);
    }

    function generateRemediationMemo() {
      const provId = document.getElementById('remediation-facility-select').value;
      const prov = PROVIDER_BY_ID.get(provId);
      const output = document.getElementById('remediation-memo-output');
      if (!prov) {
        output.textContent = 'No provider facilities available for remediation memo generation.';
        return;
      }

      const flaggedCodesList = prov.non_standard_codes_detected.length > 0
        ? prov.non_standard_codes_detected.map(c => `  - Flagged EHR local code: <code>${escapeHtml(c)}</code> -> Remap to standard RxNorm or UB-04 code`).join('<br>')
        : '  - No unmapped code tokens detected; verify message completeness and segment delimiters.';

      const reasonsHtml = prov.non_compliant_reasons.length > 0
        ? prov.non_compliant_reasons.map(r => escapeHtml(r)).join('<br>')
        : 'None';

      output.innerHTML = `
        <h4 style="margin-bottom:8px; color:var(--text);">EHR Remediation Action Item: ${escapeHtml(prov.provider_name)} (ID: ${escapeHtml(prov.provider_id)})</h4>
        <p><strong>EHR Vendor Platform:</strong> <span class="tag-ehr">${escapeHtml(prov.ehr_system)}</span> &bull; <strong>Current Score:</strong> ${escapeHtml(prov.combined_p4p_score)}% (${escapeHtml(prov.status)})</p>
        <hr style="margin:10px 0; border:none; border-top:1px solid var(--border-strong);">
        <p><strong>Primary Deficiencies:</strong></p>
        <div style="color:var(--danger-text); margin:6px 0;">${reasonsHtml}</div>
        <p style="margin-top:10px;"><strong>Terminology Remediation Instructions:</strong></p>
        <div style="background:var(--card-bg); padding:10px; border-radius:4px; border:1px solid var(--border); margin-top:4px;">
          ${flaggedCodesList}
        </div>
      `;
    }

    function openDrawer(providerId, triggerEl) {
      const prov = PROVIDER_BY_ID.get(providerId);
      if (!prov) return;

      lastDrawerTrigger = triggerEl || document.activeElement;
      const drawerStatus = getComplianceStatus(prov.combined_p4p_score, currentPassThreshold);
      const drawerScoreColor = STATUS_COLOR_VAR[drawerStatus] || 'var(--fail)';

      document.getElementById('drawer-title').textContent = prov.provider_name;
      document.getElementById('drawer-body').innerHTML = `
        <div style="margin-bottom:16px;">
          <p><strong>Provider ID:</strong> <code>${escapeHtml(prov.provider_id)}</code></p>
          <p><strong>Facility Type:</strong> ${escapeHtml(prov.facility_type)}</p>
          <p><strong>EHR Platform:</strong> <span class="tag-ehr">${escapeHtml(prov.ehr_system)}</span></p>
          <p><strong>Total Audited Records:</strong> ${Number(prov.total_records).toLocaleString()} (HL7: ${escapeHtml(prov.hl7_records)}, CCDA: ${escapeHtml(prov.ccda_records)})</p>
        </div>
        <div style="background:var(--surface-subtle); padding:12px; border-radius:6px; margin-bottom:16px;">
          <p><strong>HL7 Disposition Quality:</strong> ${escapeHtml(prov.hl7_disposition_score)}%</p>
          <p><strong>C-CDA RxNorm Quality:</strong> ${escapeHtml(prov.ccda_rxnorm_score)}%</p>
          <p style="font-size:1.1rem; margin-top:4px;"><strong>Composite P4P Score:</strong> <span style="color:${drawerScoreColor};">${escapeHtml(prov.combined_p4p_score)}%</span></p>
        </div>
        <h4 style="margin-bottom:6px;">Non-Compliance Root Causes:</h4>
        <ul style="margin-left:18px; margin-bottom:16px; color:var(--fail);">
          ${prov.non_compliant_reasons.map(r => `<li>${escapeHtml(r)}</li>`).join('') || '<li>All quality targets met.</li>'}
        </ul>
        <h4 style="margin-bottom:6px;">Detected Non-Standard Codes:</h4>
        <div style="margin-bottom:16px;">
          ${prov.non_standard_codes_detected.map(c => `<code>${escapeHtml(c)}</code> `).join('') || '<span style="color:var(--pass);">No invalid codes</span>'}
        </div>
      `;
      const overlay = document.getElementById('drawer-overlay');
      overlay.style.display = 'flex';
      const closeBtn = document.getElementById('drawer-close-btn');
      if (closeBtn) closeBtn.focus();
    }

    function closeDrawer() {
      document.getElementById('drawer-overlay').style.display = 'none';
      if (lastDrawerTrigger && typeof lastDrawerTrigger.focus === 'function') {
        lastDrawerTrigger.focus();
      }
      lastDrawerTrigger = null;
    }

    function sanitizeFilenameToken(val, fallback) {
      return String(val || '').toLowerCase().replace(/[^a-z0-9_-]+/g, '_').replace(/^_+|_+$/g, '') || fallback;
    }

    function downloadBlob(content, mimeType, ext) {
      const blob = new Blob([content], { type: mimeType });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const planToken = sanitizeFilenameToken(APP_DATA.report.plan_name, 'plan');
      const periodToken = sanitizeFilenameToken(APP_DATA.report.evaluated_period, 'period');
      a.download = `scorecard_${planToken}_${periodToken}.${ext}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function exportData(format) {
      if (format === 'json') {
        downloadBlob(JSON.stringify(APP_DATA.report, null, 2), 'application/json', 'json');
      } else if (format === 'csv') {
        const csvLines = [
          'Provider ID,Provider Name,EHR System,Combined Score (%),HL7 Score (%),CCDA Score (%),Status',
          ...APP_DATA.report.provider_scores.map(p => [
            csvCell(p.provider_id),
            csvCell(p.provider_name),
            csvCell(p.ehr_system),
            p.combined_p4p_score,
            p.hl7_disposition_score,
            p.ccda_rxnorm_score,
            csvCell(p.status),
          ].join(','))
        ];
        downloadBlob(csvLines.join('\n') + '\n', 'text/csv;charset=utf-8', 'csv');
      }
    }

    function fallbackCopyText(text) {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      let copied = false;
      try {
        copied = document.execCommand('copy');
      } catch (e) {
        copied = false;
      } finally {
        document.body.removeChild(ta);
      }
      return copied;
    }

    function flashCopyFeedback(btn, label) {
      if (!btn) return;
      const orig = btn.dataset.origLabel || btn.textContent;
      btn.dataset.origLabel = orig;
      btn.textContent = label;
      setTimeout(() => { btn.textContent = orig; }, 1600);
    }

    function copyText(elemId, btn) {
      const elem = document.getElementById(elemId);
      if (!elem) return;
      const text = elem.textContent;
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(text).then(
          () => flashCopyFeedback(btn, '✅ Copied!'),
          () => flashCopyFeedback(btn, fallbackCopyText(text) ? '✅ Copied!' : '⚠️ Copy unavailable')
        );
      } else {
        flashCopyFeedback(btn, fallbackCopyText(text) ? '✅ Copied!' : '⚠️ Copy unavailable');
      }
    }
"""

_GRAPH_CATEGORY_OPTIONS_HTML = "\n".join(
    f'              <option value="{_escape_html(category)}">{_escape_html(label)}</option>'
    for category, label in GRAPH_CATEGORY_OPTIONS
)

_GRAPH_LEGEND_ITEMS_HTML = "\n".join(
    f'            <div class="legend-item"><span class="legend-dot" style="background:{color};"></span> {_escape_html(label)}</div>'
    for color, label in GRAPH_LEGEND_ITEMS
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

    def _resolve_code_artifacts(self) -> Tuple[str, str]:
        return resolve_code_artifacts(self.report, self.rubric)

    def _render_field_rows(self) -> str:
        rows = []
        for fs in self.report.field_scores:
            badge_class = _STATUS_BADGE_CLASSES.get(fs.status, "badge-fail")
            rows.append(
                f"""
              <tr>
                <td><strong>{_escape_html(fs.field_name)}</strong><br><small style="color:var(--text-muted);">{_escape_html(fs.field_id)}</small></td>
                <td><code>{_escape_html(fs.domain.value)}</code></td>
                <td>{fs.target_threshold}%</td>
                <td>{fs.total_evaluated:,}</td>
                <td><span style="color:var(--pass); font-weight:600;">{fs.valid_count:,}</span></td>
                <td><span style="color:var(--fail); font-weight:600;">{fs.invalid_count:,}</span></td>
                <td><span style="color:var(--warn); font-weight:600;">{fs.missing_count:,}</span></td>
                <td><strong>{fs.field_quality_percent}%</strong></td>
                <td><span class="badge {badge_class}">{_escape_html(fs.status.value)}</span></td>
              </tr>
              """
            )
        return "".join(rows)

    def generate_html(self) -> str:
        """Generates a complete, self-contained single-page Canvas application."""
        rep = self.report
        sql_view_text, lookml_text = self._resolve_code_artifacts()

        base_report_dict = self._report_dict if self._report_dict is not None else asdict(rep)
        report_dict = {
            **base_report_dict,
            "recommended_sql_view": sql_view_text,
            "lookml_view_definition": lookml_text,
        }

        full_payload = {
            "report": report_dict,
            "graph": self.graph_data,
        }
        json_data_str = json.dumps(
            full_payload, separators=(",", ":"), allow_nan=False
        ).translate(_JSON_HTML_ESCAPE_TABLE)

        # Initialize simulator threshold from rubric overall_pass_threshold (never field_scores[0])
        target_thresh = (
            float(self.rubric.overall_pass_threshold)
            if self.rubric is not None
            else DEFAULT_OVERALL_PASS_THRESHOLD
        )
        if not math.isfinite(target_thresh):
            raise ValueError(f"Non-finite overall_pass_threshold: {target_thresh!r}")
        slider_min = min(50, max(0, int(target_thresh)))

        escaped_plan_name = _escape_html(rep.plan_name)
        escaped_rubric_id = _escape_html(rep.rubric_id)
        escaped_rubric_version = _escape_html(rep.rubric_version)
        escaped_period = _escape_html(rep.evaluated_period)
        escaped_uscdi = _escape_html(rep.uscdi_version.upper())
        escaped_overall_status = _escape_html(rep.overall_status.value)
        escaped_sql_view = _escape_html(sql_view_text or "-- BigQuery DDL will appear here")
        escaped_lookml = _escape_html(lookml_text or "# LookML view will appear here")
        header_badge_bg = STATUS_HEX_COLORS.get(rep.overall_status, ClinicalKnowledgeGraphBuilder.COLOR_FAIL)
        field_rows_html = self._render_field_rows()
        app_js = (
            _DASHBOARD_JS_TEMPLATE
            .replace("__TARGET_THRESH__", str(target_thresh))
            .replace("__WARNING_MARGIN__", str(DEFAULT_WARNING_MARGIN))
            .replace("__THEME_STORAGE_KEY__", _THEME_STORAGE_KEY)
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Clinical Data Reconciliation Canvas Dashboard - {escaped_plan_name}</title>
  <!-- Runs synchronously before CSS parses to prevent a light-mode flash (FOUC). -->
  <script>
    (function() {{
      var mode = 'system';
      try {{
        var saved = localStorage.getItem('{_THEME_STORAGE_KEY}');
        if (saved === 'light' || saved === 'dark' || saved === 'system') {{
          mode = saved;
        }}
      }} catch (e) {{}}
      var isDark = mode === 'dark' || (mode === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
      document.documentElement.setAttribute('data-theme-mode', mode);
    }})();
  </script>
  <!-- Cytoscape for interactive Knowledge Graph Visualization (deferred since Tab 2 initializes lazily) -->
  <script defer src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.28.1/cytoscape.min.js" integrity="sha512-RcuA+PEnJcg1caTn53YLhZ3bYVFXphzcPL1BjBoAwFiA3bErav+AndZz1xrqpAtv/8Waep2X+9zn8KWpwacUSA==" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
  <style>{_DASHBOARD_CSS}  </style>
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
        <button type="button" class="btn btn-outline" onclick="exportData('json')">📥 Export JSON</button>
        <button type="button" class="btn btn-outline" onclick="exportData('csv')">📄 Export CSV</button>
        <span class="badge" id="header-status-badge" style="background:{header_badge_bg}; color:white; font-size:0.9rem; padding:6px 14px;">
          {escaped_overall_status} ({rep.overall_p4p_score}%)
        </span>
      </div>
    </header>

    <!-- Navigation Tabs -->
    <nav class="nav-tabs" role="tablist" aria-label="Dashboard sections">
      <button type="button" class="tab-btn active" role="tab" aria-selected="true" aria-controls="tab-overview" onclick="switchTab('tab-overview', this)">📊 Executive P4P Dashboard</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-graph" onclick="switchTab('tab-graph', this)">🕸️ Clinical Knowledge Graph</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-drift" onclick="switchTab('tab-drift', this)">⚖️ Regulatory & Rubric Drift ({len(rep.drift_alerts)})</button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" aria-controls="tab-remediation" onclick="switchTab('tab-remediation', this)">🛠️ Provider Remediation & SQL</button>
    </nav>

    <!-- TAB 1: EXECUTIVE DASHBOARD -->
    <div id="tab-overview" class="tab-pane active" role="tabpanel">
      <!-- KPI Grid -->
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Overall P4P Quality Score</div>
          <div class="kpi-val" id="kpi-p4p-val" style="color:{'var(--pass)' if rep.overall_p4p_score >= target_thresh else 'var(--fail)'};">{rep.overall_p4p_score}%</div>
          <div class="kpi-sub">Target Threshold: <strong>{target_thresh}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Passing Facilities</div>
          <div class="kpi-val" id="kpi-passing-val" style="color:var(--pass);">0 / {len(rep.provider_scores)}</div>
          <div class="kpi-sub" id="kpi-pass-rate-sub">0.0% Pass Rate</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Total Records Evaluated</div>
          <div class="kpi-val">{(rep.total_hl7_evaluated + rep.total_ccda_evaluated):,}</div>
          <div class="kpi-sub">HL7v2: {rep.total_hl7_evaluated:,} | C-CDA: {rep.total_ccda_evaluated:,}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Regulatory Drift Alerts</div>
          <div class="kpi-val" style="color:{'var(--fail)' if rep.drift_alerts else 'var(--pass)'};">{len(rep.drift_alerts)}</div>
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
          <label for="threshold-slider" style="font-size:0.85rem; font-weight:600;">Pass Threshold:</label>
          <input type="range" class="sim-slider" id="threshold-slider" min="{slider_min}" max="100" step="0.5" value="{target_thresh}" oninput="updateThresholdSim(this.value)">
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
          <input type="text" class="search-input" id="prov-search" aria-label="Search facilities, EHR systems, or issues" placeholder="🔍 Search facility name, EHR, or issue..." oninput="renderProviders()">
          <select class="select-input" id="ehr-filter" aria-label="Filter by EHR system" onchange="renderProviders()">
            <option value="ALL">All EHR Systems</option>
          </select>
          <select class="select-input" id="status-filter" aria-label="Filter by compliance status" onchange="renderProviders()">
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
    <div id="tab-graph" class="tab-pane" role="tabpanel">
      <div class="graph-wrapper">
        <div id="cy-container">
          <div id="cy-canvas" style="width:100%; height:100%;"></div>
          <div class="graph-toolbar">
            <select class="select-input" id="graph-layout-select" aria-label="Knowledge graph layout" onchange="changeGraphLayout(this.value)">
              <option value="cose">Force-Directed Layout</option>
              <option value="breadthfirst">Hierarchical Tree</option>
              <option value="concentric">Concentric Rings</option>
              <option value="circle">Circular Ring</option>
            </select>
            <select class="select-input" id="graph-category-filter" aria-label="Filter knowledge graph category" onchange="filterGraphCategory(this.value)">
              <option value="ALL">All Categories</option>
{_GRAPH_CATEGORY_OPTIONS_HTML}
            </select>
            <button type="button" class="btn btn-secondary" onclick="resetGraphView()">🔄 Center & Fit</button>
          </div>
          <div class="graph-legend">
{_GRAPH_LEGEND_ITEMS_HTML}
          </div>
        </div>
        <div class="graph-sidebar" id="graph-sidebar-info">
          <h3 style="font-size:1.05rem; margin-bottom:8px; color:var(--text);">Node Inspector</h3>
          <p style="font-size:0.85rem; color:var(--text-muted);">Click on any circular node in the knowledge graph to focus its network connections, examine clinical rules, and view compliance remediation details.</p>
        </div>
      </div>
    </div>

    <!-- TAB 3: REGULATORY DRIFT EXPLORER -->
    <div id="tab-drift" class="tab-pane" role="tabpanel">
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
    <div id="tab-remediation" class="tab-pane" role="tabpanel">
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Provider Remediation Action Plan Generator</h2>
        </div>
        <div style="display:flex; gap:12px; align-items:center; margin-bottom:16px;">
          <label for="remediation-facility-select" style="font-size:0.88rem; font-weight:600;">Select Facility:</label>
          <select class="select-input" id="remediation-facility-select" onchange="generateRemediationMemo()">
            <!-- Populated via JS -->
          </select>
        </div>
        <div id="remediation-memo-output" style="background:var(--surface-subtle); border:1px solid var(--border); border-radius:8px; padding:16px; font-size:0.88rem;">
          <!-- Generated via JS -->
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">BigQuery Gold View DDL</h2>
        </div>
        <div class="code-box">
          <button type="button" class="copy-btn" onclick="copyText('bq-sql-code', this)">📋 Copy SQL</button>
          <pre id="bq-sql-code">{escaped_sql_view}</pre>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Looker LookML Semantic Layer</h2>
        </div>
        <div class="code-box">
          <button type="button" class="copy-btn" onclick="copyText('lookml-code', this)">📋 Copy LookML</button>
          <pre id="lookml-code">{escaped_lookml}</pre>
        </div>
      </div>
    </div>
  </div>

  <!-- Provider Detail Drawer -->
  <div class="drawer-overlay" id="drawer-overlay" onclick="closeDrawer()">
    <div class="drawer" id="drawer-content" role="dialog" aria-modal="true" aria-labelledby="drawer-title" onclick="event.stopPropagation()">
      <div class="drawer-header">
        <h3 id="drawer-title" style="font-size:1.1rem;">Facility Details</h3>
        <button type="button" id="drawer-close-btn" class="close-btn" aria-label="Close facility details" onclick="closeDrawer()">&times;</button>
      </div>
      <div id="drawer-body" style="font-size:0.88rem;"></div>
    </div>
  </div>

  <!-- EMBEDDED DATA ISLAND -->
  <script id="reconciliation-data" type="application/json">
{json_data_str}
  </script>

  <!-- APPLICATION JAVASCRIPT -->
  <script>{app_js}  </script>
</body>
</html>
"""
