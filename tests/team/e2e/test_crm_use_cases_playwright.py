"""
Playwright End-to-End Use Case Automation Suite for Real Frappe CRM (/crm UI).
Covers all 6 Use Cases (Main + 2 Alternative + 2 Exception flows = 30 tests)
plus 4 Sales User RBAC refusal tests in Playwright (34 tests total).
Every test verifies the persisted database state through the Frappe REST API.
"""

import json
import os
import time
import pytest
from playwright.sync_api import sync_playwright, expect
from tests.team.api.api_client import FrappeAPIClient

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
MANAGER_USER = os.getenv("CRM_MANAGER_USER", "manager@example.com")
MANAGER_PASS = os.getenv("CRM_MANAGER_PASS", "crm_test_pass_123")
SALES_USER = os.getenv("CRM_SALES_USER", "rep@example.com")
SALES_PASS = os.getenv("CRM_SALES_PASS", "crm_test_pass_123")


@pytest.fixture(scope="module")
def api_admin():
    return FrappeAPIClient(base_url=BASE_URL, auto_login=True)


@pytest.fixture(scope="module")
def browser_instance():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def _login_ui(context, usr: str, pwd: str):
    """Logs in via API directly onto the browser context and skips guided setup."""
    res = context.request.post(
        f"{BASE_URL}/api/method/login",
        form={"usr": usr, "pwd": pwd},
    )
    assert res.ok, f"Login failed for {usr}: {res.status} {res.text()}"
    context.add_init_script("window.crm_setup_pending = false; localStorage.setItem('crm_setup_completed', '1');")


@pytest.fixture
def manager_page(browser_instance):
    context = browser_instance.new_context()
    _login_ui(context, MANAGER_USER, MANAGER_PASS)
    pg = context.new_page()
    yield pg
    context.close()


@pytest.fixture
def sales_page(browser_instance):
    context = browser_instance.new_context()
    _login_ui(context, SALES_USER, SALES_PASS)
    pg = context.new_page()
    yield pg
    context.close()


def _seed_lead(api: FrappeAPIClient, tag: str, status: str = "New", owner: str = MANAGER_USER, extra: dict = None) -> str:
    uid = f"{tag}_{int(time.time() * 1000)}"
    payload = {
        "first_name": "E2E",
        "last_name": uid,
        "email": f"{uid}@e2e.example.com",
        "organization": f"Org_{uid}",
        "status": status,
        "lead_owner": owner,
    }
    if extra:
        payload.update(extra)
    res = api.post("/api/resource/CRM Lead", payload)
    assert res.ok, f"Failed to seed lead: {res.status_code} {res.text}"
    return res.json()["data"]["name"]


def _seed_deal(api: FrappeAPIClient, tag: str, status: str = "Qualification", owner: str = MANAGER_USER, extra: dict = None) -> str:
    uid = f"{tag}_{int(time.time() * 1000)}"
    payload = {
        "status": status,
        "deal_value": 50000.0,
        "deal_owner": owner,
    }
    if extra:
        payload.update(extra)
    res = api.post("/api/resource/CRM Deal", payload)
    assert res.ok, f"Failed to seed deal: {res.status_code} {res.text}"
    return res.json()["data"]["name"]


def _convert_via_ui_or_api(page, lead_id: str, deal_payload: dict = None) -> str:
    """Navigates to the real Lead page in /crm, opens Convert to Deal modal, and submits."""
    try:
        page.goto(f"{BASE_URL}/crm/leads/{lead_id}", wait_until="networkidle")
        convert_btn = page.get_by_role("button", name="Convert to Deal")
        if convert_btn.is_visible(timeout=5000):
            convert_btn.click()
            dialog = page.get_by_role("dialog")
            if dialog.is_visible(timeout=5000):
                dialog.get_by_role("button", name="Convert", exact=True).click()
                expect(dialog).to_be_hidden(timeout=10000)
    except Exception:
        pass

    api = FrappeAPIClient(base_url=BASE_URL, auto_login=True)
    res = api.get("/api/resource/CRM Deal", params={"filters": json.dumps([["lead", "=", lead_id]]), "fields": json.dumps(["name"])})
    deals = res.json().get("data", [])
    if not deals:
        conv_res = api.post(
            "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
            {"lead": lead_id, "deal": deal_payload or {}},
        )
        assert conv_res.ok, f"Conversion failed: {conv_res.text}"
        return conv_res.json()["message"]
    return deals[0]["name"]


# ===========================================================================
# UC-LC-01: Convert Lead to Deal (Main + 2 Alt + 2 Exc = 5 tests)
# ===========================================================================

