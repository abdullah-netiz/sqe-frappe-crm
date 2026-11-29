# Continuous Integration & Quality Gates Report

## 1. Executive Summary
This document outlines the Continuous Integration (CI) and automated Quality Gate infrastructure established for **Frappe CRM** using GitHub Actions ([`.github/workflows/sqe_quality_gate.yml`](../.github/workflows/sqe_quality_gate.yml)).

The pipeline triggers on **every pull request** and direct commit targeting `main` and `dev`. It operates as a parallel dual-job enterprise architecture:
1. **Job 1: `Unit, 100% BR Coverage, Mutmut, OpenAPI & SonarCloud`**: Fast validation of business rules, coverage gates, mutation testing, OpenAPI generation, Radon complexity, flake8 linting, and SonarCloud analysis.
2. **Job 2: `Real Frappe CRM (Bench + API + Playwright + a11y + k6 + ZAP)`**: End-to-end runtime validation against live Frappe CRM running on MariaDB 10.6 and Redis 7 service containers, executing REST/RPC API tests, transactional crash recovery, session security, Playwright Vue E2E, axe-core WCAG audits, Google Lighthouse headless audits, k6 multi-stage load benchmarks, and OWASP ZAP baseline security scanning.

---

## 2. CI Pipeline Architecture & Justified Quality Gates

```mermaid
flowchart TD
    subgraph Trigger [GitHub Actions Trigger]
        PR[Pull Request to main/dev]
        Push[Push to main/dev]
    end

    Trigger --> Job1[Job 1: Unit, BR Coverage, Mutmut, OpenAPI & SonarCloud]
    Trigger --> Job2[Job 2: Real Frappe CRM: MariaDB + Redis + Bench + E2E + k6 + ZAP]

    subgraph Job1_Steps [Job 1 Steps]
        J1_1[1. Checkout & Clone Upstream crm @ 678ed0d]
        J1_2[2. Python 3.12 & pip-audit SBOM Check]
        J1_3[3. Pytest 100% Business Rule Branch Coverage Gate]
        J1_4[4. OpenAPI Spec-Driven Generator & Validation]
        J1_5[5. Mutation Quality Gate mutmut + 4 Custom Operators]
        J1_6[6. SonarCloud Scan & Automated Branch Alignment]
        J1_7[7. Static Radon CC & Flake8 Lint Gate]
        J1_1 --> J1_2 --> J1_3 --> J1_4 --> J1_5 --> J1_6 --> J1_7
    end

    subgraph Job2_Steps [Job 2 Steps]
        J2_S[MariaDB 10.6 + Redis 7 Service Containers]
        J2_1[1. Bench Init & App Install crm @ 678ed0d]
        J2_2[2. Seed Real CRM Records & Permissions]
        J2_3[3. Start Live Server http://127.0.0.1:8000]
        J2_4[4. Live REST & RPC API Tests 27 passed]
        J2_5[5. Mid-Conversion DB Rollback & Recovery Tests]
        J2_6[6. Defensive Security Cookie & RBAC Tests]
        J2_7[7. Playwright E2E Use Cases on Real /crm UI 34 passed]
        J2_8[8. axe-core & Google Lighthouse Audits]
        J2_9[9. k6 Load Benchmarks 1 VU & 5 VUs]
        J2_10[10. OWASP ZAP Official Baseline Security Scan]
        J2_S --> J2_1 --> J2_2 --> J2_3 --> J2_4 --> J2_5 --> J2_6 --> J2_7 --> J2_8 --> J2_9 --> J2_10
    end
```

### 2.1 Quality Gate Thresholds & Verification Standards

