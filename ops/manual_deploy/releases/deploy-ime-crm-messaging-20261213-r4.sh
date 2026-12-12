#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

RELEASE=ime-crm-messaging-20261213
ADDABLE_BACKEND_SOURCE=customers/contact_phones.py
APP=/srv/tirexa
BACK="$APP/backend"
FRONT="$APP/frontend"
ORIGIN=https://kavehmetal.com
UPLOAD="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
trap 'rc=$?; printf "IME_CRM_DEPLOY_EXIT=%d\n" "$rc"' EXIT
[[ $# -eq 0 ]] || fail "This installer takes no arguments."
[[ $EUID -eq 0 ]] || fail "Run with sudo or systemd-run."
for tool in systemctl flock tar sha256sum git install curl node npm; do
  command -v "$tool" >/dev/null || fail "Missing command: $tool"
done

exec 9>/run/lock/tirexa-full-deploy.lock
flock -n 9 || fail "Another Tirexa deployment is in progress."
for component in backend frontend; do
  service="tirexa-$component.service"
  systemctl is-active --quiet "$service" || fail "$service is not active."
  [[ "$(systemctl show "$service" -p WorkingDirectory --value)" == "$APP/$component" ]] || fail "Unexpected source directory for $service."
done
[[ -f "$BACK/manage.py" && -f "$FRONT/package-lock.json" && -f "$FRONT/ops/deploy_frontend_release.sh" ]] || fail "Installed application source is unavailable."

pid="$(systemctl show tirexa-backend.service -p MainPID --value)"
[[ "$pid" =~ ^[1-9][0-9]*$ && -r "/proc/$pid/environ" ]] || fail "Backend process environment unavailable."
executable="$(systemctl show tirexa-backend.service -p ExecStart --value | sed -n 's/.*path=\([^ ;}]*\).*/\1/p' | head -n 1)"
backend_python=''
for candidate in "$(dirname -- "$executable")/python" "$BACK/.venv/bin/python" "$BACK/venv/bin/python" "$APP/.venv/bin/python" "$APP/venv/bin/python"; do
  if [[ "$candidate" == "$APP/"* && -x "$candidate" ]]; then
    backend_python="$candidate"
    break
  fi
done
[[ -n "$backend_python" ]] || fail "Backend virtual environment not found."

install -d -m 0700 "$APP/release-backups"
work="$(mktemp -d "$APP/release-backups/$RELEASE-r4.XXXXXX")"
back_stage=''
front_stage=''
rollback_backend=0

finish() {
  local rc=$? file
  trap - EXIT
  if (( rollback_backend )); then
    echo '==> Restoring backend source from before the release'
    while IFS= read -r file; do
      if [[ -f "$work/before/$file" ]]; then
        cp -a -- "$work/before/$file" "$BACK/$file" || printf 'ERROR: Could not restore %s\n' "$file" >&2
      elif [[ "$file" == "$ADDABLE_BACKEND_SOURCE" && -f "$work/new-backend-source" ]]; then
        rm -f -- "$BACK/$file" || printf 'ERROR: Could not remove new %s\n' "$file" >&2
      else
        printf 'ERROR: Missing rollback record for %s\n' "$file" >&2
      fi
    done < "$work/backend-files.txt"
    systemctl restart tirexa-backend.service || printf 'ERROR: Backend restart requires attention.\n' >&2
  fi
  if [[ "$back_stage" == "$APP/backend_ime_crm."* && -d "$back_stage" ]]; then
    rm -rf -- "$back_stage"
  fi
  if [[ "$front_stage" == "$APP/frontend_ime_crm."* && -d "$front_stage" ]]; then
    rm -rf -- "$front_stage"
  fi
  printf 'Backup and deployment records: %s\nIME_CRM_DEPLOY_EXIT=%d\n' "$work" "$rc"
  exit "$rc"
}
trap finish EXIT

echo '==> Verifying the two release archives'
for component in backend frontend; do
  install -m 0600 "$UPLOAD/$RELEASE-$component.tar.gz" "$work/$component.tar.gz"
done
(cd "$work" && sha256sum -c - <<'CHECKSUMS'
c716fbf6408c412c434fc74bf11d51f429ad8160164775c28973c3ca963b002e  backend.tar.gz
964757a65c8ad7d3d52c16780c9d3ae0feec7138725c12dc1fe84ef490294b2d  frontend.tar.gz
CHECKSUMS
)

apply_overlay() {
  "$backend_python" - "$ADDABLE_BACKEND_SOURCE" "$@" <<'PY_OVERLAY'
import ast
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent, indent

addable_source, *directories = sys.argv[1:]
root, payload, manifest = (Path(arg).resolve() for arg in directories)
allowed = {'backend-files.txt': ('products/external_markets.py', 'products/ime_live.py', 'customers/contact_phones.py', 'customers/models.py', 'customers/serializers.py', 'customers/views.py', 'messaging/views.py'), 'frontend-files.txt': ('app/components/admin/CustomerCrmPanel.js',)}
paths = allowed[manifest.name]
expected = {f"{kind}/{name}" for kind in ("base", "updated") for name in paths}
if {item.relative_to(payload).as_posix() for item in payload.rglob("*") if item.is_file()} != expected:
    sys.exit("ERROR: Unexpected release contents.")


def read(path):
    return path.read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")


def find_function(module, name):
    [function] = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == name]
    return function


def uses_trade_write(node, method):
    writer = f"CommodityExchangeTrade.objects.{method}"
    return any(isinstance(expr, ast.Call) and ast.unparse(expr.func) == writer
               for expr in ast.walk(node))


def ime_error_handler(function):
    [handler] = [node for node in ast.walk(function) if isinstance(node, ast.ExceptHandler)
                 and any(isinstance(expr, ast.Name) and expr.id == "_sync_state_error"
                         for expr in ast.walk(node))]
    return handler


def rebase_ime_history(current, base, updated):
    # ???????? ????? ???? ???? ??? ?? ???? ???? ??? ??? ?? ?? ????? ????? ?????.
    # ??? ????? ?????????? ?????????? ? ?????? ???? ????? ?? ???????? ???? ??????? ???????.
    live_function, base_function, updated_function = (
        find_function(ast.parse(source), "sync_ime_market") for source in (current, base, updated)
    )
    [old_loop] = [node for node in ast.walk(base_function)
                  if isinstance(node, ast.For) and uses_trade_write(node, "update_or_create")]
    [new_block] = [node for node in ast.walk(updated_function)
                   if isinstance(node, ast.If) and uses_trade_write(node, "bulk_create")]
    live_nodes = list(ast.walk(live_function))
    old_loops = [node for node in live_nodes if ast.dump(node) == ast.dump(old_loop)]
    new_blocks = [node for node in live_nodes if ast.dump(node) == ast.dump(new_block)]
    write_methods = {"CommodityExchangeTrade.objects.update_or_create",
                     "CommodityExchangeTrade.objects.bulk_create"}
    writes = [node for node in live_nodes if isinstance(node, ast.Call)
              and ast.unparse(node.func) in write_methods]
    if len(writes) != 1 or len(old_loops) + len(new_blocks) != 1:
        raise ValueError("Unrecognized IME history storage code")

    replacements = [(old_loops[0], new_block)] if old_loops else []
    old_handler = ime_error_handler(base_function)
    new_handler = ime_error_handler(updated_function)
    old_handler_signatures = {ast.dump(old_handler)}
    # ????? ??? ?? ?????? ????? ?? ???? ????? ???? ?? ????.
    old_handler.body = [node for node in old_handler.body
                        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                                and ast.unparse(node.value.func) == "logger.warning")]
    old_handler_signatures.add(ast.dump(old_handler))
    handlers = [node for node in live_nodes if ast.dump(node) in old_handler_signatures]
    if len(handlers) == 1:
        replacements.append((handlers[0], new_handler))
    elif not any(ast.dump(node) == ast.dump(new_handler) for node in live_nodes):
        print("Retained the installed IME history exception handler.", flush=True)

    lines = current.decode("utf-8").splitlines(keepends=True)
    updated_lines = updated.decode("utf-8").splitlines(keepends=True)
    for original, replacement in sorted(replacements, key=lambda pair: pair[0].lineno, reverse=True):
        first_line = lines[original.lineno - 1]
        prefix = first_line[:len(first_line) - len(first_line.lstrip())]
        code = "".join(updated_lines[replacement.lineno - 1:replacement.end_lineno])
        lines[original.lineno - 1:original.end_lineno] = [indent(dedent(code), prefix)]
    print("Rebased IME history storage onto the installed source.", flush=True)
    return "".join(lines).encode("utf-8")


def matching_statement(function, statement):
    [pattern] = ast.parse(statement).body
    matches = [node for node in ast.walk(function) if ast.dump(node) == ast.dump(pattern)]
    if len(matches) > 1:
        raise ValueError(f"{function.name} contains multiple candidate statements")
    return matches[0] if matches else None


def rebase_ime_live(current, _base, updated):
    # فقط مسیر پاسخ خالی را روی کد مستقر اعمال می‌کند و تنظیم اتصال، اعتبارسنجی و ثبت خطای سرور را حفظ می‌کند.
    module = ast.parse(current)
    release = ast.parse(updated)
    lines = current.decode("utf-8").splitlines(keepends=True)
    edits = []

    def edit(node, code, *, insert=False):
        start = node.lineno - 1
        prefix = lines[start][:node.col_offset]
        end = start if insert else node.end_lineno
        tail = b"" if insert else lines[end - 1].encode("utf-8")[node.end_col_offset:].strip()
        if prefix.strip() or (tail and not tail.startswith(b"#")):
            raise ValueError("IME live statement shares a line with installed code")
        edits.append((start, end, indent(code, prefix) + "\n"))

    get_json = find_function(module, "_get_json")
    release_get_json = find_function(release, "_get_json")
    [release_handler] = [node for node in ast.walk(release_get_json)
                         if isinstance(node, ast.ExceptHandler) and ast.unparse(node.type) == "urllib.error.HTTPError"]
    empty_market = release_handler.body[0]
    handlers = [node for node in ast.walk(get_json) if isinstance(node, ast.ExceptHandler) and node.type is not None]
    typed_handlers = [node for node in handlers if ast.unparse(node.type) == "urllib.error.HTTPError"]
    candidates = typed_handlers or [
        node for node in handlers if ast.unparse(node.type) == "Exception"
        and any(isinstance(expr, ast.Raise) and expr.exc is not None
                and ast.unparse(expr.exc) == "MarketSyncError(ERROR)" for expr in node.body)
    ]
    if len(candidates) != 1:
        raise ValueError("Unrecognized IME live HTTP error handler")
    [handler] = candidates
    if handler.name != release_handler.name or handler.body[0].lineno == handler.lineno:
        raise ValueError("Unrecognized IME live HTTP error handler")
    if not typed_handlers:
        empty_market.test = ast.BoolOp(op=ast.And(), values=[
            ast.parse("isinstance(exc, urllib.error.HTTPError)", mode="eval").body, empty_market.test
        ])
    code = ast.unparse(empty_market)
    if not matching_statement(get_json, code):
        if any(isinstance(node, ast.Constant) and node.value == 404 for node in ast.walk(handler)):
            raise ValueError("IME live HTTP handler already has a different 404 policy")
        edit(handler.body[0], code, insert=True)
    if not any(isinstance(node, ast.Import) and any(alias.name == "urllib.error" and not alias.asname
                                                   for alias in node.names) for node in module.body):
        [request_import] = [node for node in module.body if isinstance(node, ast.Import)
                            and any(alias.name == "urllib.request" and not alias.asname for alias in node.names)]
        edit(request_import, "import urllib.error", insert=True)

    parse = find_function(module, "parse_snapshot")
    strict_market = matching_statement(parse, "if market is None:\n    raise ValueError('industrial market missing')")
    if strict_market:
        edit(strict_market, "market = market or {}")
    elif not matching_statement(parse, "market = market or {}"):
        raise ValueError("Unrecognized IME live parser market validation")

    sync = find_function(module, "sync_ime_live")
    strict_fetch = matching_statement(sync, "snapshot = parse_snapshot(_get_json(MARKETS_URL), _get_json(OFFERS_URL))")
    offer_fetch = "offers = _get_json(OFFERS_URL)"
    market_fetch = "markets = _get_json(MARKETS_URL) if isinstance(offers, list) and offers else []"
    snapshot = "snapshot = parse_snapshot(markets, offers)"
    if strict_fetch:
        edit(strict_fetch, "\n".join((offer_fetch, market_fetch, snapshot)))
    elif not all(matching_statement(sync, code) for code in (offer_fetch, market_fetch, snapshot)):
        raise ValueError("Unrecognized IME live snapshot fetch")

    for start, end, code in sorted(edits, reverse=True):
        lines[start:end] = [code]
    print("Rebased IME live empty responses onto the installed source.", flush=True)
    return "".join(lines).encode("utf-8")


def stage_source(name, temporary):
    target = root / name
    if target.is_symlink() or not target.parent.is_dir() or target.parent.resolve() != target.parent:
        raise ValueError("unsafe installed source path")
    updated = read(payload / "updated" / name)
    if not target.exists() and name == addable_source:
        # نسخه‌های قدیمی ممکن است این ماژول را نداشته باشند. نسخهٔ تاییدشدهٔ بسته را اضافه می‌کنیم.
        print(f"Adding packaged source absent from the installed backend: {name}", flush=True)
        return updated
    if not target.is_file():
        raise ValueError("missing or invalid installed source")
    current = read(target)
    base = read(payload / "base" / name)
    if current == base:
        return updated
    if current == updated:
        return current
    files = [temporary / filename for filename in ("live", "base", "release")]
    for path, content in zip(files, (current, base, updated)):
        path.write_bytes(content)
    merge = subprocess.run(["git", "merge-file", "-p", *map(str, files)], capture_output=True)
    if merge.returncode == 0:
        return merge.stdout
    if not 0 < merge.returncode <= 127:
        raise ValueError(f"source merge failed (git exit {merge.returncode})")
    if name == "products/external_markets.py":
        return rebase_ime_history(current, base, updated)
    if name == "products/ime_live.py":
        return rebase_ime_live(current, base, updated)
    raise ValueError("overlapping production edits")


staged = {}
conflicts = []
with TemporaryDirectory(dir=manifest.parent) as temp:
    for name in paths:
        try:
            result = stage_source(name, Path(temp))
            if name.endswith(".py"):
                compile(result, name, "exec")
        except (OSError, SyntaxError, ValueError) as error:
            conflicts.append(name)
            print(f"ERROR: {name}: {error}", file=sys.stderr, flush=True)
        else:
            staged[name] = result
            print(f"Verified staged source: {name}", flush=True)
if conflicts:
    sys.exit(f"ERROR: {len(conflicts)} source file(s) could not be staged. Live files are unchanged.")
for name, result in staged.items():
    target = root / name
    target.write_bytes(result)
    target.chmod(0o644)
manifest.write_text("".join(f"{name}\n" for name in paths), encoding="utf-8")
PY_OVERLAY
}

