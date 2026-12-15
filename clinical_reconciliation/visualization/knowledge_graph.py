"""
Clinical Knowledge Graph Builder.
Constructs interactive graph models connecting Federal Standards (USCDI),
Standard Vocabularies (RxNorm, UB-04), Health Plan Rubric Rules,
Provider Facilities, EHR Vendors, and Discrepancy / Local Code Violations.
Optimized for clean, uncluttered visual display with concise labels,
circular nodes, and semantic color-coding.
"""

from collections import Counter
import hashlib
import re
from typing import Any, Dict, List, Optional, Set
from ..rules.models import (
    ComplianceStatus,
    DomainType,
    DriftSeverity,
    HealthPlanRubric,
    RXNORM_OID,
    ReconciliationReport,
    USCDISpecification,
)

_SLUG_RE = re.compile(r"[^a-zA-Z0-9_]+")
_PROVIDER_SUFFIX_RE = re.compile(
    "|".join(
        re.escape(phrase)
        for phrase in (
            "Metropolitan Medical Center",
            "Memorial Healthcare System",
            "Community Hospital",
            "Regional Medical Center",
            "Ambulatory Clinic",
            "Healthcare System",
            "Medical Center",
            "Health System",
            "Hospital System",
            "Hospital",
            "Health Center",
            "Clinic",
        )
    ),
    re.IGNORECASE,
)
_PLAN_NOISE_RE = re.compile(r"(Health Plan|Advantage|Care|Plan|Quality Rubric|P4P)", re.IGNORECASE)
_QUOTED_CODE_RE = re.compile(r"'([^']+)'")

_EHR_ALIASES = (
    (("epic",), "Epic"),
    (("cerner", "oracle"), "Cerner"),
    (("meditech",), "MEDITECH"),
    (("athena",), "Athena"),
    (("legacy", "custom", "in-house"), "Legacy EHR"),
    (("allscripts", "veradigm"), "Veradigm"),
    (("nextgen",), "NextGen"),
)

_DOMAIN_RULE_LABELS = {
    DomainType.HL7_DISCHARGE_DISPOSITION: "HL7 Disp (PV1-36)",
    DomainType.CCDA_MEDICATION_RXNORM: "C-CDA RxNorm",
    DomainType.ENCOUNTER_DIAGNOSIS: "ICD-10 Diagnosis",
    DomainType.LAB_RESULTS_LOINC: "LOINC Labs",
}

_NODE_CATEGORY_TYPES = (
    ("Federal Standards", "standard"),
    ("Standard Vocabularies", "terminology"),
    ("Health Plan Rubrics", "rubric"),
    ("Clinical Rules", "clinical_rule"),
    ("EHR Vendors", "ehr_vendor"),
    ("Provider Facilities", "provider"),
    ("Flagged Codes / Violations", "violation"),
    ("Drift Alerts", "drift"),
)


def _slugify(text: str) -> str:
    """Creates a collision-resistant sanitized identifier string."""
    base = _SLUG_RE.sub("_", text).strip("_").lower() or "id"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def _shorten_provider_name(name: str) -> str:
    """Generates concise, human-readable node labels for hospital facilities."""
    cleaned = _PROVIDER_SUFFIX_RE.sub("", name).strip(" &,-")
    words = cleaned.split()
    if len(words) > 3:
        cleaned = " ".join(words[:3])
    return cleaned or name[:14]


def _shorten_ehr_name(ehr: str) -> str:
    """Generates concise EHR vendor label."""
    ehr_lower = ehr.lower()
    for keywords, label in _EHR_ALIASES:
        if any(kw in ehr_lower for kw in keywords):
            return label
    return ehr.split()[0] if ehr else "EHR"


def _shorten_rule_name(field_id: str, field_name: str, domain: Optional[DomainType] = None) -> str:
    """Generates concise clinical rule label."""
    if domain in _DOMAIN_RULE_LABELS:
        return _DOMAIN_RULE_LABELS[domain]
    return field_name.split()[0] if field_name else field_id


