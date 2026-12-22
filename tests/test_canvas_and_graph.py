"""
Tests for Canvas Dashboard and Clinical Knowledge Graph Visualization.
Compatible with both standard python -m unittest and pytest.
"""

import base64
import hashlib
import json
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from clinical_reconciliation.rules.models import (
    ComplianceStatus,
    DomainType,
    FieldScore,
    FieldValidationRule,
    HealthPlanRubric,
    ProviderScore,
    ReconciliationReport,
)
from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler
from clinical_reconciliation.visualization import canvas_dashboard as canvas_dashboard_mod
from clinical_reconciliation.visualization import scorecard as scorecard_mod
from clinical_reconciliation.visualization.knowledge_graph import (
    ClinicalKnowledgeGraphBuilder,
    _slugify,
)
from clinical_reconciliation.visualization.canvas_dashboard import CanvasDashboardGenerator
from clinical_reconciliation.visualization.scorecard import ScorecardGenerator

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DIR = REPO_ROOT / "synthetic_data"


def _extract_embedded_json(html_content: str) -> dict:
    start_tag = '<script id="reconciliation-data" type="application/json">'
    start_idx = html_content.index(start_tag) + len(start_tag)
    end_idx = html_content.index("</script>", start_idx)
    return json.loads(html_content[start_idx:end_idx].strip())


class _SecurityHtmlParser(HTMLParser):
    """Collects CSP meta content, executable inline scripts, inline styles, and inline attrs."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.csp_values = []
        self.inline_event_handlers = []
        self.inline_style_attrs = []
        self.inline_scripts = []
        self.inline_styles = []
        self._in_exec_script = False
        self._script_chunks = []
        self._in_style = False
        self._style_chunks = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        for name, _ in attrs:
            lowered = name.lower()
            if lowered.startswith("on"):
                self.inline_event_handlers.append((tag, name))
            elif lowered == "style":
                self.inline_style_attrs.append((tag, name))
        if tag == "meta" and (attr_map.get("http-equiv") or "").lower() == "content-security-policy":
            self.csp_values.append(attr_map.get("content", ""))
        elif tag == "script":
            script_type = (attr_map.get("type") or "").lower()
            if "src" not in attr_map and script_type in ("", "text/javascript", "application/javascript", "module"):
                self._in_exec_script = True
                self._script_chunks = []
        elif tag == "style":
            self._in_style = True
            self._style_chunks = []

    def handle_endtag(self, tag):
        if tag == "script" and self._in_exec_script:
            self.inline_scripts.append("".join(self._script_chunks))
            self._in_exec_script = False
            self._script_chunks = []
        elif tag == "style" and self._in_style:
            self.inline_styles.append("".join(self._style_chunks))
            self._in_style = False
            self._style_chunks = []

    def handle_data(self, data):
        if self._in_exec_script:
            self._script_chunks.append(data)
        elif self._in_style:
            self._style_chunks.append(data)


class _ThemeSelectorParser(HTMLParser):
    """Parses #themeSelector buttons, SVGs, visible text, and any descendant inline onclick."""

    def __init__(self):
        super().__init__()
        self.in_selector = False
        self.selector_depth = 0
        self.current_btn = None
        self.buttons = []
        self.selector_non_btn_text = []
        self.onclick_tags = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == "div" and attr_map.get("id") == "themeSelector":
            self.in_selector = True
            self.selector_depth = 1
            if "onclick" in attr_map:
                self.onclick_tags.append(tag)
            return
        if not self.in_selector:
            return
        if "onclick" in attr_map:
            self.onclick_tags.append(tag)
        if tag == "div":
            self.selector_depth += 1
        elif tag == "button":
            self.current_btn = {
                "attrs": attr_map,
                "text": [],
                "svg_count": 0,
            }
            self.buttons.append(self.current_btn)
        elif tag == "svg" and self.current_btn is not None:
            self.current_btn["svg_count"] += 1

    def handle_endtag(self, tag):
        if not self.in_selector:
            return
        if tag == "button" and self.current_btn is not None:
            self.current_btn = None
        elif tag == "div":
            self.selector_depth -= 1
            if self.selector_depth == 0:
                self.in_selector = False

    def handle_data(self, data):
        if not self.in_selector:
            return
        if self.current_btn is not None:
            self.current_btn["text"].append(data)
        else:
            self.selector_non_btn_text.append(data)