manage() {
  "$backend_python" - "$pid" "$@" <<'PY_MANAGE'
import os
import pwd
import subprocess
import sys
from pathlib import Path

pid, backend, action, *arguments = sys.argv[1:]
if not pid.isdecimal() or int(pid) <= 1:
    sys.exit("ERROR: Backend process unavailable.")
process = Path("/proc") / pid
environment = dict(os.fsdecode(value).split("=", 1) for value in (process / "environ").read_bytes().split(b"\0") if b"=" in value)
identity = pwd.getpwuid(process.stat().st_uid)
environment["PYTHONDONTWRITEBYTECODE"] = "1"
subprocess.run(
    [sys.executable, str(Path(backend) / "manage.py"), action, *arguments], cwd=backend, env=environment,
    user=identity.pw_uid, group=identity.pw_gid, extra_groups=os.getgrouplist(identity.pw_name, identity.pw_gid),
    check=True, timeout=220,
)
PY_MANAGE
}

echo '==> Staging backend and frontend from the installed source'
back_stage="$(mktemp -d "$APP/backend_ime_crm.XXXXXX")"
front_stage="$(mktemp -d "$APP/frontend_ime_crm.XXXXXX")"
for component in backend frontend; do
  mkdir "$work/$component-payload"
  tar --no-same-owner -C "$work/$component-payload" -xzf "$work/$component.tar.gz"
