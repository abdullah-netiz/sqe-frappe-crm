"""
Lighthouse Audit Runner for Real Frappe CRM Leads and Deals Screens.
Authenticates against BASE_URL via Playwright to capture a real session cookie,
then runs Google Lighthouse on:
  - /crm/leads/view/list (Lead Screen)
  - /crm/deals/view/list (Deal Screen)
Saves before/after reports in docs/lighthouse/.
"""

import json
import os
import shutil
import subprocess
import urllib.request
import urllib.parse
import http.cookiejar

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
MANAGER_USER = os.getenv("CRM_MANAGER_USER", "manager@example.com")
MANAGER_PASS = os.getenv("CRM_MANAGER_PASS", "crm_test_pass_123")
A11Y_PHASE = os.getenv("A11Y_PHASE", "after")
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "lighthouse")


def resolve_chrome_executable():
    """
    Cross-platform Chromium browser binary resolver:
    - Checks explicit CHROME_PATH environment variable override.
    - Inspects system PATH for google-chrome, chromium, chromium-browser, and chrome.
    - Searches standard Windows installation directories and Playwright cache paths.
    """
    import glob
    candidates = [
        os.environ.get("CHROME_PATH"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    candidates.extend(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux/chrome")))
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return "google-chrome"


def resolve_lighthouse_cli():
    return os.environ.get("LIGHTHOUSE_PATH") or shutil.which("lighthouse") or "lighthouse"


def get_session_cookie_header() -> str:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    data = urllib.parse.urlencode({"usr": MANAGER_USER, "pwd": MANAGER_PASS}).encode("utf-8")
    req = urllib.request.Request(f"{BASE_URL}/api/method/login", data=data)
    with opener.open(req) as resp:
        cookies = [f"{c.name}={c.value}" for c in jar]
        return "; ".join(cookies)


def run_audit_for_url(url: str, output_base: str, cookie_header: str) -> dict:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    output_path = os.path.join(REPORTS_DIR, f"{output_base}_{A11Y_PHASE}")
    env = os.environ.copy()
    env["CHROME_PATH"] = resolve_chrome_executable()

    extra_headers = json.dumps({"Cookie": cookie_header})
    cmd = [
        resolve_lighthouse_cli(),
        url,
        "--output=json",
        "--output=html",
        f"--output-path={output_path}",
        "--only-categories=accessibility,best-practices,seo",
        f"--extra-headers={extra_headers}",
        "--chrome-flags=--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage",
        "--quiet",
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"Lighthouse warning ({proc.returncode}): {proc.stderr}")

    json_file = f"{output_path}.report.json"
    if not os.path.exists(json_file):
        return {}
    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    categories = data.get("categories", {})
    return {
        cat: int((categories[cat].get("score") or 0) * 100)
        for cat in ["accessibility", "best-practices", "seo"]
        if cat in categories
    }


def main():
    cookie_header = get_session_cookie_header()
    results = {
        "phase": A11Y_PHASE,
        "Lead Screen": run_audit_for_url(f"{BASE_URL}/crm/leads/view/list", "lead_screen", cookie_header),
        "Deal Screen": run_audit_for_url(f"{BASE_URL}/crm/deals/view/list", "deal_screen", cookie_header),
    }
    summary_file = os.path.join(REPORTS_DIR, f"lighthouse_summary_{A11Y_PHASE}.json")
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Saved Lighthouse summary ({A11Y_PHASE}) to {summary_file}")


if __name__ == "__main__":
    main()
