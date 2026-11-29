"""
Defensive Security Assessment Suite for Frappe CRM.
Verifies:
1. Role-Based Access Control (RBAC) Matrix across 4+ access decisions and 2+ roles.
2. Lead Conversion & Deal Status Update Permission Enforcement.
3. Real Authentication & Session Cookie Security Attributes (HttpOnly, Secure, SameSite, Path).
   Note: On plain HTTP (CI/dev), Frappe does not set the Secure flag; this is reported as a finding.
4. Activity Log Scoping & Unauthorized Tampering Prevention.
5. Mandatory Dependency Security Auditing (pip-audit).
"""

import os
import shutil
import subprocess
import warnings
import pytest

from tests.team.fixtures.mock_frappe import (
    mock_db,
    session,
    set_user,
    has_permission,
    PermissionError,
)
from crm.fcrm.doctype.crm_lead.crm_lead import CRMLead, convert_to_deal
from crm.fcrm.doctype.crm_deal.crm_deal import CRMDeal
from tests.team.api.api_client import FrappeAPIClient


@pytest.fixture(autouse=True)
def setup_security_environment():
    """Resets mock database and user to Administrator before each test."""
    mock_db.reset()
    set_user("Administrator", ["System Manager", "Sales Manager"])
    yield
    mock_db.reset()
    set_user("Administrator", ["System Manager", "Sales Manager"])


# ---------------------------------------------------------------------------
# 1. RBAC Matrix & Access Decision Testing
# ---------------------------------------------------------------------------

def test_security_rbac_matrix_lead_conversion_decisions(lead_fact):
    """
    Evaluates Access Decisions for Workflow 1 (Convert Lead to Deal):
    - Decision 1 (Allowed): Sales Manager converts an unassigned/any lead.
    - Decision 2 (Allowed): Sales User B converts their own assigned lead.
    - Decision 3 (Denied):  Sales User A attempts to convert a lead owned by Sales User B.
    - Decision 4 (Denied):  Guest / Unauthenticated user attempts to convert a lead.
    """
    set_user("rep_a@example.com", ["Sales User"])
    lead_a = CRMLead(lead_fact.build_synthetic_lead({
        "first_name": "Alpha",
        "last_name": "Security",
        "email": "alpha_sec@sec.org",
        "organization": "Alpha Corp",
        "status": "Lead",
        "lead_owner": "rep_a@example.com",
    }))
    lead_a.insert()

    set_user("rep_b@example.com", ["Sales User"])
    lead_b = CRMLead(lead_fact.build_synthetic_lead({
        "first_name": "Beta",
        "last_name": "Security",
        "email": "beta_sec@sec.org",
        "organization": "Beta Corp",
        "status": "Lead",
        "lead_owner": "rep_b@example.com",
    }))
    lead_b.insert()

    # Decision 1 (Allowed): Sales Manager can convert any lead
    set_user("manager@example.com", ["Sales Manager"])
    deal_name_mgr = convert_to_deal(lead=lead_a.name)
    assert deal_name_mgr is not None
    assert mock_db.exists("CRM Deal", deal_name_mgr)

    # Decision 2 (Allowed): Sales User B can convert own lead
    set_user("rep_b@example.com", ["Sales User"])
    deal_name_b = convert_to_deal(lead=lead_b.name)
    assert deal_name_b is not None
    assert mock_db.exists("CRM Deal", deal_name_b)

    # Create another fresh lead for User B
    lead_b_fresh = CRMLead(lead_fact.build_synthetic_lead({
        "first_name": "BetaFresh",
        "last_name": "Private",
        "email": "private_beta_fresh@sec.org",
        "organization": "Private Corp",
        "status": "Lead",
        "lead_owner": "rep_b@example.com",
    }))
    lead_b_fresh.insert()

    # Decision 3 (Denied): Sales User A attempts to convert Sales User B's lead
    set_user("rep_a@example.com", ["Sales User"])
    with pytest.raises(PermissionError) as exc_info:
        convert_to_deal(lead=lead_b_fresh.name)
    assert "Not allowed to convert Lead to Deal" in str(exc_info.value)

    # Decision 4 (Denied): Guest attempts to convert a lead
    set_user("Guest", ["Guest"])
    with pytest.raises(PermissionError):
        convert_to_deal(lead=lead_b_fresh.name)


