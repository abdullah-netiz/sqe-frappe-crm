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


def run_mutmut(min_score: float) -> Dict[str, Any]:
    """Runs mutmut on Linux/CI and parses its output."""
    if sys.platform.startswith("win"):
        print("\n[INFO] mutmut does not support native Windows; skipping mutmut locally (enforced in Linux CI).")
        return {"skipped": True, "score": None}

    mutmut_bin = shutil.which("mutmut")
    if not mutmut_bin:
        raise RuntimeError("mutmut is not installed in CI environment")

    print("\nRunning mutmut on crm_deal.py and crm_lead.py...")
    subprocess.run([mutmut_bin, "run"], check=False)
    res = subprocess.run([mutmut_bin, "results"], capture_output=True, text=True, check=False)
    output = res.stdout or ""
    print(output)

    with open("mutmut_results.txt", "w", encoding="utf-8") as f:
        f.write(output)

    # Parse mutmut 3.x summary lines (killed / survived)
    killed = 0
    survived = 0
    for line in output.splitlines():
        low = line.lower()
        if "killed" in low:
            killed += sum(1 for tok in line.split() if tok.isdigit()) or 0
        if "survived" in low:
            survived += sum(1 for tok in line.split() if tok.isdigit()) or 0

    total = killed + survived
    score = round((killed / total) * 100, 2) if total > 0 else 0.0
    print(f"mutmut summary: killed={killed}, survived={survived}, total={total}, score={score}%")
    if total > 0 and score < min_score:
        raise RuntimeError(f"mutmut score {score}% below threshold {min_score}%")
    return {"skipped": False, "killed": killed, "survived": survived, "total": total, "score": score}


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
        run_mutmut(args.min_mutmut_score)

    print("[PASSED] Mutation quality gate approved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