done
tar --exclude='./.git' --exclude='./.venv' --exclude='./venv' --exclude='./media' \
  --exclude='./staticfiles' --exclude='./.env*' --exclude='./*.log' --exclude='./*.sqlite3' \
  --exclude='./docs' --exclude='./openspec' --exclude='./.agents' --exclude='./.claude' \
  --exclude='__pycache__' -C "$BACK" -cf - . | tar --same-owner -C "$back_stage" -xf -
tar --exclude='./node_modules' --exclude='./.next' --exclude='./.git' --exclude='./.env*' \
  --exclude='./.npmrc' --exclude='./.turbo' -C "$FRONT" -cf - . \
  | tar --no-same-owner -C "$front_stage" -xf -
chmod 0755 "$back_stage" "$front_stage"
staging_ok=1
apply_overlay "$back_stage" "$work/backend-payload" "$work/backend-files.txt" || staging_ok=0
apply_overlay "$front_stage" "$work/frontend-payload" "$work/frontend-files.txt" || staging_ok=0
(( staging_ok )) || fail "Review all source staging errors above. Live files are unchanged."
bash -n "$front_stage/ops/deploy_frontend_release.sh"
node "$front_stage/ops/check_release_security.mjs" "$front_stage"


echo '==> Checking staged Django and CRM message permission policy'
manage "$back_stage" check
manage "$back_stage" shell -c '
import inspect
from customers.contact_phones import CustomerPhonesSerializer
from customers.models import CrmContactChannel
from messaging.views import MessagingSendView

