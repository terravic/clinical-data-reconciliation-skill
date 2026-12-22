"""Static CSS and JavaScript templates embedded by CanvasDashboardGenerator."""

THEME_INIT_JS_TEMPLATE = r"""
    (function() {
      'use strict';
      var mode = 'system';
      try {
        var saved = localStorage.getItem('__THEME_STORAGE_KEY__');
        if (saved === 'light' || saved === 'dark' || saved === 'system') {
          mode = saved;
        }
      } catch (e) {}
      var isDark = mode === 'dark' || (mode === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
      document.documentElement.setAttribute('data-theme-mode', mode);
    })();
"""

DASHBOARD_CSS = r"""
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
    .sim-label { font-size: 0.85rem; font-weight: 600; }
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
    .header-status-badge { color: white; font-size: 0.9rem; padding: 6px 14px; }
    .header-status-pass { background: #10B981; }
    .header-status-warn { background: #F59E0B; }
    .header-status-fail { background: #EF4444; }
    .text-muted { color: var(--text-muted); }
    .text-pass { color: var(--pass); }
    .text-fail { color: var(--fail); }
    .count-pass { color: var(--pass); font-weight: 600; }
    .count-warn { color: var(--warn); font-weight: 600; }
    .count-fail { color: var(--fail); font-weight: 600; }
    .section-intro { font-size: 0.88rem; color: var(--text-muted); margin-bottom: 16px; }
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
    #cy-canvas { width: 100%; height: 100%; }
    .graph-sidebar {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
      overflow-y: auto;
      height: 100%;
    }
    .graph-sidebar-heading { font-size: 1.05rem; margin-bottom: 8px; color: var(--text); }
    .graph-sidebar-intro { font-size: 0.85rem; color: var(--text-muted); }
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
    .remediation-controls { display: flex; gap: 12px; align-items: center; margin-bottom: 16px; }
    .remediation-label { font-size: 0.88rem; font-weight: 600; }
    .remediation-memo {
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px;
      font-size: 0.88rem;
    }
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
    .drawer-title { font-size: 1.1rem; }
    .drawer-body { font-size: 0.88rem; }
    .close-btn { background: none; border: none; font-size: 1.4rem; cursor: pointer; color: var(--text-muted); }
    .close-btn:hover { color: var(--text); }

    @media (max-width: 960px) {
      .graph-wrapper { grid-template-columns: 1fr; height: auto; }
      #cy-container { height: 480px; }
    }
"""

