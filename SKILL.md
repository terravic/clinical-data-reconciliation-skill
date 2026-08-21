---
name: clinical-data-reconciliation
description: >-
  Automate monthly clinical data reconciliation, health plan Pay-for-Performance (P4P) quality scoring,
  HL7v2 discharge disposition validation, C-CDA RxNorm medication auditing, regulatory drift detection
  (USCDI v2/v3), BigQuery Gold view DDL generation, Looker semantic layer synchronization,
  and interactive Canvas UI dashboards with Clinical Knowledge Graphs.
  Replaces legacy manual Excel VBA macro workflows with automated BigQuery and Python reconciliation pipelines.
---

# Clinical Data Reconciliation & P4P Quality Scoring Skill

This skill automates the extraction, validation, reconciliation, and reporting of monthly clinical data quality rules. It replaces manual, error-prone legacy processes (such as running CSV extracts through VBA-macro-enabled Excel workbooks) with robust, automated, cloud-native validation pipelines on Google Cloud (BigQuery, Cloud Storage, Looker), local Python execution engines, and **interactive Canvas UI dashboards with Clinical Knowledge Graph visualizers**.

--------------------------------------------------------------------------------

## 1. When to Use This Skill

Activate this skill when you need to:
- **Reconcile Monthly Clinical Quality Data**: Audit incoming batches of HL7v2 messages or C-CDA documents against health plan quality rubrics or federal standards.
- **Generate Interactive Canvas UI Dashboards**: Render standalone single-page visual scorecards with interactive "What-If" threshold sliders, facility search/filters, and discrepancy inspection drawers.
- **Explore Clinical Knowledge Graphs**: Visualize network relationships connecting federal standards (USCDI v2/v3), standard vocabularies (RxNorm, UB-04 Table 0112), health plan rubric rules, hospital facilities, EHR vendors (Epic, Cerner, MEDITECH), and detected non-compliant local codes.
- **Evaluate HL7v2 Discharge Dispositions**: Check whether PV1-36 discharge disposition fields are correctly populated against approved code sets (HL7 Table 0112 / UB-04).
- **Audit C-CDA Medication Standards**: Audit medication entries to ensure standard RxNorm terminology (OID `2.16.840.1.113883.6.88` / RxCUI) is used rather than proprietary local EHR codes.
- **Detect Regulatory & Rubric Drift**: Identify discrepancies when health plans modify acceptable code lists, change pass thresholds, or transition between USCDI specifications (e.g., USCDI v2 to USCDI v3).
- **Generate Provider Remediation Action Plans**: Automatically compile remediation memos for hospital interface engineering teams detailing exact non-standard codes and target RxNorm/UB-04 mappings.
- **Generate BigQuery SQL & Gold Tier Views**: Create or update BigQuery standard SQL validation queries, CTE aggregations, and versioned `CREATE OR REPLACE VIEW` DDLs for Gold datasets.
- **Sync Looker Semantic Layer**: Generate or update LookML view (`.view.lkml`) and explore (`.model.lkml`) definitions for self-service BI dashboards without data duplication.
- **Migrate Legacy Excel VBA Macros**: Ingest and convert legacy VBA macro formulas into modern declarative YAML/JSON rubric specifications.

--------------------------------------------------------------------------------

## 2. Core Architecture & Canvas UI Integration

