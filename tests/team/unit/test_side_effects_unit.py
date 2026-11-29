"""
White-box side-effect tests for CRMDeal and CRMLead controller hooks.

The existing unit tests check the main business-rule outcomes. These tests pin down
the side effects mutation testing showed were executed but never asserted:
- BR-03: closed_date is driven by the status *type* (Won), not only the literal name.
- Default status assignment for a new Deal.
- Primary contact / primary email selection.
- Owner change -> share + assign (only for existing records whose owner changed).
- Organization enrichment, status change log and lost-reason side-panel hooks.
- Hooks receive the document itself (not None).

Targets:
- crm/crm/fcrm/doctype/crm_deal/crm_deal.py
- crm/crm/fcrm/doctype/crm_lead/crm_lead.py
"""

import sys
from unittest.mock import patch

import frappe
import crm.fcrm.doctype.crm_deal.crm_deal as deal_module
import crm.fcrm.doctype.crm_lead.crm_lead as lead_module
from crm.fcrm.doctype.crm_deal.crm_deal import CRMDeal
from crm.fcrm.doctype.crm_lead.crm_lead import CRMLead
from tests.team.fixtures.mock_frappe import set_user


def _new_deal(deal_fact, **overrides):
    deal = CRMDeal(deal_fact.build_synthetic_deal(overrides))
    deal.insert()
    return deal


def _new_lead(lead_fact, **overrides):
    lead = CRMLead(lead_fact.build_synthetic_lead(overrides))
    lead.insert()
    return lead


# ---------------------------------------------------------------------------
# CRMDeal: BR-03 closed_date follows the Won status *type*
# ---------------------------------------------------------------------------

def test_deal_closed_date_set_for_custom_won_type_status(clean_db, deal_fact):
    """A status named 'Closed Won' with type 'Won' must set closed_date (looked up via CRM Deal Status.type)."""
    clean_db.tables["CRM Deal Status"]["Closed Won"] = {"name": "Closed Won", "type": "Won", "probability": 100}
    deal = _new_deal(deal_fact, status="Qualification", closed_date=None)

    deal.status = "Closed Won"
    deal.save()

    assert deal.closed_date == frappe.utils.nowdate()


def test_deal_closed_date_not_set_for_open_type_status(clean_db, deal_fact):
    deal = _new_deal(deal_fact, status="Qualification", closed_date=None)

    deal.status = "Negotiation"
    deal.save()

    assert deal.closed_date is None


# ---------------------------------------------------------------------------
# CRMDeal: default status for a new Deal
# ---------------------------------------------------------------------------

def _set_deal_statuses(db, statuses):
    db.tables["CRM Deal Status"] = {name: {"name": name, "type": typ, "probability": 10} for name, typ in statuses}


def test_new_deal_without_status_defaults_to_qualification(clean_db, deal_fact):
    """'Qualification' wins even when another Open status is listed first."""
    _set_deal_statuses(clean_db, [("Discovery", "Open"), ("Qualification", "Open"), ("Won", "Won"), ("Lost", "Lost")])

    deal = _new_deal(deal_fact, status=None)

    assert deal.status == "Qualification"


def test_new_deal_without_status_falls_back_to_first_open_status(clean_db, deal_fact):
    _set_deal_statuses(clean_db, [("Won", "Won"), ("Discovery", "Open"), ("Proposal", "Open"), ("Lost", "Lost")])

    deal = _new_deal(deal_fact, status=None)

    assert deal.status == "Discovery"


def test_existing_deal_status_is_not_overwritten(clean_db, deal_fact):
    deal = _new_deal(deal_fact, status="Negotiation")
    assert deal.status == "Negotiation"


# ---------------------------------------------------------------------------
# CRMDeal: primary contact and primary email / mobile
# ---------------------------------------------------------------------------

def test_single_contact_becomes_primary_automatically():
    deal = CRMDeal({"doctype": "CRM Deal"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 0})

    deal.set_primary_contact()

    assert deal.contacts[0].is_primary == 1


