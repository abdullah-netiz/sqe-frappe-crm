"""
Automated OpenAPI Test Data Generator for Frappe CRM SQE Project.
Reads the OpenAPI 3.0 specification (`docs/openapi_crm.yaml`) and dynamically derives:
  1. Boundary Value Analysis (3-Point BVA: min-epsilon, min, min+epsilon, max-epsilon, max, max+epsilon)
     from every numeric property's `minimum` / `maximum` constraints.
  2. Equivalence Partitioning (EP: Valid/Invalid partitions) from numeric constraints.
  3. Enum Partition Cases (every valid enum value + invalid out-of-enum value) from `enum` constraints.
  4. Required-Field Violation Cases (omitting each `required` property) from `required` lists.
  5. Baseline valid payloads synthesized from schema `example`, `default`, and `enum` definitions.
Outputs structured test fixtures in `tests/team/data/generated_api_payloads.json`.
"""

import json
import os
from typing import Any, Dict, List, Optional

import yaml


class OpenAPIDataGenerator:
    """Generates synthetic test datasets directly derived from OpenAPI schemas."""

    def __init__(self, spec_path: str = "docs/openapi_crm.yaml"):
        self.spec_path = spec_path
        self.spec = self._load_spec()

    def _load_spec(self) -> Dict[str, Any]:
        """Loads OpenAPI YAML spec file."""
        if not os.path.exists(self.spec_path):
            raise FileNotFoundError(f"OpenAPI specification not found at {self.spec_path}")
        with open(self.spec_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _get_schemas(self) -> Dict[str, Dict[str, Any]]:
        return self.spec.get("components", {}).get("schemas", {})

    def _get_schema_property(self, schema_name: str, property_name: str) -> Dict[str, Any]:
        """Extracts field properties and constraints dynamically from OpenAPI schema."""
        schema = self._get_schemas().get(schema_name, {})
        return schema.get("properties", {}).get(property_name, {})

    def _synthesize_valid_value(self, prop_name: str, prop_schema: Dict[str, Any]) -> Any:
        """Synthesizes a valid field value directly from OpenAPI property metadata."""
        if "example" in prop_schema:
            return prop_schema["example"]
        if "default" in prop_schema:
            return prop_schema["default"]
        if "enum" in prop_schema and prop_schema["enum"]:
            return prop_schema["enum"][0]

        prop_type = prop_schema.get("type", "string")
        if prop_type in ("number", "integer"):
            min_val = prop_schema.get("minimum", 0)
            max_val = prop_schema.get("maximum")
            val = min_val + 100 if max_val is None else min(min_val + 10, max_val)
            return int(val) if prop_type == "integer" else float(val)
        if prop_type == "boolean":
            return True
        return f"synthetic_{prop_name}"

    def build_valid_payload(self, schema_name: str) -> Dict[str, Any]:
        """Builds a valid baseline payload for a named schema from spec defaults/examples."""
        schema = self._get_schemas().get(schema_name, {})
        props = schema.get("properties", {})
        payload: Dict[str, Any] = {}
        for prop_name, prop_schema in props.items():
            payload[prop_name] = self._synthesize_valid_value(prop_name, prop_schema)
        return payload

    def generate_bva_for_number(
        self,
        field_name: str,
        min_val: Optional[float] = None,
        max_val: Optional[float] = None,
        epsilon: float = 0.01,
        schema_name: str = "",
    ) -> List[Dict[str, Any]]:
        """Generates 3-Point BVA test cases around OpenAPI minimum and maximum boundaries."""
        cases = []
        if min_val is not None:
            cases.extend([
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MIN_BELOW",
                    "value": round(min_val - epsilon, 4),
                    "expected_valid": False,
                    "description": f"{field_name} just below minimum boundary ({min_val - epsilon})",
                },
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MIN_EXACT",
                    "value": round(min_val, 4),
                    "expected_valid": True,
                    "description": f"{field_name} exact minimum boundary ({min_val})",
                },
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MIN_ABOVE",
                    "value": round(min_val + epsilon, 4),
                    "expected_valid": True,
                    "description": f"{field_name} just above minimum boundary ({min_val + epsilon})",
                },
            ])

        if max_val is not None:
            cases.extend([
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MAX_BELOW",
                    "value": round(max_val - epsilon, 4),
                    "expected_valid": True,
                    "description": f"{field_name} just below maximum boundary ({max_val - epsilon})",
                },
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MAX_EXACT",
                    "value": round(max_val, 4),
                    "expected_valid": True,
                    "description": f"{field_name} exact maximum boundary ({max_val})",
                },
                {
                    "schema": schema_name,
                    "field": field_name,
                    "test_type": "BVA_MAX_ABOVE",
                    "value": round(max_val + epsilon, 4),
                    "expected_valid": False,
                    "description": f"{field_name} just above maximum boundary ({max_val + epsilon})",
                },
            ])
        return cases

    def generate_equivalence_partitions_for_number(
        self,
        field_name: str,
        min_val: Optional[float] = 0.0,
        max_val: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Derives Equivalence Partitions directly from numeric min/max bounds."""
        cases = []
        if min_val is not None:
            cases.extend([
                {
                    "partition": "LARGE_BELOW_MIN",
                    "field": field_name,
                    "value": round(min_val - 100000.0, 2),
                    "expected_valid": False,
                    "description": f"Large value below minimum {min_val}",
                },
                {
                    "partition": "SMALL_BELOW_MIN",
                    "field": field_name,
                    "value": round(min_val - 0.01, 2),
                    "expected_valid": False,
                    "description": f"Smallest fractional value below minimum {min_val}",
                },
                {
                    "partition": "EXACT_MIN_BOUNDARY",
                    "field": field_name,
                    "value": round(min_val, 2),
                    "expected_valid": True,
                    "description": f"Exact minimum boundary ({min_val})",
                },
            ])
        mid_val = 25000.0 if max_val is None else round(((min_val or 0.0) + max_val) / 2.0, 2)
        cases.append({
            "partition": "TYPICAL_VALID",
            "field": field_name,
            "value": mid_val,
            "expected_valid": True,
            "description": "Typical valid in-range value",
        })
        if max_val is not None:
            cases.append({
                "partition": "ABOVE_MAX",
                "field": field_name,
                "value": round(max_val + 1.0, 2),
                "expected_valid": False,
                "description": f"Value exceeding maximum {max_val}",
            })
        else:
            cases.append({
                "partition": "LARGE_POSITIVE",
                "field": field_name,
                "value": 5000000.0,
                "expected_valid": True,
                "description": "High-value enterprise positive amount",
            })
        return cases

    def generate_enum_cases(self) -> List[Dict[str, Any]]:
        """Derives valid and invalid test cases for every enum property in OpenAPI schemas."""
        cases = []
        for schema_name, schema in self._get_schemas().items():
            for prop_name, prop_schema in schema.get("properties", {}).items():
                enum_vals = prop_schema.get("enum")
                if not enum_vals:
                    continue
                for val in enum_vals:
                    cases.append({
                        "case_id": f"ENUM-{schema_name}-{prop_name}-{val}".replace(" ", "_"),
                        "schema": schema_name,
                        "field": prop_name,
                        "value": val,
                        "expected_valid": True,
                        "description": f"Valid enum value '{val}' for {schema_name}.{prop_name}",
                    })
                cases.append({
                    "case_id": f"ENUM-{schema_name}-{prop_name}-INVALID",
                    "schema": schema_name,
                    "field": prop_name,
                    "value": "__INVALID_ENUM_VALUE__",
                    "expected_valid": False,
                    "description": f"Out-of-enum invalid value for {schema_name}.{prop_name}",
                })
        return cases

    def generate_required_field_cases(self) -> List[Dict[str, Any]]:
        """Derives negative test cases by omitting each required field declared in OpenAPI schemas."""
        cases = []
        for schema_name, schema in self._get_schemas().items():
            required_fields = schema.get("required", [])
            if not required_fields:
                continue
            base_payload = self.build_valid_payload(schema_name)
            for req_field in required_fields:
                mutated = dict(base_payload)
                mutated.pop(req_field, None)
                cases.append({
                    "case_id": f"REQ-{schema_name}-MISSING-{req_field}",
                    "schema": schema_name,
                    "missing_field": req_field,
                    "payload": mutated,
                    "expected_valid": False,
                    "description": f"Missing required field '{req_field}' in {schema_name}",
                })
        return cases

    def generate_lead_conversion_payloads(self) -> List[Dict[str, Any]]:
        """Derives lead conversion test cases directly from ConvertLeadRequest schema."""
        schema_name = "ConvertLeadRequest"
        schema = self._get_schemas().get(schema_name, {})
        props = schema.get("properties", {})
        base = self.build_valid_payload(schema_name)

        cases: List[Dict[str, Any]] = [
            {
                "case_id": "GEN-LC-VALID-BASE",
                "category": "Schema Baseline",
                "payload": dict(base),
                "expected_status": 200,
                "expected_error": None,
            }
        ]

        # Required field omissions
        for req in schema.get("required", []):
            omitted = dict(base)
            omitted.pop(req, None)
            cases.append({
                "case_id": f"GEN-LC-MISSING-{req}",
                "category": "Required Field Violation",
                "payload": omitted,
                "expected_status": 404 if req == "lead" else 400,
                "expected_error": f"Missing required field: {req}",
            })

        # Numeric constraints (minimum / maximum)
        for prop_name, prop_schema in props.items():
            if prop_schema.get("type") in ("number", "integer") and "minimum" in prop_schema:
                min_v = float(prop_schema["minimum"])
                for suffix, val, status in [
                    ("BELOW_MIN", round(min_v - 0.01, 4), 400),
                    ("AT_MIN", round(min_v, 4), 200),
                ]:
                    p = dict(base)
                    p[prop_name] = val
                    cases.append({
                        "case_id": f"GEN-LC-{prop_name}-{suffix}",
                        "category": "Spec Numeric Boundary",
                        "payload": p,
                        "expected_status": status,
                        "expected_error": f"{prop_name} below minimum" if status != 200 else None,
                    })

        # Enum constraints (e.g. if_converted)
        for prop_name, prop_schema in props.items():
            for enum_val in prop_schema.get("enum", []):
                p = dict(base)
                p[prop_name] = enum_val
                cases.append({
                    "case_id": f"GEN-LC-{prop_name}-ENUM-{enum_val}".replace(" ", "_"),
                    "category": "Spec Enum",
                    "payload": p,
                    "expected_status": 200,
                    "expected_error": None,
                })

        return cases

    def generate_deal_status_payloads(self) -> List[Dict[str, Any]]:
        """Derives deal status & boundary payloads directly from CRMDealInput schema."""
        schema_name = "CRMDealInput"
        schema = self._get_schemas().get(schema_name, {})
        props = schema.get("properties", {})
        status_enum = props.get("status", {}).get("enum", [])
        lost_reasons = props.get("lost_reason", {}).get("enum", [])

        cases: List[Dict[str, Any]] = []
        for st in status_enum:
            if st == "Lost":
                for reason in lost_reasons:
                    if reason == "Other":
                        cases.append({
                            "case_id": "GEN-DS-LOST-OTHER-NO-NOTES",
                            "category": "BR-02 Violation Missing Other Notes",
                            "payload": {"status": "Lost", "lost_reason": "Other", "lost_notes": ""},
                            "expected_status": 400,
                            "expected_error": "specify the reason for losing the deal",
                        })
                        cases.append({
                            "case_id": "GEN-DS-LOST-OTHER-VALID",
                            "category": "BR-02 Valid Other With Notes",
                            "payload": {
                                "status": "Lost",
                                "lost_reason": "Other",
                                "lost_notes": "Spec-generated justification",
                            },
                            "expected_status": 200,
                            "expected_error": None,
                        })
                    else:
                        cases.append({
                            "case_id": f"GEN-DS-LOST-{reason}".replace(" ", "_"),
                            "category": "Spec Enum Lost Reason",
                            "payload": {"status": "Lost", "lost_reason": reason},
                            "expected_status": 200,
                            "expected_error": None,
                        })
                cases.append({
                    "case_id": "GEN-DS-LOST-MISSING-REASON",
                    "category": "BR-02 Violation Missing Reason",
                    "payload": {"status": "Lost"},
                    "expected_status": 400,
                    "expected_error": "Please specify a reason",
                })
            else:
                cases.append({
                    "case_id": f"GEN-DS-STATUS-{st}".replace(" ", "_"),
                    "category": "Spec Status Enum",
                    "payload": {"status": st},
                    "expected_status": 200,
                    "expected_error": None,
                })

        # Numeric boundaries from CRMDealInput
        deal_val_schema = props.get("deal_value", {})
        if "minimum" in deal_val_schema:
            min_v = float(deal_val_schema["minimum"])
            cases.append({
                "case_id": "GEN-DS-DEAL-VALUE-BELOW-MIN",
                "category": "Spec Numeric Boundary",
                "payload": {"deal_value": round(min_v - 0.01, 4)},
                "expected_status": 400,
                "expected_error": "deal_value cannot be negative",
            })

        return cases

    def generate_all(self, output_file: str = "tests/team/data/generated_api_payloads.json") -> Dict[str, Any]:
        """Orchestrates generation of all datasets dynamically extracted from OpenAPI spec."""
        deal_props = self._get_schema_property("CRMDealInput", "deal_value")
        prob_props = self._get_schema_property("CRMDealInput", "probability")

        deal_min = float(deal_props.get("minimum", 0.0))
        deal_max = float(deal_props["maximum"]) if "maximum" in deal_props else None
        prob_min = float(prob_props.get("minimum", 0.0))
        prob_max = float(prob_props["maximum"]) if "maximum" in prob_props else None

        # Collect all numeric BVA cases across every schema in the spec
        all_numeric_bva = []
        for schema_name, schema in self._get_schemas().items():
            for prop_name, prop_schema in schema.get("properties", {}).items():
                if prop_schema.get("type") in ("number", "integer") and (
                    "minimum" in prop_schema or "maximum" in prop_schema
                ):
                    eps = 0.1 if prop_name == "probability" else 0.01
                    all_numeric_bva.extend(
                        self.generate_bva_for_number(
                            prop_name,
                            min_val=float(prop_schema["minimum"]) if "minimum" in prop_schema else None,
                            max_val=float(prop_schema["maximum"]) if "maximum" in prop_schema else None,
                            epsilon=eps,
                            schema_name=schema_name,
                        )
                    )

        dataset = {
            "metadata": {
                "specification": self.spec_path,
                "generator": "OpenAPIDataGenerator",
                "version": "3.0.0",
                "spec_version": self.spec.get("info", {}).get("version", "unknown"),
                "standards": ["OpenAPI 3.0", "3-Point BVA", "Equivalence Partitioning", "Schema-Driven"],
            },
            "bva_currency": self.generate_bva_for_number(
                "deal_value", min_val=deal_min, max_val=deal_max, epsilon=0.01, schema_name="CRMDealInput"
            ),
            "bva_probability": self.generate_bva_for_number(
                "probability", min_val=prob_min, max_val=prob_max, epsilon=0.1, schema_name="CRMDealInput"
            ),
            "all_numeric_bva": all_numeric_bva,
            "ep_currency": self.generate_equivalence_partitions_for_number(
                "deal_value", min_val=deal_min, max_val=deal_max
            ),
            "enum_cases": self.generate_enum_cases(),
            "required_field_cases": self.generate_required_field_cases(),
            "lead_conversion_cases": self.generate_lead_conversion_payloads(),
            "deal_status_cases": self.generate_deal_status_payloads(),
        }

        out_dir = os.path.dirname(output_file)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(dataset, f, indent=2)

        return dataset


if __name__ == "__main__":
    generator = OpenAPIDataGenerator()
    data = generator.generate_all()
    print(f"Generated {len(data['bva_currency'])} BVA currency cases")
    print(f"Generated {len(data['bva_probability'])} BVA probability cases")
    print(f"Generated {len(data['all_numeric_bva'])} total numeric BVA cases across schemas")
    print(f"Generated {len(data['ep_currency'])} EP currency cases")
    print(f"Generated {len(data['enum_cases'])} Enum cases")
    print(f"Generated {len(data['required_field_cases'])} Required-field violation cases")
    print(f"Generated {len(data['lead_conversion_cases'])} Lead Conversion cases")
    print(f"Generated {len(data['deal_status_cases'])} Deal Status cases")