```
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │                             Input Data Ingestion                            │
 │   • Health Plan Rubrics (YAML/JSON)          • USCDI Standards (v2 / v3)    │
 │   • Bronze/Silver HL7v2 Datasets             • Bronze/Silver C-CDA Datasets │
 │   • Legacy VBA Macro Rules                   • Provider / Hospital Registry │
 └──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │                         Clinical Reconciliation Engine                      │
 │                                                                             │
 │  [Module A: Rule Ingestion & Parsing]                                       │
 │  • Dynamic schema extraction • Code whitelists • Pass/Fail thresholds       │
 │                                                                             │
 │  [Module B: Automated Quality Scan & Scoring]                               │
 │  • HL7v2 PV1-36 evaluation   • C-CDA RxNorm audit • P4P composite weighting │
 │                                                                             │
 │  [Module C: Drift & Discrepancy Detection]                                  │
 │  • Regulatory USCDI drift    • Health plan code drift • Non-compliant flags │
 │                                                                             │
 │  [Module D: Self-Correction & SQL View Updates]                             │
 │  • BigQuery Gold DDL generator • Historical version matrix management       │
 │                                                                             │
 │  [Module E: Canvas UI & Knowledge Graph Orchestration]                      │
 │  • Interactive Canvas HTML dashboard • Cytoscape.js Clinical Knowledge Graph│
 │  • What-If Threshold Simulator • Provider Remediation Studio • LookML Sync  │
 └──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │                             Actionable Outputs                              │
 │   • Interactive Canvas HTML Dashboard (`scorecard_plan-alpha_2026_01.html`)  │
 │   • Clinical Knowledge Graph JSON Model (`..._knowledge_graph.json`)        │
 │   • Multi-Format Scorecards (JSON, CSV, Executive Markdown)                 │
 │   • BigQuery Gold Tier Views (`v_gold_clinical_quality_scores_YYYY_MM`)    │
 │   • LookML Semantic Layer (`clinical_quality_scores.view.lkml`)             │
 │   • Automated Provider Remediation Action Plans & Interface Memos           │
 └─────────────────────────────────────────────────────────────────────────────┘
```

--------------------------------------------------------------------------------

## 3. Step-by-Step Agent Execution Workflows

When an agent is asked to perform reconciliation tasks, follow these standardized workflows:

### Workflow 1: Complete Month-End Quality Scan & Canvas Dashboard Compilation
1. **Locate or Ask for Inputs**:
   - Health Plan Rubric (`.yaml` or `.json` file in `synthetic_data/rulesets/` or user path).
   - HL7v2 parsed dataset (`.json` or `.csv`).
   - C-CDA parsed dataset (`.json` or `.csv`).
   - (Optional) USCDI specification and previous month's rubric.
2. **Execute Ingestion & Scoring Engine**:
   - Run CLI command:
     ```bash
     python3 -m clinical_reconciliation.cli scan \
       --rubric synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml \
       --hl7 synthetic_data/bronze_silver/hl7v2_messages.json \
       --ccda synthetic_data/bronze_silver/ccda_documents.json \
       --uscdi synthetic_data/rulesets/uscdi_v3_spec.json \
       --period 2026-01 \
       --out-dir ./output_scorecards
     ```
3. **Analyze Results & Present to User**:
   - Present the Markdown summary table.
   - Highlight Overall P4P Score, Passing vs Failing facilities, and root causes for failures.
   - Provide clickable links to the generated interactive Canvas HTML dashboard (`.html`), Knowledge Graph (`.json`), CSV, and JSON scorecard artifacts.
   - In Canvas environments (Gemini Enterprise App, Spark, Antigravity), point the user to the interactive dashboard in the Canvas iframe preview.

---

### Workflow 2: Regulatory & Health Plan Drift Audit
1. **Identify Comparison Target**:
   - Active Rubric vs Federal USCDI version (v2 vs v3).
   - Current Rubric vs Updated/Previous Month Rubric.
2. **Execute Drift Analysis**:
   - Run CLI command:
     ```bash
     python3 -m clinical_reconciliation.cli drift \
       --rubric synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml \
       --compare-rubric synthetic_data/rulesets/health_plan_alpha_2026_p4p_v2_updated.yaml \
       --uscdi synthetic_data/rulesets/uscdi_v3_spec.json
     ```
3. **Draft Change Management Report**:
   - Summarize code list additions/deletions, threshold changes, and vocabulary upgrades.
   - Advise data engineering team on pipeline modifications.

---

