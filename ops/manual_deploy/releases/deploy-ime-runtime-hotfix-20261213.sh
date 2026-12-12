#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

[[ $EUID -eq 0 ]] || { echo 'Run with sudo or systemd-run.' >&2; exit 1; }
exec 9>/run/lock/tirexa-full-deploy.lock
flock -n 9 || { echo 'Another Tirexa deployment is running.' >&2; exit 1; }
trap 'rc=$?; printf "IME_RUNTIME_DEPLOY_EXIT=%d\n" "$rc"' EXIT

/usr/bin/python3 -u - <<'PY'
import ast
import os
import pwd
import re
import shutil
import stat
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from time import sleep

APP = Path("/srv/tirexa")
BACK = APP / "backend"
SERVICE = "tirexa-backend.service"
FILES = ("products/external_markets.py", "products/ime_live.py")


def service_value(unit, key):
    return subprocess.check_output(
        ["systemctl", "show", unit, "-p", key, "--value"], text=True
    ).strip()


def repair_source(source):
    # تنظیم غایب در استقرار قدیمی از مهلت پیش‌فرض پروژه استفاده می‌کند.
    # روی منبع مستقر فقط دسترسی به همان تنظیم و تعریف logger را تغییر می‌دهیم.
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    edits = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and node.attr == "MARKET_HTTP_TIMEOUT_SECONDS"
                and isinstance(node.value, ast.Name) and node.value.id == "settings"):
            start = offsets[node.lineno - 1] + node.col_offset
            end = offsets[node.end_lineno - 1] + node.end_col_offset
            edits.append((start, end, b'getattr(settings, "MARKET_HTTP_TIMEOUT_SECONDS", 15)'))

    assigned = any(
        isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "logger"
                                             for target in node.targets)
        or isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "logger"
        for node in tree.body
    )
    if not assigned:
        # تعریف ثبت خطا در همان ماژول قرار می‌گیرد تا خطای اصلی حفظ شود.
        index = 0
        if ast.get_docstring(tree, clean=False) is not None:
            index = 1
        while index < len(tree.body) and isinstance(tree.body[index], (ast.Import, ast.ImportFrom)):
            index += 1
        position = offsets[tree.body[index - 1].end_lineno] if index else 0
        newline = b"\r\n" if b"\r\n" in source else b"\n"
        logging_import = any(
            isinstance(node, ast.Import) and any(alias.name == "logging" and not alias.asname for alias in node.names)
            for node in tree.body[:index]
        )
        definition = [b"", b'logger = logging.getLogger(__name__)', b""]
        if not logging_import:
            definition.insert(1, b"import logging")
        edits.append((position, position, newline.join(definition)))

    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def manage(*args):
    pid = int(service_value(SERVICE, "MainPID"))
    if pid <= 1:
        raise RuntimeError("Backend process unavailable")
    proc = Path(f"/proc/{pid}")
    env = dict(os.fsdecode(value).split("=", 1)
               for value in (proc / "environ").read_bytes().split(b"\0") if b"=" in value)
    owner = pwd.getpwuid(proc.stat().st_uid)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [python, str(BACK / "manage.py"), *args], cwd=BACK, env=env,
        user=owner.pw_uid, group=owner.pw_gid, extra_groups=os.getgrouplist(owner.pw_name, owner.pw_gid),
        timeout=210, check=True,
    )


def replace_source(target, data, original_stat):
    with NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_bytes(data)
        os.chown(temporary, original_stat.st_uid, original_stat.st_gid)
        temporary.chmod(stat.S_IMODE(original_stat.st_mode))
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def verify_backend():
    for attempt in range(12):
        status = subprocess.run(
            ["curl", "--http1.1", "-sS", "--max-time", "5", "--resolve", "kavehmetal.com:443:127.0.0.1",
             "-o", "/dev/null", "-w", "%{http_code}", "https://kavehmetal.com/api/commodity-exchange/summary/"],
            capture_output=True, text=True,
        )
        if status.returncode == 0 and status.stdout == "200":
            return
        if attempt < 11:
            sleep(2)
    raise RuntimeError("Commodity exchange summary did not return HTTP 200 after backend restart")


if Path(service_value(SERVICE, "WorkingDirectory")) != BACK or BACK.resolve() != BACK:
    raise SystemExit("Unexpected backend directory")
timer_exec = service_value("tirexa-market-sync.service", "ExecStart")
interpreter = re.search(r"path=(/[^ ;}]+)", timer_exec)
if interpreter is None or not os.access(interpreter[1], os.X_OK):
    raise SystemExit("Market scheduler Python is unavailable")
python = interpreter[1]

changes = []
for relative in FILES:
    target = BACK / relative
    if target.resolve() != target or not target.is_file():
        raise SystemExit(f"Unsafe or missing backend source: {relative}")
    original = target.read_bytes()
    updated = repair_source(original)
    compile(updated, str(target), "exec")
    if updated != original:
        changes.append((target, original, updated, target.stat()))

if changes:
    backups = APP / "release-backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    record = Path(mkdtemp(prefix="ime-runtime-20261213.", dir=backups))
    print(f"Backup: {record}")
    for target, _, _, _ in changes:
        shutil.copy2(target, record / target.name)
    restart_attempted = False
    try:
        for target, _, updated, info in changes:
            replace_source(target, updated, info)
            print(f"Patched {target.relative_to(BACK)}")
        manage("check")
        restart_attempted = True
        subprocess.run(["systemctl", "restart", SERVICE], check=True)
        verify_backend()
    except Exception:
        for target, original, _, info in changes:
            replace_source(target, original, info)
        if restart_attempted:
            subprocess.run(["systemctl", "restart", SERVICE], check=True)
        raise
    for worker in ("tirexa-celery.service", "tirexa-celery-worker.service"):
        active = subprocess.run(["systemctl", "is-active", "--quiet", worker]).returncode == 0
        if active and Path(service_value(worker, "WorkingDirectory")) == BACK:
            subprocess.run(["systemctl", "restart", worker], check=True)
print("IME_RUNTIME_PATCH=ready")

manage("shell", "-c", """
from products.steel_scope import steel_trades
from products.tasks import refresh_market
from time import sleep

failed = False
for key, label in (("ime", "HISTORY"), ("ime_live", "LIVE")):
    try:
        result = refresh_market(key, force=True)
        if "skipped" in result:
            sleep(4)
            result = refresh_market(key, force=True)
        failed |= "synchronized" not in result
        print("IME_" + label + "_REFRESH=" + ("updated" if "synchronized" in result else result["skipped"]), flush=True)
        print(key, result, flush=True)
    except Exception as exc:
        failed = True
        print("IME_" + label + "_REFRESH=failed", flush=True)
        while exc is not None:
            print(type(exc).__name__, " ".join(str(exc).split())[:400], flush=True)
            exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
print("IME_LAST_CONFIRMED_TRADE_DATE=" + str(steel_trades().values_list("trade_date_jalali", flat=True).first()))
if failed:
    raise SystemExit(2)
""")
PY