def test_explicit_contact_that_is_not_listed_clears_primary():
    deal = CRMDeal({"doctype": "CRM Deal"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 0})

    deal.set_primary_contact("CONT-2")

    assert deal.contacts[0].is_primary == 0


def test_explicit_contact_is_made_primary_among_several():
    deal = CRMDeal({"doctype": "CRM Deal"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 1})
    deal.append("contacts", {"contact": "CONT-2", "is_primary": 0})

    deal.set_primary_contact("CONT-2")

    assert [c.is_primary for c in deal.contacts] == [0, 1]


def test_two_contacts_without_explicit_choice_are_left_unchanged():
    deal = CRMDeal({"doctype": "CRM Deal"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 0})
    deal.append("contacts", {"contact": "CONT-2", "is_primary": 0})

    deal.set_primary_contact()

    assert [c.is_primary for c in deal.contacts] == [0, 0]


def test_primary_contact_email_and_mobile_copied_to_deal():
    deal = CRMDeal({"doctype": "CRM Deal", "email": "old@example.com"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 0, "email": "other@example.com"})
    deal.append("contacts", {"contact": "CONT-2", "is_primary": 1, "email": " buyer@example.com ", "mobile_no": " 555 "})

    deal.set_primary_email_mobile_no()

    assert deal.email == "buyer@example.com"
    assert deal.mobile_no == "555"


def test_no_primary_contact_clears_deal_email_and_mobile():
    deal = CRMDeal({"doctype": "CRM Deal", "email": "old@example.com", "mobile_no": "123"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 0, "email": "x@example.com", "mobile_no": "999"})

    deal.set_primary_email_mobile_no()

    assert deal.email == ""
    assert deal.mobile_no == ""


# ---------------------------------------------------------------------------
# CRMDeal: owner change -> share + assign
# ---------------------------------------------------------------------------