assert callable(CustomerPhonesSerializer.update)
assert CrmContactChannel(consent="unknown").manual_send_allowed
assert not CrmContactChannel(consent="revoked").manual_send_allowed
assert not CrmContactChannel(consent="unknown", source="primary_phone_changed").manual_send_allowed
source = inspect.getsource(MessagingSendView.post)
assert "confirmed" in source and "expected_recipient" in source and "manual_send_allowed" in source
print("CRM permission policy verified.")
'

while IFS= read -r file; do
  installed="$BACK/$file"
  parent="$(dirname -- "$installed")"
  if [[ ! -d "$parent" || -L "$parent" || -L "$installed" ]]; then
    fail "Unsafe backend destination: $file"
  elif [[ -f "$installed" ]]; then
    install -d -m0700 "$work/before/$(dirname -- "$file")"
    cp -a -- "$installed" "$work/before/$file"
  elif [[ "$file" == "$ADDABLE_BACKEND_SOURCE" && ! -e "$installed" ]]; then
    printf '%s\n' "$file" > "$work/new-backend-source"
  else
    fail "Missing or invalid backend destination: $file"
  fi
done < "$work/backend-files.txt"

echo '==> Activating backend'
rollback_backend=1
while IFS= read -r file; do
  install -m0644 "$back_stage/$file" "$BACK/$file"
