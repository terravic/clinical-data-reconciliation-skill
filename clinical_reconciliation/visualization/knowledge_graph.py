"""
Clinical Knowledge Graph Builder.
Constructs interactive graph models connecting Federal Standards (USCDI),
Standard Vocabularies (RxNorm, UB-04), Health Plan Rubric Rules,
Provider Facilities, EHR Vendors, and Discrepancy / Local Code Violations.
Optimized for clean, uncluttered visual display with concise labels,
circular nodes, and semantic color-coding.
"""

import hashlib
import re
from typing import Any, Dict, List, Optional, Set
from ..rules.models import ComplianceStatus, DomainType, HealthPlanRubric, ReconciliationReport, USCDISpecification


def _slugify(text: str) -> str:
    """Creates a collision-resistant sanitized identifier string."""
    base = re.sub(r"[^a-zA-Z0-9_]+", "_", text).strip("_").lower() or "id"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def _shorten_provider_name(name: str) -> str:
    """Generates concise, human-readable node labels for hospital facilities."""
    cleaned = name
    for phrase in [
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
    ]:
        cleaned = re.sub(re.escape(phrase), "", cleaned, flags=re.IGNORECASE).strip(" &,-")

    words = cleaned.split()
    if len(words) > 3:
        cleaned = " ".join(words[:3])
    return cleaned or name[:14]


def _shorten_ehr_name(ehr: str) -> str:
    """Generates concise EHR vendor label."""
    ehr_lower = ehr.lower()
    if "epic" in ehr_lower:
        return "Epic"
    if "cerner" in ehr_lower or "oracle" in ehr_lower:
        return "Cerner"
    if "meditech" in ehr_lower:
        return "MEDITECH"
    if "athena" in ehr_lower:
        return "Athena"
    if "legacy" in ehr_lower or "custom" in ehr_lower or "in-house" in ehr_lower:
        return "Legacy EHR"
    if "allscripts" in ehr_lower or "veradigm" in ehr_lower:
        return "Veradigm"
    if "nextgen" in ehr_lower:
        return "NextGen"
    return ehr.split()[0] if ehr else "EHR"


def _shorten_rule_name(field_id: str, field_name: str, domain: Optional[DomainType] = None) -> str:
    """Generates concise clinical rule label."""
    if domain == DomainType.HL7_DISCHARGE_DISPOSITION:
        return "HL7 Disp (PV1-36)"
    if domain == DomainType.CCDA_MEDICATION_RXNORM:
        return "C-CDA RxNorm"
    if domain == DomainType.ENCOUNTER_DIAGNOSIS:
        return "ICD-10 Diagnosis"
    if domain == DomainType.LAB_RESULTS_LOINC:
        return "LOINC Labs"
    f_lower = (field_id + " " + field_name).lower()
    if "disp" in f_lower or "hl7" in f_lower or "0112" in f_lower or "ub" in f_lower:
        return "HL7 Disp (PV1-36)"
    if "rx" in f_lower or "ccda" in f_lower or "med" in f_lower:
        return "C-CDA RxNorm"
    if "diag" in f_lower or "icd" in f_lower:
        return "ICD-10 Diagnosis"
    if "lab" in f_lower or "loinc" in f_lower:
        return "LOINC Labs"
    return field_name.split()[0] if field_name else field_id


def _shorten_plan_name(plan_name: str, rubric_id: str) -> str:
    """Generates concise health plan rubric label."""
    cleaned = re.sub(r"(Health Plan|Advantage|Care|Plan|Quality Rubric|P4P)", "", plan_name, flags=re.IGNORECASE).strip()
    first_word = cleaned.split()[0] if cleaned else rubric_id[:8]
    return f"{first_word} P4P"


