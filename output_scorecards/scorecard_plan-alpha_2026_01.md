# Clinical Data Quality & P4P Reconciliation Scorecard
**Health Plan:** Alpha Care Advantage Health Plan (`RUBRIC-ALPHA-2026-Q1` v1.0) | **USCDI Standard:** v2
**Period:** 2026-01 | **Report ID:** `REC-PLAN-ALPHA-2026-01-0D9D29` | **Status:** **WARNING**

## Executive Summary
- **Overall P4P Quality Score:** `77.5%`
- **HL7v2 Records Evaluated:** `120`
- **C-CDA Records Evaluated:** `120`
- **Total Provider Facilities Scored:** `4`
- **Provider Pass Rate:** `25.0%` (1/4 passing)

## Regulatory & Rubric Drift Alerts
- **[HIGH] USCDI Version Shift (v3 -> v2)**: Health plan Alpha Care Advantage Health Plan updated USCDI baseline from v3 to v2.
  - *Action:* Update clinical ingestion pipelines and BigQuery views to conform with USCDI specs.
- **[MEDIUM] Overall P4P Pass Threshold Changed**: Overall score pass threshold changed from 88.0% to 85.0%.
  - *Action:* Notify quality committee and audit providers near borderline thresholds.
- **[HIGH] Allowed Code Whitelist Modified: HL7v2 Discharge Disposition Standard Code**: Allowed codes for F_HL7_DISP (HL7v2 Discharge Disposition Standard Code) modified. Added: None, Removed: ['51', '50'].
  - *Action:* Regenerate BigQuery Gold view and SQL validation filters.
- **[MEDIUM] Minimum Field Threshold Changed: HL7v2 Discharge Disposition Standard Code**: Field pass threshold adjusted from 92.0% to 90.0%.
  - *Action:* Adjust automated alerting thresholds in Looker dashboard.
- **[MEDIUM] Minimum Field Threshold Changed: C-CDA Medication RxNorm Terminology Compliance**: Field pass threshold adjusted from 98.0% to 95.0%.
  - *Action:* Adjust automated alerting thresholds in Looker dashboard.
- **[HIGH] USCDI Compliance Gap: Rubric v2 vs Standard v3**: Plan rubric is pegged to USCDI v2, but federal standard requires USCDI v3 (2022).
  - *Action:* Prepare migration plan to update scoring criteria to match USCDI v3

## Clinical Field Quality Breakdown
| Field ID | Field Name | Domain | Evaluated | Valid | Invalid | Missing | Quality Score | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `F_HL7_DISP` | HL7v2 Discharge Disposition Standard Code | hl7_discharge_disposition | 120 | 99 | 14 | 7 | **82.5%** (Target: 90.0%) | WARNING |
| `F_CCDA_RXN` | C-CDA Medication RxNorm Terminology Compliance | ccda_medication_rxnorm | 120 | 87 | 22 | 11 | **72.5%** (Target: 95.0%) | FAIL |

## Provider & Facility Performance Matrix
| Facility Name | EHR Vendor | HL7 Disposition (%) | C-CDA RxNorm (%) | Combined P4P (%) | Status | Top Flagged Issue |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **St. Jude Metropolitan Medical Center** | Epic Systems | 96.67% | 86.67% | **91.67%** | PASS | C-CDA RxNorm compliance 86.67% below target 95.0% |
| **Valley Regional Community Hospital** | Oracle Cerner Millennium | 73.33% | 93.33% | **83.33%** | WARNING | HL7 Disposition compliance 73.33% below target 90.0% |
| **Pinecrest Memorial Healthcare System** | MEDITECH Expanse | 96.67% | 50.0% | **73.34%** | FAIL | C-CDA RxNorm compliance 50.0% below target 95.0% |
| **Metro Urgent Care & Ambulatory Clinic** | Legacy Custom In-House EHR | 63.33% | 60.0% | **61.66%** | FAIL | HL7 Disposition compliance 63.33% below target 90.0% |