DASHBOARD_JS_TEMPLATE = r"""
  (() => {
    'use strict';

    const APP_DATA = JSON.parse(document.getElementById('reconciliation-data').textContent);
    const THEME_STORAGE_KEY = '__THEME_STORAGE_KEY__';
    const THEME_MEDIA_QUERY = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    const WARNING_MARGIN = __WARNING_MARGIN__;
    const STATUS_BADGE_CLASS = new Map([
      ['PASS', 'badge-pass'],
      ['WARNING', 'badge-warn'],
      ['FAIL', 'badge-fail'],
    ]);
    const STATUS_COLOR_VAR = new Map([
      ['PASS', 'var(--pass)'],
      ['WARNING', 'var(--warn)'],
      ['FAIL', 'var(--fail)'],
    ]);
    const CY_THEME_PALETTES = new Map([
      ['light', {
        nodeBorder: '#FFFFFF',
        nodeText: '#0F172A',
        nodeTextBg: '#FFFFFF',
        edgeLine: '#CBD5E1',
        edgeArrow: '#94A3B8',
        highlight: '#2563EB',
        highlightLabel: '#1E40AF',
      }],
      ['dark', {
        nodeBorder: '#0F172A',
        nodeText: '#F1F5F9',
        nodeTextBg: '#111827',
        edgeLine: '#475569',
        edgeArrow: '#64748B',
        highlight: '#60A5FA',
        highlightLabel: '#93C5FD',
      }],
    ]);

    let cyInstance = null;
    let lastCyTheme = null;
    let graphInitialized = false;
    let currentPassThreshold = __TARGET_THRESH__;
    let defaultGraphSidebarNodes = [];
    let lastDrawerTrigger = null;
    const dom = {};

    function safeColor(val, fallback = '#3B82F6') {
      return /^#[0-9a-fA-F]{3,8}$/.test(String(val || '')) ? val : fallback;
    }

    function csvCell(val) {
      let str = String(val ?? '');
      if (/^[\t\r]|^[\s\x00-\x1f]*[=+\-@]/.test(str)) {
        str = "'" + str;
      }
      return '"' + str.replace(/"/g, '""') + '"';
    }

    function csvNumericCell(val) {
      const trimmed = String(val ?? '').trim();
      const num = trimmed !== '' ? Number(trimmed) : NaN;
      return csvCell(Number.isFinite(num) ? num : val);
    }

    function el(tag, props, ...children) {
      const node = document.createElement(tag);
      if (props) {
        if (props.className) node.className = props.className;
        if (props.type) node.type = props.type;
        if (props.colSpan !== undefined) node.colSpan = props.colSpan;
        if (props.style) Object.assign(node.style, props.style);
        if (props.dataset) {
          for (const [k, v] of Object.entries(props.dataset)) {
            node.dataset[k] = String(v ?? '');
          }
        }
      }
      for (const child of children) {
        if (child === null || child === undefined) continue;
        node.append(child instanceof Node ? child : document.createTextNode(String(child)));
      }
      return node;
    }

    function detailRow(label, ...values) {
      return el('p', null, el('strong', null, `${label}:`), ' ', ...values);
    }

    const PROVIDER_BY_ID = new Map();
    const PREPARED_PROVIDERS = (APP_DATA.report.provider_scores || []).map(p => {
      PROVIDER_BY_ID.set(p.provider_id, p);
      const issuesText = [
        ...(p.non_compliant_reasons || []),
        ...(p.non_standard_codes_detected || []),
      ].join('\n');
      return {
        raw: p,
        searchText: `${p.provider_name}\n${p.ehr_system}\n${p.provider_id}\n${issuesText}`.toLowerCase(),
        formattedRecords: Number(p.total_records).toLocaleString(),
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
      const p = CY_THEME_PALETTES.get(isDark ? 'dark' : 'light');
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
      if (!canvas) return;
      canvas.replaceChildren(
        el('div', { style: { padding: '80px 40px', textAlign: 'center', color: 'var(--text-muted)' } }, message)
      );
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

    function bindStaticEventListeners() {
      document.querySelectorAll('[data-export-format]').forEach(btn => {
        btn.addEventListener('click', () => exportData(btn.dataset.exportFormat));
      });

      const navTabs = document.getElementById('dashboard-nav-tabs');
      if (navTabs) {
        navTabs.addEventListener('click', (evt) => {
          const btn = evt.target.closest('.tab-btn[data-tab-target]');
          if (btn) switchTab(btn.dataset.tabTarget, btn);
        });
      }

      if (dom.thresholdSlider) {
        dom.thresholdSlider.addEventListener('input', (evt) => updateThresholdSim(evt.target.value));
      }
      if (dom.provSearch) {
        dom.provSearch.addEventListener('input', renderProviders);
      }
      if (dom.ehrFilter) {
        dom.ehrFilter.addEventListener('change', renderProviders);
      }
      if (dom.statusFilter) {
        dom.statusFilter.addEventListener('change', renderProviders);
      }

      const graphLayoutSelect = document.getElementById('graph-layout-select');
      if (graphLayoutSelect) {
        graphLayoutSelect.addEventListener('change', (evt) => changeGraphLayout(evt.target.value));
      }
      const graphCategoryFilter = document.getElementById('graph-category-filter');
      if (graphCategoryFilter) {
        graphCategoryFilter.addEventListener('change', (evt) => filterGraphCategory(evt.target.value));
      }
      const graphResetBtn = document.getElementById('graph-reset-btn');
      if (graphResetBtn) {
        graphResetBtn.addEventListener('click', resetGraphView);
      }

      const remediationSelect = document.getElementById('remediation-facility-select');
      if (remediationSelect) {
        remediationSelect.addEventListener('change', generateRemediationMemo);
      }
      document.querySelectorAll('[data-copy-target]').forEach(btn => {
        btn.addEventListener('click', () => copyText(btn.dataset.copyTarget, btn));
      });

      const drawerOverlay = document.getElementById('drawer-overlay');
      if (drawerOverlay) {
        drawerOverlay.addEventListener('click', (evt) => {
          if (evt.target === drawerOverlay) closeDrawer();
        });
      }
      const drawerCloseBtn = document.getElementById('drawer-close-btn');
      if (drawerCloseBtn) {
        drawerCloseBtn.addEventListener('click', closeDrawer);
      }

      dom.providersTbody.addEventListener('click', (evt) => {
        const btn = evt.target.closest('.inspect-provider-btn');
        if (btn) openDrawer(btn.dataset.providerId, btn);
      });
      document.addEventListener('keydown', (evt) => {
        if (evt.key === 'Escape' && drawerOverlay && drawerOverlay.style.display === 'flex') {
          closeDrawer();
        }
      });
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
      defaultGraphSidebarNodes = Array.from(dom.graphSidebarInfo.childNodes).map(n => n.cloneNode(true));

      initThemeSelector();
      bindStaticEventListeners();
      populateEHRFilter();
      populateRemediationSelect();
      updateThresholdSim(currentPassThreshold);
      renderDriftAlerts();
      generateRemediationMemo();
    });

    function switchTab(tabId, btn) {
      const targetPane = document.getElementById(tabId);
      if (!targetPane) return;
      document.querySelectorAll('.tab-btn').forEach(b => {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      document.querySelectorAll('.tab-pane').forEach(pane => pane.classList.remove('active'));
      if (btn) {
        btn.classList.add('active');
        btn.setAttribute('aria-selected', 'true');
      }
      targetPane.classList.add('active');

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
      const ehrs = [...new Set((APP_DATA.report.provider_scores || []).map(p => p.ehr_system).filter(Boolean))].sort();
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
      const frag = document.createDocumentFragment();

      PREPARED_PROVIDERS.forEach(entry => {
        const p = entry.raw;
        const currentStatus = getComplianceStatus(p.combined_p4p_score, currentPassThreshold);
        if (currentStatus === 'PASS') passCount++;

        if (ehrFilter !== 'ALL' && p.ehr_system !== ehrFilter) return;
        if (statusFilter !== 'ALL' && currentStatus !== statusFilter) return;
        if (search && !entry.searchText.includes(search)) return;

        const badgeClass = STATUS_BADGE_CLASS.get(currentStatus) || 'badge-fail';
        const scoreColor = STATUS_COLOR_VAR.get(currentStatus) || 'var(--fail)';

        frag.appendChild(
          el(
            'tr',
            null,
            el(
              'td',
              null,
              el('strong', null, p.provider_name ?? ''),
              el('br'),
              el('small', { style: { color: 'var(--text-muted)' } }, `ID: ${p.provider_id ?? ''} \u2022 ${p.facility_type ?? ''}`)
            ),
            el('td', null, el('span', { className: 'tag-ehr' }, p.ehr_system ?? '')),
            el('td', null, entry.formattedRecords),
            el('td', null, el('strong', null, `${p.hl7_disposition_score ?? ''}%`)),
            el('td', null, el('strong', null, `${p.ccda_rxnorm_score ?? ''}%`)),
            el('td', null, el('strong', { style: { color: scoreColor, fontSize: '1.05rem' } }, `${p.combined_p4p_score ?? ''}%`)),
            el('td', null, el('span', { className: `badge ${badgeClass}` }, currentStatus)),
            el(
              'td',
              null,
              el(
                'button',
                {
                  type: 'button',
                  className: 'btn btn-secondary inspect-provider-btn',
                  style: { padding: '4px 8px', fontSize: '0.75rem' },
                  dataset: { providerId: p.provider_id ?? '' },
                },
                '🔍 Inspect'
              )
            )
          )
        );
      });

      if (!frag.childNodes.length) {
        frag.appendChild(
          el(
            'tr',
            null,
            el(
              'td',
              { colSpan: 8, style: { textAlign: 'center', color: 'var(--text-muted)', padding: '20px' } },
              'No provider facilities matching filter criteria.'
            )
          )
        );
      }
      dom.providersTbody.replaceChildren(frag);

      const totalProviders = PREPARED_PROVIDERS.length;
      const passRate = totalProviders > 0 ? ((passCount / totalProviders) * 100).toFixed(1) : '0.0';
      dom.kpiPassingVal.replaceChildren(
        document.createTextNode(`${passCount} `),
        el('span', { style: { fontSize: '1rem', color: 'var(--text-muted)' } }, `/ ${totalProviders}`)
      );
      dom.kpiPassRateSub.textContent = `${passRate}% Facility Pass Rate`;
    }

    function initCytoscape() {
      const canvas = document.getElementById('cy-canvas');
      if (!window.cytoscape) {
        renderGraphFallback('Knowledge Graph renderer loaded in offline fallback mode.');
        return;
      }

      const elements = [
        ...(APP_DATA.graph.nodes || []).map(n => ({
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
        ...(APP_DATA.graph.edges || []).map(e => ({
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
      dom.graphSidebarInfo.replaceChildren(...defaultGraphSidebarNodes.map(n => n.cloneNode(true)));
    }

    const NODE_DETAIL_RENDERERS = new Map([
      ['provider', (node, nodeColor) => {
        const codes = Array.isArray(node.non_standard_codes) ? node.non_standard_codes : [];
        const listItems = codes.length
          ? codes.map(c => el('li', null, el('code', null, c)))
          : [el('li', null, 'None detected')];
        return [
          detailRow('Provider ID', el('code', null, node.provider_id ?? '')),
          detailRow('Facility Type', node.facility_type ?? ''),
          detailRow('EHR Platform', el('span', { className: 'tag-ehr' }, node.ehr_system ?? '')),
          detailRow(
            'P4P Quality Score',
            el('strong', { style: { color: nodeColor } }, `${node.combined_p4p_score ?? ''}% (${node.status ?? ''})`)
          ),
          detailRow('HL7 Disposition', `${node.hl7_disposition_score ?? ''}%`),
          detailRow('C-CDA RxNorm', `${node.ccda_rxnorm_score ?? ''}%`),
          detailRow('Records Audited', Number(node.total_records ?? 0).toLocaleString()),
          el(
            'div',
            { style: { marginTop: '10px' } },
            el('strong', null, 'Detected Local Code Errors:'),
            el('ul', { style: { marginLeft: '16px', marginTop: '4px', fontSize: '0.82rem', color: 'var(--fail)' } }, ...listItems)
          ),
        ];
      }],
      ['violation', (node) => [
        detailRow('Flagged Invalid Code', el('code', null, node.code_value ?? '')),
        detailRow('Source Hospital', node.source_provider ?? ''),
        detailRow('EHR Platform', node.ehr_vendor ?? ''),
        el(
          'p',
          {
            style: {
              marginTop: '10px',
              color: 'var(--danger-text)',
              background: 'var(--danger-bg)',
              padding: '8px',
              borderRadius: '6px',
            },
          },
          el('strong', null, 'Remediation:'),
          ' Map local EHR code to standard RxNorm CUI or UB-04 FL 17 code.'
        ),
      ]],
      ['clinical_rule', (node, nodeColor) => [
        detailRow('Domain', el('code', null, node.domain ?? '')),
        detailRow('Quality Percent', `${node.quality_percent ?? ''}% (Target: ${node.target_threshold ?? ''}%)`),
        detailRow('Status', el('span', { className: 'badge', style: { background: nodeColor, color: 'white' } }, node.status ?? '')),
        detailRow('Valid Records', Number(node.valid_count ?? 0).toLocaleString()),
        detailRow('Invalid Records', Number(node.invalid_count ?? 0).toLocaleString()),
        detailRow('Missing Records', Number(node.missing_count ?? 0).toLocaleString()),
      ]],
      ['drift', (node) => {
        const sevClass = (node.severity === 'CRITICAL' || node.severity === 'HIGH') ? 'badge-fail' : 'badge-warn';
        return [
          detailRow('Severity', el('span', { className: `badge ${sevClass}` }, node.severity ?? '')),
          detailRow('Description', node.description ?? ''),
          detailRow('Recommended Action', node.recommended_action ?? ''),
        ];
      }],
      ['ehr_vendor', (node) => [
        detailRow('EHR Platform', node.vendor_name ?? ''),
        el(
          'p',
          { style: { marginTop: '6px', color: 'var(--text-muted)' } },
          'EHR platform transmitting monthly clinical messages and C-CDA payloads.'
        ),
      ]],
    ]);

    function showNodeDetails(node) {
      if (!node) return;
      const nodeColor = safeColor(node.color, '#3B82F6');
      const header = el(
        'div',
        { style: { borderBottom: '1px solid var(--border)', paddingBottom: '10px', marginBottom: '12px' } },
        el('span', { className: 'badge', style: { background: nodeColor, color: 'white' } }, node.category ?? ''),
        el('h4', { style: { fontSize: '1.05rem', marginTop: '8px', color: 'var(--text)' } }, node.full_title || node.label || '')
      );
      const renderer = NODE_DETAIL_RENDERERS.get(node.type);
      const bodyNodes = renderer
        ? renderer(node, nodeColor)
        : [el('p', { style: { color: 'var(--text-muted)' } }, node.description || 'Standard ontology node.')];
      dom.graphSidebarInfo.replaceChildren(header, ...bodyNodes);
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
        container.replaceChildren(
          el(
            'div',
            { style: { padding: '20px', background: 'var(--pass-bg)', color: 'var(--pass-text)', borderRadius: '6px' } },
            '✅ No drift detected. All rules conform to active USCDI and rubric standards.'
          )
        );
        return;
      }

      const frag = document.createDocumentFragment();
      alerts.forEach(d => {
        const isCrit = d.severity === 'CRITICAL' || d.severity === 'HIGH';
        frag.appendChild(
          el(
            'div',
            { className: `drift-alert-card${isCrit ? '' : ' warn'}` },
            el(
              'div',
              { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } },
              el(
                'strong',
                { style: { color: isCrit ? 'var(--fail-text)' : 'var(--warn-text)' } },
                `[${d.severity ?? ''}] ${d.title ?? ''}`
              ),
              el('span', { className: `badge ${isCrit ? 'badge-fail' : 'badge-warn'}` }, d.drift_type ?? '')
            ),
            el('p', { style: { margin: '6px 0', fontSize: '0.88rem', color: 'var(--text-secondary)' } }, d.description ?? ''),
            el(
              'div',
              {
                style: {
                  fontSize: '0.82rem',
                  color: 'var(--text)',
                  background: 'var(--drift-action-bg)',
                  padding: '8px',
                  borderRadius: '4px',
                  marginTop: '6px',
                },
              },
              el('strong', null, 'Recommended Action:'),
              ` ${d.recommended_action ?? ''}`
            )
          )
        );
      });
      container.replaceChildren(frag);
    }

    function populateRemediationSelect() {
      const sel = document.getElementById('remediation-facility-select');
      const frag = document.createDocumentFragment();
      (APP_DATA.report.provider_scores || []).forEach(p => {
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

      const reasons = Array.isArray(prov.non_compliant_reasons) ? prov.non_compliant_reasons : [];
      const reasonsDiv = el('div', { style: { color: 'var(--danger-text)', margin: '6px 0' } });
      if (reasons.length > 0) {
        reasons.forEach((reason, idx) => {
          if (idx > 0) reasonsDiv.appendChild(el('br'));
          reasonsDiv.appendChild(document.createTextNode(String(reason ?? '')));
        });
      } else {
        reasonsDiv.textContent = 'None';
      }

      const codes = Array.isArray(prov.non_standard_codes_detected) ? prov.non_standard_codes_detected : [];
      const codesBox = el('div', {
        style: {
          background: 'var(--card-bg)',
          padding: '10px',
          borderRadius: '4px',
          border: '1px solid var(--border)',
          marginTop: '4px',
        },
      });
      if (codes.length > 0) {
        codes.forEach((code, idx) => {
          if (idx > 0) codesBox.appendChild(el('br'));
          codesBox.append(
            document.createTextNode('  - Flagged EHR local code: '),
            el('code', null, code),
            document.createTextNode(' -> Remap to standard RxNorm or UB-04 code')
          );
        });
      } else {
        codesBox.textContent = '  - No unmapped code tokens detected; verify message completeness and segment delimiters.';
      }

      output.replaceChildren(
        el(
          'h4',
          { style: { marginBottom: '8px', color: 'var(--text)' } },
          `EHR Remediation Action Item: ${prov.provider_name ?? ''} (ID: ${prov.provider_id ?? ''})`
        ),
        el(
          'p',
          null,
          el('strong', null, 'EHR Vendor Platform:'),
          ' ',
          el('span', { className: 'tag-ehr' }, prov.ehr_system ?? ''),
          ' \u2022 ',
          el('strong', null, 'Current Score:'),
          ` ${prov.combined_p4p_score ?? ''}% (${prov.status ?? ''})`
        ),
        el('hr', { style: { margin: '10px 0', border: 'none', borderTop: '1px solid var(--border-strong)' } }),
        el('p', null, el('strong', null, 'Primary Deficiencies:')),
        reasonsDiv,
        el('p', { style: { marginTop: '10px' } }, el('strong', null, 'Terminology Remediation Instructions:')),
        codesBox
      );
    }

    function openDrawer(providerId, triggerEl) {
      const prov = PROVIDER_BY_ID.get(providerId);
      if (!prov) return;

      lastDrawerTrigger = triggerEl || document.activeElement;
      const drawerStatus = getComplianceStatus(prov.combined_p4p_score, currentPassThreshold);
      const drawerScoreColor = STATUS_COLOR_VAR.get(drawerStatus) || 'var(--fail)';
      const reasons = Array.isArray(prov.non_compliant_reasons) ? prov.non_compliant_reasons : [];
      const codes = Array.isArray(prov.non_standard_codes_detected) ? prov.non_standard_codes_detected : [];

      const reasonItems = reasons.length
        ? reasons.map(r => el('li', null, r))
        : [el('li', null, 'All quality targets met.')];

      const codesDiv = el('div', { style: { marginBottom: '16px' } });
      if (codes.length > 0) {
        codes.forEach(c => {
          codesDiv.append(el('code', null, c), document.createTextNode(' '));
        });
      } else {
        codesDiv.appendChild(el('span', { style: { color: 'var(--pass)' } }, 'No invalid codes'));
      }

      document.getElementById('drawer-title').textContent = prov.provider_name ?? '';
      document.getElementById('drawer-body').replaceChildren(
        el(
          'div',
          { style: { marginBottom: '16px' } },
          detailRow('Provider ID', el('code', null, prov.provider_id ?? '')),
          detailRow('Facility Type', prov.facility_type ?? ''),
          detailRow('EHR Platform', el('span', { className: 'tag-ehr' }, prov.ehr_system ?? '')),
          detailRow(
            'Total Audited Records',
            `${Number(prov.total_records ?? 0).toLocaleString()} (HL7: ${prov.hl7_records ?? 0}, CCDA: ${prov.ccda_records ?? 0})`
          )
        ),
        el(
          'div',
          { style: { background: 'var(--surface-subtle)', padding: '12px', borderRadius: '6px', marginBottom: '16px' } },
          detailRow('HL7 Disposition Quality', `${prov.hl7_disposition_score ?? ''}%`),
          detailRow('C-CDA RxNorm Quality', `${prov.ccda_rxnorm_score ?? ''}%`),
          el(
            'p',
            { style: { fontSize: '1.1rem', marginTop: '4px' } },
            el('strong', null, 'Composite P4P Score:'),
            ' ',
            el('span', { style: { color: drawerScoreColor } }, `${prov.combined_p4p_score ?? ''}%`)
          )
        ),
        el('h4', { style: { marginBottom: '6px' } }, 'Non-Compliance Root Causes:'),
        el('ul', { style: { marginLeft: '18px', marginBottom: '16px', color: 'var(--fail)' } }, ...reasonItems),
        el('h4', { style: { marginBottom: '6px' } }, 'Detected Non-Standard Codes:'),
        codesDiv
      );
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
      const normalized = String(val || '').toLowerCase().replace(/[^a-z0-9_-]+/g, '_');
      let start = 0;
      let end = normalized.length;
      while (start < end && normalized[start] === '_') start++;
      while (end > start && normalized[end - 1] === '_') end--;
      end = Math.min(end, start + 64);
      while (end > start && normalized[end - 1] === '_') end--;
      return normalized.slice(start, end) || fallback;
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
          ...(APP_DATA.report.provider_scores || []).map(p => [
            csvCell(p.provider_id),
            csvCell(p.provider_name),
            csvCell(p.ehr_system),
            csvNumericCell(p.combined_p4p_score),
            csvNumericCell(p.hl7_disposition_score),
            csvNumericCell(p.ccda_rxnorm_score),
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
  })();
"""
