#!/usr/bin/env bash
set -euo pipefail

SITE_NAME="${FRAPPE_SITE:-test.localhost}"
DB_ROOT_PASS="${MARIADB_ROOT_PASSWORD:-root}"
ADMIN_PASS="${CRM_ADMIN_PASS:-admin}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

bench --site "$SITE_NAME" reinstall --yes --mariadb-root-password "$DB_ROOT_PASS" --admin-password "$ADMIN_PASS"
FRAPPE_SITE="$SITE_NAME" FRAPPE_SITES_PATH="$(pwd)/sites" ./env/bin/python "$REPO_ROOT/tests/team/scripts/seed_crm.py"
