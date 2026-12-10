#!/usr/bin/env bash
# Apply committed Kavex release archives on the production server.
# Usage: bash /srv/tirexa/update.sh [both|backend|frontend]
set -Eeo pipefail

TARGET="${1:-both}"
CANONICAL_HOST="${CANONICAL_HOST:-kavehmetal.com}"
CANONICAL_ORIGIN="${CANONICAL_ORIGIN:-https://kavehmetal.com}"
LEGACY_CANONICAL_HOST="${LEGACY_CANONICAL_HOST:-kavex.ir}"
ORIGIN_IP_HOST="${ORIGIN_IP_HOST:-130.185.75.68}"
FRONTEND_API_URL="${FRONTEND_API_URL:-$CANONICAL_ORIGIN/api}"
APP_ROOT="${APP_ROOT:-/srv/tirexa}"
CRM_MOBILE_ONLY="${CRM_MOBILE_ONLY:-0}"
if [[ "$TARGET" != "both" && "$TARGET" != "backend" && "$TARGET" != "frontend" ]]; then
  echo "ERROR: target must be one of: both, backend, frontend" >&2
  exit 2
fi
if [[ "$CRM_MOBILE_ONLY" != "0" && "$CRM_MOBILE_ONLY" != "1" ]]; then
  echo "ERROR: CRM_MOBILE_ONLY must be 0 or 1" >&2
  exit 2
fi
if [[ "$CRM_MOBILE_ONLY" == "1" && "$TARGET" != "backend" ]]; then
  echo "ERROR: CRM_MOBILE_ONLY=1 is valid only for a backend release" >&2
  exit 2
fi

for component in backend frontend; do
  if [[ "$TARGET" == "both" || "$TARGET" == "$component" ]]; then
    working_dir="$(systemctl show "tirexa-$component" -p WorkingDirectory --value)"
    if [[ "$working_dir" != "$APP_ROOT/$component" ]]; then
      echo "ERROR: service runs from '$working_dir'; updater expects $APP_ROOT/$component. No release applied." >&2
      exit 1
    fi
  fi
done

upsert_env_value() {
  local file="$1"
  local key="$2"
  local value="$3"

  mkdir -p -- "$(dirname -- "$file")"
  touch -- "$file"
  if grep -q "^${key}=" "$file"; then
    sed -i "s|^${key}=.*$|${key}=${value}|" "$file"
  else
    printf '\n%s=%s\n' "$key" "$value" >> "$file"
  fi
}

backup_domain_env_once() {
  local file="$1"
  local backup="${file}.pre-kavehmetal"

  if [[ -f "$file" && ! -f "$backup" ]]; then
    cp -a -- "$file" "$backup"
  fi
}

configure_backend_domain() {
  local env_file="$APP_ROOT/backend/.env"
  backup_domain_env_once "$env_file"
  upsert_env_value "$env_file" "DJANGO_ALLOWED_HOSTS" \
    "$CANONICAL_HOST,www.$CANONICAL_HOST,127.0.0.1,localhost"
  upsert_env_value "$env_file" "CORS_ALLOWED_ORIGINS" \
    "$CANONICAL_ORIGIN,https://www.$CANONICAL_HOST"
  upsert_env_value "$env_file" "CSRF_TRUSTED_ORIGINS" \
    "$CANONICAL_ORIGIN,https://www.$CANONICAL_HOST"
  upsert_env_value "$env_file" "FRONTEND_BASE" "$CANONICAL_ORIGIN"
}

configure_frontend_domain() {
  local env_file="$APP_ROOT/frontend/.env.production.local"
  backup_domain_env_once "$env_file"
  upsert_env_value "$env_file" "NEXT_PUBLIC_SITE_URL" "$CANONICAL_ORIGIN"
  upsert_env_value "$env_file" "CANONICAL_SITE_URL" "$CANONICAL_ORIGIN"
  upsert_env_value "$env_file" "NEXT_PUBLIC_API_URL" "$FRONTEND_API_URL"
}