def test_deal_owner_change_shares_and_assigns_new_owner(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(CRMDeal, "share_with_agent") as share, patch.object(CRMDeal, "assign_agent") as assign:
        deal.deal_owner = "rep2@example.com"
        deal.save()

    share.assert_called_once_with("rep2@example.com")
    assign.assert_called_once_with("rep2@example.com")


def test_deal_save_without_owner_change_does_not_share(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(CRMDeal, "share_with_agent") as share, patch.object(CRMDeal, "assign_agent") as assign:
        deal.probability = 30
        deal.save()

    share.assert_not_called()
    assign.assert_not_called()


def test_deal_owner_cleared_does_not_share(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(CRMDeal, "share_with_agent") as share:
        deal.deal_owner = None
        deal.save()

    share.assert_not_called()


def test_new_deal_owned_by_current_user_is_assigned_but_not_shared(clean_db, deal_fact):
    set_user("rep@example.com", ["Sales User"])
    with patch.object(CRMDeal, "share_with_agent") as share, patch.object(CRMDeal, "assign_agent") as assign:
        _new_deal(deal_fact, deal_owner="rep@example.com")

    share.assert_not_called()
    assign.assert_called_once_with("rep@example.com")


# ---------------------------------------------------------------------------
# CRMDeal: organization enrichment and hooks receive the document
# ---------------------------------------------------------------------------

def test_deal_without_organization_skips_enrichment(clean_db, deal_fact):
    with patch.object(CRMDeal, "copy_enrichment_from_organization") as enrich:
        _new_deal(deal_fact, organization=None)
    enrich.assert_not_called()


def test_deal_organization_change_triggers_enrichment(clean_db, deal_fact):
    deal = _new_deal(deal_fact, organization="ORG-A")

    with patch.object(CRMDeal, "copy_enrichment_from_organization") as enrich:
        deal.organization = "ORG-B"
        deal.save()

    enrich.assert_called_once_with()


def test_deal_unchanged_organization_skips_enrichment(clean_db, deal_fact):
    deal = _new_deal(deal_fact, organization="ORG-A")

    with patch.object(CRMDeal, "copy_enrichment_from_organization") as enrich:
        deal.probability = 40
        deal.save()

    enrich.assert_not_called()


def test_deal_hooks_receive_the_document(clean_db, deal_fact):
    form = sys.modules["crm.api.form"]
    tasks = sys.modules["crm.domain_enrichment.tasks"]
    with patch.object(deal_module, "guard_doc_recipient_change") as guard, \
            patch.object(form, "enrich_form_submission") as enrich_form, \
            patch.object(tasks, "auto_enrich_on_create") as auto_enrich:
        deal = _new_deal(deal_fact)

    guard.assert_called_with(deal)
    enrich_form.assert_called_once_with(deal)
    auto_enrich.assert_called_once_with(deal)


# ---------------------------------------------------------------------------
# CRMLead: owner change, after_insert, status log, title, lost-reason panel
# ---------------------------------------------------------------------------

def test_lead_owner_change_shares_and_assigns_new_owner(clean_db, lead_fact):
    lead = _new_lead(lead_fact, lead_owner="rep@example.com")

    with patch.object(CRMLead, "share_with_agent") as share, patch.object(CRMLead, "assign_agent") as assign:
        lead.lead_owner = "rep2@example.com"
        lead.save()

    share.assert_called_once_with("rep2@example.com")
    assign.assert_called_once_with("rep2@example.com")


def test_lead_save_without_owner_change_does_not_share(clean_db, lead_fact):
    lead = _new_lead(lead_fact, lead_owner="rep@example.com")

    with patch.object(CRMLead, "share_with_agent") as share, patch.object(CRMLead, "assign_agent") as assign:
        lead.job_title = "CTO"
        lead.save()

    share.assert_not_called()
    assign.assert_not_called()


def test_new_lead_shared_with_and_assigned_to_other_owner(clean_db, lead_fact):
    with patch.object(CRMLead, "share_with_agent") as share, patch.object(CRMLead, "assign_agent") as assign:
        _new_lead(lead_fact, lead_owner="rep@example.com")

    share.assert_called_once_with("rep@example.com")
    assign.assert_called_once_with("rep@example.com")


def test_new_lead_owned_by_current_user_is_not_shared(clean_db, lead_fact):
    set_user("rep@example.com", ["Sales User"])
    with patch.object(CRMLead, "share_with_agent") as share, patch.object(CRMLead, "assign_agent") as assign:
        _new_lead(lead_fact, lead_owner="rep@example.com")

    share.assert_not_called()
    assign.assert_called_once_with("rep@example.com")


def test_lead_hooks_receive_the_document(clean_db, lead_fact):
    form = sys.modules["crm.api.form"]
    tasks = sys.modules["crm.domain_enrichment.tasks"]
    with patch.object(lead_module, "guard_doc_recipient_change") as guard, \
            patch.object(form, "enrich_form_submission") as enrich_form, \
            patch.object(tasks, "auto_enrich_on_create") as auto_enrich:
        lead = _new_lead(lead_fact)

    guard.assert_called_with(lead)
    enrich_form.assert_called_once_with(lead)
    auto_enrich.assert_called_once_with(lead)


def test_lead_status_change_logs_and_updates_lost_panel(clean_db, lead_fact):
    lead = _new_lead(lead_fact, status="New")

    with patch.object(lead_module, "add_status_change_log") as log, \
            patch.object(lead_module, "add_or_remove_lost_reason_section_in_sidepanel") as panel:
        lead.status = "Open"
        lead.save()

    log.assert_called_once_with(lead)
    panel.assert_called_once_with(lead)


def test_lead_save_without_status_change_skips_log_and_panel(clean_db, lead_fact):
    lead = _new_lead(lead_fact, status="New")

    with patch.object(lead_module, "add_status_change_log") as log, \
            patch.object(lead_module, "add_or_remove_lost_reason_section_in_sidepanel") as panel:
        lead.job_title = "CTO"
        lead.save()

    log.assert_not_called()
    panel.assert_not_called()


def test_lead_title_prefers_organization_over_name():
    lead = CRMLead({"doctype": "CRM Lead", "organization": "Acme Ltd", "lead_name": "Jane Doe"})
    lead.set_title()
    assert lead.title == "Acme Ltd"


def test_lead_title_falls_back_to_lead_name():
    lead = CRMLead({"doctype": "CRM Lead", "organization": None, "lead_name": "Jane Doe"})
    lead.set_title()
    assert lead.title == "Jane Doe"


# ---------------------------------------------------------------------------
# CRMDeal: assign_agent
# ---------------------------------------------------------------------------

def test_deal_assign_agent_assigns_new_agent(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(deal_module, "assign") as assign:
        deal.assign_agent("rep2@example.com")

    assign.assert_called_once_with(
        {"assign_to": ["rep2@example.com"], "doctype": "CRM Deal", "name": deal.name},
        ignore_permissions=True,
    )


def test_deal_assign_agent_skips_existing_assignee(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(deal_module, "assign") as assign:
        deal.assign_agent("rep@example.com")

    assign.assert_not_called()


def test_deal_assign_agent_skips_empty_agent(clean_db, deal_fact):
    deal = _new_deal(deal_fact, deal_owner="rep@example.com")

    with patch.object(deal_module, "assign") as assign:
        deal.assign_agent(None)

    assign.assert_not_called()


# ---------------------------------------------------------------------------
# CRMDeal: exchange rate
# ---------------------------------------------------------------------------

def test_deal_foreign_currency_uses_exchange_rate_to_system_currency(clean_db):
    clean_db.set_single_value("FCRM Settings", "currency", "INR")
    deal = CRMDeal({"doctype": "CRM Deal", "currency": "EUR", "exchange_rate": None})

    with patch.object(deal_module, "get_exchange_rate", return_value=90.5) as rate:
        deal.update_exchange_rate()

    rate.assert_called_once_with("EUR", "INR")
    assert deal.exchange_rate == 90.5


def test_deal_exchange_rate_defaults_system_currency_to_usd(clean_db):
    clean_db.set_single_value("FCRM Settings", "currency", None)
    deal = CRMDeal({"doctype": "CRM Deal", "currency": "EUR", "exchange_rate": None})

    with patch.object(deal_module, "get_exchange_rate", return_value=1.08) as rate:
        deal.update_exchange_rate()

    rate.assert_called_once_with("EUR", "USD")
    assert deal.exchange_rate == 1.08


def test_deal_in_system_currency_has_exchange_rate_one(clean_db):
    clean_db.set_single_value("FCRM Settings", "currency", "INR")
    deal = CRMDeal({"doctype": "CRM Deal", "currency": "INR", "exchange_rate": None})

    with patch.object(deal_module, "get_exchange_rate", return_value=90.5) as rate:
        deal.update_exchange_rate()

    rate.assert_not_called()
    assert deal.exchange_rate == 1


def test_deal_currency_change_recomputes_exchange_rate(clean_db, deal_fact):
    deal = _new_deal(deal_fact, currency="USD")
    assert deal.exchange_rate == 1

    with patch.object(deal_module, "get_exchange_rate", return_value=0.5):
        deal.currency = "EUR"
        deal.save()

    assert deal.exchange_rate == 0.5


def test_deal_unchanged_currency_keeps_exchange_rate(clean_db, deal_fact):
    deal = _new_deal(deal_fact, currency="EUR")

    with patch.object(deal_module, "get_exchange_rate", return_value=0.5):
        deal.probability = 25
        deal.save()

    assert deal.exchange_rate == 1


# ---------------------------------------------------------------------------
# CRMDeal: lost-reason side panel, Lost type lookup, default probability
# ---------------------------------------------------------------------------

def test_deal_status_change_updates_lost_reason_panel(clean_db, deal_fact):
    deal = _new_deal(deal_fact, status="Qualification")

    with patch.object(deal_module, "add_or_remove_lost_reason_section_in_sidepanel") as panel:
        deal.status = "Negotiation"
        deal.save()

    panel.assert_called_once_with(deal)


def test_deal_unchanged_status_skips_lost_reason_panel(clean_db, deal_fact):
    deal = _new_deal(deal_fact, status="Qualification")

    with patch.object(deal_module, "add_or_remove_lost_reason_section_in_sidepanel") as panel:
        deal.probability = 35
        deal.save()

    panel.assert_not_called()


def test_deal_custom_lost_type_status_requires_reason(clean_db, deal_fact):
    """BR-02 applies to any status whose type is Lost, not only the one named 'Lost'."""
    clean_db.tables["CRM Deal Status"]["Closed Lost"] = {"name": "Closed Lost", "type": "Lost", "probability": 0}
    deal = _new_deal(deal_fact, status="Qualification")

    deal.status = "Closed Lost"
    deal.lost_reason = None
    try:
        deal.save()
    except frappe.ValidationError as exc:
        assert "reason for losing the deal" in str(exc)
    else:
        raise AssertionError("Lost-type status without a reason must be rejected")


def test_deal_explicit_probability_is_kept():
    deal = CRMDeal({"doctype": "CRM Deal", "status": "Qualification", "probability": 30})
    deal.update_default_probability()
    assert deal.probability == 30

    deal.probability = 1
    deal.update_default_probability()
    assert deal.probability == 1


def test_deal_unknown_status_defaults_probability_to_zero(clean_db):
    deal = CRMDeal({"doctype": "CRM Deal", "status": "Unknown Stage", "probability": 0})
    deal.update_default_probability()
    assert deal.probability == 0


def test_primary_contact_without_details_blanks_deal_fields():
    deal = CRMDeal({"doctype": "CRM Deal", "email": "old@example.com", "mobile_no": "1", "phone": "2"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 1})

    deal.set_primary_email_mobile_no()

    assert (deal.email, deal.mobile_no, deal.phone) == ("", "", "")


def test_primary_contact_phone_copied_to_deal():
    deal = CRMDeal({"doctype": "CRM Deal"})
    deal.append("contacts", {"contact": "CONT-1", "is_primary": 1, "phone": " 777 "})

    deal.set_primary_email_mobile_no()

    assert deal.phone == "777"


# ---------------------------------------------------------------------------
# Lead conversion helpers: permission check and row lock
# ---------------------------------------------------------------------------

def test_conversion_access_checks_write_permission_on_lead():
    with patch.object(frappe, "has_permission", return_value=True) as perm:
        lead_module.validate_conversion_access("LEAD-1")

    perm.assert_called_once_with("CRM Lead", "write", "LEAD-1")


def test_conversion_access_denied_without_write_permission():
    with patch.object(frappe, "has_permission", return_value=False):
        try:
            lead_module.validate_conversion_access("LEAD-1")
        except frappe.PermissionError:
            pass
        else:
            raise AssertionError("Conversion without write permission must be rejected")


def test_conversion_access_skipped_when_doc_ignores_permissions():
    doc = CRMLead({"doctype": "CRM Lead", "name": "LEAD-1"})
    doc.flags.ignore_permissions = True

    with patch.object(frappe, "has_permission", return_value=False) as perm:
        lead_module.validate_conversion_access("LEAD-1", doc)

    perm.assert_not_called()


def test_lock_lead_selects_the_lead_row_for_update(clean_db, lead_fact):
    from tests.team.fixtures.mock_frappe import QBQuery

    lead = _new_lead(lead_fact)
    captured = []
    original_run = QBQuery.run

    def capture(self, *args, **kwargs):
        captured.append(self.get_sql())
        return original_run(self, *args, **kwargs)

    with patch.object(QBQuery, "run", capture):
        locked = lead_module.lock_lead(lead.name)

    assert captured == [f"SELECT `name` FROM `tabCRM Lead` WHERE `name` = '{lead.name}'"]
    assert locked.name == lead.name