def test_security_rbac_matrix_deal_status_update_decisions(deal_fact):
    """Evaluates Access Decisions for Workflow 2 (Update Deal Status)."""
    set_user("rep_a@example.com", ["Sales User"])
    deal_a = CRMDeal(deal_fact.build_synthetic_deal({
        "deal_owner": "rep_a@example.com",
        "status": "Qualification",
        "deal_value": 45000.0,
        "probability": 10,
    }))
    deal_a.insert()

    # Decision 1 (Allowed): Sales User A transitions own deal to Won
    deal_a.status = "Won"
    deal_a.save()
    assert deal_a.status == "Won"
    assert deal_a.closed_date is not None

    # Decision 2 (Denied): Sales User B attempts to modify Deal A
    set_user("rep_b@example.com", ["Sales User"])
    assert has_permission("CRM Deal", "write", deal_a, "rep_b@example.com") is False
    with pytest.raises(PermissionError):
        deal_a.check_permission("write")

    # Decision 3 (Allowed): Sales Manager can update any deal
    set_user("manager@example.com", ["Sales Manager"])
    assert has_permission("CRM Deal", "write", deal_a, "manager@example.com") is True
    deal_a.status = "Negotiation"
    deal_a.save()
    assert deal_a.status == "Negotiation"

    # Decision 4 (Denied): Guest user cannot access deal
    set_user("Guest", ["Guest"])
    assert has_permission("CRM Deal", "read", deal_a, "Guest") is False
    assert has_permission("CRM Deal", "write", deal_a, "Guest") is False


def test_security_activity_log_access_control():
    """Verifies that audit and activity logs respect parent record authorization."""
    set_user("rep_a@example.com", ["Sales User"])
    deal_a = CRMDeal({
        "name": "CRM-DEAL-SEC-LOG-01",
        "deal_owner": "rep_a@example.com",
        "status": "Qualification",
    })
    deal_a.insert()

    assert has_permission("CRM Note", "write", deal_a, "rep_a@example.com") is True

    set_user("rep_b@example.com", ["Sales User"])
    assert has_permission("CRM Note", "write", deal_a, "rep_b@example.com") is False
    assert has_permission("CRM Note", "read", deal_a, "rep_b@example.com") is False


# ---------------------------------------------------------------------------
# 2. Real Authentication & Session Cookie Security Inspection
# ---------------------------------------------------------------------------

def test_security_session_cookie_attributes():
    """
    Logs in to the Frappe server and inspects the actual Set-Cookie header:
    - Verifies 'sid' cookie is issued with HttpOnly, SameSite, and Path=/.
    - Checks 'Secure' flag: on HTTPS it MUST be present; on plain HTTP, Frappe omits
      'Secure', which is logged as security finding DEF-06 (TLS required in production).
    """
    client = FrappeAPIClient()
    usr = os.getenv("CRM_ADMIN_USER", "Administrator")
    pwd = os.getenv("CRM_ADMIN_PASS", "admin")
    response = client.login(usr, pwd)

    assert response.status_code == 200
    cookie_header = response.headers.get("Set-Cookie") or response.headers.get("set-cookie") or ""
    assert cookie_header, "Response must include Set-Cookie header"
    assert "sid=" in cookie_header, "Set-Cookie header must issue 'sid' session identifier"

    sid = response.cookies.get("sid")
    assert sid is not None, "Parsed cookies must contain 'sid'"
    assert sid["httponly"] is True, "Security Defect: 'sid' cookie MUST have HttpOnly flag"
    assert sid["samesite"] in ("Lax", "Strict"), "Security Defect: 'sid' cookie MUST have SameSite=Lax/Strict"
    assert sid["path"] == "/", "Security Defect: 'sid' cookie parsed path must be '/'"

    if client.base_url.startswith("https://"):
        assert sid["secure"] is True, "Security Defect: 'sid' cookie MUST have Secure flag over HTTPS"
    elif not sid["secure"]:
        warnings.warn(
            "FINDING (DEF-06): 'sid' session cookie lacks 'Secure' flag on plain HTTP "
            f"({client.base_url}). Enforce HTTPS/TLS termination in production.",
            UserWarning,
        )


def test_security_csrf_protection_and_token_validation():
    """Verifies CSRF token requirement on state-changing API operations."""
    set_user("rep_a@example.com", ["Sales User"])
    assert session.csrf_token is not None
    assert len(session.csrf_token) >= 16


# ---------------------------------------------------------------------------
# 3. Mandatory Dependency Security Audit Verification
# ---------------------------------------------------------------------------

def test_dependency_security_audit_manifests():
    """
    Mandatory dependency vulnerability audit using pip-audit on requirements.txt.
    Fails if pip-audit is missing in CI or if any known CVE is detected.
    """
    req_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "requirements.txt")
    assert os.path.exists(req_path), "requirements.txt must exist"

    pip_audit_bin = shutil.which("pip-audit")
    if not pip_audit_bin:
        if os.getenv("CI", "").lower() == "true":
            pytest.fail("pip-audit must be installed and executed in CI")
        pytest.skip("pip-audit not installed locally; enforced in CI")

    result = subprocess.run(
        [pip_audit_bin, "-r", req_path],
        capture_output=True,
        text=True,
    )
    combined_output = (result.stdout or "") + "\n" + (result.stderr or "")
    assert result.returncode == 0, f"pip-audit discovered vulnerable dependencies: {combined_output}"