def _shorten_violation_code(code: str) -> str:
    """Extracts a short, readable code token for graph nodes."""
    # If code contains quotes e.g. "'99'" or "'[BLANK/MISSING]'"
    m_quote = re.search(r"'([^']+)'", code)
    if m_quote:
        val = m_quote.group(1).strip()
        if "BLANK" in val or "MISSING" in val:
            return "MISSING"
        return f"Code {val}" if val.isdigit() and len(val) <= 3 else val[:14]

    # If code format: "C-CDA-Med: CERNER_RX_9918: ..."
    parts = [p.strip() for p in code.split(":") if p.strip()]
    for p in parts:
        if any(keyword in p for keyword in ["C-CDA", "HL7", "Med", "Disp"]):
            continue
        token = p.split()[0].strip("[]()")
        if token and len(token) > 1 and not token.lower().startswith("local"):
            return token[:14]
        elif token:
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
                nodes.append({
                    "id": node_id,
                    "label": short_label,
                    "full_title": full_title,
                    "type": node_type,
                    "category": category,
                    "color": color,
                    "size": size,
                    "shape": "ellipse",  # All nodes are circular
                    **attrs,
                })

        def add_edge(source: str, target: str, relation: str, label: str = "", **attrs):
            edge_id = f"e_{source}_{target}_{_slugify(relation)}"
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

        # 1. Federal Standard Node (Circular, Blue, 36px)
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

        # 2. Standard Terminology Vocabularies (Circular, Sky Blue, 32px)
        voc_rxnorm_id = "voc_rxnorm"
        add_node(
            node_id=voc_rxnorm_id,
            short_label="RxNorm",
            full_title="RxNorm Terminology (OID 2.16.840.1.113883.6.88)",
            node_type="terminology",
            category="Standard Vocabulary",
            color=cls.COLOR_TERMINOLOGY,
            size=32,
            standard_type="Medication Concept Identifier (RxCUI)",
            oid="2.16.840.1.113883.6.88",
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

        # Connect Federal Standard to Vocabularies
        add_edge(std_uscdi_id, voc_rxnorm_id, "MANDATES_VOCABULARY", "mandates")
        add_edge(std_uscdi_id, voc_ub04_id, "MANDATES_VOCABULARY", "mandates")

        # 3. Health Plan Rubric Node (Circular, Purple, 38px)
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

        # 4. Clinical Field Quality Rules (Circular, Teal, 32px)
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
            # Rubric enforces field rule
            add_edge(rubric_node_id, field_id, "ENFORCES_RULE", "enforces")

            # Link field rules to standard vocabularies by typed domain
            if fs.domain == DomainType.HL7_DISCHARGE_DISPOSITION:
                add_edge(field_id, voc_ub04_id, "REQUIRES_TERMINOLOGY", "requires")
            elif fs.domain == DomainType.CCDA_MEDICATION_RXNORM:
                add_edge(field_id, voc_rxnorm_id, "REQUIRES_TERMINOLOGY", "requires")

        # 5. EHR Vendors (Circular, Amber, 30px)
        ehr_node_map = {}
        distinct_ehrs = sorted({p.ehr_system for p in report.provider_scores if p.ehr_system})
        for ehr in distinct_ehrs:
            ehr_id = f"ehr_{_slugify(ehr)}"
            ehr_node_map[ehr] = ehr_id
            short_ehr_lbl = _shorten_ehr_name(ehr)
            add_node(
                node_id=ehr_id,
                short_label=short_ehr_lbl,
                full_title=f"EHR Vendor: {ehr}",
                node_type="ehr_vendor",
                category="EHR System Vendor",
                color=cls.COLOR_EHR,
                size=30,
                vendor_name=ehr,
            )

        # 6. Provider Facilities & Flagged Code Nodes (Circular, Green/Amber/Red, 34px)
        seen_invalid_codes: Set[str] = set()

        for p in report.provider_scores:
            prov_id = f"prov_{_slugify(p.provider_id)}"
            prov_color = cls.COLOR_PASS if p.status == ComplianceStatus.PASS else (
                cls.COLOR_WARN if p.status == ComplianceStatus.WARNING else cls.COLOR_FAIL
            )
            short_prov_lbl = _shorten_provider_name(p.provider_name)
            node_subtype = "provider_pass" if p.status == ComplianceStatus.PASS else (
                "provider_warn" if p.status == ComplianceStatus.WARNING else "provider_fail"
            )

            add_node(
                node_id=prov_id,
                short_label=short_prov_lbl,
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

            # Link Provider to EHR Vendor
            if p.ehr_system in ehr_node_map:
                add_edge(prov_id, ehr_node_map[p.ehr_system], "USES_EHR", "uses")

            # Link Provider to Field Rules using typed domain
            for fs in report.field_scores:
                rule_id = field_node_map.get(fs.field_id)
                if rule_id:
                    if fs.domain == DomainType.HL7_DISCHARGE_DISPOSITION:
                        score_val = p.hl7_disposition_score
                    elif fs.domain == DomainType.CCDA_MEDICATION_RXNORM:
                        score_val = p.ccda_rxnorm_score
                    else:
                        score_val = p.combined_p4p_score
                    add_edge(prov_id, rule_id, "SCORED_ON", f"{int(score_val)}%")

            # Link Provider to Flagged Local Codes (Circular, Ruby Red, 24px)
            for code in p.non_standard_codes_detected:
                code_slug = _slugify(code)
                code_node_id = f"code_{code_slug}"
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
                    # Associate code with target rule by prefix/domain
                    code_lower = code.lower()
                    is_ccda_code = code_lower.startswith("c-cda") or (
                        not code_lower.startswith("hl7")
                        and any(kw in code_lower for kw in ["metf", "rx", "med", "cui", "local", "amox", "lisa"])
                    )
                    target_rule = (
                        domain_node_map.get(DomainType.CCDA_MEDICATION_RXNORM)
                        if is_ccda_code
                        else domain_node_map.get(DomainType.HL7_DISCHARGE_DISPOSITION)
                    )
                    if target_rule:
                        add_edge(code_node_id, target_rule, "VIOLATES_RULE", "violates")

                # Edge from Provider to Invalid Code
                add_edge(prov_id, code_node_id, "EMITTED_CODE", "emitted")

        # 7. Drift Alerts (Circular, Red-Orange, 28px)
        for idx, alert in enumerate(report.drift_alerts):
            drift_id = f"drift_alert_{idx + 1}"
            drift_color = cls.COLOR_FAIL if alert.severity.value in ("CRITICAL", "HIGH") else cls.COLOR_DRIFT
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

            # Link drift alert to affected rule if available
            if alert.affected_field_id in field_node_map:
                add_edge(drift_id, field_node_map[alert.affected_field_id], "AFFECTS_RULE", "drift")
            else:
                add_edge(drift_id, std_uscdi_id, "REGULATORY_DRIFT", "drift")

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