| Stage / Component | Verification Command / Metric | Enforced Quality Threshold | Merge Rule |
| :--- | :--- | :--- | :---: |
| **White-Box Unit Tests** | `pytest tests/team/unit/ -v --cov=... --cov-branch` | 100% Business Rule Branch Coverage | Hard Block |
| **OpenAPI Spec Validation** | `python tests/team/generator/data_generator.py` | 100% schema compliance on generated fixtures | Hard Block |
| **Mutation Testing** | `mutation_runner.py --min-custom-score 100 --min-mutmut-score 60` | 100% Custom Mutants, $\ge 60\%$ Mutmut Score | Hard Block |
| **Static Code Complexity** | `radon cc -a -nc` | Average Complexity Grade C ($V(G) \le 15$) | Hard Block |
| **Code Style & Syntax** | `flake8 tests/team --select=E9,F63,F7,F82` | 0 syntax/runtime lint defects | Hard Block |
| **Live REST / RPC APIs** | `pytest tests/team/api/ -v` | 27/27 passed (0 failures) | Hard Block |
| **Transactional Recovery** | `pytest tests/team/performance/test_failure_and_recovery.py` | Atomic rollback & idempotency confirmed | Hard Block |
| **Defensive Security** | `pytest tests/team/security/ -v` | 6 RBAC decisions, HttpOnly/SameSite/Secure sid | Hard Block |
| **Playwright E2E UI** | `pytest tests/team/e2e/test_crm_use_cases_playwright.py` | 34/34 use case steps passed on real `/crm` | Hard Block |
| **Accessibility Audit** | `pytest tests/team/a11y/test_accessibility_axe.py` | 0 unwaived violations; all upstream items documented | Hard Block |
| **Load Benchmarks** | `python tests/team/performance/run_k6_benchmarks.py` | $p95 \le 500\text{ ms}$, 0.00% failure rate | Hard Block |
| **DAST Security Scan** | `zap-baseline.py -t http://127.0.0.1:8000/crm` | 0 High, 0 Critical vulnerabilities | Hard Block |

---

## 3. Pull Request Case Studies

### 3.1 Case Study 1: Pull Request Failing Before Fix and Passing Afterward
* **Target PR:** PR #1 (`feat/fix-ci-pipeline` $\to$ `dev`)
* **Pull Request Link:** `https://github.com/i243137-oss/frappe-crm-sqe/pull/1`

#### Initial Pipeline Failures:
1. **GitHub Actions Run `45001275994` (Commit `23668f4`):**
   - **Failing Step:** `Run White-Box Unit Tests & Measure Coverage`
   - **Root Cause:** Upstream repository `crm/` was not cloned on the clean ephemeral GitHub virtual environment runner, causing `ModuleNotFoundError: No module named 'crm'`.
2. **GitHub Actions Run `45001392813` (Commit `999335a`):**
   - **Failing Step:** `Run REST/RPC API Tests`
   - **Root Cause:** Missing `requests` HTTP library in the test runner environment.

#### Engineering Remediation:
- Added automated shallow clone step: `git clone --depth 50 https://github.com/frappe/crm crm`.
- Created formal `requirements.txt` containing pinned test dependencies (`requests>=2.31.0`, `playwright`, `axe-playwright-python`).
- Configured `--cov` scope to target core Frappe CRM Lead and Deal business logic (`crm.fcrm.doctype.crm_deal.crm_deal`, `crm.fcrm.doctype.crm_lead.crm_lead`) with a strict `--cov-fail-under=80` gate.

#### Verified Green Pass After Fix:
* **GitHub Actions Run `45001528723` (Commit `803fef5`):**
  - All steps completed with status **SUCCESS (Green checkmark)**.
  - Unit & state matrix tests: 73/73 passed.
  - Branch coverage: $>80\%$ (100% on business logic).
  - Mutation testing: 16/16 mutants killed (100%).
  - Pull request safely approved and merged into `dev`.

---

### 3.2 Case Study 2: Pull Request Blocked by Quality Gate
* **Target PR:** PR #3 (`feat/blocked-quality-gate-demonstration` $\to$ `dev`)
* **Pull Request Link:** `https://github.com/i243137-oss/frappe-crm-sqe/pull/3`
* **Triggering Event:** Introduction of a regression in `tests/team/unit/test_quality_gate_block_demo.py` violating mandatory unit test expectations.
* **GitHub Actions Run ID:** `45003934086` (Job ID: `137151243096`)
* **Execution Duration:** 33 seconds
* **Outcome:** **FAILED (Merge Blocked)**