resolve_backend_python() {
  local service_exec_path=""
  local candidate=""

  service_exec_path="$(
    systemctl show tirexa-backend --property=ExecStart --value 2>/dev/null \
      | sed -n 's/.*path=\([^ ;}]*\).*/\1/p' \
      | head -n 1
  )"
  if [[ "$service_exec_path" == "$APP_ROOT/"* ]]; then
    candidate="$(dirname -- "$service_exec_path")/python"
    if [[ -x "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  fi

  for candidate in \
    "$APP_ROOT/backend/.venv/bin/python" \
    "$APP_ROOT/backend/venv/bin/python" \
    "$APP_ROOT/.venv/bin/python" \
    "$APP_ROOT/venv/bin/python"
  do
    if [[ -x "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is not installed on the server." >&2
    return 1
  fi

  echo "==> No backend virtual environment found; creating $APP_ROOT/backend/.venv..." >&2
  if ! python3 -m venv "$APP_ROOT/backend/.venv"; then
    echo "ERROR: could not create the backend virtual environment. Install python3-venv and retry." >&2
    return 1
  fi
  printf '%s\n' "$APP_ROOT/backend/.venv/bin/python"
}

load_running_backend_db_environment() {
  local main_pid=""
  local entry=""
  local key=""
  local db_password_loaded=0

  main_pid="$(systemctl show tirexa-backend --property=MainPID --value)"
  if [[ ! "$main_pid" =~ ^[1-9][0-9]*$ || ! -r "/proc/$main_pid/environ" ]]; then
    echo "ERROR: tirexa-backend must be running to safely obtain its database credentials for migrations." >&2
    return 1
  fi

  while IFS= read -r -d '' entry; do
    key="${entry%%=*}"
    case "$key" in
      DB_ENGINE|DB_NAME|DB_USER|DB_HOST|DB_PORT)
        export "$entry"
        ;;
      DB_PASSWORD)
        export "$entry"
        db_password_loaded=1
        ;;
    esac
  done < "/proc/$main_pid/environ"

  if [[ "$db_password_loaded" != "1" ]]; then
    echo "ERROR: DB_PASSWORD was not found in the running tirexa-backend service." >&2
    return 1
  fi
}

cd "$APP_ROOT"

if [[ "$TARGET" == "backend" || "$TARGET" == "both" ]]; then
  if [[ "$CRM_MOBILE_ONLY" == "1" ]]; then
    echo "==> CRM mobile API release: preserving domain settings and scheduled jobs..."
  else
    echo "==> Configuring backend domain environment..."
    configure_backend_domain
  fi
  echo "==> Extracting backend..."
  tar -xzf backend.tar.gz -C backend
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    echo "==> Normalizing backend deployment helper line endings..."
    for deploy_helper in \
      ops/manual_deploy/install_market_timer.sh \
      ops/manual_deploy/install_inquiry_timer.sh \
      ops/manual_deploy/install_channel_posts_timer.sh; do
      if [[ -f "$deploy_helper" ]] && LC_ALL=C grep -q $'\r' "$deploy_helper"; then
        sed -i 's/\r$//' "$deploy_helper"
      fi
    done
  fi
  echo "==> Running migrations and collectstatic..."
  cd backend
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    bash ops/prepare_media.sh "$APP_ROOT/backend" tirexa-backend
  fi
  set -a
  # shellcheck disable=SC1091
  source ./.env
  set +a
  load_running_backend_db_environment
  BACKEND_PYTHON="$(resolve_backend_python)"
  echo "==> Backend Python: $BACKEND_PYTHON"
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    echo "==> Installing backend dependencies..."
    "$BACKEND_PYTHON" -m pip install --disable-pip-version-check -r requirements.txt
  fi
  "$BACKEND_PYTHON" manage.py migrate --noinput
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    bash ops/manual_deploy/seed_farda_sections.sh "$BACKEND_PYTHON"
    "$BACKEND_PYTHON" manage.py seed_market_price_snapshots
    if ! "$BACKEND_PYTHON" manage.py sync_external_markets; then
      echo "WARNING: market sync failed; the last successful data remains available. Check admin market settings." >&2
    fi
  fi
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    "$BACKEND_PYTHON" manage.py collectstatic --noinput | tail -1
  fi
  cd "$APP_ROOT"
  systemctl restart tirexa-backend
  echo "==> tirexa-backend: $(systemctl is-active tirexa-backend)"
  if [[ "$CRM_MOBILE_ONLY" != "1" ]]; then
    bash "$APP_ROOT/backend/ops/manual_deploy/install_market_timer.sh" "$APP_ROOT" "$BACKEND_PYTHON"
    bash "$APP_ROOT/backend/ops/manual_deploy/install_inquiry_timer.sh" "$APP_ROOT" "$BACKEND_PYTHON"
    bash "$APP_ROOT/backend/ops/manual_deploy/install_channel_posts_timer.sh" "$APP_ROOT" "$BACKEND_PYTHON"
    for celery_service in tirexa-celery tirexa-celery-worker tirexa-celery-beat; do
      if systemctl cat "$celery_service.service" >/dev/null 2>&1; then
        systemctl restart "$celery_service"
        echo "==> $celery_service: $(systemctl is-active "$celery_service")"
      fi
    done
  fi
fi

if [[ "$TARGET" == "frontend" || "$TARGET" == "both" ]]; then
  echo "==> Configuring frontend domain environment..."
  configure_frontend_domain
  FRONTEND_RELEASE="$APP_ROOT/frontend_release"
  echo "==> Extracting frontend into staging..."
  rm -rf -- "$FRONTEND_RELEASE"
  mkdir -p "$FRONTEND_RELEASE"
  tar -xzf frontend.tar.gz -C "$FRONTEND_RELEASE"

  DEPLOY_HELPER="$FRONTEND_RELEASE/ops/deploy_frontend_release.sh"
  if [[ ! -f "$DEPLOY_HELPER" ]]; then
    echo "ERROR: frontend archive is missing ops/deploy_frontend_release.sh" >&2
    exit 1
  fi

  # Git for Windows can export shell scripts with CRLF when core.autocrlf is
  # enabled. Normalize defensively before Bash parses strict-mode options.
  if LC_ALL=C grep -q $'\r' "$DEPLOY_HELPER"; then
    echo "==> Normalizing frontend deployment helper line endings..."
    sed -i 's/\r$//' "$DEPLOY_HELPER"
  fi

  CANONICAL_SITE_URL="$CANONICAL_ORIGIN" \
  NEXT_PUBLIC_SITE_URL="$CANONICAL_ORIGIN" \
  NEXT_PUBLIC_API_URL="$FRONTEND_API_URL" \
  bash "$DEPLOY_HELPER" \
    "$FRONTEND_RELEASE" \
    "$APP_ROOT/frontend" \
    "tirexa-frontend"
fi

echo
echo "===== SMOKE TESTS ====="
sleep 3
LOCAL_CANONICAL_CURL=(
  curl -k -sS --http1.1 --resolve "$CANONICAL_HOST:443:127.0.0.1"
)
if [[ "$CRM_MOBILE_ONLY" == "1" ]]; then
  echo "CRM mobile release mode: timers, Celery, market sync, and Nginx configuration were left untouched."
fi
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "home:          %{http_code}\n" \
  "$CANONICAL_ORIGIN/"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "api:           %{http_code}\n" \
  "$CANONICAL_ORIGIN/api/site-settings/"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "market API:    %{http_code}\n" \
  "$CANONICAL_ORIGIN/api/market/summary/"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "IME API:       %{http_code}\n" \
  "$CANONICAL_ORIGIN/api/commodity-exchange/summary/"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "global API:    %{http_code}\n" \
  "$CANONICAL_ORIGIN/api/global-metals/summary/"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "IME page:      %{http_code}\n" \
  "$CANONICAL_ORIGIN/commodity-exchange"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "global page:   %{http_code}\n" \
  "$CANONICAL_ORIGIN/global-metals"
"${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w "admin:         %{http_code}\n" \
  "$CANONICAL_ORIGIN/django-admin/"

if [[ "$CRM_MOBILE_ONLY" == "1" ]]; then
  MOBILE_AUTH_STATUS="$(
    "${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w '%{http_code}' \
      "$CANONICAL_ORIGIN/api/v1/crm/mobile/me/"
  )"
  if [[ "$MOBILE_AUTH_STATUS" == "401" || "$MOBILE_AUTH_STATUS" == "403" ]]; then
    echo "CRM mobile API: routed and authentication required ($MOBILE_AUTH_STATUS)"
  else
    echo "ERROR: CRM mobile API returned unexpected unauthenticated status $MOBILE_AUTH_STATUS" >&2
    exit 1
  fi
