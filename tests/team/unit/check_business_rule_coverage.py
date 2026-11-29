"""
Enforces 100% statement and 100% branch coverage on the core business-rule functions
in crm_deal.py and crm_lead.py using coverage.json produced by pytest-cov.
"""

import ast
import json
import sys
from pathlib import Path

BUSINESS_RULE_FUNCTIONS = {
    "crm/crm/fcrm/doctype/crm_deal/crm_deal.py": [
        "validate",
        "validate_status",
        "CRMDeal.set_primary_contact",
        "update_closed_date",
        "update_default_probability",
        "update_expected_deal_value",
        "validate_forecasting_fields",
        "validate_lost_reason",
    ],
    "crm/crm/fcrm/doctype/crm_lead/crm_lead.py": [
        "validate_lost_reason",
        "CRMLead.convert_to_deal",
        "convert_to_deal",
        "validate_conversion_access",
        "lock_lead",
        "existing_deal",
        "settle_converted",
        "mark_converted",
        "get_deal_fieldname",
    ],
}


def get_function_ranges(filepath: str) -> dict[str, tuple[int, int]]:
    tree = ast.parse(Path(filepath).read_text(encoding="utf-8"))
    ranges: dict[str, tuple[int, int]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            ranges[node.name] = (node.lineno, node.end_lineno or node.lineno)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, ast.FunctionDef):
                    ranges[sub.name] = (sub.lineno, sub.end_lineno or sub.lineno)
                    ranges[f"{node.name}.{sub.name}"] = (sub.lineno, sub.end_lineno or sub.lineno)
    return ranges


def main() -> int:
    cov_path = Path("coverage.json")
    if not cov_path.exists():
        print("ERROR: coverage.json not found. Run pytest with --cov-report=json first.")
        return 1

    data = json.loads(cov_path.read_text(encoding="utf-8"))
    files = data.get("files", {})

    failures = []
    for rel_path, func_names in BUSINESS_RULE_FUNCTIONS.items():
        # Match normalized path in coverage.json
        norm_target = rel_path.replace("/", "\\")
        file_cov = files.get(rel_path) or files.get(norm_target)
        if not file_cov:
            failures.append(f"Missing coverage entry for {rel_path}")
            continue

        missing_lines = set(file_cov.get("missing_lines", []))
        missing_branches = file_cov.get("missing_branches", [])
        ranges = get_function_ranges(rel_path)

        for fn in func_names:
            start, end = ranges[fn]
            fn_missing_lines = sorted(ln for ln in missing_lines if start <= ln <= end)
            fn_missing_branches = [
                br for br in missing_branches if start <= br[0] <= end
            ]
            if fn_missing_lines or fn_missing_branches:
                failures.append(
                    f"{rel_path}::{fn} ({start}-{end}) uncovered lines={fn_missing_lines}, "
                    f"uncovered branches={fn_missing_branches}"
                )
            else:
                print(f"OK 100% stmt+branch: {rel_path}::{fn} ({start}-{end})")

    if failures:
        print("\nCOVERAGE GATE FAILED on business-rule functions:")
        for f in failures:
            print("  -", f)
        return 1

    print("\nALL business-rule functions achieved 100% statement and branch coverage.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
