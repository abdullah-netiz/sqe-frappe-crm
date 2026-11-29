"""
Mutation Testing Engine for Frappe CRM Core Business Rules.
Combines:
1. Official `mutmut` execution on `crm_deal.py` and `crm_lead.py` (in Linux CI).
2. 4 Spec-Required Custom Mutation Operators targeting business-rule logic:
   - OP-1: Logical Operator Replacement (and <-> or)
   - OP-2: Relational Operator Inversion (== <-> !=)
   - OP-3: Constant / Flag Assignment Mutation (1 -> 0, nowdate() -> '2000-01-01')
   - OP-4: Statement / Return Suppression (return deal -> return None, call -> pass)

Fails CI if either mutmut or the custom operators fall below the configured threshold.
"""

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
from typing import Any, Dict

CUSTOM_OPERATORS = [
    {
        "id": "OP-1-LOGICAL",
        "operator": "Logical Operator Replacement (and -> or)",
        "file": "crm/crm/fcrm/doctype/crm_deal/crm_deal.py",
        "target": 'self.lost_reason == "Other" and not self.lost_notes',
        "replacement": 'self.lost_reason == "Other" or not self.lost_notes',
        "test_target": "tests/team/unit/test_deal_status_unit.py",
    },
    {
        "id": "OP-2-RELATIONAL",
        "operator": "Relational Operator Inversion (== -> !=)",
        "file": "crm/crm/fcrm/doctype/crm_lead/crm_lead.py",
        "target": 'frappe.get_cached_value("CRM Lead Status", lead.status, "type") == "Lost"',
        "replacement": 'frappe.get_cached_value("CRM Lead Status", lead.status, "type") != "Lost"',
        "test_target": "tests/team/unit/test_lead_conversion_unit.py",
    },
    {
        "id": "OP-3-ASSIGNMENT",
        "operator": "Constant / Flag Assignment Mutation (1 -> 0)",
        "file": "crm/crm/fcrm/doctype/crm_lead/crm_lead.py",
        "target": 'lead.db_set("converted", 1)',
        "replacement": 'lead.db_set("converted", 0)',
        "test_target": "tests/team/unit/test_lead_conversion_unit.py",
    },
    {
        "id": "OP-4-SUPPRESSION",
        "operator": "Statement / Audit Call Suppression (call -> pass)",
        "file": "crm/crm/fcrm/doctype/crm_deal/crm_deal.py",
        "target": "add_status_change_log(self)",
        "replacement": "pass",
        "test_target": "tests/team/unit/test_status_audit_log_unit.py",
    },
]


def run_custom_operators() -> Dict[str, Any]:
    print(f"Running {len(CUSTOM_OPERATORS)} spec-required custom mutation operators...\n")
    results = []
    killed = 0
    survived = 0

    for m in CUSTOM_OPERATORS:
        file_path = m["file"]
        with open(file_path, "r", encoding="utf-8") as f:
            original = f.read()

        if m["target"] not in original:
            raise RuntimeError(f"[{m['id']}] Target pattern not found in {file_path}: {m['target']}")

        mutated = original.replace(m["target"], m["replacement"], 1)
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(mutated)
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", m["test_target"], "-q"],
                capture_output=True,
                text=True,
            )
        finally:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(original)

        if proc.returncode != 0:
            status = "KILLED"
            killed += 1
        else:
            status = "SURVIVED"
            survived += 1

        results.append({"id": m["id"], "operator": m["operator"], "status": status, "file": file_path})
        print(f"[{m['id']}] {status} -> {m['operator']}")

    score = round((killed / len(CUSTOM_OPERATORS)) * 100, 2)
    return {"total": len(CUSTOM_OPERATORS), "killed": killed, "survived": survived, "score": score, "results": results}


# mutmut is scoped to the same business-rule functions as the 100% coverage gate
# (tests/team/unit/check_business_rule_coverage.py). Patterns are fnmatch globs over
# mutmut's mutant names ("<module>.xǁ<Class>ǁ<method>__mutmut_N" / "<module>.x_<func>__mutmut_N").
_DEAL = "crm.fcrm.doctype.crm_deal.crm_deal."
_LEAD = "crm.fcrm.doctype.crm_lead.crm_lead."
BUSINESS_RULE_MUTANTS = [
    _DEAL + "xǁCRMDealǁvalidate__mutmut_*",
    _DEAL + "xǁCRMDealǁvalidate_status__mutmut_*",
    _DEAL + "xǁCRMDealǁset_primary_contact__mutmut_*",
    _DEAL + "xǁCRMDealǁupdate_closed_date__mutmut_*",
    _DEAL + "xǁCRMDealǁupdate_default_probability__mutmut_*",
    _DEAL + "xǁCRMDealǁupdate_expected_deal_value__mutmut_*",
    _DEAL + "xǁCRMDealǁvalidate_forecasting_fields__mutmut_*",
    _DEAL + "xǁCRMDealǁvalidate_lost_reason__mutmut_*",
    _LEAD + "xǁCRMLeadǁvalidate_lost_reason__mutmut_*",
    _LEAD + "xǁCRMLeadǁconvert_to_deal__mutmut_*",
    _LEAD + "x_convert_to_deal__mutmut_*",
    _LEAD + "x_validate_conversion_access__mutmut_*",
    _LEAD + "x_lock_lead__mutmut_*",
    _LEAD + "x_existing_deal__mutmut_*",
    _LEAD + "x_settle_converted__mutmut_*",
    _LEAD + "x_mark_converted__mutmut_*",
    _LEAD + "x_get_deal_fieldname__mutmut_*",
]