### Workflow 3: BigQuery Gold View & SQL DDL Generation
1. **Generate DDL Query**:
   - Run CLI command:
     ```bash
     python3 -m clinical_reconciliation.cli generate-sql \
       --rubric synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml \
       --project-id my-healthcare-gcp-project \
       --dataset-silver clinical_silver \
       --dataset-gold clinical_gold \
       --period 2026-01 \
       --out-file ./output_scorecards/v_gold_clinical_quality_scores.sql
     ```
2. **Review Generated SQL**:
   - Confirm standard CTE structure (`hl7_summary`, `ccda_summary`, `FULL OUTER JOIN`).
   - Validate that labels, version annotations, and threshold formulas are embedded.

---

### Workflow 4: Looker Semantic Layer (LookML) Synchronization
1. **Generate LookML Files**:
   - Run CLI command:
     ```bash
     python3 -m clinical_reconciliation.cli sync-looker \
       --rubric synthetic_data/rulesets/health_plan_alpha_2026_p4p.yaml \
       --project-id my-healthcare-gcp-project \
       --dataset-gold clinical_gold \
       --connection bigquery_clinical_dw \
       --period 2026-01 \
       --out-dir ./output_lookml
     ```
2. **Deploy LookML**:
   - View generated `clinical_quality_scores.view.lkml` and `clinical_data_reconciliation.model.lkml`.
   - Provide files for inclusion in the Looker project repository.

---

### Workflow 5: Legacy Excel VBA Macro Migration
1. **Convert Macro Logic**:
   - Run CLI command:
     ```bash
     python3 -m clinical_reconciliation.cli migrate-vba \
       --legacy-file synthetic_data/rulesets/legacy_vba_ruleset_macro_export.json \
       --out-file ./synthetic_data/rulesets/migrated_rubric.yaml
     ```
2. **Validate Declarative Spec**:
   - Inspect converted YAML rubric and verify target columns and code lists.

--------------------------------------------------------------------------------

## 4. Python API Reference

For programmatic integration in custom scripts, Jupyter notebooks, or cloud pipelines:

```python
from clinical_reconciliation import (
    RuleIngestionEngine,
    ClinicalDataReconciler,
    ScorecardGenerator,
    ClinicalKnowledgeGraphBuilder,
    CanvasDashboardGenerator,
    BigQueryViewUpdater,
    LookerSemanticLayerSync,
    DriftDetector,
)

# 1. Load Rules & Standards
rubric = RuleIngestionEngine.load_rubric_from_file("path/to/rubric.yaml")
uscdi = RuleIngestionEngine.load_uscdi_spec("path/to/uscdi_v3.json")

# 2. Run Reconciliation Scan
reconciler = ClinicalDataReconciler(rubric=rubric, uscdi_spec=uscdi)
report = reconciler.reconcile(
    hl7_records=hl7_data,
    ccda_records=ccda_data,
    evaluated_period="2026-01"
)

# 3. Export Scorecards, Knowledge Graph & Canvas Dashboard
scorecard = ScorecardGenerator(report, rubric=rubric, uscdi_spec=uscdi)
artifacts = scorecard.save_all(output_dir="./output_scorecards")

# 4. Access Knowledge Graph Programmatically
graph = ClinicalKnowledgeGraphBuilder.build_graph(report, rubric, uscdi)
print(f"Total Graph Nodes: {graph['summary_stats']['total_nodes']}")

# 5. Generate BigQuery Gold View DDL
bq_updater = BigQueryViewUpdater(project_id="my-gcp-project")
ddl = bq_updater.generate_gold_view_ddl(rubric=rubric, transaction_month="2026-01")

# 6. Generate LookML Definitions
looker = LookerSemanticLayerSync(connection_name="bigquery_clinical_dw")
view_lkml = looker.generate_lookml_view(rubric=rubric)
```

--------------------------------------------------------------------------------

## 5. Non-PHI & Synthetic Data Assurance

All sample files, test cases, and demonstration scripts within this skill use **100% synthetic, procedurally generated data**. No Protected Health Information (PHI) or Personally Identifiable Information (PII) is included or required. The skill is fully compliant with HIPAA de-identification standards.