fi

if [[ "$TARGET" == "frontend" || "$TARGET" == "both" ]]; then
  assert_default_https_host_rejected() {
    local host="$1"
    local label="$2"
    local status curl_status
    set +e
    status="$(
      curl -k -sS --http1.1 -o /dev/null -w '%{http_code}' \
        --connect-to "$host:443:127.0.0.1:443" \
        "https://$host/" 2>/dev/null
    )"
    curl_status=$?
    set -e
    if [[ "$status" == "444" && "$curl_status" -eq 0 ]] || \
        [[ "$status" == "000" && ( "$curl_status" -eq 52 || "$curl_status" -eq 56 ) ]]; then
      echo "$label:       rejected by Nginx default (444)"
    else
      echo "ERROR: $label was not rejected by Nginx default (HTTP $status, curl exit $curl_status)" >&2
      return 1
    fi
  }
  assert_default_https_host_rejected "$ORIGIN_IP_HOST" "origin IP"
  assert_default_https_host_rejected "$LEGACY_CANONICAL_HOST" "legacy host"

  ST52_REDIRECT_RESULT="$(
    "${LOCAL_CANONICAL_CURL[@]}" -o /dev/null -w '%{http_code}|%{redirect_url}' \
      "$CANONICAL_ORIGIN/category/sheet/ST52?source=deploy-smoke"
  )"
  IFS='|' read -r ST52_REDIRECT_STATUS ST52_REDIRECT_URL <<< "$ST52_REDIRECT_RESULT"
  echo "ST52 legacy:   $ST52_REDIRECT_STATUS -> $ST52_REDIRECT_URL"

  if [[ "$ST52_REDIRECT_STATUS" != "301" || "$ST52_REDIRECT_URL" != "$CANONICAL_ORIGIN/category/sheet/st52?source=deploy-smoke" ]]; then
    echo "ERROR: uppercase ST52 did not redirect permanently to the lowercase canonical URL" >&2
    exit 1
  fi

  ROBOTS="$("${LOCAL_CANONICAL_CURL[@]}" "$CANONICAL_ORIGIN/robots.txt")"
  mapfile -t ROBOTS_SITEMAP_LINES < <(
    grep -iE '^[[:space:]]*sitemap[[:space:]]*:' <<< "$ROBOTS" || true
  )
  EXPECTED_SITEMAP_LINE="Sitemap: $CANONICAL_ORIGIN/sitemap.xml"
  if [[ ${#ROBOTS_SITEMAP_LINES[@]} -eq 1 && "${ROBOTS_SITEMAP_LINES[0]}" == "$EXPECTED_SITEMAP_LINE" ]]; then
    echo "canonical sitemap: exactly one directive in robots.txt"
  else
    echo "ERROR: robots.txt must contain exactly: $EXPECTED_SITEMAP_LINE" >&2
    printf 'Found sitemap directives:\n%s\n' "${ROBOTS_SITEMAP_LINES[*]:-(none)}" >&2
    exit 1
  fi
fi

SETTINGS="$("${LOCAL_CANONICAL_CURL[@]}" "$CANONICAL_ORIGIN/api/site-settings/")"
if grep -q google_tag_manager_id <<< "$SETTINGS"; then
  echo "GTM field: present"
else
  echo "GTM field: missing"
fi
if grep -q openai_configured <<< "$SETTINGS"; then
  echo "openai_configured field: present"
else
  echo "openai_configured field: missing"
fi
if grep -q openai_api_key <<< "$SETTINGS"; then
  echo "SECURITY ERROR: openai_api_key is public"
else
  echo "OpenAI key: hidden"
fi
echo "===== DONE ====="

if [[ "$TARGET" == "backend" || "$TARGET" == "both" ]]; then
  echo
  echo "===== POST-DEPLOY REMINDER ====="
  echo "Sales and SEO assistants use separate credentials."
  echo "Verify each assistant API key in the admin panel."
  echo "Default AvalAI base URL: https://api.avalai.ir/v1"
fi
