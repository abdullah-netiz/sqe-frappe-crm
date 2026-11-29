"""
Test suite validating data produced by OpenAPIDataGenerator against live/offline endpoints.
Verifies compliance with OpenAPI spec constraints: enums, min/max BVA, EP, and required fields.
"""

import pytest
from tests.team.api.api_client import FrappeAPIClient
from tests.team.fixtures.lead_factory import build_synthetic_lead
from tests.team.fixtures.deal_factory import build_synthetic_deal
from tests.team.generator.data_generator import OpenAPIDataGenerator


@pytest.fixture
def client():
    return FrappeAPIClient()


@pytest.fixture(scope="module")
def generated_data():
    generator = OpenAPIDataGenerator()
    return generator.generate_all()


def test_generator_metadata_and_integrity(generated_data):
    """Verify that the generator dynamically derives spec-driven categories."""
    assert "metadata" in generated_data
    assert "bva_currency" in generated_data
    assert "bva_probability" in generated_data
    assert "all_numeric_bva" in generated_data
    assert "ep_currency" in generated_data
    assert "enum_cases" in generated_data
    assert "required_field_cases" in generated_data
    assert "lead_conversion_cases" in generated_data
    assert "deal_status_cases" in generated_data
    assert len(generated_data["bva_currency"]) == 3
    assert len(generated_data["bva_probability"]) == 6
    assert len(generated_data["enum_cases"]) >= 10
    assert len(generated_data["required_field_cases"]) >= 2


def test_generator_reacts_to_spec_enums_and_required(generated_data):
    """Verify enum and required-field cases match docs/openapi_crm.yaml definitions."""
    enum_fields = {(c["schema"], c["field"]) for c in generated_data["enum_cases"]}
    assert ("ConvertLeadRequest", "if_converted") in enum_fields
    assert ("CRMDealInput", "status") in enum_fields
    assert ("CRMDealInput", "lost_reason") in enum_fields

    req_fields = {(c["schema"], c["missing_field"]) for c in generated_data["required_field_cases"]}
    assert ("ConvertLeadRequest", "lead") in req_fields
    assert ("CRMDealInput", "status") in req_fields


def test_execute_generated_lead_conversion_cases(clean_db, client, generated_data):
    """Executes the dynamically generated lead conversion cases against the API."""
    cases = generated_data["lead_conversion_cases"]

    for case in cases:
        payload = case["payload"].copy()

        # If lead is specified, ensure it exists in DB via REST API
        if "lead" in payload:
            lead_data = build_synthetic_lead({"name": payload["lead"], "status": "New"})
            res_l = client.post("/api/resource/CRM Lead", lead_data)
            if res_l.ok and res_l.json().get("data", {}).get("name"):
                payload["lead"] = res_l.json()["data"]["name"]

        res = client.post(
            "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
            payload,
        )

        # Note: BR-01 negative values on real Frappe CRM without non_negative:1 may return 200 (DEF-05)
        if case["case_id"].endswith("BELOW_MIN") and res.status_code == 200:
            pytest.xfail("Real Frappe CRM accepts negative deal_value (tracked as DEF-05)")

        assert res.status_code == case["expected_status"], (
            f"Case {case['case_id']} failed: Expected {case['expected_status']} but got {res.status_code} ({res.json()})"
        )


def test_execute_generated_deal_status_cases(clean_db, client, generated_data):
    """Executes the dynamically generated deal status cases against the API."""
    cases = generated_data["deal_status_cases"]

    for case in cases:
        deal_data = build_synthetic_deal({"status": "Qualification", "deal_value": 50000.0})
        res_create = client.post("/api/resource/CRM Deal", deal_data)
        deal_name = res_create.json()["data"]["name"]

        payload = case["payload"]
        res = client.put(f"/api/resource/CRM Deal/{deal_name}", payload)

        if case["case_id"] == "GEN-DS-DEAL-VALUE-BELOW-MIN" and res.status_code == 200:
            pytest.xfail("Real Frappe CRM accepts negative deal_value (tracked as DEF-05)")

        assert res.status_code == case["expected_status"], (
            f"Case {case['case_id']} failed: Expected {case['expected_status']} but got {res.status_code} ({res.json()})"
        )


def test_execute_generated_bva_currency(clean_db, client, generated_data):
    """Executes the generated 3-point boundary value analysis cases on deal value."""
    bva_cases = generated_data["bva_currency"]

    for case in bva_cases:
        deal_data = build_synthetic_deal({"status": "Qualification", "deal_value": 1000.0})
        res_create = client.post("/api/resource/CRM Deal", deal_data)
        deal_name = res_create.json()["data"]["name"]

        res = client.put(f"/api/resource/CRM Deal/{deal_name}", {"deal_value": case["value"]})

        if case["expected_valid"]:
            assert res.status_code == 200, f"Expected valid boundary for {case['value']}"
        else:
            if res.status_code == 200:
                pytest.xfail("Real Frappe CRM accepts negative deal_value (tracked as DEF-05)")
            assert res.status_code == 400, f"Expected invalid boundary rejection for {case['value']}"
