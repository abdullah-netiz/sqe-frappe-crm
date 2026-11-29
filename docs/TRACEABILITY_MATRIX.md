# SE3002 Software Quality Engineering – Requirements Traceability Matrix (RTM)
**System Under Test:** Frappe CRM  
**Target Module:** Leads and Deals  
**Document Reference:** `docs/TRACEABILITY_MATRIX.md`  
**Milestone:** Milestone 2 Deliverable  

---

## 1. Traceability Architecture

The Bidirectional Traceability Matrix links every Functional Requirement (FR) and Business Rule (BR) to its source code implementation, test level, test case IDs, and verification deliverables.

```mermaid
flowchart LR
    FR[Functional Requirements] --> Source[Source Implementation]
    BR[Business Rules] --> Source
    Source --> Unit[Unit Tests: TC-UNIT]
    Source --> API[API Tests: TC-API]
    Source --> E2E[E2E Tests: TC-E2E]
    Source --> Sec[Security Tests: TC-SEC]
    Source --> Perf[Perf Tests: TC-PERF]
```

---

## 2. Requirements Traceability Matrix (RTM)

| Req ID | Business Rule | Requirement Summary | Implementation File & Lines | Test Case ID(s) | Test Level | Target Milestone |
| :---: | :---: | :--- | :--- | :--- | :---: | :---: |
| **FR-LC-01** | BR-04 | Convert Lead to Deal (valid flow, entity creation, field mapping) | `crm/crm/fcrm/doctype/crm_lead/crm_lead.py:548-577, 357-440` | `TC-UNIT-LC-01`, `TC-API-LC-01`, `TC-E2E-LC-01` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-LC-02** | BR-04 | Reject conversion of Lost lead & unauthorized user | `crm/crm/fcrm/doctype/crm_lead/crm_lead.py:568-569, 579-584` | `TC-UNIT-LC-02`, `TC-API-LC-02`, `TC-E2E-LC-EX1` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-LC-03** | BR-04 | Row lock, idempotency & duplicate prevention policy | `crm/crm/fcrm/doctype/crm_lead/crm_lead.py:564-567, 586-602` | `TC-UNIT-LC-03`, `TC-API-LC-03`, `TC-PERF-REC-01` | Unit, API, Perf | Milestone 4, 5, 12 |
| **FR-DS-01** | BR-03 | Deal transition to Won (closed_date set to nowdate(), probability updated) | `crm/crm/fcrm/doctype/crm_deal/crm_deal.py:103-104, 250-263` | `TC-UNIT-DS-01`, `TC-API-DS-01`, `TC-E2E-DS-01` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-DS-02** | BR-02 | Deal transition to Lost (lost_reason mandatory; notes required if Other) | `crm/crm/fcrm/doctype/crm_deal/crm_deal.py:285-296` | `TC-UNIT-DS-02` (MCC/MCDC), `TC-API-DS-02`, `TC-E2E-DS-EX1` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-DS-03** | — | Status change audit logging (child table, duration tracking, log owner) | `crm/crm/fcrm/doctype/crm_status_change_log/crm_status_change_log.py:45-85` | `TC-UNIT-DS-03`, `TC-API-DS-03`, `TC-E2E-DS-02` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-SH-01** | — | Cross-workflow shared data consistency (lead link preservation, no duplicates) | `crm/crm/fcrm/doctype/crm_deal/crm_deal.py:407`, `crm_lead.py:574` | `TC-UNIT-SH-01`, `TC-API-SH-01`, `TC-E2E-SH-01` | Unit, API, E2E | Milestone 4, 5, 7 |
| **FR-AU-01** | — | RBAC enforcement: Sales Manager vs. Sales User scoped access | `crm/crm/permissions/org_hierarchy.py:17-61` | `TC-UNIT-AU-01`, `TC-API-AU-01`, `TC-SEC-01`, `TC-SEC-02` | Unit, API, Security | Milestone 4, 5, 11 |
| **FR-FC-01** | BR-01 | Forecasting mandatory fields & non-negative currency boundaries | `crm/crm/fcrm/doctype/crm_deal/crm_deal.py:275-284, 568-573` | `TC-UNIT-BR1-BVA`, `TC-API-BVA-01`, `TC-GEN-01` | Unit, API, Data Gen | Milestone 4, 5, 6 |

---

## 3. Business Rule to Test Case Coverage

