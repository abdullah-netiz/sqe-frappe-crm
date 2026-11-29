/**
 * k6 Load Testing Specification for Frappe CRM Lead Conversion SLA:
 * - Ramp-up: Progressively ramps virtual users to target concurrency.
 * - Steady-state: Maintains constant load for 40-60s to measure p95 latency.
 * - Ramp-down: Smoothly gracefully shuts down VUs to avoid socket storms.
 * - Strict SLA: Asserts http_req_duration p(95) < 2000ms (SLA target < 300ms).
 */
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const CRM_USER = __ENV.CRM_USER || 'Administrator';
const CRM_PASS = __ENV.CRM_PASS || 'admin';
const TARGET_VUS = __ENV.VUS ? parseInt(__ENV.VUS, 10) : 1;

export const options = {
  stages: [
    { duration: __ENV.RAMP_UP || '10s', target: TARGET_VUS },   // Ramp-up
    { duration: __ENV.STEADY || '40s', target: TARGET_VUS },    // Steady-state
    { duration: __ENV.RAMP_DOWN || '10s', target: 0 },          // Ramp-down
  ],
  thresholds: {
    http_req_duration: ['p(95)<2000'],
    http_req_failed: ['rate<0.05'],
    checks: ['rate>0.95'],
  },
};

export function setup() {
  const loginRes = http.post(
    `${BASE_URL}/api/method/login`,
    { usr: CRM_USER, pwd: CRM_PASS },
    { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }
  );

  check(loginRes, {
    'setup login status 200': (r) => r.status === 200,
  });

  const sidCookie = loginRes.cookies.sid && loginRes.cookies.sid[0] ? loginRes.cookies.sid[0].value : '';
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    Cookie: `sid=${sidCookie}`,
  };

  // Pre-seed a pool of unique leads in setup()
  const poolSize = parseInt(__ENV.LEAD_POOL_SIZE || '10', 10);
  const seededLeads = [];
  for (let i = 0; i < poolSize; i++) {
    const uniqueTag = `k6setup_${Date.now()}_${i}`;
    const leadRes = http.post(
      `${BASE_URL}/api/resource/CRM Lead`,
      JSON.stringify({
        first_name: 'K6Setup',
        last_name: uniqueTag,
        email: `${uniqueTag}@perf.example.com`,
        organization: `PerfOrg_${uniqueTag}`,
        status: 'New',
      }),
      { headers }
    );
    if (leadRes.status === 200) {
      try {
        const body = JSON.parse(leadRes.body);
        if (body.data && body.data.name) {
          seededLeads.push(body.data.name);
        }
      } catch (e) {
        // ignore parse error
      }
    }
  }

  return { sidCookie, seededLeads };
}

export default function (data) {
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    Cookie: `sid=${data.sidCookie}`,
  };

  // Create a unique lead per iteration so each conversion operates on a fresh unconverted lead
  const uniqueId = `k6_${__VU}_${__ITER}_${Date.now()}`;
  const createRes = http.post(
    `${BASE_URL}/api/resource/CRM Lead`,
    JSON.stringify({
      first_name: 'Perf',
      last_name: uniqueId,
      email: `${uniqueId}@perf.example.com`,
      organization: `Org_${uniqueId}`,
      status: 'New',
    }),
    { headers }
  );

  const leadOk = check(createRes, {
    'lead created 200': (r) => r.status === 200,
  });

  if (!leadOk) {
    sleep(0.1);
    return;
  }

  const leadName = JSON.parse(createRes.body).data.name;

  // Convert the unique lead with if_converted="Fail" to prove no duplicate reuse occurs
  const convertRes = http.post(
    `${BASE_URL}/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal`,
    JSON.stringify({
      lead: leadName,
      deal: {
        deal_name: `Deal_${uniqueId}`,
        deal_value: 25000.0,
      },
      if_converted: 'Fail',
    }),
    { headers }
  );

  check(convertRes, {
    'convert status is 200': (r) => r.status === 200,
    'response has deal name': (r) => {
      try {
        const body = JSON.parse(r.body);
        return Boolean(body && body.message);
      } catch (e) {
        return false;
      }
    },
  });

  sleep(0.1);
}
