# SE3002 Software Quality Engineering – Record of Generative AI Tool Use

**System Under Test:** Frappe CRM  
**Target Module:** Leads and Deals  
**Document Reference:** `docs/AI_USE_RECORD.md`  
**CLO Mapping:** CLO1 (Viva, Live Task & AI-Use Record – 20 Marks)  
**Student Contributors & Group Members:**  
- **Umair Hassan**
- **Abdullah**
- **Muhammad Anas**

---

## 1. Academic Integrity Statement & Disclosure Policy

In strict compliance with Section 7 (*AI use and plagiarism*) of the SE3002 Software Quality Engineering course specification, this document records only **actual prompts** issued by the team during this project, including the remediation prompts from the current session. No fabricated or example-only prompts are included.

---

## 2. Actual Prompts Issued & Verification Log

| Session / Task | Tool Used | Actual Prompt Issued | Verification & Changes Made |
| :---: | :---: | :--- | :--- |
| **Remediation & Real Frappe CRM Migration** | Antigravity | *"there is problems in it.fix all these ... A. Root cause: no real Frappe CRM ... B. Fixable without the real CRM ... fix these"* | Verified `crm/LICENSE` (`AGPL-3.0`), `crm_deal.py`, `crm_lead.py`, `crm_deal.json`, `crm_lead.json`, and `router.js`. Replaced mock-only API/E2E/ZAP/k6/a11y stubs with real Frappe bench CI job, live `FrappeAPIClient` (`OFFLINE=1` opt-in), 34 Playwright tests against `/crm`, `mutmut` + 4 custom operators, 100% business-rule statement+branch coverage gate, spec-driven `OpenAPIDataGenerator`, and SonarCloud CI integration. |

---

## 3. Viva Voce Defense Commitment

Every member of this project group:
1. Understands every line of source code, test logic, fixture implementation, and configuration file in `tests/team/`, `docs/`, and `.github/`.
2. Is prepared to rerun any selected test on demand during the viva examination and explain its exact assertions.
3. Affirms that all reported data is truthful, reproducible, and backed by actual tool outputs.
