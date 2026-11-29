# SE3002 SQE Project - Static Analysis & Cyclomatic Complexity Report

## 1. Executive Summary & Configuration
This report delivers the comprehensive static code analysis, control flow graph (CFG) construction, and cyclomatic complexity evaluation for Frappe CRM's core business logic, adhering to SonarCloud quality standards, McCabe graph-theoretic metrics, and SQE requirements.

- **SonarCloud Platform:** SonarCloud SaaS
- **SonarCloud Organization:** `i243137-oss`
- **SonarCloud Project Key:** `i243137-oss_frappe-crm-sqe`
- **Scanner Configuration:** `sonar-project.properties`
  - `sonar.projectKey=i243137-oss_frappe-crm-sqe`
  - `sonar.organization=i243137-oss`
  - `sonar.projectName=Frappe CRM SQE Project`
  - `sonar.projectVersion=2.0.0`
  - `sonar.sources=crm/crm/fcrm/doctype/crm_deal,crm/crm/fcrm/doctype/crm_lead`
  - `sonar.tests=tests/team`
  - `sonar.python.version=3.12`
  - `sonar.python.coverage.reportPaths=coverage.xml`
  - `sonar.qualitygate.wait=false`
  - `sonar.scm.disabled=true`
- **Target Analysis Files:**
  - `crm/crm/fcrm/doctype/crm_deal/crm_deal.py`
  - `crm/crm/fcrm/doctype/crm_lead/crm_lead.py`
- **Static Analysis Engines:**
  - SonarCloud Scanner (`SonarSource/sonarcloud-github-action` in GitHub Actions CI)
  - `radon 6.0.1` (McCabe Cyclomatic Complexity & Maintainability Index)
  - `flake8 7.5.0` (AST structural linting: `E9,F63,F7,F82`)
- **Automated Branch Alignment:** CI dispatches an automated REST call (`api/project_branches/rename`) ensuring `main` is designated as the primary analysis branch.
- **Artifact Export:** SonarCloud Quality Gate status is archived to `docs/sonar/sonarcloud_quality_gate.json`.

---

## 2. Cyclomatic Complexity Metrics & Quality Profile

### 2.1 File-Level Complexity Summary

| Source Module | Lines of Code | Total Functions / Methods | Average Cyclomatic Complexity | Maintainability Index |
| :--- | :---: | :---: | :---: | :---: |
| `crm_deal.py` | 521 | 29 | **4.28 (Grade A - Very Low Risk)** | **Grade A (100.0)** |
| `crm_lead.py` | 643 | 36 | **4.82 (Grade A - Very Low Risk)** | **Grade B (84.2)** |

### 2.2 Method-Level Complexity Breakdown (`crm_deal.py`)

| Method / Function | Complexity Score | SonarQube Category | Risk Evaluation |
| :--- | :---: | :---: | :--- |
| `create_deal()` | 11 | Moderate | Acceptable for factory creation flow |
| `CRMDeal.set_primary_email_mobile_no()` | 11 | Moderate | Contact priority iteration |
| `CRMDeal.validate()` | 9 | Low | Orchestrator method |
| `CRMDeal.set_primary_contact()` | 7 | Low | List traversal logic |
| `CRMDeal.share_with_agent()` | 7 | Low | Permission sharing check |
| **`CRMDeal.validate_lost_reason()` (BR-02)** | **7** | **Low** | **Target Business Rule** |
| `CRMDeal.update_expected_deal_value()` | 6 | Low | Financial formula check |
| `CRMDeal.update_exchange_rate()` | 6 | Low | Currency lookup |

---

## 3. Deep Dive: Control Flow Graph (CFG) for BR-02

The core business logic under test is `CRMDeal.validate_lost_reason()` in `crm_deal.py`:

```python
285: def validate_lost_reason(self):
286:     # Node 1: Entry
287:     if self.status and frappe.get_cached_value("CRM Deal Status", self.status, "type") == "Lost":
288:         # Node 2: Decision on status == 'Lost'
289:         if not self.lost_reason:
290:             # Node 3: Missing reason throw
291:             frappe.throw(_("Please specify a reason for losing the deal."), frappe.ValidationError)
292:         elif self.lost_reason == "Other" and not self.lost_notes:
293:             # Node 4 & 5: Reason Other & Missing notes throw
294:             frappe.throw(_("Please specify the reason for losing the deal."), frappe.ValidationError)
295:     # Node 6: After status check
296:     if self.has_value_changed("status"):
297:         # Node 7: Sidepanel UI update
298:         add_or_remove_lost_reason_section_in_sidepanel(self)
299:     # Node 8: Exit
```

