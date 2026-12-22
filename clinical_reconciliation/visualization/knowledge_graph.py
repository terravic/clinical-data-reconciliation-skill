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
from typing import Any, Dict, List, Optional, Set, Tuple
from ..rules.models import (
    ComplianceStatus,
    DomainType,
    DriftSeverity,
    HealthPlanRubric,
    ProviderScore,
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

_NODE_TYPE_STANDARD = "standard"
_NODE_TYPE_TERMINOLOGY = "terminology"
_NODE_TYPE_RUBRIC = "rubric"
_NODE_TYPE_RULE = "clinical_rule"
_NODE_TYPE_EHR = "ehr_vendor"
_NODE_TYPE_PROVIDER = "provider"
_NODE_TYPE_VIOLATION = "violation"
_NODE_TYPE_DRIFT = "drift"

_CAT_STANDARD = "Federal Regulatory Standard"
_CAT_TERMINOLOGY = "Standard Vocabulary"
_CAT_RUBRIC = "Health Plan Quality Rubric"
_CAT_RULE = "Clinical Quality Rule"
_CAT_EHR = "EHR System Vendor"
_CAT_PROVIDER = "Provider Facility"
_CAT_VIOLATION = "Flagged Local Code Discrepancy"
_CAT_DRIFT = "Regulatory & Rubric Drift"

_NODE_CATEGORY_TYPES = (
    ("Federal Standards", _NODE_TYPE_STANDARD),
    ("Standard Vocabularies", _NODE_TYPE_TERMINOLOGY),
    ("Health Plan Rubrics", _NODE_TYPE_RUBRIC),
    ("Clinical Rules", _NODE_TYPE_RULE),
    ("EHR Vendors", _NODE_TYPE_EHR),
    ("Provider Facilities", _NODE_TYPE_PROVIDER),
    ("Flagged Codes / Violations", _NODE_TYPE_VIOLATION),
    ("Drift Alerts", _NODE_TYPE_DRIFT),
)

GRAPH_CATEGORY_OPTIONS: Tuple[Tuple[str, str], ...] = (
    (_CAT_STANDARD, "Federal Standards"),
    (_CAT_TERMINOLOGY, "Standard Vocabularies"),
    (_CAT_RUBRIC, "Health Plan Rubrics"),
    (_CAT_RULE, "Clinical Rules"),
    (_CAT_EHR, "EHR Vendors"),
    (_CAT_PROVIDER, "Provider Facilities"),
    (_CAT_VIOLATION, "Invalid Codes"),
    (_CAT_DRIFT, "Drift Alerts"),
)

_VOC_RXNORM_ID = "voc_rxnorm"
_VOC_UB04_ID = "voc_ub04_hl7_0112"
_DOMAIN_VOCAB_TARGETS = {
    DomainType.HL7_DISCHARGE_DISPOSITION: _VOC_UB04_ID,
    DomainType.CCDA_MEDICATION_RXNORM: _VOC_RXNORM_ID,
}


_COLOR_STANDARD = "#2563EB"       # Federal Standard (Royal Blue)
_COLOR_TERMINOLOGY = "#0284C7"    # Standard Vocabulary (Sky Blue)
_COLOR_RUBRIC = "#7C3AED"         # Health Plan Rubric (Purple)
_COLOR_RULE = "#0D9488"           # Clinical Quality Rule (Teal)
_COLOR_EHR = "#D97706"            # EHR Vendor (Warm Amber)
_COLOR_PASS = "#10B981"           # Passing Facility (Emerald Green)
_COLOR_WARN = "#F59E0B"           # Warning Facility (Orange)
_COLOR_FAIL = "#EF4444"           # Failing Facility (Crimson Red)
_COLOR_VIOLATION = "#E11D48"      # Flagged Local Code / Error (Ruby Red)
_COLOR_DRIFT = "#EA580C"          # Drift Alert (Red-Orange)

STATUS_HEX_COLORS = {
    ComplianceStatus.PASS: _COLOR_PASS,
    ComplianceStatus.WARNING: _COLOR_WARN,
    ComplianceStatus.FAIL: _COLOR_FAIL,
}

GRAPH_LEGEND_ITEMS: Tuple[Tuple[str, str], ...] = (
    (_COLOR_STANDARD, "Standard (USCDI)"),
    (_COLOR_TERMINOLOGY, "Vocabulary (RxNorm/UB04)"),
    (_COLOR_RUBRIC, "Rubric"),
    (_COLOR_RULE, "Rule"),
    (_COLOR_EHR, "EHR"),
    (_COLOR_PASS, "Pass Provider"),
    (_COLOR_WARN, "Warn Provider"),
    (_COLOR_FAIL, "Fail Provider"),
    (_COLOR_VIOLATION, "Invalid Code"),
    (_COLOR_DRIFT, "Drift"),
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
    parts = ehr.split()
    return parts[0] if parts else "EHR"


def _shorten_rule_name(field_id: str, field_name: str, domain: Optional[DomainType] = None) -> str:
    """Generates concise clinical rule label."""
    if domain in _DOMAIN_RULE_LABELS:
        return _DOMAIN_RULE_LABELS[domain]
    parts = field_name.split()
    return parts[0] if parts else field_id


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
    for part in code.split(":"):
        part = part.strip()
        if not part or any(keyword in part for keyword in ("C-CDA", "HL7", "Med", "Disp")):
            continue
        token = part.split()[0].strip("[]()")
        if token:
            return token[:14]

    parts = code.split()
    return parts[0][:14] if parts else "ERR"


def _classify_violation_domain(code: str) -> DomainType:
    """Classifies a flagged code string to either C-CDA RxNorm or HL7 Disposition."""
    code_lower = code.lower()
    is_ccda = code_lower.startswith("c-cda") or (
        not code_lower.startswith("hl7")
        and any(kw in code_lower for kw in ("rx", "med", "cui", "local"))
    )
    return DomainType.CCDA_MEDICATION_RXNORM if is_ccda else DomainType.HL7_DISCHARGE_DISPOSITION


def _provider_domain_score(provider: ProviderScore, domain: DomainType) -> float:
    if domain == DomainType.HL7_DISCHARGE_DISPOSITION:
        return provider.hl7_disposition_score
    if domain == DomainType.CCDA_MEDICATION_RXNORM:
        return provider.ccda_rxnorm_score
    return provider.combined_p4p_score


class _GraphAccumulator:
    """Collects deduplicated nodes, edges, and category counts during graph assembly."""

    def __init__(self) -> None:
        self.nodes: List[Dict[str, Any]] = []
        self.edges: List[Dict[str, Any]] = []
        self._node_ids: Set[str] = set()
        self._edge_ids: Set[str] = set()
        self._type_counts: Counter = Counter()
        self._relation_slugs: Dict[str, str] = {}

    def add_node(
        self,
        node_id: str,
        short_label: str,
        full_title: str,
        node_type: str,
        category: str,
        color: str,
        size: int = 30,
        **attrs: Any,
    ) -> None:
        if node_id in self._node_ids:
            return
        self._node_ids.add(node_id)
        self._type_counts[node_type] += 1
        self.nodes.append({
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

    def add_edge(self, source: str, target: str, relation: str, label: str = "", **attrs: Any) -> None:
        rel_slug = self._relation_slugs.get(relation)
        if rel_slug is None:
            rel_slug = _slugify(relation)
            self._relation_slugs[relation] = rel_slug
        edge_id = f"e_{source}_{target}_{rel_slug}"
        if source in self._node_ids and target in self._node_ids and edge_id not in self._edge_ids:
            self._edge_ids.add(edge_id)
            self.edges.append({
                "id": edge_id,
                "source": source,
                "target": target,
                "relation": relation,
                "label": label,
                **attrs,
            })

    def to_payload(self, report: ReconciliationReport) -> Dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "summary_stats": {
                "total_nodes": len(self.nodes),
                "total_edges": len(self.edges),
                "node_categories": {
                    label: self._type_counts[node_type]
                    for label, node_type in _NODE_CATEGORY_TYPES
                },
                "overall_status": report.overall_status.value,
                "overall_score": report.overall_p4p_score,
            },
        }


class ClinicalKnowledgeGraphBuilder:
    """Builds graph nodes and edges for interactive visualization."""

    # Semantic Color Palette
    COLOR_STANDARD = _COLOR_STANDARD
    COLOR_TERMINOLOGY = _COLOR_TERMINOLOGY
    COLOR_RUBRIC = _COLOR_RUBRIC
    COLOR_RULE = _COLOR_RULE
    COLOR_EHR = _COLOR_EHR
    COLOR_PASS = _COLOR_PASS
    COLOR_WARN = _COLOR_WARN
    COLOR_FAIL = _COLOR_FAIL
    COLOR_VIOLATION = _COLOR_VIOLATION
    COLOR_DRIFT = _COLOR_DRIFT

    @classmethod
    def _add_standard_nodes(cls, graph: _GraphAccumulator, uscdi_ver: str) -> str:
        std_uscdi_id = f"std_uscdi_{_slugify(uscdi_ver)}"
        graph.add_node(
            node_id=std_uscdi_id,
            short_label=f"USCDI {uscdi_ver.upper()}",
            full_title=f"ONC United States Core Data for Interoperability (USCDI {uscdi_ver.upper()})",
            node_type=_NODE_TYPE_STANDARD,
            category=_CAT_STANDARD,
            color=cls.COLOR_STANDARD,
            size=36,
            version=uscdi_ver,
            description=f"Federal ONC USCDI {uscdi_ver.upper()} baseline specification for certified health IT interoperability.",
        )
        graph.add_node(
            node_id=_VOC_RXNORM_ID,
            short_label="RxNorm",
            full_title=f"RxNorm Terminology (OID {RXNORM_OID})",
            node_type=_NODE_TYPE_TERMINOLOGY,
            category=_CAT_TERMINOLOGY,
            color=cls.COLOR_TERMINOLOGY,
            size=32,
            standard_type="Medication Concept Identifier (RxCUI)",
            oid=RXNORM_OID,
            description="Normalized naming system for generic and branded drugs (NLM / ONC standard).",
        )
        graph.add_node(
            node_id=_VOC_UB04_ID,
            short_label="UB-04 / Disp",
            full_title="HL7 Table 0112 / UB-04 Discharge Status Standards",
            node_type=_NODE_TYPE_TERMINOLOGY,
            category=_CAT_TERMINOLOGY,
            color=cls.COLOR_TERMINOLOGY,
            size=32,
            standard_type="Discharge Disposition",
            description="Uniform Billing (UB-04 FL 17) Patient Discharge Status and HL7 Table 0112 standard codes.",
        )
        graph.add_edge(std_uscdi_id, _VOC_RXNORM_ID, "MANDATES_VOCABULARY", "mandates")
        graph.add_edge(std_uscdi_id, _VOC_UB04_ID, "MANDATES_VOCABULARY", "mandates")
        return std_uscdi_id

    @classmethod
    def _add_rubric_and_rule_nodes(
        cls, graph: _GraphAccumulator, report: ReconciliationReport
    ) -> Tuple[str, Dict[str, str], Dict[DomainType, str]]:
        rubric_node_id = f"rubric_{_slugify(report.rubric_id)}"
        graph.add_node(
            node_id=rubric_node_id,
            short_label=_shorten_plan_name(report.plan_name, report.rubric_id),
            full_title=f"{report.plan_name} ({report.rubric_id} v{report.rubric_version})",
            node_type=_NODE_TYPE_RUBRIC,
            category=_CAT_RUBRIC,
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
        for field_score in report.field_scores:
            rule_node_id = f"rule_{_slugify(field_score.field_id)}"
            field_node_map[field_score.field_id] = rule_node_id
            domain_node_map.setdefault(field_score.domain, rule_node_id)
            graph.add_node(
                node_id=rule_node_id,
                short_label=_shorten_rule_name(
                    field_score.field_id, field_score.field_name, field_score.domain
                ),
                full_title=f"{field_score.field_name} ({field_score.field_id})",
                node_type=_NODE_TYPE_RULE,
                category=_CAT_RULE,
                color=cls.COLOR_RULE,
                size=32,
                field_id=field_score.field_id,
                domain=field_score.domain.value,
                quality_percent=field_score.field_quality_percent,
                target_threshold=field_score.target_threshold,
                status=field_score.status.value,
                valid_count=field_score.valid_count,
                invalid_count=field_score.invalid_count,
                missing_count=field_score.missing_count,
                total_evaluated=field_score.total_evaluated,
                remediation_notes=field_score.remediation_notes,
            )
            graph.add_edge(rubric_node_id, rule_node_id, "ENFORCES_RULE", "enforces")

            vocab_target = _DOMAIN_VOCAB_TARGETS.get(field_score.domain)
            if vocab_target:
                graph.add_edge(rule_node_id, vocab_target, "REQUIRES_TERMINOLOGY", "requires")

        return rubric_node_id, field_node_map, domain_node_map

    @classmethod
    def _add_ehr_nodes(cls, graph: _GraphAccumulator, report: ReconciliationReport) -> Dict[str, str]:
        ehr_node_map: Dict[str, str] = {}
        for ehr in sorted({
            provider.ehr_system.strip()
            for provider in report.provider_scores
            if provider.ehr_system and provider.ehr_system.strip()
        }):
            ehr_id = f"ehr_{_slugify(ehr)}"
            ehr_node_map[ehr] = ehr_id
            graph.add_node(
                node_id=ehr_id,
                short_label=_shorten_ehr_name(ehr),
                full_title=f"EHR Vendor: {ehr}",
                node_type=_NODE_TYPE_EHR,
                category=_CAT_EHR,
                color=cls.COLOR_EHR,
                size=30,
                vendor_name=ehr,
            )
        return ehr_node_map

    @classmethod
    def _ensure_violation_node(
        cls,
        graph: _GraphAccumulator,
        code: str,
        provider: ProviderScore,
        code_node_ids: Dict[str, str],
        domain_node_map: Dict[DomainType, str],
    ) -> str:
        code_node_id = code_node_ids.get(code)
        if code_node_id is not None:
            return code_node_id
        code_node_id = f"code_{_slugify(code)}"
        code_node_ids[code] = code_node_id
        graph.add_node(
            node_id=code_node_id,
            short_label=_shorten_violation_code(code),
            full_title=f"Flagged Invalid Code: {code}",
            node_type=_NODE_TYPE_VIOLATION,
            category=_CAT_VIOLATION,
            color=cls.COLOR_VIOLATION,
            size=24,
            code_value=code,
            source_provider=provider.provider_name,
            ehr_vendor=provider.ehr_system,
        )
        target_rule = domain_node_map.get(_classify_violation_domain(code))
        if target_rule:
            graph.add_edge(code_node_id, target_rule, "VIOLATES_RULE", "violates")
        return code_node_id

    @classmethod
    def _add_provider_and_violation_nodes(
        cls,
        graph: _GraphAccumulator,
        report: ReconciliationReport,
        field_node_map: Dict[str, str],
        domain_node_map: Dict[DomainType, str],
    ) -> None:
        ehr_node_map = cls._add_ehr_nodes(graph, report)
        code_node_ids: Dict[str, str] = {}
        for provider in report.provider_scores:
            prov_id = f"prov_{_slugify(provider.provider_id)}"
            graph.add_node(
                node_id=prov_id,
                short_label=_shorten_provider_name(provider.provider_name),
                full_title=f"{provider.provider_name} (ID: {provider.provider_id})",
                node_type=_NODE_TYPE_PROVIDER,
                category=_CAT_PROVIDER,
                color=STATUS_HEX_COLORS.get(provider.status, cls.COLOR_FAIL),
                size=34,
                provider_id=provider.provider_id,
                facility_type=provider.facility_type,
                ehr_system=provider.ehr_system,
                combined_p4p_score=provider.combined_p4p_score,
                hl7_disposition_score=provider.hl7_disposition_score,
                ccda_rxnorm_score=provider.ccda_rxnorm_score,
                total_records=provider.total_records,
                status=provider.status.value,
                non_compliant_reasons=provider.non_compliant_reasons,
                non_standard_codes=provider.non_standard_codes_detected,
            )

            ehr_key = provider.ehr_system.strip() if provider.ehr_system else ""
            if ehr_key in ehr_node_map:
                graph.add_edge(prov_id, ehr_node_map[ehr_key], "USES_EHR", "uses")

            for field_score in report.field_scores:
                rule_id = field_node_map[field_score.field_id]
                score_val = _provider_domain_score(provider, field_score.domain)
                graph.add_edge(prov_id, rule_id, "SCORED_ON", f"{int(score_val)}%")

            for code in provider.non_standard_codes_detected:
                code_node_id = cls._ensure_violation_node(
                    graph, code, provider, code_node_ids, domain_node_map
                )
                graph.add_edge(prov_id, code_node_id, "EMITTED_CODE", "emitted")

    @classmethod
    def _add_drift_nodes(
        cls,
        graph: _GraphAccumulator,
        report: ReconciliationReport,
        rubric_node_id: str,
        std_uscdi_id: str,
        field_node_map: Dict[str, str],
    ) -> None:
        for idx, alert in enumerate(report.drift_alerts, 1):
            drift_id = f"drift_alert_{idx}"
            drift_color = (
                cls.COLOR_FAIL
                if alert.severity in (DriftSeverity.CRITICAL, DriftSeverity.HIGH)
                else cls.COLOR_DRIFT
            )
            short_drift_lbl = "USCDI Drift" if "uscdi" in alert.title.lower() else "Rubric Drift"
            graph.add_node(
                node_id=drift_id,
                short_label=short_drift_lbl,
                full_title=f"[{alert.severity.value}] {alert.title}",
                node_type=_NODE_TYPE_DRIFT,
                category=_CAT_DRIFT,
                color=drift_color,
                size=28,
                severity=alert.severity.value,
                drift_type=alert.drift_type.value,
                description=alert.description,
                recommended_action=alert.recommended_action,
                affected_field=alert.affected_field_id,
            )
            graph.add_edge(rubric_node_id, drift_id, "HAS_DRIFT_ALERT", "alert")

            affected_rule_id = field_node_map.get(alert.affected_field_id)
            if affected_rule_id:
                graph.add_edge(drift_id, affected_rule_id, "AFFECTS_RULE", "drift")
            else:
                graph.add_edge(drift_id, std_uscdi_id, "REGULATORY_DRIFT", "drift")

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
        `rubric` and `uscdi_spec` are retained in the signature for API compatibility.
        """
        del rubric, uscdi_spec
        graph = _GraphAccumulator()
        std_uscdi_id = cls._add_standard_nodes(graph, report.uscdi_version or "v3")
        rubric_node_id, field_node_map, domain_node_map = cls._add_rubric_and_rule_nodes(graph, report)
        cls._add_provider_and_violation_nodes(graph, report, field_node_map, domain_node_map)
        cls._add_drift_nodes(graph, report, rubric_node_id, std_uscdi_id, field_node_map)
        return graph.to_payload(report)