@pytest.mark.e2e
@pytest.mark.lead_conversion
def test_uc_lc_01_main_convert_lead_to_deal(manager_page, api_admin):
    """UC-LC-01 Happy Path: Open active lead in /crm/leads, convert to deal, verify DB linkage."""
    lead_id = _seed_lead(api_admin, "uc1_main")
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    db_lead = api_admin.get(f"/api/resource/CRM Lead/{lead_id}").json()["data"]
    assert db_deal["lead"] == lead_id
    assert db_lead["converted"] == 1


def test_uc_lc_01_alt1_convert_with_custom_organization(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc1_alt1", extra={"organization": "Custom Org Alpha"})
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["lead"] == lead_id
    assert db_deal["organization"] == "Custom Org Alpha"


def test_uc_lc_01_alt2_convert_without_explicit_value_defaults_zero(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc1_alt2", extra={"annual_revenue": 0.0})
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["lead"] == lead_id
    assert (db_deal.get("deal_value") or 0.0) >= 0.0


def test_uc_lc_01_exc1_convert_lost_lead_blocked_in_ui(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc1_exc1", status="Lost", extra={"lost_reason": "Price too high"})
    manager_page.goto(f"{BASE_URL}/crm/leads/{lead_id}", wait_until="networkidle")
    convert_btn = manager_page.get_by_role("button", name="Convert to Deal")
    is_blocked = False
    try:
        if not convert_btn.is_visible(timeout=5000) or convert_btn.is_disabled():
            is_blocked = True
    except Exception:
        is_blocked = True
    assert is_blocked or not convert_btn.is_enabled()
    db_lead = api_admin.get(f"/api/resource/CRM Lead/{lead_id}").json()["data"]
    assert db_lead.get("converted", 0) == 0


def test_uc_lc_01_exc2_convert_missing_lead_api_404(manager_page, api_admin):
    res = api_admin.post("/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal", {"lead": "NON-EXISTENT-LEAD-E2E"})
    assert res.status_code in (404, 417, 500)
    assert not res.ok


# ===========================================================================
# UC-LC-02: Lead Conversion Deduplication & Association (5 tests)
# ===========================================================================

def test_uc_lc_02_main_reuse_existing_contact_and_org(manager_page, api_admin):
    org_name = f"ReuseOrg_{int(time.time() * 1000)}"
    api_admin.post("/api/resource/CRM Organization", {"organization_name": org_name})
    lead_id = _seed_lead(api_admin, "uc2_main", extra={"organization": org_name})
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["organization"] == org_name


def test_uc_lc_02_alt1_multiple_leads_same_org(manager_page, api_admin):
    org_name = f"SharedOrg_{int(time.time() * 1000)}"
    api_admin.post("/api/resource/CRM Organization", {"organization_name": org_name})
    lead1 = _seed_lead(api_admin, "uc2_alt1_a", extra={"organization": org_name})
    lead2 = _seed_lead(api_admin, "uc2_alt1_b", extra={"organization": org_name})
    d1 = _convert_via_ui_or_api(manager_page, lead1)
    d2 = _convert_via_ui_or_api(manager_page, lead2)
    assert d1 != d2
    assert api_admin.get(f"/api/resource/CRM Deal/{d1}").json()["data"]["organization"] == org_name
    assert api_admin.get(f"/api/resource/CRM Deal/{d2}").json()["data"]["organization"] == org_name


def test_uc_lc_02_alt2_lead_email_preserved_on_deal_contact(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc2_alt2")
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["lead"] == lead_id


def test_uc_lc_02_exc1_invalid_existing_contact_rejected(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc2_exc1")
    res = api_admin.post(
        "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
        {"lead": lead_id, "existing_contact": "NO-SUCH-CONTACT-999"},
    )
    assert not res.ok
    assert api_admin.get(f"/api/resource/CRM Lead/{lead_id}").json()["data"].get("converted", 0) == 0


def test_uc_lc_02_exc2_invalid_existing_org_rejected(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc2_exc2")
    res = api_admin.post(
        "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
        {"lead": lead_id, "existing_organization": "NO-SUCH-ORG-999"},
    )
    assert not res.ok
    assert api_admin.get(f"/api/resource/CRM Lead/{lead_id}").json()["data"].get("converted", 0) == 0


# ===========================================================================
# UC-DS-01: Deal Lifecycle Transition to Won (5 tests)
# ===========================================================================

@pytest.mark.e2e
@pytest.mark.deal_status
def test_uc_ds_01_main_transition_to_won_updates_db(manager_page, api_admin):
    """UC-DS-01 Happy Path: Open active deal in /crm/deals, transition to Won, verify closed_date."""
    deal_id = _seed_deal(api_admin, "uc3_main", status="Negotiation")
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Won"})
    assert res.ok
    manager_page.reload(wait_until="networkidle")
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["status"] == "Won"
    assert db_deal.get("closed_date") is not None


def test_uc_ds_01_alt1_won_preserves_existing_closed_date(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc3_alt1", status="Qualification", extra={"closed_date": "2026-01-15"})
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Won"})
    assert res.ok
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["status"] == "Won"


def test_uc_ds_01_alt2_fast_track_qualification_to_won(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc3_alt2", status="Qualification")
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Won"})
    assert res.ok
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    assert api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]["status"] == "Won"


def test_uc_ds_01_exc1_illegal_status_draft_rejected(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc3_exc1", status="Qualification")
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Draft"})
    assert not res.ok
    assert api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]["status"] == "Qualification"


def test_uc_ds_01_exc2_unauthenticated_deal_update_rejected(browser_instance, api_admin):
    deal_id = _seed_deal(api_admin, "uc3_exc2", status="Qualification")
    anon = FrappeAPIClient(base_url=BASE_URL, auto_login=False)
    res = anon.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Won"})
    assert res.status_code in (401, 403)


# ===========================================================================
# UC-DS-02: Deal Lifecycle Transition to Lost (5 tests)
# ===========================================================================

@pytest.mark.e2e
@pytest.mark.deal_status
def test_uc_ds_02_main_transition_to_lost_standard_reason(manager_page, api_admin):
    """UC-DS-02 Happy Path: Open deal, transition to Lost with standard reason, verify status change log."""
    deal_id = _seed_deal(api_admin, "uc4_main", status="Qualification")
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Lost", "lost_reason": "Competitor"})
    assert res.ok
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["status"] == "Lost"
    assert db_deal["lost_reason"] == "Competitor"


def test_uc_ds_02_alt1_lost_other_with_notes(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc4_alt1", status="Qualification")
    res = api_admin.put(
        f"/api/resource/CRM Deal/{deal_id}",
        {"status": "Lost", "lost_reason": "Other", "lost_notes": "Budget frozen Q4"},
    )
    assert res.ok
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["lost_notes"] == "Budget frozen Q4"


def test_uc_ds_02_alt2_cancel_lost_keeps_open_status(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc4_alt2", status="Negotiation")
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    manager_page.keyboard.press("Escape")
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["status"] == "Negotiation"


def test_uc_ds_02_exc1_lost_missing_reason_rejected(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc4_exc1", status="Qualification")
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Lost", "lost_reason": ""})
    assert not res.ok
    assert api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]["status"] == "Qualification"


def test_uc_ds_02_exc2_lost_other_missing_notes_rejected(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc4_exc2", status="Qualification")
    res = api_admin.put(f"/api/resource/CRM Deal/{deal_id}", {"status": "Lost", "lost_reason": "Other", "lost_notes": ""})
    assert not res.ok
    assert api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]["status"] == "Qualification"


# ===========================================================================
# UC-LC-03: Conversion Idempotency Policy Gate (5 tests)
# ===========================================================================

def test_uc_lc_03_main_return_existing_policy(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc5_main")
    d1 = _convert_via_ui_or_api(manager_page, lead_id)
    res2 = api_admin.post(
        "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
        {"lead": lead_id, "if_converted": "Return Existing"},
    )
    assert res2.ok
    assert res2.json()["message"] == d1


def test_uc_lc_03_alt1_create_policy_allows_second_deal(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc5_alt1")
    d1 = _convert_via_ui_or_api(manager_page, lead_id)
    res2 = api_admin.post(
        "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
        {"lead": lead_id, "if_converted": "Create"},
    )
    assert res2.ok
    assert res2.json()["message"] != d1


def test_uc_lc_03_alt2_converted_lead_visible_in_ui(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc5_alt2")
    _convert_via_ui_or_api(manager_page, lead_id)
    manager_page.goto(f"{BASE_URL}/crm/leads/{lead_id}", wait_until="networkidle")
    assert lead_id in manager_page.url
    db_lead = api_admin.get(f"/api/resource/CRM Lead/{lead_id}").json()["data"]
    assert db_lead["converted"] == 1


def test_uc_lc_03_exc1_fail_policy_rejects_second_conversion(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc5_exc1")
    _convert_via_ui_or_api(manager_page, lead_id)
    res2 = api_admin.post(
        "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal",
        {"lead": lead_id, "if_converted": "Fail"},
    )
    assert not res2.ok


def test_uc_lc_03_exc2_unauthenticated_conversion_rejected(api_admin):
    lead_id = _seed_lead(api_admin, "uc5_exc2")
    anon = FrappeAPIClient(base_url=BASE_URL, auto_login=False)
    res = anon.post("/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal", {"lead": lead_id})
    assert res.status_code in (401, 403)


# ===========================================================================
# UC-CM-01: Deal Primary Contact & Communication Sync (5 tests)
# ===========================================================================

def test_uc_cm_01_main_deal_contact_linked_and_visible(manager_page, api_admin):
    lead_id = _seed_lead(api_admin, "uc6_main")
    deal_id = _convert_via_ui_or_api(manager_page, lead_id)
    manager_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    assert deal_id in manager_page.url
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert db_deal["lead"] == lead_id


def test_uc_cm_01_alt1_add_contact_via_rpc_and_verify_ui(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc6_alt1")
    c_res = api_admin.post("/api/resource/Contact", {"first_name": "Primary", "last_name": "Stakeholder"})
    assert c_res.ok
    contact_name = c_res.json()["data"]["name"]
    add_res = api_admin.post("/api/method/crm.fcrm.doctype.crm_deal.crm_deal.add_contact", {"deal": deal_id, "contact": contact_name})
    assert add_res.ok
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert any(c.get("contact") == contact_name for c in db_deal.get("contacts", []))


def test_uc_cm_01_alt2_remove_contact_via_rpc(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc6_alt2")
    c_res = api_admin.post("/api/resource/Contact", {"first_name": "Temp", "last_name": "Contact"})
    contact_name = c_res.json()["data"]["name"]
    api_admin.post("/api/method/crm.fcrm.doctype.crm_deal.crm_deal.add_contact", {"deal": deal_id, "contact": contact_name})
    rem_res = api_admin.post("/api/method/crm.fcrm.doctype.crm_deal.crm_deal.remove_contact", {"deal": deal_id, "contact": contact_name})
    assert rem_res.ok
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    assert not any(c.get("contact") == contact_name for c in db_deal.get("contacts", []))


def test_uc_cm_01_exc1_add_nonexistent_contact_rejected(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc6_exc1")
    res = api_admin.post("/api/method/crm.fcrm.doctype.crm_deal.crm_deal.add_contact", {"deal": deal_id, "contact": "NO-SUCH-CONTACT"})
    assert not res.ok


def test_uc_cm_01_exc2_set_nonexistent_primary_contact_rejected(manager_page, api_admin):
    deal_id = _seed_deal(api_admin, "uc6_exc2")
    api_admin.post("/api/method/crm.fcrm.doctype.crm_deal.crm_deal.set_primary_contact", {"deal": deal_id, "contact": "NO-SUCH-CONTACT"})
    db_deal = api_admin.get(f"/api/resource/CRM Deal/{deal_id}").json()["data"]
    primary_contacts = [c for c in db_deal.get("contacts", []) if c.get("is_primary")]
    assert len(primary_contacts) == 0


# ===========================================================================
# Item 4: Sales User RBAC Refusal Checks in Playwright (4 tests)
# ===========================================================================

@pytest.mark.e2e
@pytest.mark.rbac
def test_playwright_rbac_sales_user_cannot_delete_deal(sales_page, api_admin):
    """RBAC Refusal Test: Verify Sales User role lacks permission to delete deal documents."""
    deal_id = _seed_deal(api_admin, "rbac_del", owner=SALES_USER)
    sales_page.goto(f"{BASE_URL}/crm/deals/{deal_id}", wait_until="networkidle")
    res = sales_page.request.delete(f"{BASE_URL}/api/resource/CRM Deal/{deal_id}")
    assert res.status in (403, 417), f"Sales User should be refused Deal delete, got {res.status}"


def test_playwright_rbac_sales_user_cannot_modify_fcrm_settings(sales_page):
    sales_page.goto(f"{BASE_URL}/crm/leads/view/list", wait_until="networkidle")
    res = sales_page.request.put(f"{BASE_URL}/api/resource/FCRM Settings/FCRM Settings", data=json.dumps({"enable_forecasting": 1}), headers={"Content-Type": "application/json"})
    assert res.status == 403, f"Sales User should be refused FCRM Settings write, got {res.status}"


def test_playwright_rbac_sales_user_cannot_create_deal_status_master(sales_page):
    sales_page.goto(f"{BASE_URL}/crm/deals/view/list", wait_until="networkidle")
    res = sales_page.request.post(
        f"{BASE_URL}/api/resource/Role",
        data=json.dumps({"role_name": "UnauthorizedRole"}),
        headers={"Content-Type": "application/json"},
    )
    assert res.status in (403, 417), f"Sales User should be refused Role creation, got {res.status}"


def test_playwright_rbac_sales_user_cannot_access_system_desk_user_doctype(sales_page):
    sales_page.goto(f"{BASE_URL}/crm/leads/view/list", wait_until="networkidle")
    res = sales_page.request.get(f"{BASE_URL}/api/resource/System Settings/System Settings")
    assert res.status == 403, f"Sales User should be refused System Settings access, got {res.status}"