| Business Rule | Rule Classification | Coverage Goal | Assigned Test Cases | Verification Evidence |
| :---: | :--- | :--- | :--- | :--- |
| **BR-01** | Boundary / Limit | 3-Point Boundary Value Analysis ($-0.01, 0.00, +0.01$) | `TC-UNIT-BR1-BVA`, `TC-API-BVA-01` | `docs/UNIT_TEST_REPORT.md` |
| **BR-02** | Decision with 2+ Boolean Conditions | 100% Multiple Condition Coverage (MCC) & MC/DC | `TC-UNIT-MCC-01` through `TC-UNIT-MCC-10`, `TC-UNIT-MCDC-01`..`04` | `docs/UNIT_TEST_REPORT.md`, `docs/MUTATION_REPORT.md` |
| **BR-03** | State Change Rule | Positive/negative state transition & date assertion | `TC-UNIT-DS-01`, `TC-API-DS-01`, `TC-E2E-DS-01` | `docs/UNIT_TEST_REPORT.md`, `docs/API_TEST_REPORT.md` |
| **BR-04** | Status Gate & Idempotency Rule | Ineligible rejection & 3 idempotent settle policies | `TC-UNIT-LC-02`, `TC-UNIT-LC-03`, `TC-API-LC-02`, `TC-API-LC-03` | `docs/UNIT_TEST_REPORT.md`, `docs/API_TEST_REPORT.md` |


---

## 4. Non-Functional Requirements (NFR) Traceability

| NFR ID | Quality Attribute | Target Standard / SLA | Implementation / Tool | Verified In Test Cases | Verification Evidence |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **NFR-A11Y-01** | Accessibility | WCAG 2.1 AA Zero Violations | xe-core + Playwright | TC-A11Y-01 through TC-A11Y-04 | docs/ACCESSIBILITY_REPORT.md |
| **NFR-A11Y-02** | Usability / Best Practice | Lighthouse Accessibility Score $\ge 95$ | Chrome DevTools Protocol / Lighthouse | TC-A11Y-05 through TC-A11Y-08 | docs/lighthouse/ |
| **NFR-PERF-01** | Latency SLA |  < 300	ext{ms}$ under 1 VU & 5 VU load | k6 OSS Benchmark Runner | TC-PERF-01, TC-PERF-02 | docs/PERFORMANCE_REPORT.md |
| **NFR-PERF-02** | Throughput / Reliability | Zero unexpected errors (.00\%$) | k6 Stage Ramping Automation | TC-PERF-03, TC-PERF-04 | docs/performance/ |
| **NFR-REC-01** | Fault Tolerance / ACID | Database atomic rollback under network/DB drop | Pytest Controlled Recovery Harness | TC-PERF-REC-01, TC-PERF-REC-02 | 	ests/team/performance/test_failure_and_recovery.py |
| **NFR-SEC-01** | Session Security | Secure cookie attributes & RBAC enforcement | OWASP ZAP Passive Scan & RBAC Matrix | TC-SEC-01 through TC-SEC-06 | docs/SECURITY_REPORT.md |

---

## 5. Defect Verification Traceability Matrix

| Defect ID | Associated Requirement | Root Cause Category | Remediated Component | Regression Test Case | Verification Status |
| :---: | :---: | :--- | :--- | :--- | :---: |
| **DEF-01** | NFR-A11Y-01 | Insufficient contrast palette | Deal.vue styling | 	est_deal_screen_axe_wcag_aa | **Verified Closed** |
| **DEF-02** | FR-LC-03 | Concurrency race condition | crm_lead.py::convert_to_deal | 	est_lead_conversion_concurrent_double_conversion | **Verified Closed** |
| **DEF-03** | CI-GATE-01 | Missing package clone in runner | .github/workflows/sqe_quality_gate.yml | 	est_infrastructure_smoke.py | **Verified Closed** |
| **DEF-04** | FR-DS-02 | RPC bypass of client modal checks | crm_deal.py::validate | 	est_api_deal_transition_to_lost_missing_reason_rejected | **Verified Closed** |
| **DEF-05** | FR-FC-01 | Metadata-only schema check | crm_deal.py, crm_lead.py | 	est_bva_currency_boundaries | **Open (Reported)** |
| **DEF-06** | NFR-SEC-01 | Plain HTTP session cookie | Frappe Auth pi/method/login | 	est_session_cookie_security_attributes | **Open (Reported)** |
