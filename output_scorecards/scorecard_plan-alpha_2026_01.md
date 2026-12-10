# Clinical Data Quality & P4P Reconciliation Scorecard
**Health Plan:** Alpha Care Advantage Health Plan (`RUBRIC-ALPHA-2026-Q1` v1.0) | **USCDI Standard:** v2
**Period:** 2026-01 | **Report ID:** `REC-PLAN-ALPHA-2026-01-D4113C` | **Status:** **WARNING**

## Executive Summary
- **Overall P4P Quality Score:** `77.5%`
- **HL7v2 Records Evaluated:** `120`
- **C-CDA Records Evaluated:** `120`
- **Total Provider Facilities Scored:** `4`
- **Provider Pass Rate:** `25.0%` (1/4 passing)

## Regulatory & Rubric Drift Alerts
- **[HIGH] USCDI Compliance Gap: Rubric v2 vs Standard v3**: Plan rubric is pegged to USCDI v2, but federal standard requires USCDI v3 (2022).
  - *Action:* Prepare migration plan to update scoring criteria to match USCDI v3
- **[MEDIUM] USCDI v3 SDOH Data Class Missing**: USCDI v3 mandates Social Determinants of Health (SDOH) capture, but rubric RUBRIC-ALPHA-2026-Q1 defines no SDOH/USCDI demographics rule.
  - *Action:* Add a LOINC/SNOMED-CT SDOH validation rule to align with USCDI v3.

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