class TestCanvasAndKnowledgeGraph(unittest.TestCase):

    def _build_sample_report(self):
        rubric_path = SYNTHETIC_DIR / "rulesets" / "health_plan_alpha_2026_p4p.yaml"
        uscdi_path = SYNTHETIC_DIR / "rulesets" / "uscdi_v3_spec.json"
        hl7_path = SYNTHETIC_DIR / "bronze_silver" / "hl7v2_messages.json"
        ccda_path = SYNTHETIC_DIR / "bronze_silver" / "ccda_documents.json"

        rubric = RuleIngestionEngine.load_rubric_from_file(rubric_path)
        uscdi = RuleIngestionEngine.load_uscdi_spec(uscdi_path)

        hl7_data = json.loads(hl7_path.read_text(encoding="utf-8"))
        ccda_data = json.loads(ccda_path.read_text(encoding="utf-8"))

        reconciler = ClinicalDataReconciler(rubric=rubric, uscdi_spec=uscdi)
        report = reconciler.reconcile(
            hl7_records=hl7_data,
            ccda_records=ccda_data,
            evaluated_period="2026-01",
        )
        return report, rubric, uscdi

    def _assert_strict_csp(self, doc: str) -> None:
        sec_parser = _SecurityHtmlParser()
        sec_parser.feed(doc)
        self.assertEqual(sec_parser.inline_event_handlers, [])
        self.assertEqual(sec_parser.inline_style_attrs, [])
        self.assertEqual(len(sec_parser.csp_values), 1)

        directives = {}
        for part in sec_parser.csp_values[0].split(";"):
            part = part.strip()
            if not part:
                continue
            name, _, value = part.partition(" ")
            directives[name] = value.strip()

        for directive in ("default-src", "connect-src", "img-src", "object-src", "base-uri", "form-action"):
            self.assertEqual(directives.get(directive), "'none'")

        script_tokens = directives.get("script-src", "").split()
        self.assertNotIn("'unsafe-inline'", script_tokens)
        self.assertEqual(len(sec_parser.inline_scripts), 2)
        for script_body in sec_parser.inline_scripts:
            digest = base64.b64encode(hashlib.sha256(script_body.encode("utf-8")).digest()).decode("ascii")
            self.assertIn(f"'sha256-{digest}'", script_tokens)

        style_tokens = directives.get("style-src", "").split()
        self.assertNotIn("'unsafe-inline'", style_tokens)
        self.assertEqual(len(sec_parser.inline_styles), 1)
        for style_body in sec_parser.inline_styles:
            digest = base64.b64encode(hashlib.sha256(style_body.encode("utf-8")).digest()).decode("ascii")
            self.assertIn(f"'sha256-{digest}'", style_tokens)

    def test_knowledge_graph_generation_and_unique_edge_ids(self):
        report, rubric, uscdi = self._build_sample_report()

        graph = ClinicalKnowledgeGraphBuilder.build_graph(report, rubric, uscdi)

        self.assertIn("nodes", graph)
        self.assertIn("edges", graph)
        self.assertIn("summary_stats", graph)

        nodes = graph["nodes"]
        edges = graph["edges"]
        self.assertGreater(len(nodes), 5)
        self.assertGreater(len(edges), 5)

        # Cytoscape throws on duplicate IDs: verify 100% unique node and edge IDs
        self.assertEqual(len(nodes), len({n["id"] for n in nodes}))
        self.assertEqual(len(edges), len({e["id"] for e in edges}))

        node_types = {n["type"] for n in nodes}
        self.assertIn("standard", node_types)
        self.assertIn("terminology", node_types)
        self.assertIn("rubric", node_types)
        self.assertIn("clinical_rule", node_types)
        self.assertIn("provider", node_types)

        provider_nodes = [n for n in nodes if n["type"] == "provider"]
        self.assertEqual(len(provider_nodes), len(report.provider_scores))
        for pn in provider_nodes:
            self.assertIn("combined_p4p_score", pn)
            self.assertIn(pn["status"], ("PASS", "WARNING", "FAIL"))

        relations = {e["relation"] for e in edges}
        self.assertIn("ENFORCES_RULE", relations)
        self.assertIn("MANDATES_VOCABULARY", relations)
        self.assertIn("REQUIRES_TERMINOLOGY", relations)

    def test_knowledge_graph_slugify_collisions_and_domain_routing(self):
        # Custom field IDs (LEGACY_1, LEGACY_2) without "hl7"/"rx" substrings,
        # colliding ASCII punctuation provider IDs, and non-ASCII facility IDs.
        rubric = HealthPlanRubric(
            rubric_id="R-CUSTOM",
            plan_id="P-CUSTOM",
            plan_name="Custom Plan",
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v2",
            field_rules=[
                FieldValidationRule("LEGACY_1", "Disp", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", ["01"]),
                FieldValidationRule("LEGACY_2", "Meds", DomainType.CCDA_MEDICATION_RXNORM, "Med", "RxNorm"),
            ],
        )
        hl7 = [
            {"facility_id": "HOSP-01", "facility_name": "Dash Hospital", "discharge_disposition_code": "01"},
            {"facility_id": "HOSP_01", "facility_name": "Underscore Hospital", "discharge_disposition_code": "99"},
            {"facility_id": "東京病院", "facility_name": "東京病院", "discharge_disposition_code": "01"},
            {"facility_id": "大阪病院", "facility_name": "大阪病院", "discharge_disposition_code": "01"},
        ]
        ccda = [
            {"facility_id": "HOSP-01", "facility_name": "Dash Hospital", "medication_code": "LOCAL_BAD"},
            {"facility_id": "HOSP_01", "facility_name": "Underscore Hospital", "medication_code": "866514", "medication_code_system_oid": "2.16.840.1.113883.6.88"},
        ]
        report = ClinicalDataReconciler(rubric=rubric).reconcile(hl7, ccda)
        graph = ClinicalKnowledgeGraphBuilder.build_graph(report, rubric)

        provider_nodes = [n for n in graph["nodes"] if n["type"] == "provider"]
        self.assertEqual(len(provider_nodes), 4)
        self.assertEqual(len({n["id"] for n in provider_nodes}), 4)

        req_edges = [e for e in graph["edges"] if e["relation"] == "REQUIRES_TERMINOLOGY"]
        self.assertEqual({e["target"] for e in req_edges}, {"voc_ub04_hl7_0112", "voc_rxnorm"})

        # HOSP-01 has 100% HL7 and 0% C-CDA; ensure SCORED_ON maps each rule via DomainType
        hosp_dash = next(n for n in provider_nodes if n["provider_id"] == "HOSP-01")
        rule_hl7 = next(n for n in graph["nodes"] if n["type"] == "clinical_rule" and n["field_id"] == "LEGACY_1")
        rule_ccda = next(n for n in graph["nodes"] if n["type"] == "clinical_rule" and n["field_id"] == "LEGACY_2")
        hl7_edge = next(e for e in graph["edges"] if e["source"] == hosp_dash["id"] and e["target"] == rule_hl7["id"])
        ccda_edge = next(e for e in graph["edges"] if e["source"] == hosp_dash["id"] and e["target"] == rule_ccda["id"])
        self.assertEqual(hl7_edge["label"], "100%")
        self.assertEqual(ccda_edge["label"], "0%")

    def test_knowledge_graph_handles_whitespace_only_metadata_without_crashing(self):
        report = ReconciliationReport(
            report_id="REC-WS",
            rubric_id="R-WS",
            plan_name="   ",
            rubric_version="1.0",
            uscdi_version="v3",
            evaluated_period="2026-01",
            total_hl7_evaluated=1,
            total_ccda_evaluated=0,
            overall_p4p_score=50.0,
            overall_status=ComplianceStatus.FAIL,
            field_scores=[
                FieldScore(
                    field_id="F_SDOH",
                    field_name="   ",
                    domain=DomainType.DEMOGRAPHICS_USCDI,
                    total_evaluated=1,
                    valid_count=0,
                    invalid_count=1,
                    missing_count=0,
                    field_quality_percent=0.0,
                    target_threshold=90.0,
                    status=ComplianceStatus.FAIL,
                )
            ],
            provider_scores=[
                ProviderScore(
                    provider_id="P-WS",
                    provider_name="   ",
                    facility_type="Hospital",
                    ehr_system="   ",
                    total_records=1,
                    hl7_records=1,
                    ccda_records=0,
                    hl7_disposition_score=0.0,
                    ccda_rxnorm_score=0.0,
                    combined_p4p_score=0.0,
                    status=ComplianceStatus.FAIL,
                    non_standard_codes_detected=["   "],
                )
            ],
        )
        graph = ClinicalKnowledgeGraphBuilder.build_graph(report)
        self.assertTrue(any(n["type"] == "provider" for n in graph["nodes"]))
        self.assertFalse(any(n["type"] == "ehr_vendor" for n in graph["nodes"]))
        self.assertTrue(any(n["type"] == "violation" and n["label"] == "ERR" for n in graph["nodes"]))

    def test_canvas_dashboard_generation_threshold_sri_and_tab4(self):
        report, rubric, uscdi = self._build_sample_report()

        generator = CanvasDashboardGenerator(report, rubric, uscdi)
        html_content = generator.generate_html()

        self.assertIn("<!DOCTYPE html>", html_content)
        self.assertIn("Clinical Data Quality & P4P Executive Dashboard", html_content)
        self.assertIn("reconciliation-data", html_content)
        self.assertIn("cytoscape", html_content)
        self.assertIn('integrity="sha512-', html_content)
        self.assertIn('crossorigin="anonymous"', html_content)
        self.assertIn('id="cy-canvas"', html_content)
        self.assertIn('data-tab-target="tab-overview"', html_content)
        self.assertNotIn("event.currentTarget", html_content)
        self.assertIn("URL.revokeObjectURL", html_content)

        # Verify strict hash-pinned CSP and zero inline event/style attributes across the document
        self._assert_strict_csp(html_content)

        # Threshold must initialize from rubric.overall_pass_threshold (85.0), NOT field_scores[0] (90.0)
        self.assertIn("let currentPassThreshold = 85.0;", html_content)
        self.assertNotIn("let currentPassThreshold = 90.0;", html_content)

        # Tab 4 SQL and LookML must be populated rather than placeholders
        self.assertIn("CREATE OR REPLACE VIEW", html_content)
        self.assertIn("view: clinical_quality_scores", html_content)

        # Validate embedded JSON is parseable
        parsed_data = _extract_embedded_json(html_content)

        self.assertIn("report", parsed_data)
        self.assertIn("graph", parsed_data)
        self.assertEqual(parsed_data["report"]["report_id"], report.report_id)
        self.assertGreater(len(parsed_data["graph"]["nodes"]), 0)

    def test_canvas_dashboard_xss_and_script_breakout_protection(self):
        evil_plan = 'Evil</title><img src=x onerror=alert(1)>'
        evil_hosp = 'Hosp</SCRIPT><svg onload=alert(1)>'
        evil_id = "H'1\"<b>x</b>"
        rubric = HealthPlanRubric(
            rubric_id="R-<script>",
            plan_id="P-XSS",
            plan_name=evil_plan,
            version="1.0",
            effective_date="2026-01-01",
            uscdi_version="v2",
            overall_pass_threshold=85.0,
            field_rules=[
                FieldValidationRule("F1", "<b>Disp</b>", DomainType.HL7_DISCHARGE_DISPOSITION, "PV1-36", "HL7", ["01"]),
            ],
        )
        hl7 = [{"facility_id": evil_id, "facility_name": evil_hosp, "discharge_disposition_code": "01"}]
        report = ClinicalDataReconciler(rubric=rubric).reconcile(hl7, [])
        html_content = CanvasDashboardGenerator(report, rubric).generate_html()

        # Raw XSS payloads must never appear unescaped in HTML or embedded <script>
        self.assertNotIn("</title><img src=x onerror=alert(1)>", html_content)
        self.assertNotIn("</SCRIPT>", html_content)
        self.assertNotIn("onclick=\"openDrawer(", html_content)
        self.assertNotIn(".innerHTML", html_content)
        self.assertNotIn("function escapeHtml(", html_content)
        self.assertIn("document.createElement", html_content)
        self.assertIn(".replaceChildren(", html_content)
        self.assertIn("providerId", html_content)
        self.assertIn("NODE_DETAIL_RENDERERS = new Map(", html_content)
        self.assertIn("'use strict';", html_content)
        self.assertIn("csvNumericCell(", html_content)
        self.assertNotIn("/^_+|_+$/g", html_content)

        # Embedded JSON island must still decode cleanly to exact original strings
        parsed = _extract_embedded_json(html_content)
        self.assertEqual(parsed["report"]["plan_name"], evil_plan)
        self.assertEqual(parsed["report"]["provider_scores"][0]["provider_name"], evil_hosp)
        self.assertEqual(parsed["report"]["provider_scores"][0]["provider_id"], evil_id)

        # Malformed/injected numeric score fields fail closed before HTML interpolation
        injected_style = "<style>body{display:none}</style>"
        bad_thresh_fs = FieldScore(**{**report.field_scores[0].__dict__, "target_threshold": injected_style})
        bad_thresh_report = ReconciliationReport(**{**report.__dict__, "field_scores": [bad_thresh_fs]})
        with self.assertRaises(ValueError):
            CanvasDashboardGenerator(bad_thresh_report, rubric).generate_html()

        bad_pct_fs = FieldScore(**{**report.field_scores[0].__dict__, "field_quality_percent": injected_style})
        bad_pct_report = ReconciliationReport(**{**report.__dict__, "field_scores": [bad_pct_fs]})
        with self.assertRaises(ValueError):
            CanvasDashboardGenerator(bad_pct_report, rubric).generate_html()

        bad_overall_report = ReconciliationReport(**{**report.__dict__, "overall_p4p_score": injected_style})
        with self.assertRaises(ValueError):
            CanvasDashboardGenerator(bad_overall_report, rubric).generate_html()

    def test_scorecard_generator_with_canvas(self):
        report, rubric, uscdi = self._build_sample_report()

        with tempfile.TemporaryDirectory() as tmp_dir:
            scorecard = ScorecardGenerator(report, rubric=rubric, uscdi_spec=uscdi)
            artifacts = scorecard.save_all(tmp_dir, base_name="test_canvas_scorecard")

            self.assertIn("json", artifacts)
            self.assertIn("graph_json", artifacts)
            self.assertIn("csv", artifacts)
            self.assertIn("markdown", artifacts)
            self.assertIn("html", artifacts)

            html_file = Path(artifacts["html"])
            graph_file = Path(artifacts["graph_json"])

            self.assertTrue(html_file.exists())
            self.assertTrue(graph_file.exists())

            html_text = html_file.read_text(encoding="utf-8")
            self.assertIn("Clinical Knowledge Graph", html_text)
            self.assertIn("What-If", html_text)

            graph_dict = json.loads(graph_file.read_text(encoding="utf-8"))
            self.assertIn("nodes", graph_dict)
            self.assertIn("edges", graph_dict)

    def test_canvas_dashboard_icon_only_theme_selector_and_dark_mode(self):
        report, rubric, uscdi = self._build_sample_report()
        html_content = CanvasDashboardGenerator(report, rubric, uscdi).generate_html()

        for label, doc in (
            ("generated", html_content),
            ("committed", (REPO_ROOT / "output_scorecards" / "scorecard_plan-alpha_2026_01.html").read_text(encoding="utf-8")),
        ):
            with self.subTest(dashboard=label):
                self.assertIn(':root[data-theme="dark"]', doc)
                # Guard against unscoped [data-theme="dark"] CSS rules matching the theme toggle buttons.
                self.assertIsNone(re.search(r'(?<!:root)(?<!html)\[data-theme="(?:dark|light)"\]', doc))
                self.assertIn("prefers-color-scheme: dark", doc)
                self.assertIn("localStorage.getItem('clinical-dashboard-theme')", doc)
                self.assertIn("buildCytoscapeStyles", doc)
                self.assertIn("fallbackCopyText", doc)
                self.assertIn("evt.key === 'Escape'", doc)
                self.assertIn('role="dialog"', doc)
                self.assertIn('role="tablist"', doc)
                self.assertIn('for="threshold-slider"', doc)
                self.assertIn("p.non_compliant_reasons", doc)
                self.assertIn("elements(':visible')", doc)
                self.assertIn("Math.round((passThreshold - WARNING_MARGIN)", doc)
                self.assertNotIn(".innerHTML", doc)
                self._assert_strict_csp(doc)

                parser = _ThemeSelectorParser()
                parser.feed(doc)

                self.assertEqual(len(parser.buttons), 3)
                self.assertEqual("".join(parser.selector_non_btn_text).strip(), "")
                self.assertEqual(parser.onclick_tags, [])

                expected = [
                    ("themeBtnLight", "light", "Light theme"),
                    ("themeBtnDark", "dark", "Dark theme"),
                    ("themeBtnSystem", "system", "System theme"),
                ]
                for btn, (btn_id, theme_val, aria_label) in zip(parser.buttons, expected):
                    attrs = btn["attrs"]
                    self.assertEqual(attrs.get("id"), btn_id)
                    self.assertEqual(attrs.get("type"), "button")
                    self.assertEqual(attrs.get("data-theme"), theme_val)
                    self.assertEqual(attrs.get("title"), aria_label)
                    self.assertEqual(attrs.get("aria-label"), aria_label)
                    self.assertEqual(attrs.get("aria-pressed"), "false")
                    self.assertNotIn("onclick", attrs)
                    self.assertEqual(btn["svg_count"], 1)
                    self.assertEqual("".join(btn["text"]).strip(), "")

        # Non-finite overall_pass_threshold fails closed before JS interpolation
        nan_rubric = HealthPlanRubric(**{**rubric.__dict__, "overall_pass_threshold": float("nan")})
        with self.assertRaises(ValueError):
            CanvasDashboardGenerator(report, nan_rubric, uscdi).generate_html()

    def test_knowledge_graph_slugify_has_no_global_cache(self):
        self.assertFalse(hasattr(_slugify, "cache_info"))

    def test_scorecard_to_dict_artifact_resolution_and_single_pass_save_all(self):
        report, rubric, uscdi = self._build_sample_report()
        self.assertEqual(report.recommended_sql_view, "")
        self.assertEqual(report.lookml_view_definition, "")

        # to_dict() and to_json() resolve SQL/LookML without mutating the source report
        scorecard = ScorecardGenerator(report, rubric=rubric, uscdi_spec=uscdi)
        report_dict = scorecard.to_dict()
        self.assertIn("CREATE OR REPLACE VIEW", report_dict["recommended_sql_view"])
        self.assertIn("view: clinical_quality_scores", report_dict["lookml_view_definition"])
        self.assertEqual(report.recommended_sql_view, "")
        self.assertEqual(report.lookml_view_definition, "")

        parsed_json = json.loads(scorecard.to_json())
        self.assertEqual(parsed_json["recommended_sql_view"], report_dict["recommended_sql_view"])
        self.assertEqual(parsed_json["lookml_view_definition"], report_dict["lookml_view_definition"])

        # Fallback when rubric is None or evaluated_period is non-YYYY-MM
        no_rubric_dict = ScorecardGenerator(report, rubric=None).to_dict()
        self.assertEqual(no_rubric_dict["recommended_sql_view"], "")
        self.assertEqual(no_rubric_dict["lookml_view_definition"], "")

        custom_period_report = ReconciliationReport(**{**report.__dict__, "evaluated_period": "Q1-2026"})
        custom_period_dict = ScorecardGenerator(custom_period_report, rubric=rubric).to_dict()
        self.assertEqual(custom_period_dict["recommended_sql_view"], "")
        self.assertEqual(custom_period_dict["lookml_view_definition"], "")

        # save_all() resolves code artifacts once and reuses them in CanvasDashboardGenerator
        with tempfile.TemporaryDirectory() as tmp_dir:
            with (
                mock.patch.object(
                    scorecard_mod,
                    "resolve_code_artifacts",
                    wraps=scorecard_mod.resolve_code_artifacts,
                ) as scorecard_resolve,
                mock.patch.object(
                    canvas_dashboard_mod,
                    "resolve_code_artifacts",
                    wraps=canvas_dashboard_mod.resolve_code_artifacts,
                ) as canvas_resolve,
            ):
                saved = scorecard.save_all(tmp_dir, base_name="single_pass_test")
                self.assertEqual(scorecard_resolve.call_count, 1)
                self.assertEqual(canvas_resolve.call_count, 0)
                html_text = Path(saved["html"]).read_text(encoding="utf-8")
                self.assertIn("CREATE OR REPLACE VIEW", html_text)
                self.assertIn("view: clinical_quality_scores", html_text)


if __name__ == "__main__":
    unittest.main()