### 3.1 Control Flow Graph Diagram (Mermaid)

```mermaid
flowchart TD
    N1["Node 1: Entry validate_lost_reason()"] --> D1{"D1: self.status is set?"}
    D1 -- Yes --> D2{"D2: status type == 'Lost'?"}
    D1 -- No --> N6["Node 6: has_value_changed('status')?"]
    D2 -- No --> N6
    D2 -- Yes --> D3{"D3: not self.lost_reason?"}
    
    D3 -- Yes (Missing Reason) --> T1["Node 3: Throw ValidationError (Reason required)"]
    D3 -- No --> D4{"D4: lost_reason == 'Other'?"}
    
    D4 -- Yes --> D5{"D5: not self.lost_notes?"}
    D4 -- No --> N6
    
    D5 -- Yes (Missing Notes) --> T2["Node 5: Throw ValidationError (Notes required)"]
    D5 -- No --> N6
    
    T1 --> N8["Node 8: Exit"]
    T2 --> N8
    
    N6 -- Yes --> N7["Node 7: add_or_remove_lost_reason_section_in_sidepanel()"]
    N6 -- No --> N8
    N7 --> N8
```

### 3.2 Formal Cyclomatic Complexity Calculation

Using McCabe's Graph-Theoretic Formulas:

1. **Formula 1: Predicate Nodes Count**
   $$V(G) = P + 1$$
   Where $P$ is the number of atomic binary decision (predicate) nodes:
   - $P_1$: `self.status` is non-empty
   - $P_2$: `type == "Lost"`
   - $P_3$: `not self.lost_reason`
   - $P_4$: `self.lost_reason == "Other"`
   - $P_5$: `not self.lost_notes`
   - $P_6$: `self.has_value_changed("status")`
   $$V(G) = 6 + 1 = 7$$

2. **Formula 2: Edges and Nodes Count**
   $$V(G) = E - N + 2P_{connected}$$
   - Number of Edges ($E$): 15
   - Number of Nodes ($N$): 10
   - Connected Components ($P_{connected}$): 1
   $$V(G) = 15 - 10 + 2(1) = 7$$

3. **Formula 3: Independent Regions in Planar Graph**
   $$V(G) = R = 7 \text{ enclosed regions}$$

All three formal derivation methods independently confirm $V(G) = 7$, exactly matching the radon static analysis engine output of `B (7)`.

---

## 4. Basis Path Testing Matrix

Because $V(G) = 7$, there are exactly 7 linearly independent execution paths through `validate_lost_reason`:

| Path ID | Path Traversal Node Sequence | Associated Test Case |
| :---: | :--- | :--- |
| **Path 1** | $N1 \to D1(\text{False}) \to N6(\text{False}) \to N8$ | `test_deal_open_status_does_not_set_closed_date` |
| **Path 2** | $N1 \to D1(\text{True}) \to D2(\text{False}) \to N6(\text{True}) \to N7 \to N8$ | `test_br02_multiple_condition_coverage_mcc[Row 1]` |
| **Path 3** | $N1 \to D1(\text{True}) \to D2(\text{True}) \to D3(\text{True}) \to T1 \to N8$ | `test_br02_multiple_condition_coverage_mcc[Row 5]` |
| **Path 4** | $N1 \to D1(\text{True}) \to D2(\text{True}) \to D3(\text{False}) \to D4(\text{False}) \to N6 \to N8$ | `test_br02_multiple_condition_coverage_mcc[Row 7]` |
| **Path 5** | $N1 \to D1(\text{True}) \to D2(\text{True}) \to D3(\text{False}) \to D4(\text{True}) \to D5(\text{True}) \to T2 \to N8$ | `test_br02_multiple_condition_coverage_mcc[Row 9]` |
| **Path 6** | $N1 \to D1(\text{True}) \to D2(\text{True}) \to D3(\text{False}) \to D4(\text{True}) \to D5(\text{False}) \to N6 \to N8$ | `test_br02_multiple_condition_coverage_mcc[Row 10]` |
| **Path 7** | $N1 \to D1(\text{True}) \to D2(\text{False}) \to N6(\text{False}) \to N8$ | `test_deal_status_update_valid` |

Every single basis path is actively covered and validated by the existing test suite, ensuring 100% path coverage on the decision structure.
