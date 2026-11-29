"""
White-Box Unit Test Suite: Business Rules & Boundary Value Analysis (BVA).
Covers:
- BR-02 / BR-03 / BR-04 business-rule functions in crm_deal.py and crm_lead.py
  with 100% statement and branch coverage.
- FR-SH-01: Cross-workflow relational link invariance.

Note on BR-01 (Non-negative currency):
  BR-01 is declared via `non_negative: 1` in crm_deal.json / crm_lead.json and
  enforced by Frappe Framework's Document.validate_value() at runtime (not in
  crm_deal.py / crm_lead.py). Per SQE policy, we do NOT duplicate BR-01 in
  mock_frappe.py; real BR-01 behavior is tested against the live Frappe CRM
  server in tests/team/api/test_api_bva_and_ep.py.
"""

from types import SimpleNamespace
import pytest

import frappe
from crm.fcrm.doctype.crm_deal.crm_deal import CRMDeal
from crm.fcrm.doctype.crm_lead.crm_lead import (
    CRMLead,
    convert_to_deal,
    get_deal_fieldname,
    mark_converted,
    validate_conversion_access,
)
from tests.team.fixtures.mock_frappe import Document, set_user


# ---------------------------------------------------------------------------
# FR-SH-01: Cross-Workflow Relational Integrity & Persistence
# ---------------------------------------------------------------------------

def test_cross_workflow_shared_data_relationship(clean_db, lead_fact):
    """TC-UNIT-SH-01: Lead converted to Deal preserves unbroken relationship under status changes."""
    lead_data = lead_fact.build_synthetic_lead({
        "first_name": "Thomas",
        "last_name": "Jefferson",
        "organization": "Declaration Corp",
    })
    lead = CRMLead(lead_data)
    lead.insert()

    deal_name = convert_to_deal(lead=lead.name)
    assert deal_name is not None

    deal = clean_db.get_doc("CRM Deal", deal_name)
    assert deal.lead == lead.name

    deal.status = "Negotiation"
    deal.save()
    assert clean_db.get_doc("CRM Deal", deal_name).lead == lead.name

    deal.status = "Won"
    deal.save()
    assert clean_db.get_doc("CRM Deal", deal_name).lead == lead.name
    assert clean_db.get_doc("CRM Deal", deal_name).status == "Won"

    lead_records = clean_db.get_all("CRM Lead", {"name": lead.name})
    assert len(lead_records) == 1
    assert clean_db.get_doc("CRM Lead", lead.name).converted == 1


# ---------------------------------------------------------------------------
# 100% Statement & Branch Coverage Tests for Business-Rule Functions
# ---------------------------------------------------------------------------

def test_deal_business_rule_branches_complete(clean_db, deal_fact):
    """Covers remaining branches in CRMDeal.validate, validate_status, set_primary_contact,
    update_closed_date, and update_expected_deal_value."""
    # 1. update_closed_date when status == 'Won' and closed_date is None
    deal_won = CRMDeal({"doctype": "CRM Deal", "status": "Won", "closed_date": None})
    deal_won.update_closed_date()
    assert deal_won.closed_date == frappe.utils.nowdate()

    # 2. update_expected_deal_value when auto_update_expected_deal_value is enabled
    clean_db.single_values.setdefault("FCRM Settings", {})["auto_update_expected_deal_value"] = 1
    deal_val = CRMDeal({
        "doctype": "CRM Deal",
        "status": "Qualification",
        "net_total": 45000.0,
        "expected_deal_value": 10000.0,
    })
    deal_val.update_expected_deal_value()
    assert deal_val.expected_deal_value == 45000.0

    # 3. validate() when deal_owner changes on an existing deal
    deal = CRMDeal(deal_fact.build_synthetic_deal({"status": "Qualification", "deal_owner": "rep@example.com"}))
    deal.insert()
    deal.deal_owner = "manager@example.com"
    deal.save()
    assert deal.deal_owner == "manager@example.com"

    # 4. set_primary_contact with multiple contacts (matching, non-matching, and contact=None)
    c1 = Document({"contact": "CONT-1", "is_primary": 1})
    c2 = Document({"contact": "CONT-2", "is_primary": 0})
    deal.contacts = [c1, c2]
    deal.set_primary_contact(None)
    deal.set_primary_contact("CONT-2")
    assert c1.is_primary == 0
    assert c2.is_primary == 1

    # 5. validate_status fallback when 'Qualification' does not exist
    if "Qualification" in clean_db.tables.get("CRM Deal Status", {}):
        del clean_db.tables["CRM Deal Status"]["Qualification"]
    deal_fallback = CRMDeal({"doctype": "CRM Deal"})
    deal_fallback.validate_status()
    assert deal_fallback.status is not None


def test_lead_business_rule_branches_complete(clean_db, lead_fact):
    """Covers remaining branches in validate_conversion_access, mark_converted,
    CRMLead.validate_lost_reason, and get_deal_fieldname."""
    # 1. validate_conversion_access with ignore_permissions flag
    doc_flag = SimpleNamespace(flags={"ignore_permissions": True})
    validate_conversion_access("ANY-LEAD", doc=doc_flag)

    # 2. mark_converted when 'Qualified' missing and sla + 'Replied' present
    lead = CRMLead(lead_fact.build_synthetic_lead({"status": "Open", "sla": "Default SLA"}))
    lead.insert()
    if "Qualified" in clean_db.tables.get("CRM Lead Status", {}):
        del clean_db.tables["CRM Lead Status"]["Qualified"]
    clean_db.tables.setdefault("CRM Communication Status", {})["Replied"] = {"name": "Replied"}
    mark_converted(lead)
    assert lead.converted == 1
    assert lead.communication_status == "Replied"

    # 3. validate_lost_reason when status has NOT changed (branch 185->exit)
    lead_unchanged = CRMLead(lead_fact.build_synthetic_lead({"status": "Open"}))
    lead_unchanged.insert()
    lead_unchanged.validate_lost_reason()

    # 4. get_deal_fieldname with a custom field not in LEAD_DEAL_FIELD_MAP
    class FakeMeta:
        fields = {}
        def has_field(self, name):
            return False

    custom_field = Document({"fieldname": "custom_tier", "fieldtype": "Data", "is_custom_field": 1})
    assert get_deal_fieldname(custom_field, FakeMeta()) is None

    # 5. CRMLead.convert_to_deal instance method delegation
    lead_method = CRMLead(lead_fact.build_synthetic_lead({"status": "Open"}))
    lead_method.insert()
    deal_from_method = lead_method.convert_to_deal()
    assert deal_from_method is not None
