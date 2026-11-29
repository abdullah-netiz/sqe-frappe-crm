# SE3002 Software Quality Engineering – Mutation Testing Report

**System Under Test:** Frappe CRM (`crm_deal.py`, `crm_lead.py`)  
**Document Reference:** `docs/MUTATION_REPORT.md`

---

## 1. Mutation Testing Strategy

Mutation testing combines:
1. **`mutmut` (`pyproject.toml` `[tool.mutmut]`)** running on the business-rule functions of `crm_deal.py` and `crm_lead.py` (the same functions held to 100% coverage by `check_business_rule_coverage.py`) against `tests/team/unit/` in Linux CI (`ubuntu-latest`), with results exported to `mutmut_results.txt`.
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
- **`mutmut` Business-Rule Score:** `92.35%` (`338/366` killed, `28` survived, `0` unchecked), mutmut 3.9.0 on Linux CI (`--with-mutmut --min-mutmut-score 60`). Per-mutant results are in the `mutmut_results.txt` CI artifact.

### 2.1 Fixing the mutmut gate

The first CI runs reported `mutmut summary: total=0` and still passed the gate. Three problems were found and fixed in `mutation_runner.py` / `pyproject.toml`:

1. **No mutants were executed.** mutmut copies only the files it mutates into `mutants/`, so the tests could not import the rest of the `crm` package (`ModuleNotFoundError: crm.fcrm.doctype.crm_status_change_log`). The whole package is now copied with `also_copy`.
2. **Module names did not match.** mutmut named the code `crm.crm.fcrm...` (from the `crm/crm/` path) while the tests import `crm.fcrm...`, and the upstream `crm/tests/` folder shadowed the team's `tests/` package. The runner now runs mutmut in a workspace where the package sits at `src/crm/` (mutmut strips `src.`).
3. **The gate passed with zero results.** It now reads every mutant's status (`mutmut results --all true`) and fails if mutmut errors, evaluates 0 mutants, leaves mutants unchecked, or scores below the threshold.

Once mutmut actually ran, the business-rule score was below the gate. `tests/team/unit/test_side_effects_unit.py` adds tests for side effects the suite executed but never asserted: closed date driven by the Won status *type*, default status selection, primary contact/email/phone, owner change share/assign, organization enrichment, exchange rate, lost-reason panel, conversion permission check and the `lock_lead` row lock.

Of the remaining 28 survivors, about half change only an error message's wording, or drop the exception class (the mock `frappe.throw` defaults to `ValidationError`, so `frappe.ValidationError` -> default is equivalent here). The others are small logic gaps worth a follow-up test: the arguments `CRMLead.convert_to_deal` forwards, `update_expected_deal_value` with forecasting off, `expected_deal_value == 0` -> `== 1`, `mark_converted`'s SLA condition, and `get_deal_fieldname`'s custom-field branch. `existing_deal`'s default `fieldname` is equivalent (`"name"`).
