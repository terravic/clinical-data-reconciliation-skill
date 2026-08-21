"""
Tests for Canvas Dashboard and Clinical Knowledge Graph Visualization.
"""

import json
from pathlib import Path
import pytest

from clinical_reconciliation.rules.parser import RuleIngestionEngine
from clinical_reconciliation.engine.reconciler import ClinicalDataReconciler
from clinical_reconciliation.visualization.knowledge_graph import ClinicalKnowledgeGraphBuilder
from clinical_reconciliation.visualization.canvas_dashboard import CanvasDashboardGenerator
from clinical_reconciliation.visualization.scorecard import ScorecardGenerator


@pytest.fixture
def sample_reconciliation_report():
    rubric_path = Path("synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml")
    uscdi_path = Path("synthetic_data/rulesets/uscdi_v3_spec.json")
    hl7_path = Path("synthetic_data/bronze_silver/hl7v2_messages.json")
    ccda_path = Path("synthetic_data/bronze_silver/ccda_documents.json")

    rubric = RuleIngestionEngine.load_rubric_from_file(rubric_path)
    uscdi = RuleIngestionEngine.load_uscdi_spec(uscdi_path)

    hl7_data = json.loads(hl7_path.read_text())
    ccda_data = json.loads(ccda_path.read_text())

    reconciler = ClinicalDataReconciler(rubric=rubric, uscdi_spec=uscdi)
    report = reconciler.reconcile(
        hl7_records=hl7_data,
        ccda_records=ccda_data,
        evaluated_period="2026-01",
    )
    return report, rubric, uscdi


def test_knowledge_graph_generation(sample_reconciliation_report):
    report, rubric, uscdi = sample_reconciliation_report

    graph = ClinicalKnowledgeGraphBuilder.build_graph(report, rubric, uscdi)

    assert "nodes" in graph
    assert "edges" in graph
    assert "summary_stats" in graph

    nodes = graph["nodes"]
    edges = graph["edges"]
    assert len(nodes) > 5
    assert len(edges) > 5

    node_types = {n["type"] for n in nodes}
    assert "standard" in node_types
    assert "terminology" in node_types
    assert "rubric" in node_types
    assert "clinical_rule" in node_types
    assert "provider" in node_types

    # Ensure provider nodes have scores and statuses
    provider_nodes = [n for n in nodes if n["type"] == "provider"]
    assert len(provider_nodes) == len(report.provider_scores)
    for pn in provider_nodes:
        assert "combined_p4p_score" in pn
        assert pn["status"] in ("PASS", "WARNING", "FAIL")

    # Check edges
    relations = {e["relation"] for e in edges}
    assert "ENFORCES_RULE" in relations
    assert "MANDATES_VOCABULARY" in relations


def test_canvas_dashboard_generation(sample_reconciliation_report):
    report, rubric, uscdi = sample_reconciliation_report

    generator = CanvasDashboardGenerator(report, rubric, uscdi)
    html_content = generator.generate_html()

    assert "<!DOCTYPE html>" in html_content
    assert "Clinical Data Quality & P4P Executive Dashboard" in html_content
    assert "reconciliation-data" in html_content
    assert "cytoscape" in html_content
    assert "tab-overview" in html_content
    assert "tab-graph" in html_content
    assert "tab-drift" in html_content
    assert "tab-remediation" in html_content
    assert "threshold-slider" in html_content

    # Validate embedded JSON is parseable
    start_tag = '<script id="reconciliation-data" type="application/json">'
    end_tag = '</script>'
    start_idx = html_content.index(start_tag) + len(start_tag)
    end_idx = html_content.index(end_tag, start_idx)
    raw_json = html_content[start_idx:end_idx].strip()
    parsed_data = json.loads(raw_json)

    assert "report" in parsed_data
    assert "graph" in parsed_data
    assert parsed_data["report"]["report_id"] == report.report_id
    assert len(parsed_data["graph"]["nodes"]) > 0


def test_scorecard_generator_with_canvas(sample_reconciliation_report, tmp_path):
    report, rubric, uscdi = sample_reconciliation_report

    scorecard = ScorecardGenerator(report, rubric=rubric, uscdi_spec=uscdi)
    artifacts = scorecard.save_all(tmp_path, base_name="test_canvas_scorecard")

    assert "json" in artifacts
    assert "graph_json" in artifacts
    assert "csv" in artifacts
    assert "markdown" in artifacts
    assert "html" in artifacts

    html_file = Path(artifacts["html"])
    graph_file = Path(artifacts["graph_json"])

    assert html_file.exists()
    assert graph_file.exists()

    html_text = html_file.read_text(encoding="utf-8")
    assert "Clinical Knowledge Graph" in html_text
    assert "What-If" in html_text

    graph_dict = json.loads(graph_file.read_text(encoding="utf-8"))
    assert "nodes" in graph_dict
    assert "edges" in graph_dict