def _shorten_plan_name(plan_name: str, rubric_id: str) -> str:
    """Generates concise health plan rubric label."""
    cleaned = _PLAN_NOISE_RE.sub("", plan_name).strip()
    first_word = cleaned.split()[0] if cleaned else rubric_id[:8]
    return f"{first_word} P4P"


def _shorten_violation_code(code: str) -> str:
    """Extracts a short, readable code token for graph nodes."""
    # Quoted codes look like "'99'" or "'[BLANK/MISSING]'"
    m_quote = _QUOTED_CODE_RE.search(code)
    if m_quote:
        val = m_quote.group(1).strip()
        if "BLANK" in val or "MISSING" in val:
            return "MISSING"
        return f"Code {val}" if val.isdigit() and len(val) <= 3 else val[:14]

    # Prefixed format: "C-CDA-Med: CERNER_RX_9918: ..."
    parts = [p.strip() for p in code.split(":") if p.strip()]
    for p in parts:
        if any(keyword in p for keyword in ("C-CDA", "HL7", "Med", "Disp")):
            continue
        token = p.split()[0].strip("[]()")
        if token:
            return token[:14]

    return code.split()[0][:14] if code else "ERR"


class ClinicalKnowledgeGraphBuilder:
    """Builds graph nodes and edges for interactive visualization."""

    # Semantic Color Palette
    COLOR_STANDARD = "#2563EB"       # Federal Standard (Royal Blue)
    COLOR_TERMINOLOGY = "#0284C7"    # Standard Vocabulary (Sky Blue)
    COLOR_RUBRIC = "#7C3AED"         # Health Plan Rubric (Purple)
    COLOR_RULE = "#0D9488"           # Clinical Quality Rule (Teal)
    COLOR_EHR = "#D97706"            # EHR Vendor (Warm Amber)
    COLOR_PASS = "#10B981"           # Passing Facility (Emerald Green)
    COLOR_WARN = "#F59E0B"           # Warning Facility (Orange)
    COLOR_FAIL = "#EF4444"           # Failing Facility (Crimson Red)
    COLOR_VIOLATION = "#E11D48"      # Flagged Local Code / Error (Ruby Red)
    COLOR_DRIFT = "#EA580C"          # Drift Alert (Red-Orange)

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
        edge_ids: Set[str] = set()
        type_counts: Counter = Counter()
        relation_slugs: Dict[str, str] = {}
        status_colors = {
            ComplianceStatus.PASS: cls.COLOR_PASS,
            ComplianceStatus.WARNING: cls.COLOR_WARN,
            ComplianceStatus.FAIL: cls.COLOR_FAIL,
        }

        def add_node(
            node_id: str,
            short_label: str,
            full_title: str,
            node_type: str,
            category: str,
            color: str,
            size: int = 30,
            **attrs,
        ):
            if node_id not in node_ids:
                node_ids.add(node_id)
                type_counts[node_type] += 1
                nodes.append({
                    "id": node_id,
                    "label": short_label,
                    "full_title": full_title,
                    "type": node_type,
                    "category": category,
                    "color": color,
                    "size": size,
                    "shape": "ellipse",
                    **attrs,
                })

        def add_edge(source: str, target: str, relation: str, label: str = "", **attrs):
            rel_slug = relation_slugs.get(relation)
            if rel_slug is None:
                rel_slug = _slugify(relation)
                relation_slugs[relation] = rel_slug
            edge_id = f"e_{source}_{target}_{rel_slug}"
            if source in node_ids and target in node_ids and edge_id not in edge_ids:
                edge_ids.add(edge_id)
                edges.append({
                    "id": edge_id,
                    "source": source,
                    "target": target,
                    "relation": relation,
                    "label": label,
                    **attrs,
                })

        uscdi_ver = report.uscdi_version or "v3"
        std_uscdi_id = f"std_uscdi_{_slugify(uscdi_ver)}"
        add_node(
            node_id=std_uscdi_id,
            short_label=f"USCDI {uscdi_ver.upper()}",
            full_title=f"ONC United States Core Data for Interoperability (USCDI {uscdi_ver.upper()})",
            node_type="standard",
            category="Federal Regulatory Standard",
            color=cls.COLOR_STANDARD,
            size=36,
            version=uscdi_ver,
            description=f"Federal ONC USCDI {uscdi_ver.upper()} baseline specification for certified health IT interoperability.",
        )

        voc_rxnorm_id = "voc_rxnorm"
        add_node(
            node_id=voc_rxnorm_id,
            short_label="RxNorm",
            full_title=f"RxNorm Terminology (OID {RXNORM_OID})",
            node_type="terminology",
            category="Standard Vocabulary",
            color=cls.COLOR_TERMINOLOGY,
            size=32,
            standard_type="Medication Concept Identifier (RxCUI)",
            oid=RXNORM_OID,
            description="Normalized naming system for generic and branded drugs (NLM / ONC standard).",
        )

        voc_ub04_id = "voc_ub04_hl7_0112"
        add_node(
            node_id=voc_ub04_id,
            short_label="UB-04 / Disp",
            full_title="HL7 Table 0112 / UB-04 Discharge Status Standards",
            node_type="terminology",
            category="Standard Vocabulary",
            color=cls.COLOR_TERMINOLOGY,
            size=32,
            standard_type="Discharge Disposition",
            description="Uniform Billing (UB-04 FL 17) Patient Discharge Status and HL7 Table 0112 standard codes.",
        )

        add_edge(std_uscdi_id, voc_rxnorm_id, "MANDATES_VOCABULARY", "mandates")
        add_edge(std_uscdi_id, voc_ub04_id, "MANDATES_VOCABULARY", "mandates")

        rubric_node_id = f"rubric_{_slugify(report.rubric_id)}"
        short_plan_lbl = _shorten_plan_name(report.plan_name, report.rubric_id)
        add_node(
            node_id=rubric_node_id,
            short_label=short_plan_lbl,
            full_title=f"{report.plan_name} ({report.rubric_id} v{report.rubric_version})",
            node_type="rubric",
            category="Health Plan Quality Rubric",
            color=cls.COLOR_RUBRIC,
            size=38,
            rubric_id=report.rubric_id,
            version=report.rubric_version,
            period=report.evaluated_period,
            overall_score=report.overall_p4p_score,
            status=report.overall_status.value,
        )

        field_node_map: Dict[str, str] = {}
        domain_node_map: Dict[DomainType, str] = {}
        for fs in report.field_scores:
            field_id = f"rule_{_slugify(fs.field_id)}"
            field_node_map[fs.field_id] = field_id
            domain_node_map.setdefault(fs.domain, field_id)
            short_rule_lbl = _shorten_rule_name(fs.field_id, fs.field_name, fs.domain)
            add_node(
                node_id=field_id,
                short_label=short_rule_lbl,
                full_title=f"{fs.field_name} ({fs.field_id})",
                node_type="clinical_rule",
                category="Clinical Quality Rule",
                color=cls.COLOR_RULE,
                size=32,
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
            )
            add_edge(rubric_node_id, field_id, "ENFORCES_RULE", "enforces")

            if fs.domain == DomainType.HL7_DISCHARGE_DISPOSITION:
                add_edge(field_id, voc_ub04_id, "REQUIRES_TERMINOLOGY", "requires")
            elif fs.domain == DomainType.CCDA_MEDICATION_RXNORM:
                add_edge(field_id, voc_rxnorm_id, "REQUIRES_TERMINOLOGY", "requires")

        ehr_node_map: Dict[str, str] = {}
        for ehr in sorted({p.ehr_system for p in report.provider_scores if p.ehr_system}):
            ehr_id = f"ehr_{_slugify(ehr)}"
            ehr_node_map[ehr] = ehr_id
            add_node(
                node_id=ehr_id,
                short_label=_shorten_ehr_name(ehr),
                full_title=f"EHR Vendor: {ehr}",
                node_type="ehr_vendor",
                category="EHR System Vendor",
                color=cls.COLOR_EHR,
                size=30,
                vendor_name=ehr,
            )

        seen_invalid_codes: Set[str] = set()
        for p in report.provider_scores:
            prov_id = f"prov_{_slugify(p.provider_id)}"
            prov_color = status_colors.get(p.status, cls.COLOR_FAIL)

            add_node(
                node_id=prov_id,
                short_label=_shorten_provider_name(p.provider_name),
                full_title=f"{p.provider_name} (ID: {p.provider_id})",
                node_type="provider",
                category="Provider Facility",
                color=prov_color,
                size=34,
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
            )

            if p.ehr_system in ehr_node_map:
                add_edge(prov_id, ehr_node_map[p.ehr_system], "USES_EHR", "uses")

            for fs in report.field_scores:
                rule_id = field_node_map.get(fs.field_id)
                if not rule_id:
                    continue
                if fs.domain == DomainType.HL7_DISCHARGE_DISPOSITION:
                    score_val = p.hl7_disposition_score
                elif fs.domain == DomainType.CCDA_MEDICATION_RXNORM:
                    score_val = p.ccda_rxnorm_score
                else:
                    score_val = p.combined_p4p_score
                add_edge(prov_id, rule_id, "SCORED_ON", f"{int(score_val)}%")

            for code in p.non_standard_codes_detected:
                code_node_id = f"code_{_slugify(code)}"
                if code not in seen_invalid_codes:
                    seen_invalid_codes.add(code)
                    add_node(
                        node_id=code_node_id,
                        short_label=_shorten_violation_code(code),
                        full_title=f"Flagged Invalid Code: {code}",
                        node_type="violation",
                        category="Flagged Local Code Discrepancy",
                        color=cls.COLOR_VIOLATION,
                        size=24,
                        code_value=code,
                        source_provider=p.provider_name,
                        ehr_vendor=p.ehr_system,
                    )
                    code_lower = code.lower()
                    is_ccda_code = code_lower.startswith("c-cda") or (
                        not code_lower.startswith("hl7")
                        and any(kw in code_lower for kw in ("rx", "med", "cui", "local"))
                    )
                    target_rule = (
                        domain_node_map.get(DomainType.CCDA_MEDICATION_RXNORM)
                        if is_ccda_code
                        else domain_node_map.get(DomainType.HL7_DISCHARGE_DISPOSITION)
                    )
                    if target_rule:
                        add_edge(code_node_id, target_rule, "VIOLATES_RULE", "violates")

                add_edge(prov_id, code_node_id, "EMITTED_CODE", "emitted")

        for idx, alert in enumerate(report.drift_alerts, 1):
            drift_id = f"drift_alert_{idx}"
            drift_color = (
                cls.COLOR_FAIL
                if alert.severity in (DriftSeverity.CRITICAL, DriftSeverity.HIGH)
                else cls.COLOR_DRIFT
            )
            short_drift_lbl = "USCDI Drift" if "uscdi" in alert.title.lower() else "Rubric Drift"
            add_node(
                node_id=drift_id,
                short_label=short_drift_lbl,
                full_title=f"[{alert.severity.value}] {alert.title}",
                node_type="drift",
                category="Regulatory & Rubric Drift",
                color=drift_color,
                size=28,
                severity=alert.severity.value,
                drift_type=alert.drift_type.value,
                description=alert.description,
                recommended_action=alert.recommended_action,
                affected_field=alert.affected_field_id,
            )
            add_edge(rubric_node_id, drift_id, "HAS_DRIFT_ALERT", "alert")

            if alert.affected_field_id in field_node_map:
                add_edge(drift_id, field_node_map[alert.affected_field_id], "AFFECTS_RULE", "drift")
            else:
                add_edge(drift_id, std_uscdi_id, "REGULATORY_DRIFT", "drift")

        summary_stats = {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "node_categories": {label: type_counts[node_type] for label, node_type in _NODE_CATEGORY_TYPES},
            "overall_status": report.overall_status.value,
            "overall_score": report.overall_p4p_score,
        }

        return {
            "nodes": nodes,
            "edges": edges,
            "summary_stats": summary_stats,
        }
