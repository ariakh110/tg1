#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

[[ $EUID -eq 0 ]] || { echo 'Run with sudo or systemd-run.' >&2; exit 1; }
exec 9>/run/lock/tirexa-full-deploy.lock
flock -n 9 || { echo 'Another Tirexa deployment is running.' >&2; exit 1; }
trap 'rc=$?; printf "CRM_MOBILE_ACTIVITY_DEPLOY_EXIT=%d\n" "$rc"' EXIT

/usr/bin/python3 -u - <<'PY'
import os
import pwd
import re
import shutil
import stat
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from time import sleep

back = Path("/srv/tirexa/backend")
service = "tirexa-backend.service"
target = back / "customers/mobile_api.py"


def service_value(unit, key):
    return subprocess.check_output(
        ["systemctl", "show", unit, "-p", key, "--value"], text=True
    ).strip()


def repair_source(source):
    # فقط روش ثبت فعالیت این کلاس را تغییر می‌دهد و بقیهٔ API مستقر را حفظ می‌کند.
    prefix = b"class MobileActivityCreateView(MobileRoleAPIView):\n"
    before = b'''    def post(self, request):
        serializer = MobileActivityCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        customer = get_object_or_404(
            _customer_scope(request.user, self.role_code), pk=data["customer_id"]
        )
'''
    after = before.replace(b"post(self, request):", b"post(self, request, pk):").replace(
        b"        customer = get_object_or_404(",
        (
            '        # فعالیت فقط روی پروندهٔ مسیر ثبت می‌شود و شناسهٔ ناسازگار پذیرفته نیست.\n'
            '        if data["customer_id"] != pk:\n'
            '            raise serializers.ValidationError({"customer_id": "شناسهٔ مشتری با پروندهٔ انتخاب‌شده هم‌خوانی ندارد."})\n'
            '        customer = get_object_or_404('
        ).encode(),
    ).replace(b'pk=data["customer_id"]', b"pk=pk")
    eol = b"\r\n" if b"\r\n" in source else b"\n"
    old = (prefix + before).replace(b"\n", eol)
    new = (prefix + after).replace(b"\n", eol)
    if source.count(new) == 1:
        return source
    if source.count(old) != 1:
        raise SystemExit("Installed activity handler differs from the supported source")
    return source.replace(old, new, 1)


def replace_source(data):
    with NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_bytes(data)
        os.chown(temporary, metadata.st_uid, metadata.st_gid)
        temporary.chmod(stat.S_IMODE(metadata.st_mode))
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def manage(*args):
    pid = int(service_value(service, "MainPID"))
    if pid <= 1:
        raise RuntimeError("Backend process unavailable")
    proc = Path(f"/proc/{pid}")
    env = dict(os.fsdecode(value).split("=", 1)
               for value in (proc / "environ").read_bytes().split(b"\0") if b"=" in value)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    owner = pwd.getpwuid(proc.stat().st_uid)
    subprocess.run(
        [interpreter[1], str(back / "manage.py"), *args], cwd=back, env=env,
        user=owner.pw_uid, group=owner.pw_gid, extra_groups=os.getgrouplist(owner.pw_name, owner.pw_gid),
        timeout=120, check=True,
    )


if Path(service_value(service, "WorkingDirectory")) != back or target.resolve() != target or not target.is_file():
    raise SystemExit("Unexpected backend source path")
interpreter = re.search(r"path=(/[^ ;}]+)", service_value("tirexa-market-sync.service", "ExecStart"))
if interpreter is None or not os.access(interpreter[1], os.X_OK):
    raise SystemExit("Backend Python is unavailable")

original = target.read_bytes()
updated = repair_source(original)
compile(updated, str(target), "exec")
metadata = target.stat()
if updated != original:
    backups = back.parent / "release-backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    record = Path(mkdtemp(prefix="crm-mobile-activity-20261214.", dir=backups))
    shutil.copy2(target, record / target.name)
    print(f"Backup: {record}")
    restart_attempted = False
    try:
        replace_source(updated)
        manage("check")
        manage("shell", "-c", (
            'from django.urls import resolve; from inspect import signature; '
            'route = resolve("/api/v1/crm/mobile/customers/1/activities/"); '
            'assert tuple(signature(route.func.cls.post).parameters) == ("self", "request", "pk")'
        ))
        restart_attempted = True
        subprocess.run(["systemctl", "restart", service], check=True)
        for attempt in range(12):
            probe = subprocess.run(
                ["curl", "--http1.1", "-sS", "--max-time", "5", "--resolve", "kavehmetal.com:443:127.0.0.1",
                 "-o", "/dev/null", "-w", "%{http_code}", "https://kavehmetal.com/api/v1/crm/mobile/customers/1/activities/"],
                capture_output=True, text=True,
            )
            if probe.returncode == 0 and probe.stdout in {"401", "403"}:
                break
            if attempt < 11:
                sleep(2)
        else:
            raise RuntimeError("Protected CRM activity route did not respond after restart")
    except Exception:
        replace_source(original)
        if restart_attempted:
            subprocess.run(["systemctl", "restart", service], check=True)
        raise
print("CRM_MOBILE_ACTIVITY_API=ready")
PY
