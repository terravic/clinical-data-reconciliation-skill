# ==============================================================================
# LookML Model: clinical_data_reconciliation (Clinical Data Reconciliation Semantic Layer)
# Connection: bigquery_clinical_dw
# ==============================================================================

connection: "bigquery_clinical_dw"

include: "/views/**/*.view.lkml"

explore: clinical_quality_scores {
  label: "Clinical Quality & Reconciliation Performance"
  description: "Self-service analytics for monthly Pay-for-Performance (P4P) scores, HL7v2 disposition accuracy, and C-CDA RxNorm compliance on BigQuery."

  always_filter: {
    filters: [clinical_quality_scores.transaction_month: "2026-01"]
  }
}
