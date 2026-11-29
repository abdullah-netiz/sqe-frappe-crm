"""
Runner Script for k6 Load Testing & Benchmark Reporting against Live Frappe CRM.
Executes 4 benchmark runs against BASE_URL (default http://127.0.0.1:8000):
  1. 1 VU with ramp-up / steady / ramp-down stages (Run 1)
  2. 1 VU with ramp-up / steady / ramp-down stages (Run 2)
  3. 5 VUs with ramp-up / steady / ramp-down stages (Run 1)
  4. 5 VUs with ramp-up / steady / ramp-down stages (Run 2)

Outputs raw JSON summaries and consolidated summary into docs/performance/.
"""

import json
import os
import shutil
import subprocess

K6_EXE = shutil.which("k6") or r"C:\Program Files\k6\k6.exe"
SCRIPT_PATH = os.path.join(os.path.dirname(__file__), "k6_lead_conversion.js")
DOCS_PERF_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "performance")
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")


def execute_k6_run(vus: int, run_id: str) -> dict:
    """
    Executes an isolated k6 load test run against Frappe CRM:
    - Sets target VU concurrency and stage duration parameters.
    - Captures raw performance metrics and exports run JSON to docs/performance/.
    - Validates SLA threshold compliance on p95 latency and request error rates.
    """
    os.makedirs(DOCS_PERF_DIR, exist_ok=True)
    json_summary_file = os.path.join(DOCS_PERF_DIR, f"k6_{vus}vu_run{run_id}.json")

    cmd = [
        K6_EXE,
        "run",
        "-e", f"BASE_URL={BASE_URL}",
        "-e", f"VUS={vus}",
        "--summary-export", json_summary_file,
        SCRIPT_PATH,
    ]

    print(f"\n=== k6 Benchmark: {vus} VU(s) | Run #{run_id} | Target: {BASE_URL} ===")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    print(proc.stdout)
    if proc.stderr:
        print(proc.stderr)
    if proc.returncode != 0:
        raise RuntimeError(f"k6 run failed (vus={vus}, run={run_id}) with exit code {proc.returncode}")

    with open(json_summary_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    metrics = data.get("metrics", {})
    dur = metrics.get("http_req_duration", {})
    reqs = metrics.get("http_reqs", {})
    failed = metrics.get("http_req_failed", {})

    return {
        "vus": vus,
        "run": run_id,
        "base_url": BASE_URL,
        "total_requests": int(reqs.get("count", 0)),
        "rps": round(reqs.get("rate", 0), 2),
        "latency_avg_ms": round(dur.get("avg", 0), 2),
        "latency_p95_ms": round(dur.get("p(95)", 0), 2),
        "latency_max_ms": round(dur.get("max", 0), 2),
        "failure_rate_pct": round(failed.get("value", 0) * 100, 2),
    }


def main():
    all_results = [
        execute_k6_run(vus=1, run_id="1"),
        execute_k6_run(vus=1, run_id="2"),
        execute_k6_run(vus=5, run_id="1"),
        execute_k6_run(vus=5, run_id="2"),
    ]

    summary_file = os.path.join(DOCS_PERF_DIR, "k6_benchmark_summary.json")
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)
    print(f"Saved consolidated k6 summary to {summary_file}")


if __name__ == "__main__":
    main()