done < "$work/backend-files.txt"
systemctl restart tirexa-backend.service

local_get() {
  curl --http1.1 -sS --max-time 8 --resolve kavehmetal.com:443:127.0.0.1 \
    -o /dev/null -w '%{http_code}' "$ORIGIN$1"
}
ready=0
for attempt in {1..12}; do
  status="$(local_get '/api/commodity-exchange/summary/' || true)"
  if [[ "$status" == 200 ]] && systemctl is-active --quiet tirexa-backend.service; then
    ready=1
    break
  fi
  sleep 2
done
(( ready )) || fail "Public commodity exchange summary returned HTTP ${status:-000}."
status="$(local_get '/api/messaging/send/')"
[[ "$status" == 401 || "$status" == 403 ]] || fail "Protected single-message endpoint returned HTTP $status."

echo '==> Building and activating frontend with the installed release helper'
CANONICAL_SITE_URL="$ORIGIN" NEXT_PUBLIC_SITE_URL="$ORIGIN" NEXT_PUBLIC_API_URL="$ORIGIN/api" \
  FRONTEND_HEALTHCHECK_URL="$ORIGIN/" FRONTEND_HEALTHCHECK_RESOLVE=kavehmetal.com:443:127.0.0.1 \
  bash "$front_stage/ops/deploy_frontend_release.sh" "$front_stage" "$FRONT" tirexa-frontend
rollback_backend=0
systemctl is-active tirexa-backend.service tirexa-frontend.service

echo '==> Running a single official commodity exchange refresh'
pid="$(systemctl show tirexa-backend.service -p MainPID --value)"
manage "$BACK" shell -c '
from products.external_markets import MarketSyncError
from products.ime_live import live_snapshot
from products.steel_scope import steel_trades
from products.tasks import refresh_market

for key in ("ime", "ime_live"):
    try:
        outcome = refresh_market(key, force=True)
        print(key, outcome, flush=True)
        status = "updated" if "synchronized" in outcome else outcome["skipped"]
    except MarketSyncError as exc:
        print(key, "FAILED:", exc, flush=True)
        status = "failed"
    print(("IME_HISTORY_REFRESH=" if key == "ime" else "IME_LIVE_REFRESH=") + status, flush=True)

latest = steel_trades().values_list("trade_date_jalali", flat=True).first()
live = live_snapshot()
print("IME_LAST_CONFIRMED_TRADE_DATE=" + str(latest or "none"))
print("IME_LIVE_STALE=" + str(live["stale"]))
print("IME_LIVE_OFFERS=" + str(live["count"]))
'
echo "Market timer: $(systemctl is-active tirexa-market-sync.timer || true)"
echo '==> Installed combined commodity exchange and CRM messaging release.'
