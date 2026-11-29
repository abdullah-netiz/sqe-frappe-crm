"""
Seed script for real Frappe CRM (`test.localhost`).
Creates:
  - Sales Manager user (manager@example.com)
  - Sales User accounts (rep@example.com, rep_b@example.com)
  - CRM Deal Statuses (Qualification, Demo, Proposal, Negotiation, Won, Lost)
  - CRM Lead Statuses (New, Open, Qualified, Lost)
  - CRM Lost Reasons (Price too high, Competitor, Missing features, Bad timing, Other)
  - Sample Leads
Run via:
  bench --site test.localhost execute tests.team.scripts.seed_crm.seed_all
or:
  frappe-bench/env/bin/python tests/team/scripts/seed_crm.py
"""

import os


def _ensure_role_user(email: str, first_name: str, password: str, roles: list[str]):
    import frappe

    if frappe.db.exists("User", email):
        user = frappe.get_doc("User", email)
    else:
        user = frappe.get_doc({
            "doctype": "User",
            "email": email,
            "first_name": first_name,
            "enabled": 1,
            "new_password": password,
            "send_welcome_email": 0,
        })
        user.insert(ignore_permissions=True)

    existing_roles = {r.role for r in user.roles}
    for role in roles:
        if role not in existing_roles and frappe.db.exists("Role", role):
            user.append("roles", {"role": role})
    user.save(ignore_permissions=True)


def seed_all():
    import frappe

    pwd = os.getenv("CRM_SEED_PASSWORD", "crm_test_pass_123")
    if frappe.db.exists("DocType", "FCRM Settings"):
        frappe.db.set_single_value("FCRM Settings", "setup_completed", 1)
    _ensure_role_user("manager@example.com", "Sales Manager", pwd, ["Sales Manager", "System Manager"])
    _ensure_role_user("rep@example.com", "Sales Rep", pwd, ["Sales User"])
    _ensure_role_user("rep_b@example.com", "Sales Rep B", pwd, ["Sales User"])

    deal_statuses = [
        ("Qualification", "Open", 10),
        ("Demo", "Open", 30),
        ("Proposal", "Open", 60),
        ("Negotiation", "Open", 80),
        ("Won", "Won", 100),
        ("Lost", "Lost", 0),
    ]
    for name, stype, prob in deal_statuses:
        if not frappe.db.exists("CRM Deal Status", name):
            frappe.get_doc({
                "doctype": "CRM Deal Status",
                "deal_status": name,
                "type": stype,
                "probability": prob,
            }).insert(ignore_permissions=True)

    lead_statuses = [
        ("New", "Open"),
        ("Open", "Open"),
        ("Qualified", "Open"),
        ("Lost", "Lost"),
    ]
    for name, stype in lead_statuses:
        if not frappe.db.exists("CRM Lead Status", name):
            frappe.get_doc({
                "doctype": "CRM Lead Status",
                "lead_status": name,
                "type": stype,
            }).insert(ignore_permissions=True)

    lost_reasons = ["Price too high", "Competitor", "Missing features", "Bad timing", "Other"]
    for reason in lost_reasons:
        if not frappe.db.exists("CRM Lost Reason", reason):
            frappe.get_doc({
                "doctype": "CRM Lost Reason",
                "lost_reason": reason,
            }).insert(ignore_permissions=True)

    salutations = ["Mr", "Ms", "Mrs", "Dr"]
    for s in salutations:
        if frappe.db.exists("DocType", "Salutation") and not frappe.db.exists("Salutation", s):
            frappe.get_doc({"doctype": "Salutation", "salutation": s}).insert(ignore_permissions=True)

    territories = ["United States", "All Territories"]
    for t in territories:
        if frappe.db.exists("DocType", "CRM Territory") and not frappe.db.exists("CRM Territory", t):
            frappe.get_doc({"doctype": "CRM Territory", "territory_name": t}).insert(ignore_permissions=True)

    industries = ["Technology", "Healthcare", "Finance"]
    for ind in industries:
        if frappe.db.exists("DocType", "CRM Industry") and not frappe.db.exists("CRM Industry", ind):
            frappe.get_doc({"doctype": "CRM Industry", "industry": ind}).insert(ignore_permissions=True)

    orgs = ["Analytical Engines", "COBOL Systems", "Enigma Labs", "BVA Org", "BVA Spec Org", "Global Outreach Alliance", "National Postal Service"]
    for org in orgs:
        if frappe.db.exists("DocType", "CRM Organization") and not frappe.db.exists("CRM Organization", org):
            frappe.get_doc({"doctype": "CRM Organization", "organization_name": org}).insert(ignore_permissions=True)

    sample_leads = [
        {"first_name": "Ada", "last_name": "Lovelace", "email": "ada@analytical.org", "organization": "Analytical Engines", "status": "New", "lead_owner": "manager@example.com"},
        {"first_name": "Grace", "last_name": "Hopper", "email": "grace@compiler.org", "organization": "COBOL Systems", "status": "Open", "lead_owner": "rep@example.com"},
        {"first_name": "Alan", "last_name": "Turing", "email": "alan@bletchley.org", "organization": "Enigma Labs", "status": "Lost", "lost_reason": "Competitor", "lead_owner": "manager@example.com"},
    ]
    for lead in sample_leads:
        if not frappe.db.exists("CRM Lead", {"email": lead["email"]}):
            frappe.get_doc({"doctype": "CRM Lead", **lead}).insert(ignore_permissions=True)

    frappe.db.commit()
    print("Seeded Frappe CRM test.localhost successfully.")


if __name__ == "__main__":
    import frappe

    site = os.getenv("FRAPPE_SITE", "test.localhost")
    sites_path = os.getenv("FRAPPE_SITES_PATH", "sites")

    # If running from inside frappe-bench, sites folder is "sites"
    # If running from inside sites directory, sites folder is "."
    if os.path.isdir("sites"):
        sites_path = "sites"
    elif os.path.isdir(site):
        sites_path = "."

    frappe.init(site=site, sites_path=sites_path)

    # Ensure logs directory exists for site and bench before connect()
    try:
        os.makedirs(frappe.get_site_path("logs"), exist_ok=True)
    except Exception:
        pass
    try:
        os.makedirs(os.path.join(frappe.utils.get_bench_path(), "logs"), exist_ok=True)
    except Exception:
        pass

    frappe.connect()
    try:
        seed_all()
    finally:
        frappe.destroy()
