# SE3002 Software Quality Engineering – Mutation Testing Report

**System Under Test:** Frappe CRM (`crm_deal.py`, `crm_lead.py`)  
**Document Reference:** `docs/MUTATION_REPORT.md`

---

## 1. Mutation Testing Strategy

Mutation testing combines:
1. **`mutmut` (`pyproject.toml` `[tool.mutmut]`)** running on `crm/crm/fcrm/doctype/crm_deal/crm_deal.py` and `crm/crm/fcrm/doctype/crm_lead/crm_lead.py` against `tests/team/unit/` in Linux CI (`ubuntu-latest`), with results exported to `mutmut_results.txt`.
2. **4 Spec-Required Custom Mutation Operators** (`tests/team/mutation/mutation_runner.py`):
   - `OP-1-LOGICAL`: Logical Operator Replacement (`and` -> `or` in `validate_lost_reason`)
   - `OP-2-RELATIONAL`: Relational Operator Inversion (`==` -> `!=` in Lost lead conversion guard)
   - `OP-3-ASSIGNMENT`: Constant / Flag Assignment Mutation (`converted = 1` -> `0` in `mark_converted`)
   - `OP-4-SUPPRESSION`: Statement / Audit Call Suppression (`add_status_change_log(self)` -> `pass`)

---

## 2. Observed Local Results (4 Custom Operators)

Executed via `python tests/team/mutation/mutation_runner.py`:

| Operator ID | Description | Target File | Status |
| :--- | :--- | :--- | :---: |
| `OP-1-LOGICAL` | Logical Operator Replacement (`and` -> `or`) | `crm_deal.py` | **KILLED** |
| `OP-2-RELATIONAL` | Relational Operator Inversion (`==` -> `!=`) | `crm_lead.py` | **KILLED** |
| `OP-3-ASSIGNMENT` | Constant / Flag Assignment Mutation (`1` -> `0`) | `crm_lead.py` | **KILLED** |
| `OP-4-SUPPRESSION` | Statement / Audit Call Suppression (`call` -> `pass`) | `crm_deal.py` | **KILLED** |

- **Custom Operators Score:** `100.0%` (`4/4` killed).
- **`mutmut` Whole-File Score:** Executed on Linux CI (`--with-mutmut --min-mutmut-score 60`) because `mutmut 3.8.1` does not support native Windows (`fork()`). Rebuild exact `mutmut` counts from the `mutmut_results.txt` CI artifact after the workflow run completes.
