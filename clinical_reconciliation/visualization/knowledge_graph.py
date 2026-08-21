"""
Clinical Knowledge Graph Builder.
Constructs interactive graph models connecting Federal Standards (USCDI),
Standard Vocabularies (RxNorm, UB-04), Health Plan Rubric Rules,
Provider Facilities, EHR Vendors, and Discrepancy / Local Code Violations.
"""

import re
from typing import Any, Dict, List, Optional, Set
from ..rules.models import ComplianceStatus, HealthPlanRubric, ReconciliationReport, USCDISpecification


def _slugify(text: str) -> str:
    """Creates a sanitized identifier string."""
    return re.sub(r"[^a-zA-Z0-9_]+", "_", text).strip("_").lower()


class ClinicalKnowledgeGraphBuilder:
    """Builds graph nodes and edges for interactive visualization."""

    @classmethod
    def build_graph(
        cls,
        report: ReconciliationReport,
        rubric: Optional[HealthPlanRubric] = None,
        uscdi_spec: Optional[USCDISpecification] = None,
    ) -> Dict[str, Any]:
        """
        Builds a comprehensive Knowledge Graph from a ReconciliationReport.
        Returns a dict with 'nodes', 'edges', and 'summary_stats'.
        """
        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []
        node_ids: Set[str] = set()

        def add_node(node_id: str, label: str, node_type: str, category: str, **attrs):
            if node_id not in node_ids:
                node_ids.add(node_id)
                nodes.append({
                    "id": node_id,
                    "label": label,
                    "type": node_type,
                    "category": category,
                    **attrs,
                })

        def add_edge(source: str, target: str, relation: str, label: str = "", **attrs):
            if source in node_ids and target in node_ids:
                edges.append({
                    "id": f"e_{source}_{target}_{_slugify(relation)}",
                    "source": source,
                    "target": target,
                    "relation": relation,
                    "label": label or relation,
                    **attrs,
                })

        # 1. Federal Standard Node
        uscdi_ver = report.uscdi_version or "v3"
        std_uscdi_id = f"std_uscdi_{_slugify(uscdi_ver)}"
        add_node(
            node_id=std_uscdi_id,
            label=f"USCDI {uscdi_ver.upper()}",
            node_type="standard",
            category="Federal Regulatory Standard",
            version=uscdi_ver,
            description=f"Federal ONC United States Core Data for Interoperability {uscdi_ver.upper()} specification",
            color="#2563EB",
            icon="shield",
        )

        # 2. Standard Terminology Vocabularies
        voc_rxnorm_id = "voc_rxnorm"
        add_node(
            node_id=voc_rxnorm_id,
            label="RxNorm (OID 2.16.840.1.113883.6.88)",
            node_type="terminology",
            category="Standard Vocabulary",
            standard_type="Medication Terminology",
            oid="2.16.840.1.113883.6.88",
            description="Normalized naming system for generic and branded drugs (NLM / ONC standard)",
            color="#0284C7",
            icon="database",
        )

        voc_ub04_id = "voc_ub04_hl7_0112"
        add_node(
            node_id=voc_ub04_id,
            label="HL7 Table 0112 / UB-04 Discharge Status",
            node_type="terminology",
            category="Standard Vocabulary",
            standard_type="Discharge Disposition",
            description="Uniform Billing (UB-04) Patient Discharge Status and HL7 Table 0112 standards",
            color="#0284C7",
            icon="database",
        )

        # Connect Federal Standard to Vocabularies
        add_edge(std_uscdi_id, voc_rxnorm_id, "MANDATES_VOCABULARY", "Mandates RxNorm")
        add_edge(std_uscdi_id, voc_ub04_id, "MANDATES_VOCABULARY", "Mandates UB-04/HL7 0112")

        # 3. Health Plan Rubric Node
        rubric_node_id = f"rubric_{_slugify(report.rubric_id)}"
        add_node(
            node_id=rubric_node_id,
            label=f"{report.plan_name} P4P Rubric",
            node_type="rubric",
            category="Health Plan Quality Rubric",
            rubric_id=report.rubric_id,
            version=report.rubric_version,
            period=report.evaluated_period,
            overall_score=report.overall_p4p_score,
            status=report.overall_status.value,
            color="#7C3AED",
            icon="award",
        )

        # 4. Clinical Field Quality Rules
        field_node_map = {}
        for fs in report.field_scores:
            field_id = f"rule_{_slugify(fs.field_id)}"
            field_node_map[fs.field_id] = field_id
            add_node(
                node_id=field_id,
                label=f"{fs.field_name}",
                node_type="clinical_rule",
                category="Clinical Quality Rule",
                field_id=fs.field_id,
                domain=fs.domain.value,
                quality_percent=fs.field_quality_percent,
                target_threshold=fs.target_threshold,
                status=fs.status.value,
                valid_count=fs.valid_count,
                invalid_count=fs.invalid_count,
                missing_count=fs.missing_count,
                total_evaluated=fs.total_evaluated,
                remediation_notes=fs.remediation_notes,
                color="#0D9488",
                icon="check-circle",
            )
            # Rubric enforces field rule
            add_edge(rubric_node_id, field_id, "ENFORCES_RULE", f"Target: {fs.target_threshold}%")

            # Link field rules to appropriate standard vocabularies
            if "disposition" in fs.field_id.lower() or "hl7" in fs.field_id.lower():
                add_edge(field_id, voc_ub04_id, "REQUIRES_TERMINOLOGY", "Table 0112 / UB-04")
            if "rx" in fs.field_id.lower() or "med" in fs.field_id.lower() or "ccda" in fs.field_id.lower():
                add_edge(field_id, voc_rxnorm_id, "REQUIRES_TERMINOLOGY", "RxNorm OID")

        # 5. EHR Vendors
        ehr_node_map = {}
        distinct_ehrs = sorted({p.ehr_system for p in report.provider_scores if p.ehr_system})
        for ehr in distinct_ehrs:
            ehr_id = f"ehr_{_slugify(ehr)}"
            ehr_node_map[ehr] = ehr_id
            add_node(
                node_id=ehr_id,
                label=f"EHR: {ehr}",
                node_type="ehr_vendor",
                category="EHR System Vendor",
                vendor_name=ehr,
                color="#D97706",
                icon="server",
            )

        # 6. Provider Facilities & Flagged Code Nodes
        seen_invalid_codes: Set[str] = set()

        for p in report.provider_scores:
            prov_id = f"prov_{_slugify(p.provider_id)}"
            prov_color = "#10B981" if p.status == ComplianceStatus.PASS else (
                "#F59E0B" if p.status == ComplianceStatus.WARNING else "#EF4444"
            )
            add_node(
                node_id=prov_id,
                label=p.provider_name,
                node_type="provider",
                category="Provider Facility",
                provider_id=p.provider_id,
                facility_type=p.facility_type,
                ehr_system=p.ehr_system,
                combined_p4p_score=p.combined_p4p_score,
                hl7_disposition_score=p.hl7_disposition_score,
                ccda_rxnorm_score=p.ccda_rxnorm_score,
                total_records=p.total_records,
                status=p.status.value,
                non_compliant_reasons=p.non_compliant_reasons,
                non_standard_codes=p.non_standard_codes_detected,
                color=prov_color,
                icon="home",
            )

            # Link Provider to EHR Vendor
            if p.ehr_system in ehr_node_map:
                add_edge(prov_id, ehr_node_map[p.ehr_system], "USES_EHR", "EHR System")

            # Link Provider to Field Rules
            for fs in report.field_scores:
                rule_id = field_node_map.get(fs.field_id)
                if rule_id:
                    score_val = p.hl7_disposition_score if "hl7" in fs.field_id.lower() else p.ccda_rxnorm_score
                    add_edge(prov_id, rule_id, "SCORED_ON", f"{score_val}%")

            # Link Provider to Flagged Local Codes
            for code in p.non_standard_codes_detected:
                code_slug = _slugify(code)
                code_node_id = f"code_{code_slug}"
                if code not in seen_invalid_codes:
                    seen_invalid_codes.add(code)
                    add_node(
                        node_id=code_node_id,
                        label=f"Invalid Code: {code}",
                        node_type="violation",
                        category="Flagged Local Code Discrepancy",
                        code_value=code,
                        source_provider=p.provider_name,
                        ehr_vendor=p.ehr_system,
                        color="#DC2626",
                        icon="alert-triangle",
                    )
                    # Associate code with likely target rule
                    if any(kw in code.lower() for kw in ["metf", "rx", "med", "cui", "local", "amox", "lisa"]):
                        rx_rule = next((r_id for f_id, r_id in field_node_map.items() if "rx" in f_id.lower() or "ccda" in f_id.lower()), None)
                        if rx_rule:
                            add_edge(code_node_id, rx_rule, "VIOLATES_RULE", "Non-RxNorm Code")
                    else:
                        hl7_rule = next((r_id for f_id, r_id in field_node_map.items() if "hl7" in f_id.lower() or "disp" in f_id.lower()), None)
                        if hl7_rule:
                            add_edge(code_node_id, hl7_rule, "VIOLATES_RULE", "Non-Table 0112 Code")

                # Edge from Provider to Invalid Code
                add_edge(prov_id, code_node_id, "EMITTED_CODE", "Discrepancy")

        # 7. Drift Alerts
        for idx, alert in enumerate(report.drift_alerts):
            drift_id = f"drift_alert_{idx + 1}"
            drift_color = "#DC2626" if alert.severity.value in ("CRITICAL", "HIGH") else "#F59E0B"
            add_node(
                node_id=drift_id,
                label=f"[{alert.severity.value}] {alert.title}",
                node_type="drift",
                category="Regulatory & Rubric Drift",
                severity=alert.severity.value,
                drift_type=alert.drift_type.value,
                description=alert.description,
                recommended_action=alert.recommended_action,
                affected_field=alert.affected_field_id,
                color=drift_color,
                icon="alert-octagon",
            )
            add_edge(rubric_node_id, drift_id, "HAS_DRIFT_ALERT", f"[{alert.severity.value}]")

            # Link drift alert to affected rule if available
            if alert.affected_field_id in field_node_map:
                add_edge(drift_id, field_node_map[alert.affected_field_id], "AFFECTS_RULE", "Schema Drift")
            else:
                add_edge(drift_id, std_uscdi_id, "REGULATORY_DRIFT", "Version Drift")

        summary_stats = {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "node_categories": {
                "Federal Standards": sum(1 for n in nodes if n["type"] == "standard"),
                "Standard Vocabularies": sum(1 for n in nodes if n["type"] == "terminology"),
                "Health Plan Rubrics": sum(1 for n in nodes if n["type"] == "rubric"),
                "Clinical Rules": sum(1 for n in nodes if n["type"] == "clinical_rule"),
                "EHR Vendors": sum(1 for n in nodes if n["type"] == "ehr_vendor"),
                "Provider Facilities": sum(1 for n in nodes if n["type"] == "provider"),
                "Flagged Codes / Violations": sum(1 for n in nodes if n["type"] == "violation"),
                "Drift Alerts": sum(1 for n in nodes if n["type"] == "drift"),
            },
            "overall_status": report.overall_status.value,
            "overall_score": report.overall_p4p_score,
        }

        return {
            "nodes": nodes,
            "edges": edges,
            "summary_stats": summary_stats,
        }
