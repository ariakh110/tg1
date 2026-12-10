# Manual Deployment Tools

These files are the version-controlled source for the Kavex manual deployment workflow.

- `deploy.ps1` discovers the backend from its own location and the sibling `kavehmetal front` repository, builds archives from the committed `dev-ariakhayer` branches, validates the frontend archive, copies the canonical updater to the current user's `deploy` folder, and optionally uploads/applies the release as `deploy@130.185.75.68` by default.
- `update.sh` is uploaded to `/srv/tirexa/update.sh` beside the release archives.
- `frontend/ops/deploy_frontend_release.sh` is carried inside `frontend.tar.gz` and performs the isolated install, build, activation, and rollback.

The remote upload first stages files under the `deploy` user's home directory. The apply step then requests `sudo`, installs the release files under `/srv/tirexa`, and runs the updater as root. This avoids requiring direct write access to `/srv/tirexa` for the SSH account.

For backend releases, the updater discovers the Python environment used by the systemd service or a conventional `/srv/tirexa` virtual-environment path. It creates `.venv` only when no existing environment is available, synchronizes `requirements.txt`, and then runs migrations and `collectstatic`.

For a narrowly scoped CRM mobile API release, `CRM_MOBILE_ONLY=1 bash /srv/tirexa/update.sh backend` preserves the current domain environment and skips dependency installation, media preparation, `collectstatic`, catalog/market synchronization, timer installation, and Celery restarts. It still applies database migrations and restarts the backend. Health requests use HTTP/1.1 to avoid the known origin-side HTTP/2 curl failure.

After migrations, `update.sh` runs the idempotent catalog baseline and market synchronization commands. IME synchronization reads the official physical-trade service with a bounded request and keeps the last successful rows if that service is unavailable. Global synchronization is skipped with a warning until a provider key is configured. The post-deploy checks request all three market APIs and both new pages.

The updater restarts any installed `tirexa-celery`, `tirexa-celery-worker`, or `tirexa-celery-beat` systemd units so the market schedules load the new tasks. The global-market task checks hourly and honors the 1–168 hour minimum interval selected by the administrator. If no beat unit is installed, run the two sync management commands from cron or add a Celery beat service before relying on unattended updates.

Configure the global-market provider from the admin dashboard under `تنظیمات سایت → بازار جهانی فلزات`. The server environment key remains an optional fallback for existing deployments:

```dotenv
METALS_DEV_API_KEY=replace-with-server-side-key
MARKET_HTTP_TIMEOUT_SECONDS=15
```

Do not add `METALS_DEV_API_KEY` to any `NEXT_PUBLIC_*` frontend variable. The admin settings API never returns the stored key. Without a configured key, `/global-metals` displays a clear unavailable state and any reviewed CSV observations remain visible. Staff can upload CSV from the same settings panel, call `POST /api/admin/global-metals/import/` using an authenticated admin token, or run `python manage.py import_global_metals /path/to/file.csv`. Required headers are `instrument_code,name_fa,name_en,price,currency,unit,exchange,observed_at,provider,source_url`.

Daily channel reports are managed from `پیام‌رسانی → پیام‌های آماده بورس`. After deploying the messaging migrations, configure independent Telegram and Bale bot tokens and channel destinations in that tab. The owner-supplied default channel links are `https://t.me/kavehmetal` and `https://ble.ir/kavehmetal`; each bot must have permission to post in its respective channel. The HTTPS Telegram API root can be changed to a reachable relay where needed. Tokens are write-only and blank updates preserve existing credentials.

Select a report date and either item/producer/delivery reports or group summaries, then generate previews. An empty requested day does not silently fall back to older reports. Publishing requires an explicit admin action; deploying or generating previews never posts messages. The existing outbound log records each platform's result. Already successful drafts are not resent, definite rejections support explicit retry, and uncertain delivery requires checking the channel before any manual repost. VAT defaults to zero additional adjustment; any selected percentage is disclosed in the message.

For manual server upload, run:

```powershell
.\ops\manual_deploy\deploy.ps1 both -PrepareOnly
```

Then upload the generated archive files and `update.sh` from `%USERPROFILE%\deploy`. The `-PrepareOnly` option never connects to the server. Use `-DeployDir` to choose another output folder and `-SshPort` for a nonstandard SSH port. Advanced overrides are available through `KAVEHMETAL_BACKEND_REPO`, `KAVEHMETAL_FRONTEND_REPO`, `KAVEHMETAL_DEPLOY_DIR`, `KAVEHMETAL_DEPLOY_SERVER`, `KAVEHMETAL_DEPLOY_SSH_PORT`, and `KAVEHMETAL_APP_ROOT`.

The updater migrates only the public-domain keys in the existing backend and frontend environment files, including the backend `FRONTEND_BASE`. It preserves all secrets and writes a one-time `.pre-kavehmetal` backup beside each changed environment file.

For frontend releases, the updater probes the local Nginx HTTPS listener and verifies that the canonical host serves normally while the raw origin IP and unconfigured legacy host are rejected by the default Nginx virtual host (`return 444`). Curl may report HTTP `000` with exit `52` or `56` because Nginx intentionally closes the connection without an HTTP response. The updater also verifies the lowercase ST52 redirect and requires exactly one canonical sitemap directive in `robots.txt`. The defaults can be overridden with `CANONICAL_HOST`, `CANONICAL_ORIGIN`, `LEGACY_CANONICAL_HOST`, `ORIGIN_IP_HOST`, and `FRONTEND_API_URL`.

### Windows line endings: invalid option name / pipefail

The standalone updater copied by deploy.ps1 is normalized to UTF-8 without BOM and LF, independently of the checkout's line endings. Git archive already applies .gitattributes to archived shell helpers.

For an updater uploaded before this fix, normalize both the uploaded source and installed copy, then retry:

```bash
sudo sed -i 's/\r$//' /home/deploy/kavehmetal-release/update.sh /srv/tirexa/update.sh
sudo env APP_ROOT=/srv/tirexa bash /srv/tirexa/update.sh both
```

Regression: powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/manual_deploy/test_shell_export.ps1. No real deployment is performed by that test.
