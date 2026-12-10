#!/usr/bin/env bash
set -euo pipefail

if [[ "$EUID" -ne 0 ]]; then
  echo "ERROR: run this helper with sudo so it can read the backend service environment." >&2
  exit 1
fi

if [[ "$#" -lt 1 ]]; then
  echo "Usage: sudo bash ops/manual_deploy/import_sms_panel_leads.sh WORKBOOK.xlsx [--apply --expected-sha256 HASH --expected-create-count N] [--created-by USERNAME]" >&2
  exit 2
fi

APP_ROOT="${APP_ROOT:-/srv/tirexa}"
BACKEND_ROOT="$APP_ROOT/backend"
WORKBOOK="$1"
shift

cd "$BACKEND_ROOT"
if [[ ! -f .env ]]; then
  echo "ERROR: $BACKEND_ROOT/.env was not found." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source ./.env
set +a

main_pid="$(systemctl show tirexa-backend --property=MainPID --value)"
if [[ ! "$main_pid" =~ ^[1-9][0-9]*$ || ! -r "/proc/$main_pid/environ" ]]; then
  echo "ERROR: tirexa-backend must be running to read its database environment." >&2
  exit 1
fi

while IFS= read -r -d '' entry; do
  key="${entry%%=*}"
  case "$key" in
    DB_ENGINE|DB_NAME|DB_USER|DB_HOST|DB_PORT|DB_PASSWORD)
      export "$entry"
      ;;
  esac
done < "/proc/$main_pid/environ"

service_exec_path="$(
  systemctl show tirexa-backend --property=ExecStart --value \
    | sed -n 's/.*path=\([^ ;}]*\).*/\1/p' \
    | head -n 1
)"
BACKEND_PYTHON=""
if [[ "$service_exec_path" == "$APP_ROOT/"* ]]; then
  candidate="$(dirname -- "$service_exec_path")/python"
  if [[ -x "$candidate" ]]; then
    BACKEND_PYTHON="$candidate"
  fi
fi

if [[ -z "$BACKEND_PYTHON" ]]; then
  for candidate in \
    "$BACKEND_ROOT/.venv/bin/python" \
    "$BACKEND_ROOT/venv/bin/python" \
    "$APP_ROOT/.venv/bin/python" \
    "$APP_ROOT/venv/bin/python"
  do
    if [[ -x "$candidate" ]]; then
      BACKEND_PYTHON="$candidate"
      break
    fi
  done
fi

if [[ -z "$BACKEND_PYTHON" ]]; then
  echo "ERROR: could not find the Python environment used by tirexa-backend." >&2
  exit 1
fi

exec "$BACKEND_PYTHON" manage.py import_sms_panel_leads "$WORKBOOK" "$@"