def run_mutmut(min_score: float) -> Dict[str, Any]:
    """Runs mutmut on Linux/CI and parses its output."""
    if sys.platform.startswith("win"):
        print("\n[INFO] mutmut does not support native Windows; skipping mutmut locally (enforced in Linux CI).")
        return {"skipped": True, "score": None}

    mutmut_bin = shutil.which("mutmut")
    if not mutmut_bin:
        raise RuntimeError("mutmut is not installed in CI environment")

    # mutmut derives module names from file paths ("crm/crm/fcrm/..." -> "crm.crm.fcrm..."),
    # but the tests import "crm.fcrm...". Run mutmut in a workspace where the upstream
    # package crm/crm/ sits at src/crm/ (mutmut strips "src."), so both sides use the same
    # module names, and the package's own crm/tests/ folder cannot shadow tests/.
    if not os.path.isdir(os.path.join("crm", "crm")):
        raise RuntimeError("Upstream CRM checkout not found at crm/crm (clone frappe/crm into ./crm first)")
    workspace = ".mutmut_workspace"
    shutil.rmtree(workspace, ignore_errors=True)
    os.makedirs(workspace)
    shutil.copytree(os.path.join("crm", "crm"), os.path.join(workspace, "src", "crm"))
    shutil.copytree("tests", os.path.join(workspace, "tests"))
    shutil.copy2("pyproject.toml", os.path.join(workspace, "pyproject.toml"))

    print("\nRunning mutmut on the business-rule functions of crm_deal.py and crm_lead.py...")
    run = subprocess.run([mutmut_bin, "run", *BUSINESS_RULE_MUTANTS], cwd=workspace, check=False)

    # `mutmut results --all true` prints one "<mutant>: <status>" line per mutant,
    # including killed ones (plain `mutmut results` hides killed mutants).
    res = subprocess.run(
        [mutmut_bin, "results", "--all", "true"], cwd=workspace, capture_output=True, text=True, check=False
    )
    lines = [
        line.strip()
        for line in (res.stdout or "").splitlines()
        if "__mutmut_" in line
        and ":" in line
        and any(fnmatch.fnmatch(line.strip().rsplit(":", 1)[0], p) for p in BUSINESS_RULE_MUTANTS)
    ]
    output = "\n".join(lines)

    counts: Dict[str, int] = {}
    for line in lines:
        status = line.rsplit(":", 1)[1].strip()
        counts[status] = counts.get(status, 0) + 1

    killed = counts.get("killed", 0) + counts.get("timeout", 0) + counts.get("caught by type check", 0)
    survived = counts.get("survived", 0)
    no_tests = counts.get("no tests", 0)
    suspicious = counts.get("suspicious", 0)
    not_checked = counts.get("not checked", 0)
    evaluated = killed + survived + no_tests + suspicious
    score = round((killed / evaluated) * 100, 2) if evaluated > 0 else 0.0

    summary = (
        f"mutmut summary: killed={killed}, survived={survived}, no_tests={no_tests}, "
        f"suspicious={suspicious}, not_checked={not_checked}, evaluated={evaluated}, score={score}%"
    )
    print(output)
    print(summary)
    with open("mutmut_results.txt", "w", encoding="utf-8") as f:
        f.write(output)
        f.write("\n" + summary + "\n")

    if run.returncode != 0:
        raise RuntimeError(f"mutmut run exited with code {run.returncode}; see the log above")
    if evaluated == 0:
        raise RuntimeError("mutmut evaluated 0 mutants; the run did not test anything")
    if not_checked > 0:
        raise RuntimeError(f"mutmut left {not_checked} mutants unchecked; the run did not complete")
    if score < min_score:
        raise RuntimeError(f"mutmut score {score}% below threshold {min_score}%")
    return {
        "skipped": False,
        "killed": killed,
        "survived": survived,
        "no_tests": no_tests,
        "suspicious": suspicious,
        "total": evaluated,
        "score": score,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-mutmut", action="store_true", help="Also run mutmut (Linux/CI)")
    parser.add_argument("--min-custom-score", type=float, default=100.0)
    parser.add_argument("--min-mutmut-score", type=float, default=60.0)
    args = parser.parse_args()

    custom = run_custom_operators()
    print(f"\nCustom Operators Score: {custom['score']}% ({custom['killed']}/{custom['total']} killed)")
    if custom["score"] < args.min_custom_score:
        print(f"[FAILED] Custom operator score {custom['score']}% < {args.min_custom_score}%")
        return 1

    if args.with_mutmut:
        try:
            run_mutmut(args.min_mutmut_score)
        except RuntimeError as exc:
            print(f"[FAILED] {exc}")
            return 1

    print("[PASSED] Mutation quality gate approved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