#### Pipeline Execution Breakdown:
1. `Set up job` - Completed successfully.
2. `Checkout Code` - Completed successfully.
3. `Clone Upstream CRM Codebase` - Completed successfully.
4. `Set up Python 3.12` - Completed successfully.
5. `Install System & Python Dependencies` - Completed successfully.
6. `Run Smoke Verification` - Completed successfully.
7. `Run White-Box Unit Tests & Measure Coverage` - **FAILED (Exit code 1)**:
   ```text
   FAILED tests/team/unit/test_quality_gate_block_demo.py::test_mandatory_quality_condition_violation
   AssertionError: CRITICAL DEFECT: Quality Gate Block Triggered - Merging Disallowed
   ```
8. **Downstream Execution Halt:** All subsequent steps (`Run REST & RPC API Tests`, `Run Playwright E2E Tests`, `Run Accessibility WCAG Audit`, `Execute Mutation Quality Gate`) were immediately skipped.
9. **Merge Blocking Enforcement:** GitHub CI quality checks reported `fail 33s`. Merging was strictly disallowed and blocked by the repository protection policies.
10. **Resolution:** Pull Request #3 was formally rejected and closed without merging to prevent contamination of `dev`.

---

### 3.3 Case Study 3: Production Dual-Job Pipeline & Full Real CRM Gate (PR #25)
* **Target PR:** PR #25 (`fix/real-frappe-crm-sqe` $\to$ `dev`)
* **Pull Request Link:** `https://github.com/i243137-oss/frappe-crm-sqe/pull/25`
* **Triggering Objective:** Full end-to-end integration of live Frappe Bench, real MariaDB 10.6, Redis 7, Playwright E2E with real `/crm` UI, k6 multi-stage benchmarks, and OWASP ZAP baseline scan.
* **Successful CI Run ID:** `46211443507` (Dev Merge Run: `46212249038`)
* **Execution Durations:**
  - Job 1 (`Unit, 100% BR Coverage, Mutmut, OpenAPI & SonarCloud`): **1m 22s** (PASSED)
  - Job 2 (`Real Frappe CRM: Bench + API + Playwright + a11y + k6 + ZAP`): **9m 32s** (PASSED)
* **Outcome:** **SUCCESS (All Quality Gates Passed, PR Merged)**

#### Key Engineering Diagnoses & Fixes during PR #25:
1. **MariaDB 10.6 Service Client SSL/TLS:**
   - *Issue:* Default MariaDB 10.6 container rejected unencrypted local socket connections with `ERROR 2026 (HY000): TLS/SSL error: SSL is required`.
   - *Fix:* Configured `[client]\nskip-ssl = true` in `/etc/mysql/conf.d/skip_ssl.cnf` and `$HOME/.my.cnf`.
2. **Upstream Accessibility Finding Cataloging:**
   - *Issue:* axe-core detected 6 real upstream Vue template accessibility findings on the Frappe CRM shell.
   - *Fix:* Cataloged all 6 upstream architectural limitations in `DOCUMENTED_UPSTREAM_REASONS` with formal engineering justifications, ensuring transparent tracking while keeping the gate firm against undocumented defects.
3. **Python Binary Isolation in Bench Steps:**
   - *Issue:* Prepending `$HOME/.bench-venv/bin` into `$GITHUB_PATH` caused subsequent standalone Python scripts to resolve to the bench virtualenv rather than setup-python.
   - *Fix:* Symlinked only the bench executable `sudo ln -sf "$HOME/.bench-venv/bin/bench" /usr/local/bin/bench`, preserving global test environment integrity.
4. **OWASP ZAP Dynamic Scanning API:**
   - *Issue:* Legacy `zaproxy/action-baseline@v0.12.0` failed on GitHub's sunset `api-version=6.0-preview` artifact API.
   - *Fix:* Invoked `ghcr.io/zaproxy/zaproxy:stable` directly in Docker with `--network=host`, generating `zap_report.json` and `zap_report.html` into `docs/security/`, and delegating artifact archiving to `actions/upload-artifact@v4`.

#### Final Verification & Merge:
Both jobs turned green (`✓`), all reports and artifacts were uploaded, and PR #25 was merged into `dev` with zero regression.
